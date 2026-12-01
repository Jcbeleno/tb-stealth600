#!/usr/bin/env bash
# Starts tb600_gui against fakes only: no headset, no real Windows partition, no ~/.config or ~/.cache/tb600.
#   tests/run_gui_fake.sh
# - fake tb600d state (tests/fake_state.py), alive until the GUI is gone: if it dies the GUI is closed at once, so
#   refresh() can never fall back to the real device;
# - fake Windows partition $D/win (listed as ntfs3 in a fake mount table) with Swarm II firmware 6.170.0.0;
# - a second folder $D/elegida/Firmware with 6.180.0.0 to try «Elegir carpeta…»;
# - TB600_CONFIG/TB600_STATE/TB600_MOUNTS/TB600_BACKUPS/TB600_PROFILES point into $D: the real mount table and
#   ~/.config/tb600 are never read or written;
# - GDK_DEBUG=no-portals: file dialogs stay inside this GUI (else the portal opens a picker on the real desktop)
# - TB600_NO_DEVICE=1: the GUI never opens the headset (Reiniciar, Restablecer, any control and the stale-state
#   fallback of refresh() fail with a visible error instead). The feeder watchdog below is a second safety net.
set -u
cd "$(dirname "$0")/.."
D=$(mktemp -d)
python3 tests/fake_state.py "$D/state.json" & FEED=$!
for _ in $(seq 50); do [ -s "$D/state.json" ] && break; sleep 0.1; done
[ -s "$D/state.json" ] || { echo "fake_state did not start" >&2; kill $FEED; exit 1; }
python3 tests/fake_swarm.py "$D/win/Program Files/Turtle Beach Swarm II/Data/Firmware" 6.170.0.0
python3 tests/fake_swarm.py "$D/elegida/Firmware" 6.180.0.0
printf 'proc /proc proc rw 0 0\n/dev/fake0 %s ntfs3 ro,relatime 0 0\n' "$D/win" > "$D/mounts"
echo '{}' > "$D/config.json"
echo "Carpeta para «Elegir carpeta…»: $D/elegida"
echo "Subir versión: python3 tests/fake_swarm.py $D/elegida/Firmware 6.190.0.0"
GDK_DEBUG=no-portals GTK_USE_PORTAL=0 TB600_NO_DEVICE=1 TB600_STATE="$D/state.json" TB600_CONFIG="$D/config.json" TB600_MOUNTS="$D/mounts" \
  TB600_BACKUPS="$D/backups" TB600_PROFILES="$D/profiles" python3 tb600_gui.py & GUI=$!
while kill -0 $GUI 2>/dev/null; do
  if ! kill -0 $FEED 2>/dev/null; then echo "fake_state died: closing the GUI" >&2; kill $GUI; break; fi
  sleep 0.5
done
wait $GUI 2>/dev/null
kill $FEED 2>/dev/null   # the state feeder goes last: only after the GUI is gone
echo "temp dir: $D"
