"""CA1-CA4: tb600_fw reads the firmware bundled with a local Swarm II install. No network, no hardware, no mounting."""
import ast, inspect, os
from pathlib import Path

import pytest

import fwkit
import tb600_fw as fw

T0 = 1_800_000_000.0
INSTALLED = {"transmitter": "6.163.1646.0", "headset": "6.163.1646.0"}
NEW = {"transmitter": "6.170.0.0", "headset": "6.171.0.0"}


@pytest.fixture
def no_mounts(tmp_path):
    return fwkit.write_mounts(tmp_path / "mounts", [])


# --- CA1: installed vs available ---------------------------------------------------------------
def test_ca1_parse_version():
    assert fw.parse_version("6.163.1646.0") == (6, 163, 1646, 0)
    assert fw.parse_version(" 6.163.1646.0\x00\n") == (6, 163, 1646, 0)
    assert fw.parse_version("7") == (7,)
    # int() accepts "1_0", "+1", " 1" and full-width digits: the parser must not
    for bad in (None, "", "6..1", "v6.1", "6.x", "6.1-beta", "-1.2", "6.1_0", "6.+1", "6. 1", "６.1", 6.1, b"6.1"):
        with pytest.raises(ValueError):
            fw.parse_version(bad)


@pytest.mark.parametrize("installed,available,want", [
    ("6.163.1646.0", "6.170.0.0", "update"),
    ("6.163.1646.0", "6.163.1646.0", "current"),
    ("6.170.0.0", "6.163.1646.0", "newer_installed"),
    ("6.99.0.0", "6.163.0.0", "update"),  # numeric, not lexicographic
    ("6.163", "6.163.0.0", "current"),  # missing parts count as 0
    (None, "6.163.1646.0", "unknown"),
    ("6.163.1646.0", None, "unknown"),
    ("garbage", "6.163.1646.0", "unknown"),
    ("6.163.1646.0", "６.170", "unknown"),
])
def test_ca1_compare(installed, available, want):
    assert fw.compare(installed, available) == want


def test_ca1_no_network_code():
    """Decision 2026-12-01: no server, no key, no network. The module must not even import a network stack."""
    tree = ast.parse(inspect.getsource(fw))
    mods = {a.name.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    mods |= {n.module.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module}
    assert not mods & {"urllib", "http", "socket", "requests", "ssl", "ftplib", "subprocess", "threading",
                       "importlib"}
    assert "__import__" not in inspect.getsource(fw)


def test_ca3_mounts_path_override(monkeypatch, tmp_path):
    import importlib
    monkeypatch.setenv("TB600_MOUNTS", str(tmp_path / "m"))
    try:
        assert importlib.reload(fw).MOUNTS == str(tmp_path / "m")
    finally:
        monkeypatch.delenv("TB600_MOUNTS")
        importlib.reload(fw)
    assert fw.MOUNTS == "/proc/self/mounts"


# --- CA2: version.ini + info.ini ----------------------------------------------------------------
def test_ca2_read_package(tmp_path):
    bins = fwkit.make_tree(tmp_path, NEW)
    p = fw.read_package(str(tmp_path), "10F5_224C")
    assert p == {"version": "6.170.0.0", "fw_version": "61700", "file": bins["transmitter"],
                 "nvkey": str(Path(bins["transmitter"]).with_name("SPARROW_TX_NVkey_v6_170_0.xml"))}
    assert fw.read_package(str(tmp_path), "10F5_224E")["version"] == "6.171.0.0"


def test_ca2_missing_package_is_none(tmp_path):
    fwkit.make_tree(tmp_path, {"transmitter": "6.170.0.0"})
    assert fw.read_package(str(tmp_path), "10F5_224E") is None
    assert fw.read_package(str(tmp_path / "nowhere"), "10F5_224C") is None


def _pkg(tmp_path, version_ini, info_ini=b"file=a.bin\r\nnvkey=a.xml\r\n", fwdir="61700", files=("a.bin",)):
    d = tmp_path / "STEALTH_600" / "10F5_224C"
    (d / fwdir).mkdir(parents=True, exist_ok=True)
    (d / "version.ini").write_bytes(version_ini)
    if info_ini is not None:
        (d / fwdir / "info.ini").write_bytes(info_ini)
    for f in files:
        (d / fwdir / f).write_bytes(b"x")
    return str(tmp_path)


GOOD_V = b"[General]\r\nversion=6.170.0.0\r\nfw_version=61700\r\n"


def test_ca2_tolerates_bom_lf_and_case(tmp_path):
    root = _pkg(tmp_path, b"\xef\xbb\xbf[general]\nVersion = 6.170.0.0\nFW_VERSION=61700\n",
                info_ini=b"\xef\xbb\xbf; comment\nFILE = a.bin\n")
    p = fw.read_package(root, "10F5_224C")
    assert p["version"] == "6.170.0.0" and p["file"].endswith("/61700/a.bin") and p["nvkey"] is None


@pytest.mark.parametrize("version_ini,info_ini,files", [
    (b"[General]\r\nfw_version=61700\r\n", b"file=a.bin\r\n", ("a.bin",)),                       # no version
    (b"[General]\r\nversion=6.x\r\nfw_version=61700\r\n", b"file=a.bin\r\n", ("a.bin",)),        # bad version
    (b"[General]\r\nversion=6.170.0.0\r\n", b"file=a.bin\r\n", ("a.bin",)),                      # no fw_version
    (b"[General]\r\nversion=6.170.0.0\r\nfw_version=../61700\r\n", b"file=a.bin\r\n", ("a.bin",)),  # traversal
    (b"version=6.170.0.0\r\nfw_version=61700\r\n", b"file=a.bin\r\n", ("a.bin",)),               # no section
    (GOOD_V, None, ("a.bin",)),                                                                   # no info.ini
    (GOOD_V, b"nvkey=a.xml\r\n", ("a.bin",)),                                                      # no file=
    (GOOD_V, b"file=missing.bin\r\n", ("a.bin",)),                                                 # .bin absent
    (GOOD_V, b"file=../../../etc/passwd\r\n", ("a.bin",)),                                         # traversal
    (GOOD_V, b"file=/etc/passwd\r\n", ("a.bin",)),                                                 # absolute
    (GOOD_V, b"file=..\\..\\evil.bin\r\n", ("a.bin",)),                                            # NSIS-style
    (GOOD_V, b"file=\r\n", ("a.bin",)),                                                            # empty
    (b"\xff\xfe\x00garbage", b"file=a.bin\r\n", ("a.bin",)),                                       # binary
    (GOOD_V, b"\xff\xfe\x00\x01", ("a.bin",)),                                                     # binary info
    (b"[General]\r\nversion=6.170.0.0\r\nversion=6.171.0.0\r\nfw_version=61700\r\n", b"file=a.bin\r\n", ("a.bin",)),
    (GOOD_V, b"file=a.bin\r\nfile=b.bin\r\n", ("a.bin", "b.bin")),                              # duplicate file=
    (GOOD_V, b"file=a.bin\r\nFILE=a.bin\r\n", ("a.bin",)),                                      # duplicate, other case
    (GOOD_V, b"file=a.bin\r\nnvkey=../../x.xml\r\n", ("a.bin",)),                                # nvkey traversal
    (GOOD_V, b"file=a.bin\r\nnvkey=..\r\n", ("a.bin",)),                                         # nvkey ..
    (GOOD_V, b"file=a.bin\r\nnvkey=/etc/x.xml\r\n", ("a.bin",)),                                 # nvkey absolute
])
def test_ca2_malformed_is_firmwareerror(tmp_path, version_ini, info_ini, files):
    root = _pkg(tmp_path, version_ini, info_ini, files=files)
    with pytest.raises(fw.FirmwareError):
        fw.read_package(root, "10F5_224C")


def test_ca2_bin_symlink_outside_package(tmp_path):
    outside = tmp_path / "outside.bin"
    outside.write_bytes(b"not here")
    root = _pkg(tmp_path / "t", GOOD_V, b"file=a.bin\r\n", files=())
    os.symlink(outside, tmp_path / "t" / "STEALTH_600" / "10F5_224C" / "61700" / "a.bin")
    with pytest.raises(fw.FirmwareError):
        fw.read_package(root, "10F5_224C")


def test_ca2_bin_symlink_inside_package_ok(tmp_path):
    root = _pkg(tmp_path, GOOD_V, b"file=a.bin\r\n", files=("real.bin",))
    pkg = tmp_path / "STEALTH_600" / "10F5_224C" / "61700"
    os.symlink(pkg / "real.bin", pkg / "a.bin")
    assert os.path.realpath(fw.read_package(root, "10F5_224C")["file"]) == str((pkg / "real.bin").resolve())


def test_ca2_mutations_only_firmwareerror(tmp_path):
    """Every single-line deletion / byte flip of a good pair: a dict or FirmwareError, never another exception."""
    good_info = b"file=a.bin\r\nnvkey=a.xml\r\n"
    variants = []
    for src, which in ((GOOD_V, "v"), (good_info, "i")):
        lines = src.splitlines(keepends=True)
        muts = [b"".join(lines[:i] + lines[i + 1:]) for i in range(len(lines))]
        muts += [src[:n] for n in range(0, len(src), 3)]
        for b in (b"", b"==", b"=[", b"\x00", b"]", b"\xc3"):
            muts += [src.replace(b"=", b, 1), src.replace(b"\r\n", b, 1)]
        variants += [(m, good_info) if which == "v" else (GOOD_V, m) for m in muts]
    wrong = []
    for i, (v, inf) in enumerate(variants):
        root = _pkg(tmp_path / str(i), v, inf)
        try:
            p = fw.read_package(root, "10F5_224C")
        except fw.FirmwareError:
            continue
        except Exception as e:
            wrong.append(f"{type(e).__name__}: {e!r} for {v!r} / {inf!r}")
            continue
        if p is not None and not (isinstance(p["version"], str) and os.path.isfile(p["file"])):
            wrong.append(f"bad result {p!r}")
    assert not wrong, "\n".join(wrong[:10])


# --- CA3: where to look ---------------------------------------------------------------------------
def test_ca3_ntfs_mounts_from_mount_table(tmp_path):
    m = fwkit.write_mounts(tmp_path / "mounts", [("/mnt/Windows Disk", "ntfs3"), ("/home", "ext4"),
                                                 ("/run/media/u/C", "fuseblk"), ("/mnt/old", "ntfs")])
    assert fw.mounted_ntfs(m) == ["/mnt/Windows Disk", "/run/media/u/C", "/mnt/old"]
    assert fw.mounted_ntfs(str(tmp_path / "missing")) == []


def test_ca3_finds_swarm_on_mounted_windows(tmp_path):
    win = tmp_path / "win c"
    root = fwkit.make_swarm_install(win, NEW)
    m = fwkit.write_mounts(tmp_path / "mounts", [(str(win), "ntfs3"), (str(tmp_path / "empty"), "ntfs3")])
    assert fw.find_sources(None, m) == [root]


def test_ca3_configured_folder_first_and_deduplicated(tmp_path):
    win = tmp_path / "win"
    on_win = fwkit.make_swarm_install(win, NEW)
    mine = tmp_path / "mine" / "Firmware"
    fwkit.make_tree(mine, {"transmitter": "6.180.0.0"})
    m = fwkit.write_mounts(tmp_path / "mounts", [(str(win), "ntfs3")])
    assert fw.find_sources(str(mine), m) == [str(mine), on_win]
    assert fw.find_sources(on_win, m) == [on_win]  # same folder twice: listed once
    assert fw.find_sources(on_win + "/", m) == [on_win]  # trailing slash
    install = str(Path(on_win).parent.parent)  # …/Turtle Beach Swarm II picked by hand, same as the mount's
    assert fw.find_sources(install, m) == [on_win]
    link = tmp_path / "link-to-win-firmware"
    os.symlink(on_win, link)
    assert fw.find_sources(str(link), m) == [str(link)]  # same folder through a symlink: first spelling kept


@pytest.mark.parametrize("pick", ["partition", "install", "data", "firmware", "stealth"])
def test_ca3_normalize_user_pick(tmp_path, pick):
    root = Path(fwkit.make_swarm_install(tmp_path / "c", NEW))
    chosen = {"partition": tmp_path / "c", "install": root.parent.parent, "data": root.parent, "firmware": root,
              "stealth": root / "STEALTH_600"}[pick]
    assert fw.normalize_source(str(chosen)) == str(root)


def test_ca3_normalize_case_insensitive_and_none(tmp_path):
    fwkit.make_tree(tmp_path / "c" / "program files" / "turtle beach swarm ii" / "DATA" / "firmware", NEW)
    found = fw.normalize_source(str(tmp_path / "c"))
    assert found and fw.read_package(found, "10F5_224C")["version"] == "6.170.0.0"
    assert fw.normalize_source(str(tmp_path / "nothing")) is None
    assert fw.normalize_source(None) is None


def test_ca3_never_mounts_or_writes():
    """Read-only by construction: no mounting (that is an explicit user action), no file opened for writing."""
    src = inspect.getsource(fw)
    for word in ("udisksctl", "os.system", "Popen", ".write(", '"w"', "'w'", '"a"', "'a'", '"wb"', "'wb'", "mkdir"):
        assert word not in src, f"tb600_fw must stay read-only: found {word!r}"


# --- CA4: the result tb600d publishes and the GUI shows ------------------------------------------
def test_ca4_update_available(tmp_path, no_mounts):
    bins = fwkit.make_tree(tmp_path / "fw", NEW)
    r = fw.check(INSTALLED, [str(tmp_path / "fw")], now=T0)
    assert r == {"checked": T0, "source": str(tmp_path / "fw"), "status": "update", "error": None,
                 "transmitter": {"installed": "6.163.1646.0", "available": "6.170.0.0", "file": bins["transmitter"],
                                 "status": "update"},
                 "headset": {"installed": "6.163.1646.0", "available": "6.171.0.0", "file": bins["headset"],
                             "status": "update"}}


def test_ca4_current_and_mixed(tmp_path):
    fwkit.make_tree(tmp_path / "fw", {"transmitter": "6.163.1646.0", "headset": "6.163.1646.0"})
    assert fw.check(INSTALLED, [str(tmp_path / "fw")])["status"] == "current"
    fwkit.make_tree(tmp_path / "fw2", {"transmitter": "6.163.1646.0", "headset": "6.170.0.0"})
    r = fw.check(INSTALLED, [str(tmp_path / "fw2")])
    assert r["status"] == "update" and r["transmitter"]["status"] == "current" and r["headset"]["status"] == "update"
    fwkit.make_tree(tmp_path / "fw3", {"transmitter": "6.100.0.0", "headset": "6.163.1646.0"})
    assert fw.check(INSTALLED, [str(tmp_path / "fw3")])["status"] == "newer_installed"


def test_ca4_installed_unknown(tmp_path):
    fwkit.make_tree(tmp_path / "fw", NEW)
    r = fw.check({}, [str(tmp_path / "fw")])
    assert r["status"] == "unknown" and r["transmitter"] == {
        "installed": None, "available": "6.170.0.0", "file": r["transmitter"]["file"], "status": "unknown"}


def test_ca4_no_source():
    r = fw.check(INSTALLED, [])
    assert r["status"] == "no_source" and r["source"] is None and r["error"] is None
    assert r["transmitter"] == {"installed": "6.163.1646.0", "available": None, "file": None, "status": "unknown"}


def test_ca4_first_usable_source_wins_and_broken_ones_are_reported(tmp_path):
    broken = tmp_path / "broken"
    _pkg(broken, b"[General]\r\nversion=6.x\r\nfw_version=61700\r\n")
    fwkit.make_tree(tmp_path / "a", {"transmitter": "6.180.0.0", "headset": "6.180.0.0"})
    fwkit.make_tree(tmp_path / "b", NEW)
    r = fw.check(INSTALLED, [str(broken), str(tmp_path / "a"), str(tmp_path / "b")])
    assert r["source"] == str(tmp_path / "a") and r["transmitter"]["available"] == "6.180.0.0"
    assert r["status"] == "update"
    assert r["error"] and str(broken) in r["error"]  # broken sources are reported even when a later one wins
    only_broken = fw.check(INSTALLED, [str(broken)])
    assert only_broken["status"] == "no_source" and only_broken["error"] and str(broken) in only_broken["error"]


def test_ca4_one_device_missing_in_source(tmp_path):
    fwkit.make_tree(tmp_path / "fw", {"headset": "6.170.0.0"})
    r = fw.check(INSTALLED, [str(tmp_path / "fw")])
    assert r["transmitter"]["available"] is None and r["transmitter"]["status"] == "unknown"
    assert r["headset"]["status"] == "update" and r["status"] == "update"


def test_ca4_unreadable_source_never_raises(tmp_path):
    r = fw.check(INSTALLED, [str(tmp_path / "gone"), "/proc/1/root/forbidden", "\x00bad"])
    assert r["status"] == "no_source"


def test_ca4_signature_tracks_changes(tmp_path):
    fwkit.make_tree(tmp_path / "fw", NEW)
    s1 = fw.signature([str(tmp_path / "fw")])
    assert s1 == fw.signature([str(tmp_path / "fw")])
    v = tmp_path / "fw" / "STEALTH_600" / "10F5_224C" / "version.ini"
    v.write_bytes(v.read_bytes().replace(b"6.170.0.0", b"6.175.0.0"))
    os.utime(v, ns=(1_900_000_000_000_000_000, 1_900_000_000_000_000_000))
    assert fw.signature([str(tmp_path / "fw")]) != s1
    assert fw.signature([]) != s1
