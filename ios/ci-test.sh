#!/usr/bin/env bash
# Runs the UI test on an iPhone and an iPad simulator against a local server (for a throwaway CI Mac).
set -euo pipefail
cd "$(dirname "$0")"
export XDG_CONFIG_HOME="$PWD/build/server-config"
python3 -m venv build/server-venv
build/server-venv/bin/pip install -q -r ../app/requirements-linux.txt
# a pretend printer that accepts whatever it's sent (an unreachable one would make the server warn)
python3 -c '
import socketserver
class Sink(socketserver.BaseRequestHandler):
    def handle(self):
        while self.request.recv(65536): pass
socketserver.ThreadingTCPServer(("127.0.0.1", 9100), Sink).serve_forever()' &
sink=$!
sudo lpadmin -p SmokePrinter -E -v socket://127.0.0.1:9100 -P ../app/packaging/linux/cups/tailprint.ppd
server() { (cd ../app && ../ios/build/server-venv/bin/python -m tailprint.server_cli "$@"); }
server default SmokePrinter
server run > build/server.log 2>&1 &
pid=$!
trap 'kill $pid $sink' EXIT
for _ in $(seq 30); do nc -z 127.0.0.1 8631 && break; sleep 1; done
token="$(python3 -c 'import json,os;print(json.load(open(os.environ["XDG_CONFIG_HOME"]+"/tailprint-time/config.json"))["token"])')"
export TEST_RUNNER_TP_PAIR="tailprint://pair?name=Laptop&url=127.0.0.1:8631&token=$token"

rm -rf dist/shots dist/simulator; mkdir -p dist/shots dist/simulator
pick() { xcrun simctl list devices available -j | python3 -c '
import json,sys
want=sys.argv[1]
ds=[d for r,v in sorted(json.load(sys.stdin)["devices"].items(), reverse=True) if "iOS" in r for d in v]
print(next(d["udid"] for d in ds if d["name"].startswith(want)))' "$1"; }
fail=0
for kind in iPhone iPad; do
    id="$(pick $kind)"
    xcodebuild test -project TailPrintTime.xcodeproj -scheme TailPrintTime -destination "id=$id" \
        -derivedDataPath build/sim -resultBundlePath "build/$kind.xcresult" -quiet || fail=1
    xcrun xcresulttool export attachments --path "build/$kind.xcresult" --output-path "build/att-$kind" || true
    python3 - "$kind" <<'PY'
import json, pathlib, shutil, sys
kind = sys.argv[1]
d = pathlib.Path(f"build/att-{kind}")
manifest = d / "manifest.json"
if manifest.exists():
    for test in json.loads(manifest.read_text()):
        for a in test.get("attachments", []):
            name = a.get("suggestedHumanReadableName", "shot.png").split("_")[0]
            shutil.copy(d / a["exportedFileName"], f"dist/shots/{kind}-{name}{pathlib.Path(a['exportedFileName']).suffix}")
PY
done
# simulator build, e.g. for trying the app in a browser-based simulator
(cd build/sim/Build/Products/Debug-iphonesimulator && zip -qry ../../../../../dist/simulator/TailPrintTime-simulator.zip TailPrintTime.app)
echo "--- server jobs"; server jobs
[ "$(server jobs | grep -c '^OK .*Sample page.pdf')" -ge 4 ] || { echo "expected 4 sample jobs (app + share sheet, iPhone + iPad)"; fail=1; }
exit $fail
