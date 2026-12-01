"""Firmware check for the Stealth 600: reads the firmware bundled with a local Swarm II install.

Read-only and offline: no network, no mounting, no device access. The source is a Swarm II
Data/Firmware folder, either picked by the user or found on an already mounted NTFS partition.
"""
import configparser
import os
import re
import time

PIDS = {"transmitter": "10F5_224C", "headset": "10F5_224E"}
PRODUCT_DIR = "STEALTH_600"
SWARM_FIRMWARE = ("Program Files", "Turtle Beach Swarm II", "Data", "Firmware")
NTFS_TYPES = {"ntfs", "ntfs3", "fuseblk"}
MOUNTS = os.environ.get("TB600_MOUNTS", "/proc/self/mounts")
_STRIP = " \t\r\n\x00"


class FirmwareError(Exception):
    pass


def parse_version(s):
    # int() on raw parts would accept "1_0", "+1", " 1" and full-width digits
    if not isinstance(s, str):
        raise ValueError(f"not a string: {s!r}")
    s = s.strip(_STRIP)
    if not re.fullmatch(r"[0-9]+(\.[0-9]+)*", s, re.ASCII):
        raise ValueError(f"bad version: {s!r}")
    return tuple(int(p) for p in s.split("."))


def compare(installed, available):
    try:
        a, b = parse_version(installed), parse_version(available)
    except ValueError:
        return "unknown"
    n = max(len(a), len(b))
    a, b = a + (0,) * (n - len(a)), b + (0,) * (n - len(b))
    return "update" if a < b else "newer_installed" if a > b else "current"


def _name(v):
    if not v or v in (".", "..") or any(c in v for c in "/\\\x00"):
        raise ValueError(f"bad file name: {v!r}")
    return v


def _read_package(d):
    with open(os.path.join(d, "version.ini"), "rb") as f:
        cp = configparser.ConfigParser(interpolation=None)
        cp.read_string(f.read().decode("utf-8-sig"))
    sec = next((s for s in cp.sections() if s.lower() == "general"), None)
    if sec is None:
        raise ValueError("no [General] section")
    version = parse_version(cp.get(sec, "version", fallback=None)) and cp.get(sec, "version").strip(_STRIP)
    fw_version = cp.get(sec, "fw_version", fallback="")
    if not re.fullmatch(r"[0-9]+", fw_version, re.ASCII):
        raise ValueError(f"bad fw_version: {fw_version!r}")
    pkg = os.path.join(d, fw_version)
    with open(os.path.join(pkg, "info.ini"), "rb") as f:
        text = f.read().decode("utf-8-sig")
    info = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line[0] in ";#[" or "=" not in line:
            continue
        k, _, v = line.partition("=")
        k = k.strip().lower()
        if k in info:
            raise ValueError(f"duplicate key: {k}")
        info[k] = v.strip()
    binfile = os.path.join(pkg, _name(info.get("file")))
    if not os.path.isfile(binfile):
        raise ValueError(f"missing: {binfile}")
    if not os.path.realpath(binfile).startswith(os.path.realpath(pkg) + os.sep):
        raise ValueError(f"points outside the package: {binfile}")
    nvkey = os.path.join(pkg, _name(info["nvkey"])) if info.get("nvkey") else None
    return {"version": version, "fw_version": fw_version, "file": binfile, "nvkey": nvkey}


def read_package(fw_root, pid):
    d = os.path.join(fw_root, PRODUCT_DIR, pid)
    if not os.path.exists(os.path.join(d, "version.ini")):
        return None
    try:
        return _read_package(d)
    except (OSError, ValueError, configparser.Error) as e:
        raise FirmwareError(f"{d}: {e}") from e


def _walk(base, parts):
    """Follow parts under base, matching names case-insensitively when the exact one is missing."""
    try:
        for p in parts:
            nxt = os.path.join(base, p)
            if not os.path.isdir(nxt):
                hit = next((n for n in sorted(os.listdir(base)) if n.lower() == p.lower()), None)
                if hit is None:
                    return None
                nxt = os.path.join(base, hit)
            base = nxt
    except (OSError, ValueError):
        return None
    return base


def normalize_source(path):
    if not path or not isinstance(path, str):
        return None
    path = path.rstrip("/") or "/"
    if os.path.basename(path).lower() == PRODUCT_DIR.lower():
        path = os.path.dirname(path) or "/"
    for parts in ((), ("Firmware",), ("Data", "Firmware"), SWARM_FIRMWARE):
        base = _walk(path, parts)
        if base and _walk(base, (PRODUCT_DIR,)):
            return base
    return None


def mounted_ntfs(mounts_file=None):
    try:
        with open(mounts_file or MOUNTS, errors="replace") as f:
            lines = f.read().splitlines()
    except OSError:
        return []
    out = []
    for line in lines:
        fields = line.split()
        if len(fields) >= 3 and fields[2] in NTFS_TYPES:
            out.append(re.sub(r"\\([0-7]{3})", lambda m: chr(int(m[1], 8)), fields[1]))
    return out


def find_sources(firmware_dir=None, mounts_file=None):
    out, seen = [], set()
    for cand in [firmware_dir] + mounted_ntfs(mounts_file):
        s = normalize_source(cand)
        if s and os.path.realpath(s) not in seen:
            seen.add(os.path.realpath(s))
            out.append(s)
    return out


def signature(sources):
    def mtime(s, pid):
        try:
            return os.stat(os.path.join(s, PRODUCT_DIR, pid, "version.ini")).st_mtime_ns
        except (OSError, ValueError):
            return None
    return tuple((s, pid, mtime(s, pid)) for s in sources for pid in PIDS.values())


def check(installed, sources, now=None):
    err, source, found = None, None, {}
    for s in sources:
        pk = {}
        for role, pid in PIDS.items():
            try:
                p = read_package(s, pid)
            except FirmwareError as e:
                err = err or f"{s}: {e}"
                continue
            if p:
                pk[role] = p
        if pk:
            source, found = s, pk
            break
    res = {"checked": now or time.time(), "source": source, "status": None, "error": err}
    for role in PIDS:
        inst = (installed or {}).get(role) or (installed or {}).get(f"{role}_fw")  # Headset.info() uses *_fw
        inst = inst.strip(_STRIP) or None if isinstance(inst, str) else None
        p = found.get(role)
        avail = p["version"] if p else None
        res[role] = {"installed": inst, "available": avail, "file": p["file"] if p else None,
                     "status": compare(inst, avail)}
    sts = [res[r]["status"] for r in PIDS]
    res["status"] = ("no_source" if source is None else "update" if "update" in sts
                     else "current" if all(x == "current" for x in sts)
                     else "newer_installed" if "newer_installed" in sts else "unknown")
    return res
