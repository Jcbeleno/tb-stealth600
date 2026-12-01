"""CA6 (text part): what the FIRMWARE row in Dispositivo > Mantenimiento says. Clicks are tested by jefe-probador."""
import pytest

gi = pytest.importorskip("gi")
import tb600_gui  # noqa: E402

T0 = 1_800_000_000.0
SRC = "/mnt/win/Program Files/Turtle Beach Swarm II/Data/Firmware"


def dev(installed, available, status):
    return {"installed": installed, "available": available, "file": available and f"/x/{available}.bin",
            "status": status}


def fwu(status, tx=("6.163.1646.0", "6.170.0.0", "update"), hs=("6.163.1646.0", "6.170.0.0", "update"),
        source=SRC, error=None):
    return {"checked": T0, "source": source, "status": status, "error": error,
            "transmitter": dev(*tx), "headset": dev(*hs)}


def test_ca6_never_checked():
    assert tb600_gui.fw_text(None) == "Sin comprobar"


def test_ca6_busy():
    assert tb600_gui.fw_text({"busy": True}) == "Buscando…"
    assert tb600_gui.fw_text({**fwu("update"), "busy": True}) == "Buscando…"


def test_ca6_no_source():
    f = fwu("no_source", tx=("6.163.1646.0", None, "unknown"), hs=("6.163.1646.0", None, "unknown"), source=None)
    assert tb600_gui.fw_text(f) == "No se encontró Swarm II: usa Elegir carpeta…"


def test_ca6_no_source_with_error():
    f = fwu("no_source", tx=("6.163.1646.0", None, "unknown"), hs=("6.163.1646.0", None, "unknown"), source=None,
            error="/mnt/x: version.ini sin version")
    assert tb600_gui.fw_text(f) == "No se pudo leer el firmware de Swarm II: /mnt/x: version.ini sin version"


def test_ca6_update_available():
    assert tb600_gui.fw_text(fwu("update")) == "Actualización disponible: transmisor 6.170.0.0, headset 6.170.0.0"
    f = fwu("update", tx=("6.163.1646.0", "6.163.1646.0", "current"))
    assert tb600_gui.fw_text(f) == "Actualización disponible: headset 6.170.0.0"


def test_ca6_mixed_update_and_unknown():
    f = fwu("update", hs=("6.163.1646.0", None, "unknown"))
    assert tb600_gui.fw_text(f) == "Actualización disponible: transmisor 6.170.0.0"


def test_ca6_up_to_date():
    same = ("6.163.1646.0", "6.163.1646.0", "current")
    assert tb600_gui.fw_text(fwu("current", tx=same, hs=same)) == "Al día (6.163.1646.0)"


def test_ca6_newer_installed():
    f = fwu("newer_installed", tx=("6.163.1646.0", "6.100.0.0", "newer_installed"),
            hs=("6.163.1646.0", "6.163.1646.0", "current"))
    assert tb600_gui.fw_text(f) == "La instalada es más nueva que la de Swarm II"


def test_ca6_installed_unknown():
    f = fwu("unknown", tx=(None, "6.170.0.0", "unknown"), hs=(None, "6.170.0.0", "unknown"))
    assert tb600_gui.fw_text(f) == "Disponible 6.170.0.0 · versión instalada desconocida"


# --- where the FIRMWARE row gets its data ---------------------------------------------------------
def test_ca6_fw_from_state_prefers_daemon():
    f = fwu("update")
    assert tb600_gui.fw_from_state({"fw_update": f}, None) == (f, False)
    assert tb600_gui.fw_from_state({"fw_update": f}, fwu("current")) == (f, False)


def test_ca6_fw_from_state_own_check_when_state_lacks_it():
    # a running tb600d without fw_update (older daemon, or tests/fake_state.py) must not leave the row empty
    assert tb600_gui.fw_from_state({"connected": True}, None) == (None, True)
    own = fwu("current")
    assert tb600_gui.fw_from_state({"connected": True}, own) == (own, False)
    assert tb600_gui.fw_from_state({}, None) == (None, True)


# --- isolation for tests/run_gui_fake.sh: never the real headset, never the real ~/.config ---------
def test_ca6_env_overrides(tmp_path):
    import os, subprocess, sys
    env = {**os.environ, "TB600_NO_DEVICE": "1", "TB600_BACKUPS": str(tmp_path / "b"),
           "TB600_PROFILES": str(tmp_path / "p")}
    code = "import tb600_gui as g; print(g.NO_DEVICE, g.BACKUPS, g.PROFILES, sep='|')"
    out = subprocess.run([sys.executable, "-c", code], cwd=str(fwkit_root()), env=env, capture_output=True,
                         text=True, timeout=30)
    assert out.stdout.strip() == f"True|{tmp_path / 'b'}|{tmp_path / 'p'}", out.stderr
    env = {k: v for k, v in os.environ.items() if not k.startswith("TB600_")}
    out = subprocess.run([sys.executable, "-c", code], cwd=str(fwkit_root()), env=env, capture_output=True,
                         text=True, timeout=30)
    home = os.path.expanduser("~/.config/tb600")
    assert out.stdout.strip() == f"False|{home}/backups|{home}/profiles", out.stderr


def fwkit_root():
    from pathlib import Path
    return Path(__file__).resolve().parent.parent


def test_ca6_no_device_worker_never_opens_headset(monkeypatch):
    """With TB600_NO_DEVICE every device job (Reiniciar, Restablecer, any control, the stale-state fallback of
    refresh()) fails with a visible error and Headset() is never constructed."""
    import threading, types
    opened, errors, done = [], [], threading.Event()

    def boom(*a, **k):
        opened.append(1)
        raise AssertionError("Headset() opened under TB600_NO_DEVICE")
    monkeypatch.setattr(tb600_gui, "Headset", boom)
    monkeypatch.setattr(tb600_gui, "NO_DEVICE", True)
    monkeypatch.setattr(tb600_gui, "GLib", types.SimpleNamespace(idle_add=lambda f, *a: f(*a)))
    w = tb600_gui.Worker(lambda msg: (errors.append(msg), done.set()))
    w.start()
    for job in (lambda h: h.reboot("headset"), lambda h: h.factory_reset(), lambda h: h.set("mic_mute", True),
                lambda h: h.snapshot()):
        done.clear()
        w.do(job, lambda res: done.set())
        assert done.wait(5)
    assert opened == [] and len(errors) == 4 and all("TB600_NO_DEVICE" in e for e in errors)


def test_ca6_headset_only_opened_by_worker():
    """Every device access goes through Worker.run, so TB600_NO_DEVICE covers all of them."""
    import ast, inspect
    tree = ast.parse(inspect.getsource(tb600_gui))
    parent = {c: n for n in ast.walk(tree) for c in ast.iter_child_nodes(n)}
    sites = []
    for n in ast.walk(tree):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "Headset":
            fn = n
            while fn in parent and not isinstance(fn, ast.FunctionDef):
                fn = parent[fn]
            cls = parent.get(fn)
            sites.append((getattr(cls, "name", None), fn.name))
    assert sites == [("Worker", "run")]


# --- fw_set_dir / fw_search / apply_state throttle, with a stub in place of the GTK window -----------------
import threading  # noqa: E402
import time  # noqa: E402
import fwkit  # noqa: E402

W = tb600_gui.Window


class Stub:
    """Just enough of Window for the fw_* methods; GTK widgets replaced by recorders."""

    def __init__(self):
        self.cfg, self.sub, self.toasts_seen, self.fw_btns = {}, [], [], [_Btn(), _Btn()]
        self.fw_row = self
        self.toasts = self
        self._last_st = {"info": {"transmitter_fw": "6.163.1646.0", "headset_fw": "6.163.1646.0"}}
        self.threads = []

    def set_subtitle(self, t): self.sub.append(t)
    def set_tooltip_text(self, t): self.tip = t
    def add_toast(self, t): self.toasts_seen.append(t)
    def fw_search(self): W.fw_search(self)
    def fw_done(self, res, txt): W.fw_done(self, res, txt)
    def fw_set_dir(self, p): W.fw_set_dir(self, p)


class _Btn:
    def set_sensitive(self, v): self.s = v


@pytest.fixture
def stub(monkeypatch):
    saved = []
    monkeypatch.setattr(tb600_gui, "save_config", lambda c: saved.append(dict(c)))
    monkeypatch.setattr(tb600_gui.GLib, "idle_add", lambda f, *a: f(*a))
    monkeypatch.setattr(tb600_gui.Adw, "Toast", lambda title: title)
    s = Stub()
    s.saved = saved
    real = threading.Thread

    def thread(target, daemon):  # run the worker body inline: deterministic, no sleeping
        t = real(target=target, daemon=daemon)
        s.threads.append(t)
        return t
    monkeypatch.setattr(tb600_gui.threading, "Thread", thread)
    monkeypatch.setattr(tb600_gui.tb600_fw, "find_sources", lambda d=None, mounts_file=None: [d] if d else [])
    return s


def run(s):
    for t in s.threads:
        t.join()
    s.threads.clear()


def test_ca6_pick_folder_saves_and_searches(stub, tmp_path):
    root = tmp_path / "elegida"
    fwkit.make_tree(root / "Firmware", {"transmitter": "6.180.0.0", "headset": "6.180.0.0"})
    stub.fw_set_dir(str(root))
    run(stub)
    assert stub.cfg["firmware_dir"] and stub.saved and stub.saved[-1]["firmware_dir"] == stub.cfg["firmware_dir"]
    assert stub.sub[-1] == "Actualización disponible: transmisor 6.180.0.0, headset 6.180.0.0"
    assert all(b.s for b in stub.fw_btns)


def test_ca6_search_again_after_bump(stub, tmp_path):
    root = tmp_path / "elegida"
    fwkit.make_tree(root / "Firmware", {"transmitter": "6.180.0.0", "headset": "6.180.0.0"})
    stub.fw_set_dir(str(root))
    run(stub)
    fwkit.make_tree(root / "Firmware", {"transmitter": "6.190.0.0", "headset": "6.190.0.0"})
    stub.fw_search()
    assert stub.sub[-1] == "Buscando…"
    run(stub)
    assert stub.sub[-1] == "Actualización disponible: transmisor 6.190.0.0, headset 6.190.0.0"


def test_ca6_folder_without_firmware_toasts_and_keeps_config(stub, tmp_path):
    stub.fw_set_dir(str(tmp_path))
    assert stub.toasts_seen == ["Esa carpeta no tiene Firmware/STEALTH_600"]
    assert stub.cfg == {} and stub.saved == [] and stub.threads == []


def test_ca6_failing_check_retried_at_most_every_30s(stub, monkeypatch):
    def boom(*a, **k):
        raise OSError("disco dormido")
    monkeypatch.setattr(tb600_gui.tb600_fw, "check", boom)
    started = []
    stub.fw_search = lambda: (started.append(1), W.fw_search(stub))
    W.fw_refresh(stub, {}); run(stub)
    W.fw_refresh(stub, {}); run(stub)
    assert len(started) == 1
    assert "No se pudo leer el firmware de Swarm II: disco dormido" in stub.sub


def test_ca6_fw_from_state_own_newer_than_daemon_wins():
    old, new = {**fwu("update"), "checked": 100.0}, {**fwu("current"), "checked": 200.0}
    assert tb600_gui.fw_from_state({"fw_update": old}, new) == (new, False)
    assert tb600_gui.fw_from_state({"fw_update": new}, old) == (new, False)


def test_ca6_no_connection_still_checks_firmware(stub, monkeypatch, tmp_path):
    # refresh() without a live state (state.json missing) must still reach fw_refresh and start a check
    monkeypatch.setattr(tb600_gui.tb600d, "STATE", str(tmp_path / "nope.json"))
    monkeypatch.setattr(tb600_gui.tb600_fw, "check", lambda inst, src: fwu("current"))
    stub.in_flight, stub._direct_t = True, time.time()  # skip the direct-poll branch
    stub.fw_refresh = lambda info: W.fw_refresh(stub, info)
    W.refresh(stub)
    run(stub)
    assert stub.sub[-1].startswith("Al día")


def test_ca6_tooltip_shows_source_and_error(stub):
    stub.fw_done(fwu("update", error="/mnt/b: roto"), "x")
    assert stub.tip == SRC + "\n/mnt/b: roto"
