"""tb600d reboots a transmitter that plays audio but answers no command (seen after a warm reboot of the PC)."""
import pytest

import tb600d
from tb600 import TBError


class FakeHeadset:
    def __init__(self, replies):
        self.replies, self.rebooted, self.dev = list(replies), [], self

    def race(self, rid, payload=b"", flag=0, **kw):
        assert (rid, flag) == (0x1C07, 0)  # asks the transmitter, not the headset (which may just be off)
        r = self.replies.pop(0)
        if isinstance(r, Exception):
            raise r
        return r

    def reboot(self, target):
        self.rebooted.append(target)


@pytest.mark.parametrize("replies, rebooted", [
    ([None, None], ["transmitter"]),
    ([b"fw"], []),
    ([None, b"fw"], []),  # one lost reply is not silence
    ([TBError("transmitter gone")], []),
])
def test_revive_only_when_silent(replies, rebooted):
    h = FakeHeadset(replies)
    assert tb600d.revive(h) is bool(rebooted)
    assert h.rebooted == rebooted


def test_main_reboots_once_per_silence(monkeypatch, tmp_path):
    """Silent for good: one reboot, however many times the loop retries."""
    made, handlers = [], {}

    class Silent(FakeHeadset):
        def __init__(self):
            super().__init__([None] * 2)
            made.append(self)
            if len(made) == 4:
                handlers[tb600d.signal.SIGTERM]()

        def groups(self):
            raise TBError("no response to GET index")

        def close(self):
            pass

    class Proc:
        def poll(self):
            return None

        def terminate(self):
            pass

        def wait(self, timeout=None):
            pass

    monkeypatch.setattr(tb600d.dsp, "CACHE", str(tmp_path))
    for name in ("STATE", "VOLUMES", "RAM"):
        monkeypatch.setattr(tb600d, name, str(tmp_path / name))
    monkeypatch.setattr(tb600d.signal, "signal", lambda s, f: handlers.__setitem__(s, f))
    monkeypatch.setattr(tb600d.time, "sleep", lambda s: None)
    monkeypatch.setattr(tb600d, "Headset", Silent)
    monkeypatch.setattr(tb600d, "pactl", lambda *a: "")
    monkeypatch.setattr(tb600d, "sinks", lambda: {"hw": "100%", "tb600_game": "50%", "tb600_chat": "50%"})
    monkeypatch.setattr(tb600d, "headset_sink", lambda names: "hw")
    monkeypatch.setattr(tb600d, "publish_fw", lambda *a: None)
    monkeypatch.setattr(tb600d, "rehome", lambda hw: None)
    monkeypatch.setattr(tb600d, "fade", lambda *a, **k: None)
    monkeypatch.setattr(tb600d.dsp, "start_sinks", lambda s: [Proc()])
    monkeypatch.setattr(tb600d.dsp, "start_fx", lambda *a: Proc())
    monkeypatch.setattr(tb600d.subprocess, "run", lambda *a, **k: None)
    tb600d.main()
    assert len(made) == 4
    assert sum(len(h.rebooted) for h in made) == 1
