# Changelog

The newest version goes on top. The **Release** workflow copies a version's section into its GitHub
release, so write it for the people who install the app. Start each section with `## 1.2.3`.

## 1.4.15

**Tailscale on your router (subnet router)**

- **No Tailscale needed on the printer PC:** turn on **Tailscale is on my router** in the server's Settings (`tailprint-time-server set gateway on`) and accept the firewall update on Windows. The server uses its local IP for pairing and web print links and accepts routed connections from your Tailscale gateway.
- **Android & desktop apps:** fixed remote printing to a gateway-routed server when your phone is on another Wi-Fi network, and kept the server-proof check active whenever connecting to a private IP.

## 1.4.14

**Android app**

- **Smaller, faster app:** code optimisation and shrinking are now enabled for release builds.
- **Android 15 & 16 display polish:** migrated edge-to-edge system bar handling to Android's current APIs and updated Material components.

## 1.4.13

**Android app: this version installs as a second app**

The app's package name changed, so Android does not treat it as an update of the one you have. After installing:

- Scan the pairing QR code again and choose your settings again.
- Turn on the TailPrint Time print service again, and allow camera, notifications and app installs when asked.
- Uninstall the old TailPrint Time. Until then it keeps offering this update, and Share and Print list the app twice.

**Server app**

- **Check for updates:** a button on the **About** page asks for a newer version right away.

## 1.4.12

**Server and apps**

- **Live server status:** while an app is open, it shows a server going off or coming back by itself, within about
  half a minute at most. Update the server as well.

**Computer apps**

- **Update notification:** the computer tells you once when a new version is out.

## 1.4.11

**Printing without Tailscale or internet**

- The pairing code now also carries the server's **Local IP** and port. When the server can't be reached through
  Tailscale, the Android, Windows, Linux and Mac apps use the local network by themselves. Turn on **Also allow devices
  on my home Wi-Fi** in the server's Settings (and accept the firewall update) for this to work.
- Devices paired earlier learn the Local IP the next time they connect, once the server is updated.
- The server's Status page shows **Address**, **Local IP** and **Token**. The Address reads
  **(no Tailscale connection)** while Tailscale or the internet is down.
- An app only sends its token to the local address after the computer there has shown that it is your server.

**Android app**

- **Pull down to refresh** now also checks for a new version, at most once an hour.
- **New version notification:** the phone checks once a day in the background, even with the app closed, and tells you when a
  release is out. Tap it to update.

**Windows apps**

- **A PC is a Server or a Client:** setup asks which, and updates keep it. A PC that has both is asked once which one to
  keep; settings and paired devices stay. To change it later, uninstall and run setup again.
- **Update inside the app:** the new-version banner's button now opens a window with what changed in every version you
  missed, downloads the installer and starts it.

**Server and apps**

- A print server now looks for new releases every quarter hour and tells every app that connects to it the newest one,
  which shows it at once. A device that was off hears it the next time it connects. The download still comes from
  GitHub only.

## 1.4.9

**Android app**

- **Update inside the app:** the new-version banner now opens a page with what changed in every version you missed and a
  **Download** button that fills as it downloads, then Android's own install box. The first time, Android asks you to allow installs from TailPrint Time.
- New app icon (the neon printer) and the same printer in the small title bar.

**Print server**

- The home Wi-Fi setting now reads **Also allow devices on my home Wi-Fi**, as computers can use it too, not only phones.

## 1.4.8

**Android app**

- **New print window** (when you share a file to TailPrint), matching the main page: a sheet from the bottom on an
  upright phone, and two columns on tablets, in Samsung DeX and with the phone sideways.
- Server and printer lists open inside their card, copies have **−** and **+** buttons, pages per sheet is a
  1 / 2 / 4 switch, and the other options are switches.

The Windows and Linux apps have no changes in this version.

## 1.4.7

**All apps**

- **Our own drawings:** status messages, the activity log and the Android server cards show drawn icons instead of emoji and plain glyphs.
- **New version banner:** when a newer release is out, a red banner at the top of the Status page (on Android, above
  your servers) takes you to the download. The apps ask GitHub once a day and download nothing.
- **Paper saver:** print 2 or 4 pages on one sheet and skip blank pages, with a count of the sheets you saved. It's off
  until you choose it. Update the print server too.
- **Held jobs (Android):** turn on **Hold until I scan the printer's QR** and your pages wait on the server until you
  scan the code at the printer. Held files are removed after 24 hours.
- **Printer QR:** the server can show, save and print a QR sheet for each printer (**Printers** → **QR**).
- **Two-sided by hand:** for printers that print one side only. It prints one side, shows how to turn the stack over,
  then prints the other.
- **Send later:** if the server is off, the Windows, Linux and Android apps keep the job and send it when it is back.
- **Ready notices:** "Your print is ready" and printer problems, as far as the print system reports them.

Update the print server to 1.4.7 too: these need it. Scanning the printer QR, real two-sided printing by hand and the
ready notices have not been tried on a real printer yet.

**Windows and Linux apps**

- Fixed: the Client or Server window could stop responding at random and had to be ended in Task Manager.
- Long printer, server, device, guest and file names now end in “…” and no longer stretch or push the window around. Point at a cut name to see all of it.
- A new look for the Server and Client windows: a sidebar with icons, big status cards and rounder buttons.

**Android app**

- **Tablets and Samsung DeX:** a big-screen layout with a menu at the side or along the bottom and two columns, which
  rearranges as you resize the window.
- Fixed: on some phones the home screen kept flipping between the big logo and the small title bar while scrolling.
- The logo fades softly into the page again, from just under the printer, with no grey band or dark line.
- Long printer, server and file names end in “…” instead of spreading over several lines.

**Updating from 1.4.3 or older:** pair each device again, then on the server's **Devices** page click
**Turn off…** to retire the old shared token. Devices you paired before keep printing until you do.

## 1.4.6

**Windows setup**

- Setup now asks **What is this PC for?** and explains Server, Client and Both, with the version at the bottom.
- The setup window now looks like Attendance Time's: a white header with a line under it, a grey page and a smaller window.

**All apps**

- The developer name is now shown as **Crescendo_BLYAT**, in the Windows installed-apps list and inside the apps.
- On Windows, the installed-apps list shows the name as just **TailPrint Time**, without the version number.

**Android**

- The whole TailPrint Time sign now shows on the home screen: the fade into the page starts below it.
- When you scroll down, the top bar now has a solid background, so its title and the clock no longer sit on the logo.
- The share screen's button, boxes and check mark are now the app's blue.
- On the share screen, **Print** stays in view in wide windows and with the phone sideways.
- On the share screen, **Pages** has its own row, so its example is no longer cut off.
- Works properly in Samsung DeX, landscape and split screen: in a wide window the logo sits beside your servers, and resizing keeps what you were typing.
- Keyboard and mouse: **F5** or **Ctrl+R** checks your servers again, **Enter** saves a server, and buttons light up under the pointer.

**Linux and Raspberry Pi**

- Linux packages are back: `amd64` for PCs, `arm64` and `armhf` for Raspberry Pi. **Nobody has tried them on a real
  Linux computer or Raspberry Pi yet**, so please report what happens.

**The project**

- The donation links are now checked in the tests and release scripts, so they only change with the developer's approval.

**Updating from 1.4.3 or older:** pair each device again, then on the server's **Devices** page click
**Turn off…** to retire the old shared token. Devices you paired before keep printing until you do.

## 1.4.5

**All apps**

- The Reddit button and help link now open [r/CrescendoTime](https://www.reddit.com/r/CrescendoTime/), where you can ask for help
  or report a problem.

**Updating from 1.4.3 or older:** pair each device again, then on the server's **Devices** page click
**Turn off…** to retire the old shared token. Devices you paired before keep printing until you do.

## 1.4.4

**After updating:** pair each device again, then on the server's **Devices** page click **Turn off…** to retire
the old shared token. Devices you paired before keep printing until you do.

**Server**

- New **Devices** page: see every phone, computer and browser that has connected, and remove any one of them.
  Each device now gets its own token.

**Windows**

- The Server and Client windows have one fixed size and no scrollbars.

**Printing**

- Prints come out on the paper size the app asks for, A3 included. Every app now offers the common office paper
  sizes. If your printer doesn't have that size, it uses its default paper, scaled to fit, and you're told.

**Android**

- New free and open-source QR scanner. The app asks for camera access the first time you scan.

## 1.4.3

**Windows**

- Updating now removes the old program files first and keeps your settings.

## 1.4.2

**Android**

- Pull down on the main screen to check your servers again. You no longer need to close and reopen the app.
- Servers are checked all at once, so one that's switched off no longer delays the others.
- A server that can't be reached now just says **Offline**.
- The title shows the printer icon instead of the cup.

**iPhone and iPad** (source code only, not built for this release)

- Server status updates when you come back to the app, and a failed check is tried a second time.
- The title shows the printer icon instead of the cup.

**Windows**

- The installer now refreshes old desktop and Start menu shortcut icons.

## 1.4.1

**Android**

- Share `.txt` and OpenDocument files (`.odt`, `.ods`, `.odp`) to TailPrint Time. Selected text prints too.
- The share screen is wider, so the **Pages** box and the **Print** button are no longer cut off.
- The app is now a release build instead of a debug build. It installs over 1.4.0 and keeps your servers.

**All apps**

- The tray and notification icon now matches the printer icon in the taskbar.

## 1.4.0

First release of TailPrint Time: print over Tailscale to a printer connected to a Windows, Linux, Raspberry Pi or macOS computer.

**Apps**

- Server and client apps for Windows, Linux (including Raspberry Pi) and macOS, with graphical and command-line versions.
- Android and iPhone/iPad clients.
- Print from any app: the Android Print menu, a Windows virtual printer, Linux CUPS queues and the Mac PDF menu.

**Print without installing an app**

- **Web print:** the server has its own print page for iPhone, iPad, Chromebook or any browser.
- **Guest passes:** a visitor scans a code and prints without getting your token. A pass ends after a set time or number of files. It works over Tailscale, or over your home Wi-Fi if you make the pass for it.

**Printing while you're away**

- The server keeps the computer awake while it runs.
- Windows can print before anyone signs in (optional, also needs "Run unattended" in Tailscale).
- You're warned when the printer is off, out of paper or paused.
- On a Windows server, .txt files now respect copies, pages, two-sided and paper size.

**Android**

- New One UI style design with a collapsing logo header and a server list you can add to and edit.
- Fixed the print service crashing and listing no printers.
- Fixed the print service switch always showing Off.
- The three-dot menu is gone; its two actions are buttons on the main screen.
- The package name is now `com.crescendo.tailprinttime`, so uninstall any older build and pair again.

**Also**

- New logo. On computers, a new coffee-cup tray icon and a taskbar icon drawn from the logo; on Android, the neon cup notification icon.
- Debug logs are off by default. Turn on "Save a debug log" if you need one.

Guest passes and web printing have not yet been tried on a real printer or iPhone, and the iPhone and Mac apps have only been tested on GitHub's machines.
