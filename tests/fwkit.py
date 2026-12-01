"""Test helpers for the firmware check: synthetic Swarm II Data/Firmware trees and fake mount tables.

Nothing proprietary: the trees hold hand-written version.ini / info.ini files (CRLF, info.ini without a
section header, like the real ones) and placeholder .bin/.xml files with a few ASCII bytes.
"""
import os
from pathlib import Path

HERE = Path(__file__).resolve().parent
FIXTURES = HERE / "fixtures"
PIDS = {"transmitter": "10F5_224C", "headset": "10F5_224E"}
NAMES = {"transmitter": ("VTB_2242_SPARROW_TX", "SPARROW_TX"), "headset": ("VTB_2244_SPARROW_RX", "SPARROW_RX")}
SWARM_FIRMWARE = ("Program Files", "Turtle Beach Swarm II", "Data", "Firmware")


def fw_number(version):
    """6.163.1646.0 -> 61631646 (Swarm's fw_version: the first three parts glued)."""
    return "".join(version.split(".")[:3])


def make_tree(fw_root, versions, bins=True):
    """Writes <fw_root>/STEALTH_600/<PID>/version.ini + <fw_version>/info.ini (+ placeholder .bin/.xml).

    versions: {"transmitter": "6.170.0.0", "headset": "6.171.0.0"} (a role may be left out).
    Returns {role: absolute path of its .bin}.
    """
    out = {}
    for role, ver in versions.items():
        d = Path(fw_root) / "STEALTH_600" / PIDS[role]
        num = fw_number(ver)
        pkg = d / num
        pkg.mkdir(parents=True, exist_ok=True)
        (d / "version.ini").write_bytes(f"[General]\r\nversion={ver}\r\nfw_version={num}\r\n".encode())
        tag = "_".join(ver.split(".")[:3])
        binname = f"{NAMES[role][0]}_fota_package_v{tag}.bin"
        nvname = f"{NAMES[role][1]}_NVkey_v{tag}.xml"
        (pkg / "info.ini").write_bytes(f"file={binname}\r\nnvkey={nvname}\r\n".encode())
        if bins:
            (pkg / binname).write_bytes(b"synthetic placeholder, not firmware")
            (pkg / nvname).write_bytes(b'<NvKeyTable Version="2.0"></NvKeyTable>')
        out[role] = str((pkg / binname).resolve())
    return out


def make_swarm_install(mount, versions):
    """A fake Windows partition: <mount>/Program Files/Turtle Beach Swarm II/Data/Firmware/STEALTH_600/…"""
    root = Path(mount).joinpath(*SWARM_FIRMWARE)
    make_tree(root, versions)
    return str(root)


def write_mounts(path, entries):
    """/proc/self/mounts-style file. entries: [(target, fstype)]. Spaces are escaped as \\040 like the kernel does."""
    lines = [f"/dev/fake{i} {t.replace(' ', chr(92) + '040')} {fs} ro,relatime 0 0\n" for i, (t, fs) in enumerate(entries)]
    Path(path).write_text("proc /proc proc rw 0 0\n" + "".join(lines))
    return str(path)


def isolate_env():
    for k in ("TB600_STATE", "TB600_CONFIG", "TB600_MOUNTS"):
        os.environ.pop(k, None)
