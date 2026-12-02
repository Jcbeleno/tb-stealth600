"""CA5: tb600d publishes fw_update in state.json; re-reads the Swarm II folders at start and when they change."""
import ast, inspect, json, os, textwrap, threading

import pytest

import fwkit
import tb600_fw as fw
import tb600d

T0 = 1_800_000_000.0
INFO = {"transmitter_fw": "6.163.1646.0", "headset_fw": "6.163.1646.0", "battery": 80}
NEW = {"transmitter": "6.170.0.0", "headset": "6.170.0.0"}


@pytest.fixture
def env(tmp_path, monkeypatch):
    fwkit.make_tree(tmp_path / "fw", NEW)
    monkeypatch.setattr(fw, "MOUNTS", fwkit.write_mounts(tmp_path / "mounts", []))
    monkeypatch.setattr(tb600d, "STATE", str(tmp_path / "state.json"))
    monkeypatch.setattr(tb600d, "_fw", {"key": None, "light": None, "poll": 0.0, "result": None})
    calls = []
    real = fw.check

    def counting(*a, **k):
        calls.append(a)
        return real(*a, **k)
    monkeypatch.setattr(fw, "check", counting)
    return tmp_path, {"firmware_dir": str(tmp_path / "fw")}, calls


def pub(st, info, cfg, now):
    """publish_fw, wait for the worker thread, publish again to pick up its result."""
    tb600d.publish_fw(st, info, cfg, now=now)
    th = tb600d._fw.get("thread")
    if th:
        th.join(5)
    tb600d.publish_fw(st, info, cfg, now=now)


def test_ca5_state_json_carries_fw_update(env):
    tmp, cfg, _ = env
    st = {"connected": True, "time": T0}
    pub(st, INFO, cfg, now=T0)
    tb600d.write_state(st)
    out = json.loads((tmp / "state.json").read_text())["fw_update"]
    assert out["status"] == "update" and out["source"] == str(tmp / "fw")
    assert out["transmitter"]["installed"] == "6.163.1646.0" and out["transmitter"]["available"] == "6.170.0.0"
    assert out["headset"]["status"] == "update"


def test_ca5_rereads_only_on_change(env):
    tmp, cfg, calls = env
    first = {}
    pub(first, INFO, cfg, now=T0)
    assert len(calls) == 1 and first["fw_update"]["status"] == "update"  # at start
    for dt in (1, 2, 5, 29, tb600d.FW_POLL + 1):
        st = {}  # main() builds a fresh st every loop (tb600d.py:~212): the cached result must be put back each time
        pub(st, INFO, cfg, now=T0 + dt)
        assert st["fw_update"] == first["fw_update"]
    assert len(calls) == 1  # nothing changed: polled at most every FW_POLL, same mtimes, no re-check
    assert tb600d.FW_POLL <= 60
    v = tmp / "fw" / "STEALTH_600" / "10F5_224C" / "version.ini"
    v.write_bytes(v.read_bytes().replace(b"6.170.0.0", b"6.175.0.0"))
    os.utime(v, ns=(1_900_000_000_000_000_000,) * 2)
    st = {}
    pub(st, INFO, cfg, now=T0 + 2 * tb600d.FW_POLL + 2)
    assert len(calls) == 2 and st["fw_update"]["transmitter"]["available"] == "6.175.0.0"


def test_ca5_installed_or_folder_change_rechecks_at_once(env):
    tmp, cfg, calls = env
    pub({}, INFO, cfg, now=T0)
    st = {}
    pub(st, {**INFO, "transmitter_fw": "6.170.0.0"}, cfg, now=T0 + 1)  # flashed in Windows meanwhile
    assert len(calls) == 2 and st["fw_update"]["transmitter"]["status"] == "current"
    other = tmp / "other"
    fwkit.make_tree(other, {"transmitter": "6.190.0.0", "headset": "6.190.0.0"})
    pub(st, INFO, {"firmware_dir": str(other)}, now=T0 + 2)  # user picked another folder
    assert len(calls) == 3 and st["fw_update"]["source"] == str(other)


def test_ca5_new_mount_triggers_recheck(env, tmp_path):
    _, cfg, calls = env
    pub({}, INFO, cfg, now=T0)
    win = tmp_path / "win"
    fwkit.make_swarm_install(win, {"transmitter": "6.200.0.0", "headset": "6.200.0.0"})
    fwkit.write_mounts(fw.MOUNTS, [(str(win), "ntfs3")])  # the user mounts the Windows partition meanwhile
    pub({}, INFO, cfg, now=T0 + tb600d.FW_POLL + 1)
    assert len(calls) == 2


def test_ca5_published_while_headset_away(env):
    _, cfg, _ = env
    st = {"connected": False, "time": T0}
    pub(st, {}, cfg, now=T0)
    assert st["fw_update"]["transmitter"]["status"] == "unknown"
    assert st["fw_update"]["transmitter"]["available"] == "6.170.0.0"


def test_ca5_blocked_source_does_not_block_loop(env, monkeypatch):
    import time
    _, cfg, _ = env
    gate = threading.Event()
    monkeypatch.setattr(fw, "find_sources", lambda *a, **k: gate.wait(10) and [])
    t0 = time.time()
    st = {}
    tb600d.publish_fw(st, INFO, cfg, now=T0)
    tb600d.publish_fw(st, INFO, cfg, now=T0 + 1)
    assert time.time() - t0 < 0.5 and st["fw_update"] is None
    first = tb600d._fw["thread"]
    tb600d.publish_fw(st, INFO, cfg, now=T0 + 2)
    assert tb600d._fw["thread"] is first  # no second thread while one is alive
    gate.set()
    first.join(5)


def test_ca5_hung_check_flags_error(env, monkeypatch):
    _, cfg, _ = env
    pub({}, INFO, cfg, T0)  # one good result
    gate = threading.Event()
    monkeypatch.setattr(fw, "find_sources", lambda *a, **k: gate.wait(10) and [])
    tb600d.publish_fw({}, INFO, cfg, now=T0 + tb600d.FW_POLL + 1)  # poll launches the hung worker
    st = {}
    tb600d.publish_fw(st, INFO, cfg, now=T0 + tb600d.FW_POLL + 1 + tb600d.FW_HUNG + 1)
    assert st["fw_update"]["error"] == "Swarm II no responde" and st["fw_update"]["status"] == "update"
    gate.set()
    tb600d._fw["thread"].join(5)


def test_ca5_default_config_has_firmware_dir():
    assert "firmware_dir" in tb600d.DEFAULTS and tb600d.DEFAULTS["firmware_dir"] is None


def test_ca5_main_loop_publishes():
    """publish_fw(st, …) sits directly under `if due:` (runs connected or not), never inside try/except/with."""
    tree = ast.parse(textwrap.dedent(inspect.getsource(tb600d.main)))
    parent = {c: n for n in ast.walk(tree) for c in ast.iter_child_nodes(n)}
    calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
             and n.func.id == "publish_fw" and n.args and isinstance(n.args[0], ast.Name) and n.args[0].id == "st"]
    assert len(calls) == 1, "exactly one publish_fw(st, …) call in main()"
    conds, node = [], calls[0]
    while node in parent:
        node = parent[node]
        if isinstance(node, (ast.If, ast.IfExp)):
            conds.append(ast.unparse(node.test))
        if isinstance(node, ast.Try) and not node.handlers:
            continue  # try/finally only (main's cleanup): nothing is caught, so nothing can skip the call
        assert not isinstance(node, (ast.Try, ast.With, ast.For, ast.FunctionDef, ast.Lambda)) or node is tree.body[0], \
            f"publish_fw must not be inside {type(node).__name__}"
    assert conds == ["due"], f"publish_fw must depend only on `if due:`, found conditions {conds}"
    write = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
             and n.func.id == "write_state"]
    assert write and all(parent[parent[w]] is parent[parent[calls[0]]] for w in write), "same `if due:` as write_state"
    assert calls[0].lineno < min(w.lineno for w in write), "publish before writing"


@pytest.mark.parametrize("var,attr", [("TB600_STATE", "STATE"), ("TB600_CONFIG", "CONFIG")])
def test_ca5_path_overrides(monkeypatch, tmp_path, var, attr):
    import importlib
    monkeypatch.setenv(var, str(tmp_path / "x.json"))
    try:
        assert getattr(importlib.reload(tb600d), attr) == str(tmp_path / "x.json")
    finally:
        monkeypatch.delenv(var)
        importlib.reload(tb600d)
