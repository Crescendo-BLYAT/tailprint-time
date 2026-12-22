# TailPrint Time ☕🖨📱

Print from your Android phone to any printer connected to your Windows PC (or Raspberry Pi), over Tailscale.

```
windows/     Windows app: GUI, tray icon, QR pairing, installer
pi-server/   Raspberry Pi / Linux server (CUPS)
android/     Android app (Share menu → TailPrint)
```

## 1. Windows app + installer
You need a Windows machine to compile the installer (it can't be built on Mac/Linux).

**Option A: on your laptop**
1. Install Python 3.12: `winget install Python.Python.3.12`
2. `cd windows` then `powershell -ExecutionPolicy Bypass -File build.ps1`
3. Run `windows\installer\Output\TailPrintTime-Setup-1.0.0.exe`

**Option B: GitHub (no local setup)**
Create a (private) GitHub repo, upload everything in this zip (keep the `.github` folder), then
Actions → "Build Windows installer" → Run workflow → download the artifact.

After installing, TailPrint Time lives in the system tray and starts with Windows.
Open it → **Status** tab → scan the QR from the phone app.

Run from source for development: `cd windows; pip install -r requirements.txt; python run.py`

### Printer support
TailPrint Time talks to the Windows print spooler, so **any printer with a working Windows driver works**:
Epson, HP, Canon, Brother, Samsung, Xerox, Ricoh, Kyocera, Lexmark, Zebra/Dymo label printers, network/Wi-Fi/WSD
printers and shared printers. If it prints from Notepad, it prints from TailPrint Time. Duplex, black & white,
paper size, page range and copies are passed to the driver where the printer supports them.

Files: PDF, images (JPG/PNG/BMP/GIF/TIFF/WebP), TXT work out of the box.
Word/Excel/PowerPoint/OpenDocument need LibreOffice (free) or Microsoft Office installed on the PC.

## 2. Raspberry Pi (optional)
`cd pi-server && bash install_pi.sh`, then add your printer in CUPS (https://localhost:631/admin).
Enter the printed token and `pi-name:8631` in the Android app (Server 2).

## 3. Android app
**Option A: GitHub builds the APK for you (no Android Studio)**
Actions → "Build Android APK" → Run workflow → download `TailPrintTime-APK` → unzip → copy the `.apk` to your phone and
open it (allow "install unknown apps" when asked).

**Option B: Android Studio**
Open `android/` (it creates the Gradle wrapper), run on your phone.

Then: TailPrint Time → **Scan QR from computer**. In any app: **Share → TailPrint Time**.

## Security
The server only accepts connections from Tailscale addresses (100.64.0.0/10), and every request needs the token.
The installer opens the Windows Firewall port for Tailscale addresses only. "Allow home Wi-Fi" is off by default.

## Troubleshooting
- Windows logs/config: `%APPDATA%\TailPrint\` (Settings → "Open data folder")
- Phone can't connect: Tailscale on both devices? Status tab shows a warning if Tailscale isn't connected. Try Settings → "Fix firewall".
- Wrong printer showing: Printers tab → switch printers on/off for the phone, choose the default.
