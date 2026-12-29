<div align="center">
<img width="512" height="512" alt="TailPrint Time logo" src="app/tailprint/assets/logo.png" />
</div>

# TailPrint Time ☕🖨

Print from your phone or any computer to a printer connected to another computer or Raspberry Pi,
from anywhere, over [Tailscale](https://tailscale.com). Free to use.

| | Server (shares printers) | Client (prints to a server) |
|---|---|---|
| **Windows** | GUI + tray app | GUI + virtual printer + "Send to" menu |
| **Linux (amd64) & Raspberry Pi** | GUI **and** command line, systemd service | GUI **and** command line |
| **macOS** | GUI + menu bar icon, or command line | GUI + command line + Print dialog PDF menu |
| **Android** | | Share menu → TailPrint Time |
| **iPhone / iPad** | | Share sheet → TailPrint Time |
| **Anything with a browser** | | Web print page, no install |

```
app/        the Windows, Linux and macOS apps (Python)
  tailprint/        shared code: server, client, GUIs, command-line tools
  packaging/windows build.ps1 + installer.iss  (Server and Client in one setup.exe)
  packaging/linux   build-deb.sh               (.deb for amd64, arm64, armhf)
  packaging/macos   build.sh                   (.pkg for Apple silicon and Intel Macs)
android/    the Android app
docs/       DESIGN.md: TailPrint's design notes; design/: the look shared by the Time apps
ios/        the iPhone and iPad app (SwiftUI)
.github/workflows/  GitHub builds all of it for you
```

## Download
The Windows, Linux, Mac and Android apps look for a newer release once a day. When there is one, a red banner appears
(at the top of the Status page; on Android, above your servers). On Windows its button opens an update window listing
what changed in every version you missed, with a **Download** button: the installer is downloaded, checked against
GitHub's size and fingerprint, and then **Install** starts it (Windows asks for permission). On Linux and Mac the button
opens the Releases page.
The computer also shows a system notification, once for each new version, while a TailPrint window or its tray icon is
running.
On Android it opens an update page listing what changed in every version you missed, with a **Download** button: the app
is downloaded, checked against GitHub's size and fingerprint, and Android asks you to install it (the first time, it also
asks you to allow installs from TailPrint Time). Nothing is downloaded or installed until you tap. On Android it also checks once a day in the background and sends a
notification for a new release, and pulling down to refresh checks at most once an hour. It reads `update.json` in this
repository (written at each release), with GitHub's release list as the fallback. The checks are plain
requests to GitHub and send nothing about you or your printing.

A print server looks every quarter hour (also with no window open) and tells every app that connects to it the newest
release; a device that was off hears it the next time it connects. The app shows that at once, and always downloads
from GitHub.

On Windows a PC is a **Server or a Client**: setup asks which, and updates keep it. A PC that had both is asked once which to
keep, and settings and paired devices stay. To change it later, uninstall and run setup again.

Downloads are on the [**Releases** page](https://github.com/Crescendo-BLYAT/tailprint-time/releases): the Windows installer, the
Android app and, from 1.4.6, Linux packages (`amd64` for PCs, `arm64` or `armhf` for a 64-bit or 32-bit Raspberry Pi OS).
Install one with `sudo apt install ./tailprint-time_<version>_<arch>.deb`.

**The Linux packages have not been tried on a real Linux computer or Raspberry Pi yet.** Please report what happens.

**Mac and iPhone/iPad packages are paused** to save build costs: there's no download for them at the moment. Their source
code is here (`app/`, `ios/`), so you can build them yourself on a Mac: `bash app/packaging/macos/build.sh` and
`bash ios/build.sh`.

## Build on GitHub (costs Actions minutes)
**Actions** → pick a workflow → **Run workflow**:

| Workflow | Produces |
|---|---|
| Build Windows installer | `TailPrintTime-Setup-<version>.exe` (choose Server or Client) |
| Build Android APK | `app-release.apk` |
| Build Linux packages, Build macOS installer, Build iOS app | paused |

To switch the paused ones back on, add the repository variable `BUILD_APPLE_LINUX` = `true`
(Settings → Secrets and variables → Actions → Variables).

## Tests
Nothing runs on GitHub by itself. Run them from **Actions** → **Tests** → **Run workflow**, or yourself:
```bash
pip install -r app/requirements-linux.txt pytest httpx
python -m pytest app/tests
```

## Publish a release
1. Add the new version at the top of `CHANGELOG.md` on `main`, for example `## 1.4.2`, with a few lines on what changed.
2. On your Windows computer, double-click **`Release.cmd`** in the repository folder.

It updates `main`, builds the Windows installer, the signed APK and the Linux packages (in WSL with Ubuntu), shows what will be published and waits for you to type
`YES`. Then it creates the release with the tag, the notes and the files.

- **Signing file:** keep it outside the repository, by default
  `X:\My Drive\CrescendoTime\GitHub signing keys\tailprint-time.zip`. Only `tailprint-time-signing-secrets.txt` inside it is read,
  without unpacking it; a plain copy of that file works too. `Release.cmd -PickKey` chooses
  another one.
- **First time:** it offers to install the GitHub CLI, opens your browser to sign in, and offers to let git use that
  sign-in so it can fetch by itself.
- **Try without publishing:** `Release.cmd -DryRun`.

Publishing starts no GitHub build. (**Actions** → **Release** → **Run workflow** still builds and publishes on GitHub,
if you're happy to pay for the minutes.)

### Google Play build
Double-click **`Release-G.cmd`** to build the Android app for Google Play into `dist\play\<version>\`: the `.aab` to upload in
Play Console and a matching `.apk` to try on a phone. It publishes nothing, and `Release.cmd` never puts these files on GitHub.

It has the same package name as the GitHub APK, but Google signs what people get from Play with its own key, so neither installs
over the other: uninstall one before installing the other. Play updates it itself, so it cannot install apps,
and its update page opens Google Play. It has one "Tip the developer" button (Ko-fi) in place of the Ko-fi and PayPal ones, and a link to the [privacy policy](docs/play/privacy-policy.md). How to publish it is in [docs/play/publish.md](docs/play/publish.md). It targets Android 16 (API 36), as Play requires. The permanent key is
only the upload key there. Every upload needs a new version number.

## Paired devices
Each phone, computer or browser gets its own token, so you can remove one without touching the others.

- **Server window → Devices** lists what has connected, with its Tailscale name, when it was added and when it was last used. **Remove** stops that device from printing until you pair it again; **Remove all…** starts over.
- **Command line:** `tailprint-time-server devices`, then `tailprint-time-server devices remove <id>` (or `all`).
- The pairing code (Status page, or `info`) is for one new device. Once it has connected, the server shows a new code. A device appears in the list the first time it connects.

**Updating from 1.4.x:** devices you already paired keep working, on the old token they all shared. The list marks them *old shared token*, and they can only be removed together. To get full control, pair each device again, then click **Turn off…** on the Devices page (`devices remove old`). That also cuts off old devices that never show up.

## Without Tailscale or internet
The server's Status page shows its **Address** (through Tailscale), its **Local IP** (on your network) and the **Token**, and
the pairing code carries all three. When the server can't be reached through Tailscale, the apps try the Local IP by
themselves. For that, turn on **Also allow devices on my home Wi-Fi** in the server's Settings
(`tailprint-time-server set lan on`) and let it update the firewall. With it off, only Tailscale devices get in, as before.

The local network connection is plain HTTP, so use it on a network you trust. Before an app sends its token to a local
address, the computer there has to prove it already holds that token. The files you print are not encrypted on the way.
If the server gets a new local address while Tailscale is down and your app hasn't connected since, type the new
**Local IP** into the app, or give the server a fixed address in your router. The web print page, guest passes and the
iPhone app don't switch by themselves.

## Held jobs: print when you're there
On the phone, turn on **Hold until I scan the printer's QR** and the job waits on the server. It comes out only when you, at the
printer, scan its QR code, so nobody else picks up your pages.

- **The sheet for the printer:** Server → **Printers** → **QR** → **Print it** (or **Save picture…**). On the command line:
  `tailprint-time-server qr NAME --print`.
- **Phone:** turn on the switch in the share window. At the printer open **Waiting prints** → **Scan printer QR**.

Holding is for the phone, which you have with you at the printer. The desktop apps and command line print straight away.

Only the device that sent a job can release or cancel it. Devices still on the old shared token count as one device.
The QR holds no token, so it can stay on show. A held file is stored on the server, unencrypted, until it is printed,
cancelled, or 24 hours have passed. Guests and the web page can't hold jobs, and neither can Android's own Print
dialog or the Linux system print dialogs.

## Two-sided by hand
For printers that print only one side, such as the Epson L310: choose **By hand (long edge)** or **(short edge)** under
Sides (command line: `print --by-hand`). TailPrint prints one side and tells you how to turn the stack; tap
**Continue** and it prints the other. It works with PDF, text and Office files. The back side waits 24 hours.
If backs land on the wrong sheets, turn on **back sides in reverse order** in the printer's **QR** window
(`tailprint-time-server set reverse-backs NAME`). **This has not been tried on a real printer yet**, so try two sheets
first.

## Server off? It goes later
If the server can't be reached, the Windows, Android and Linux apps keep the job and send it when the server is back,
once, even if the connection broke halfway. Waiting jobs are listed under **Waiting** (Android: **Waiting prints**),
where you can cancel them. They are dropped after 3 days.
On Windows the tray helper sends them; on Linux the client window has to be open, or run `tailprint-time waiting`.
Android looks again at least about every 15 minutes while it is allowed to run in the background.

## "Your print is ready"
The phone and the computer you sent from tell you when the job has left the server's print queue, or when the printer
reports a problem such as no paper. This is what the printer driver tells the computer. Some drivers report little, and
the last page may still be coming out. Turn it off with **Tell me when my print is ready**.

Held jobs, two-sided by hand and these messages need TailPrint Time 1.4.7 or newer on the server and in the app.

## Print from a browser (no app)
The server has its own print page, so an iPhone, iPad, Chromebook or borrowed laptop can print without installing anything.

- **Your own devices:** Server → **Guests & web** → **Show code**, or `tailprint-time-server info`. The link contains a token for that device, so don't share it.
- **Guest passes:** Server → **Guests & web** → **Create pass**, or `tailprint-time-server guest new Ana --hours 4 --prints 10 --wifi`. A visitor scans the code and prints.

A guest pass ends after the time or number of files you chose, or when you end it (`guest revoke Ana`). It reaches one printer, up to 5 copies and 25 MB per file, and only PDFs, pictures and text (no Office files, which could carry macros). The file's content must match its name. After 20 wrong tokens, an address has to wait a few minutes. It limits files, not pages, so a long PDF counts as one.

**Where a guest can print from:** by default only Tailscale. A pass made for home Wi-Fi (`--wifi`, or the switch in the app, which starts on) also works from your local network. A pass "over home Wi-Fi" lets only its holder in from your network; everyone else there is still refused. That connection is plain HTTP, so use it on a Wi-Fi you trust. On Windows you're asked once to open the firewall to your local network. On Linux with ufw, allow port 8631 from your network.

## Print from any app (system print dialogs)
| | How | Setup |
|---|---|---|
| **Android** | Appears in the normal Print menu of Chrome, Gallery, Docs, Files... | Open TailPrint Time → **Open Android printing settings** → turn on **TailPrint Time**. (Samsung: Settings → Connections → More connection settings → Printing.) |
| **Windows** | A printer named **TailPrint Time** in every Print dialog | Tick "Add a TailPrint Time printer to Windows" in the installer (or Client → *Virtual printer* tab). A tray helper catches the job and opens the client window, or sends it straight to your default printer. |
| **Linux** | One printer per server printer in LibreOffice, Firefox, GNOME/KDE apps... | `tailprint-time pair "<link>"` then `tailprint-time cups add` (asks for sudo once). Remove with `tailprint-time cups remove`. |

Page range, copies, two-sided, colour/black & white and paper size from those dialogs are passed through.

### Paper saver
Put **2 or 4 pages on one sheet**, and **skip blank pages**. Both are off until you choose them: **Pages per sheet** and
**Skip blank pages** on the Android share screen and the web print page, on the Windows client's **Printing** page (which
also covers the virtual printer), and `--per-sheet 4 --skip-blank` on the command line. The apps count the **sheets you
saved**.

It works on PDFs, Office files and text, not on pictures, and keeps your page range, copies, two-sided and paper size.
With 2 pages on a sheet, "long edge" still turns like a book. A page counts as blank only if it would leave the paper
completely white, so a faint mark keeps it (a scan of an empty page on off-white paper is kept too). Android's own Print
dialog doesn't offer these two choices. Update the server as well: an older one prints normally and the app tells you.

### Paper sizes
The server prints on the size the app asks for. Every TailPrint Time menu offers the sizes found in Word, Google Docs,
LibreOffice and OpenOffice: A4, Letter, Legal, F4, A3 and A5 first, then A6, B4–B6 (ISO and JIS), Folio, Executive,
Statement, Tabloid, Quarto, 16K, 32K, 4×6 in, 5×7 in, a Japanese postcard and envelopes. A size from another app's
Print dialog, custom ones included, is matched by its measurements. If the printer's driver doesn't offer that size,
the job prints on the printer's default paper, scaled to fit, and the sender is told. With **Printer default**, the
server PC's own printer settings decide (on Windows: the printer's **Printing preferences**).
(`tailprint-time cups add` uses a printer description file; CUPS prints a "printer drivers are deprecated" notice, which is harmless today.)

## Windows
Run the installer. **Server**: open "TailPrint Time Server", scan the QR from the phone app.
**Client**: open "TailPrint Time Client", add your server (paste its pairing link), choose the default printer and options, and print from any app to the **TailPrint Time** printer. Jobs go straight to your printer (switch on "Ask me before sending" if you want a window each time). Right-click a file → **Send to → TailPrint Time** also works.
Any printer with a Windows driver works.

The Server and Client windows have a fixed size and no scrollbars; long lists move with the mouse wheel, touchpad or arrow keys.

### Printing while you're away
- The server keeps the computer awake while it runs (Settings → *Keep this computer awake*, or `tailprint-time-server set awake off`). Closing a laptop lid or choosing Sleep still puts it to sleep, so set the lid action to "Do nothing" if you close it.
- To print after a restart without signing in to Windows, turn on **Settings → Print even before anyone signs in**, and in Tailscale turn on [Run unattended](https://tailscale.com/docs/how-to/run-unattended). Word, Excel and PowerPoint files then need LibreOffice, because Microsoft Office doesn't work without a signed-in user.
- If the printer is off or out of paper, the sender is warned that the job is waiting (all the apps).

## Linux (Ubuntu, Debian, Mint, Raspberry Pi OS...)
```bash
bash app/packaging/linux/build-deb.sh amd64             # Raspberry Pi: arm64 (64-bit OS) or armhf (32-bit OS)
sudo apt install ./app/dist/deb/tailprint-time_*_amd64.deb
```
(Needs internet during install: it sets up its own Python environment in /opt/tailprint-time.
 Raspberry Pi OS Lite: `sudo apt install --no-install-recommends ./file.deb` skips the GUI libraries.)

**Server, command line**
```bash
tailprint-time-server printers            # what CUPS knows about; [x] = shared
tailprint-time-server enable|disable|default NAME
tailprint-time-server info                # address, token, pairing link + QR code for the next device
tailprint-time-server devices             # paired devices; `devices remove <id>` takes access away
sudo systemctl enable --now tailprint-time-server@$USER   # run in the background, starts at boot
```
**Server, GUI:** `tailprint-time-server-gui` (or the app menu). Closing the window stops it.
Use *either* the GUI *or* the systemd service, not both at once (same port).

**Client, command line**
```bash
tailprint-time pair "tailprint://pair?name=...&url=...&token=..."     # link from the server's Status page / `info`
tailprint-time printers
tailprint-time print report.pdf photo.jpg -n 2 --duplex long --mono --paper a4 --pages 1-3
tailprint-time cups add        # add the server's printers to every app's Print dialog
```
**Client, GUI:** `tailprint-time-gui` is a set-and-forget bridge: add servers, choose where jobs go and how they
print (Printing page), check Status and Activity. Opening a file with it (right-click → Open With) shows a small print dialog.

Linux server needs CUPS (`sudo apt install cups`) with your printer added (http://localhost:631).
Word/Excel/PowerPoint need LibreOffice. With ufw: `sudo ufw allow in on tailscale0 to any port 8631`.

## macOS
Build the `.pkg` on your Mac with `bash app/packaging/macos/build.sh` (it lands in `app/dist/macos/pkg/`). It installs **TailPrint Time Server** and **TailPrint Time Client** into Applications, plus the `tailprint-time` and `tailprint-time-server` commands.
The installer isn't signed by Apple, so macOS blocks it the first time: System Settings → Privacy & Security → **Open Anyway**.

- **Server**: open the app, scan the QR from your phone. Closing the window leaves it running in the menu bar. Allow incoming connections if macOS asks. The Mac has to be awake to print.
- **Client**: add your server, then in Client → *Print menu* click **Add to Print menu** (or `tailprint-time print-menu install`). In any app: File → Print → PDF menu → **Send to TailPrint Time**. It uses the settings on the *Printing* page, not the ones in the Mac print dialog.
- Word/Excel/PowerPoint on a Mac server need LibreOffice.

## Android
Package name: `com.crescendotime.tailprinttime`. (A build under an older package name installs as a separate app: uninstall it, then pair again.)
Install the APK, open TailPrint Time → **Scan QR from computer** (Android asks for the camera the first time; it is only used for this). Then in any app: Share → TailPrint Time.

Pull down on the main screen to check again whether your servers are online.

On tablets and in Samsung DeX the app has its own big-screen layout: a menu at the side (or along the bottom when the window is tall) and the page in two columns, rearranging as you resize the window. A small window looks like the phone app, and on a phone held sideways the logo moves beside your servers. With a keyboard, **F5** or **Ctrl+R** checks the servers and **Enter** saves a server.

You can share PDFs, pictures, Word, Excel and PowerPoint documents, OpenDocument files (`.odt`, `.ods`, `.odp`) and `.txt` files. Text you select and share prints too. Office and OpenDocument files need LibreOffice or Microsoft Office on the server.

## iPhone and iPad
Needs iOS 16 or later and Tailscale on the device. There's no download for it at the moment: `bash ios/build.sh` on a Mac makes the `.ipa`, which isn't signed and isn't on the App Store. To install it, sign it with your own Apple ID, for example with [Sideloadly](https://sideloadly.io) on a Windows PC or Mac with the device plugged in. With a free Apple ID it stops working after 7 days and has to be installed again. TestFlight needs a paid Apple Developer account.

Open the app, add your server (scan the QR or paste the pairing link), then print from any app with Share → TailPrint Time. While the app is on screen it stays connected to your servers (a line every 10 seconds), so one going off or coming back shows by itself; you can also pull down to check again. A closed app gets nothing until you open it. If the Share sheet screen asks for the server again, paste the pairing link there once.

## Security
The server only accepts Tailscale addresses (100.64.0.0/10) and needs a paired device's token (or a guest pass) on every request.
Home Wi-Fi access is off by default (Settings, or `tailprint-time-server set lan on`); a guest pass made for home Wi-Fi is the one exception.

## Good to know
- No debug log is written unless you turn on **Save a debug log** (server: Settings; Windows and Mac client: Printing page;
  command line: `tailprint-time-server set debug on`).
- The Windows virtual printer uses Windows' built-in "Microsoft Print To PDF" driver with a file port. It needs that
  Windows feature (on by default; the installer enables it if missing).
- Jobs from the virtual printer are kept in `C:\ProgramData\TailPrintTime\jobs` for 3 days if you close the window.

## Support ☕
Free to use. If it saves you a trip to the printer, you can buy me a coffee:
[Ko-fi](https://ko-fi.com/coffeetime_with_crescendo) · [PayPal](https://paypal.me/CrescendoCoffeeTime)

These are the only donation links of the official TailPrint Time, and only its developer can approve a change to them
([CONTRIBUTING.md](CONTRIBUTING.md)).

Need help or found a problem? Ask on [r/CrescendoTime](https://www.reddit.com/r/CrescendoTime/).

## License
TailPrint Time is free software under the [GNU General Public License v3.0 or later](LICENSE). You can use, change and
share it; if you share a changed version, you must share its source under the same license.
[THIRD-PARTY.md](THIRD-PARTY.md) lists what it is built with.
