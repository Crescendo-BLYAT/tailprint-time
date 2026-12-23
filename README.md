# TailPrint Time ☕🖨

Print from your phone or any computer to a printer connected to another computer or Raspberry Pi,
from anywhere, over [Tailscale](https://tailscale.com). Free to use.

| | Server (shares printers) | Client (prints to a server) |
|---|---|---|
| **Windows** | GUI + tray app | GUI + "Send to" menu |
| **Linux (amd64) & Raspberry Pi** | GUI **and** command line, systemd service | GUI **and** command line |
| **Android** | | Share menu → TailPrint Time |

```
app/        the Windows + Linux apps (Python)
  tailprint/        shared code: server, client, GUIs, command-line tools
  packaging/windows build.ps1 + installer.iss  (Server and Client in one setup.exe)
  packaging/linux   build-deb.sh               (.deb for amd64, arm64, armhf)
android/    the Android app
.github/workflows/  GitHub builds all of it for you
```

## Get the installers (GitHub does the compiling)
Upload this folder to a GitHub repo (keep the hidden `.github` folder), then **Actions** → pick a workflow → **Run workflow**:

| Workflow | Produces |
|---|---|
| Build Windows installer | `TailPrintTime-Setup-1.1.0.exe` (choose Server, Client or both) |
| Build Linux packages | `tailprint-time_1.1.0_amd64.deb`, `_arm64.deb`, `_armhf.deb` |
| Build Android APK | `app-debug.apk` |

## Windows
Run the installer. **Server**: open "TailPrint Time Server", scan the QR from the phone app.
**Client**: right-click any file → **Send to → TailPrint Time**, or open "TailPrint Time Client".
Any printer with a Windows driver works.

## Linux (Ubuntu, Debian, Mint, Raspberry Pi OS...)
```bash
sudo apt install ./tailprint-time_1.1.0_amd64.deb      # Raspberry Pi: _arm64.deb (64-bit OS) or _armhf.deb (32-bit OS)
```
(Needs internet during install: it sets up its own Python environment in /opt/tailprint-time.
 Raspberry Pi OS Lite: `sudo apt install --no-install-recommends ./file.deb` skips the GUI libraries.)

**Server, command line**
```bash
tailprint-time-server printers            # what CUPS knows about; [x] = shared
tailprint-time-server enable|disable|default NAME
tailprint-time-server info                # address, token, pairing link + QR code in the terminal
sudo systemctl enable --now tailprint-time-server@$USER   # run in the background, starts at boot
```
**Server, GUI:** `tailprint-time-server-gui` (or the app menu). Closing the window stops it.
Use *either* the GUI *or* the systemd service, not both at once (same port).

**Client, command line**
```bash
tailprint-time pair "tailprint://pair?name=...&url=...&token=..."     # link from the server's Status tab / `info`
tailprint-time printers
tailprint-time print report.pdf photo.jpg -n 2 --duplex long --mono --paper a4 --pages 1-3
```
**Client, GUI:** `tailprint-time-gui`, or right-click a file → Open With → TailPrint Time Client.

Linux server needs CUPS (`sudo apt install cups`) with your printer added (http://localhost:631).
Word/Excel/PowerPoint need LibreOffice. With ufw: `sudo ufw allow in on tailscale0 to any port 8631`.

## Android
Install the APK, open TailPrint Time → **Scan QR from computer**. Then in any app: Share → TailPrint Time.

## Security
The server only accepts Tailscale addresses (100.64.0.0/10) and needs the token on every request.
Home Wi-Fi access is off by default (Settings, or `tailprint-time-server set lan on`).

## Not included (yet)
The client sends files; it isn't a system-wide virtual printer, so apps' normal Print dialogs can't target it.
A Windows virtual printer / CUPS backend would be the next step.

## Support ☕
Free to use. If it saves you a trip to the printer, you can buy me a coffee:
[Ko-fi](https://ko-fi.com/coffeetime_with_crescendo) · [PayPal](https://paypal.me/CrescendoCoffeeTime) · [Reddit u/Crescendo_BLYAT](https://www.reddit.com/user/Crescendo_BLYAT/)
