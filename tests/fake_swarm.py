#!/usr/bin/env python3
"""Writes a synthetic Swarm II Data/Firmware tree (no proprietary bytes) for trying the GUI by hand.

  python3 tests/fake_swarm.py <Firmware dir> <version>        e.g. … $D/elegida/Firmware 6.190.0.0
Both the transmitter (10F5_224C) and the headset (10F5_224E) get <version>; re-running bumps it in place.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fwkit  # noqa: E402

if __name__ == "__main__":
    root, ver = sys.argv[1], sys.argv[2]
    fwkit.make_tree(root, {"transmitter": ver, "headset": ver})
    print(f"{root}: firmware {ver}")
