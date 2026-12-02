"""Volume and DSP-control paths that once failed silently (made-up 100% volume, pw-cli errors taken as applied)."""
import subprocess

import tb600_dsp as dsp
import tb600d


def run_printing(out):
    return lambda *a, **k: subprocess.CompletedProcess(a, 0, stdout=out, stderr="")


def test_sink_volume_without_output_is_unknown(monkeypatch):
    monkeypatch.setattr(subprocess, "run", run_printing(""))  # sink vanished between listing and reading
    assert tb600d.sink_volume("tb600_game") is None
    monkeypatch.setattr(subprocess, "run", run_printing("Volume: front-left: 30147 /  46% / -20,23 dB"))
    assert tb600d.sink_volume("tb600_game") == "46%"


def test_set_controls_rejected_by_pw_cli_drops_cached_id(monkeypatch):
    monkeypatch.setitem(dsp._ids, "tb600_game_fx", 99999)
    monkeypatch.setattr(subprocess, "run", run_printing('Error: "set-param: unknown global \'99999\'"'))
    assert dsp.set_controls("tb600_game_fx", {"shhL:Gain": 0.0}) is False
    assert "tb600_game_fx" not in dsp._ids  # next try looks the node up again


def test_write_json_never_leaves_a_partial_file(tmp_path):
    p = str(tmp_path / "config.json")
    tb600d.write_json(p, {"surround": True})
    assert open(p).read() == '{"surround": true}'
    assert not (tmp_path / "config.json.tmp").exists()


def test_spooled_reads_and_clears_the_buffer(tmp_path, monkeypatch):
    monkeypatch.setattr(tb600d, "UPDATES", str(tmp_path / "updates.jsonl"))
    (tmp_path / "updates.jsonl").write_text('{"UP": "SHH", "KVP": {"800": "1"}}\nnot json\n')
    lock = open(tmp_path / "lock", "w")
    assert tb600d.spooled(lock.fileno()) == [("SHH", {"800": "1"})]
    assert tb600d.spooled(lock.fileno()) == []


def test_sinks_reads_names_and_volumes_in_one_call(monkeypatch):
    out = '[{"name": "tb600_game", "volume": {"front-left": {"value_percent": "46%"}}}, {"name": "null", "volume": {}}]'
    monkeypatch.setattr(subprocess, "run", run_printing(out))
    assert tb600d.sinks() == {"tb600_game": "46%", "null": None}
    monkeypatch.setattr(subprocess, "run", run_printing(""))
    assert tb600d.sinks() == {}
