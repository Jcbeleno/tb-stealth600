#!/usr/bin/env python3
"""Feeds a fake tb600d state.json for GUI tests: tests/fixtures/state_connected.json with a fresh "time" every 0.5 s.

  python3 tests/fake_state.py <path/to/state.json>

While it runs, tb600_gui.refresh() sees a live daemon and never opens the real headset. If it stops for 5 s the GUI
falls back to the real device: kill it only after the GUI is closed (tests/run_gui_fake.sh does that).
"""
import json, sys, time
from pathlib import Path

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "state_connected.json"


def main():
    out = Path(sys.argv[1])
    out.parent.mkdir(parents=True, exist_ok=True)
    tpl = json.loads(FIXTURE.read_text())
    while True:
        tmp = out.with_suffix(".tmp")
        tmp.write_text(json.dumps({**tpl, "time": time.time()}))
        tmp.replace(out)
        time.sleep(0.5)


if __name__ == "__main__":
    main()
