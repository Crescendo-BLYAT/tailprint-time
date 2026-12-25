# Changelog

The newest version goes on top. The **Release** workflow copies a version's section into its GitHub
release, so write it for the people who install the app. Start each section with `## 1.2.3`.

## 1.4.0

First release of TailPrint Time: print over Tailscale to a printer connected to a Windows, Linux, Raspberry Pi or macOS computer.

**Apps**

- Server and client apps for Windows, Linux (including Raspberry Pi) and macOS, with graphical and command-line versions.
- Android and iPhone/iPad clients.
- Print from any app: the Android Print menu, a Windows virtual printer, Linux CUPS queues and the Mac PDF menu.

**Print without installing an app**

- **Web print:** the server has its own print page for iPhone, iPad, Chromebook or any browser.
- **Guest passes:** a visitor scans a code and prints without getting your token. A pass ends after a set time or number of files.

**Printing while you're away**

- The server keeps the computer awake while it runs.
- Windows can print before anyone signs in (optional, also needs "Run unattended" in Tailscale).
- You're warned when the printer is off, out of paper or paused.
- On a Windows server, .txt files now respect copies, pages, two-sided and paper size.

**Android**

- New One UI style design with a collapsing logo header and a server list you can add to and edit.
- Fixed the print service crashing and listing no printers.
- The package name is now `com.crescendo.tailprinttime`, so uninstall any older build and pair again.

**Also**

- New logo, with the neon cup as the tray and notification icon.
- Debug logs are off by default. Turn on "Save a debug log" if you need one.

Guest passes and web printing have not yet been tried on a real printer or iPhone, and the iPhone and Mac apps have only been tested on GitHub's machines.
