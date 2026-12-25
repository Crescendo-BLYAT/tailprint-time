#!/usr/bin/env bash
# Installs the built .pkg and exercises it (meant for a throwaway CI Mac: it changes printers and settings).
set -euo pipefail
cd "$(dirname "$0")/../.."
out="$PWD/dist/macos/shots"; mkdir -p "$out"
sudo installer -pkg dist/macos/pkg/*.pkg -target /
ls -d "/Applications/TailPrint Time Server.app" "/Applications/TailPrint Time Client.app"
export PATH="/usr/local/bin:$PATH"
tailprint-time --version
tailprint-time-server --version

# a printer that goes nowhere, so jobs stay in the queue where we can see them
sudo lpadmin -p SmokePrinter -E -v socket://127.0.0.1:9 -P packaging/linux/cups/tailprint.ppd   # macOS refuses raw queues
tailprint-time-server default SmokePrinter

open "/Applications/TailPrint Time Server.app"
for _ in $(seq 30); do nc -z 127.0.0.1 8631 && break; sleep 1; done
sleep 8
screencapture -x "$out/server.png" || true
pgrep -f "TailPrint Time Server.app" >/dev/null || { echo "server app exited"; exit 1; }

token="$(python3 -c 'import json,os;print(json.load(open(os.path.expanduser("~/Library/Application Support/TailPrint Time/devices.json")))["next"])')"
tailprint-time add ci 127.0.0.1:8631 "$token"
tailprint-time printers | grep SmokePrinter
echo "smoke test" > /tmp/smoke.txt
tailprint-time print /tmp/smoke.txt -p SmokePrinter

# the Print dialog entry: run it the way macOS does
tailprint-time print-menu install
/usr/sbin/cupsfilter /tmp/smoke.txt > /tmp/smoke.pdf 2>/dev/null
"$HOME/Library/PDF Services/Send to TailPrint Time" "From the print menu" "" /tmp/smoke.pdf
for _ in $(seq 40); do tailprint-time-server jobs | grep -q "From the print menu.pdf" && break; sleep 1; done
tailprint-time-server jobs | tee /dev/stderr | grep -q "OK .*From the print menu.pdf"

open "/Applications/TailPrint Time Client.app"
sleep 12
screencapture -x "$out/client.png" || true
pgrep -f "TailPrint Time Client.app" >/dev/null || { echo "client app exited"; exit 1; }
open -a "/Applications/TailPrint Time Client.app" /tmp/smoke.pdf
sleep 10
screencapture -x "$out/open-with.png" || true
pgrep -f "TailPrint Time Client.app.*smoke.pdf" >/dev/null || { echo "Open With didn't show the print window"; exit 1; }

cat "$HOME/Library/Application Support/TailPrint Time/tailprint.log" || true
echo "smoke test passed"
