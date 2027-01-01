# tb-stealth600

Linux control app for the **Turtle Beach Stealth 600 Gen 3 PC** headset (transmitter `10f5:224c`), a replacement for Swarm II.
The protocol was reverse-engineered from Swarm II.

![TB Stealth 600 app](docs/screenshot.png)

| Chat-mix wheel on the headset, live in the app | Sections and transitions |
|---|---|
| ![wheel](docs/wheel.gif) | ![tour](docs/tour.gif) |

Videos: [wheel.mp4](docs/wheel.mp4) · [tour.mp4](docs/tour.mp4)

- `tb600.py`: library (HID RACE + CoAP: settings, EQ, custom presets, backup/restore)
- `tbctl.py`: CLI (`tbctl show`, `tbctl set noise_gate on`, `tbctl eq game`, `tbctl watch`…)
- `tb600d.py`: user service: live state over CoAP Observe, PipeWire DSP (game/chat mix, Superhuman Hearing, Chat Boost, 7.1 virtual surround with the SADIE II HRTF), battery alerts
- `tb600_fw.py`: compares the transmitter/headset firmware with the one shipped by a local Swarm II install (mounted Windows partition or a folder chosen in the GUI); read-only, no network; the app never mounts partitions
- `tb600_gui.py`: GTK4/libadwaita app in the Swarm II style
- `noctalia-plugins/stealth600`: battery widget for Noctalia

## Install

One command on any distro with systemd and PipeWire (Arch/CachyOS, Debian 13, Ubuntu 24.04+, Fedora 40+, openSUSE):

```sh
curl -fsSL https://raw.githubusercontent.com/Jcbeleno/tb-stealth600/main/install.sh | bash
```

It installs the missing packages, the udev rule (sudo), the app in `~/.local/share/tb-stealth600`, the launcher and
the `tb600d` user service. Run it again to update; `install.sh --uninstall` removes everything.
From a checkout, `./install.sh` installs that folder in place.

Requires GTK ≥ 4.12 and libadwaita ≥ 1.5. The 3D surround uses HRIRs from SADIE II (Apache-2.0, see `assets/hrir/NOTICE`).

Firmware: the GUI shows whether the Swarm II install has newer transmitter/headset firmware; flashing is not implemented yet (protocol notes in `docs/firmware-dfu.md`).

QuickSwitch: the transmitter LED turns green on PC (2.4 GHz) and blue on Bluetooth. The firmware does this on its own
(only `GSI.290` changes, 1 = PC / 0 = Bluetooth; no host command, independent of `Swm.500`).

## Commands

Settings and headset (`tbctl --help` lists everything; add `--json` before the command for machine-readable output from
`info`, `show`, `get`, `eq` and `dump`):

| Command | What it does |
|---|---|
| `tb600-gui` | Open the app |
| `tbctl info` | Transmitter and headset firmware, battery |
| `tbctl show` | All settings with their names and values |
| `tbctl get noise_gate` | Read one setting |
| `tbctl set chat_mix 70` | Change one setting |
| `tbctl toggle mic_mute` | Flip an on/off setting and notify (for hotkeys) |
| `tbctl eq game` / `tbctl eq mic` | Show the EQ; add 10 values in tenths of dB (-90 to 90) to write it |
| `tbctl preset game list` | List EQ presets; also `save NAME`, `use NAME`, `delete NAME` (`game` or `mic`) |
| `tbctl tones` | Play a test tone per EQ band |
| `tbctl watch` | Print changes made on the headset (Ctrl+C to stop) |
| `tbctl backup FILE` / `tbctl restore FILE` | Save or restore all settings and custom presets |
| `tbctl reboot headset` / `tbctl reboot transmitter` | Reboot one of the two devices |
| `tbctl factory-reset --yes` | **Erase** all headset settings and custom presets |

Service:

| Command | What it does |
|---|---|
| `systemctl --user status tb600d` | Is it running? |
| `systemctl --user restart tb600d` | Restart it (audio cuts out for a few seconds) |
| `systemctl --user stop tb600d` / `start tb600d` | Stop or start it |
| `journalctl --user -u tb600d -f` | Follow its log |
| `cat ~/.cache/tb600/state.json` | Last state it published, including the error if there is one |

### The app stays on "Conectando…"

Audio can keep working while the app cannot read the headset. Run `tbctl info`:

- It prints firmware and battery: the device answers. Restart the service and reopen the app.
- It prints `transmitter None`: the transmitter itself is not answering (seen after rebooting the PC). `tb600d` reboots
  it once on its own; to do it by hand, run `tbctl reboot transmitter` (audio cuts out for a few seconds). If that does
  not help, unplug the transmitter and plug it back in.

## Disclaimer

Unofficial project, not affiliated with or endorsed by Turtle Beach Corporation. "Turtle Beach", "Stealth", "Swarm"
and "Superhuman Hearing" are trademarks of Turtle Beach Corporation.

The headset photos shown in the app are © Turtle Beach Corporation. They are **not** in this repository: the installer
(`tb600_views.py`) downloads them for your own use from the Turtle Beach store, or from its Internet Archive copy.
