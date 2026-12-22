#!/usr/bin/env bash
# Run on the Raspberry Pi:  bash install_pi.sh
set -e
cd "$(dirname "$0")"
sudo apt update
sudo apt install -y cups python3-venv python3-pip printer-driver-escpr
sudo usermod -aG lpadmin "$USER"
python3 -m venv .venv
.venv/bin/pip install -q -r requirements.txt

sudo tee /etc/systemd/system/tailprint.service >/dev/null <<UNIT
[Unit]
Description=TailPrint server
After=network-online.target tailscaled.service cups.service
Wants=network-online.target

[Service]
User=$USER
WorkingDirectory=$PWD
ExecStart=$PWD/.venv/bin/python $PWD/server.py
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
UNIT

sudo systemctl daemon-reload
sudo systemctl enable --now tailprint
echo
echo "Done! Put this in the phone app:"
.venv/bin/python server.py --init
echo "Server URL: http://$(hostname):8631  (use your Tailscale MagicDNS name or 100.x IP)"
echo "Add your printer in CUPS: https://localhost:631/admin  (or: sudo lpadmin / cupsctl)"
