# TailPrint Time design notes

The shared look of the "Time" apps is in [design/README.md](design/README.md). Follow it for anything new or redesigned.
This file holds what is TailPrint's own, and records where the apps still differ from the guide.

`design/` is a copy of the guide in the Attendance Time repository. To change a shared rule, change it there and copy
the folder here again.

## Where TailPrint differs from the shared guide

Nothing here has been changed in the apps. As the guide says, each app keeps its current values until its look is next
worked on.

| What | TailPrint now | Shared guide |
| --- | --- | --- |
| secondary text in light (Android, web page) | `#70707F` | `#5F606E` |
| text links in light (Android, web page) | `#00A0E6` | `#0A74B8` |
| Windows page, dark card | `#F4F4FB`, `#18181D` | `#F6F4FB`, `#18181E` |
| Windows text | `#14141C`, `#F5F5F8` | `#181820`, `#F5F5FA` |
| Windows dark secondary text, dark accent | `#A5A6B3`, `#43B9F7` | `#9696A6`, `#3CBEFA` |
| Windows gradients | cyan `#19CDF2` to `#2A72FF`, orange and pink slightly different | `#19CDF5` to `#2E78FF`, `#FF8E38` to `#FF5478` |
| Windows card corner | 22 | 24 |
| update warning: fill, edge, title and text, button | `#FFD1D4`, `#F29BA0`, `#4E0A10`, `#B3261E` | `#FFD3D6`, `#F59AA2`, `#4A1015` and `#6D262D`, `#B3262F` |
| font | the system font (Segoe UI on Windows); Inter is not shipped | Inter, shipped with the app |
| web page header | small app icon and title | the sign in a square hero, as on the phone |
| section headers, body text | bold 20, 15 to 17 | semibold 17 to 20, 15 to 16 |

One TailPrint rule is stricter than the guide: its Windows windows have one fixed size (below), where the guide also
covers resizable and small windows.

## Layout
- **Hero header**: the neon logo fills a square at the top (as wide as the screen) and fades into the page colour from
  70 % of the square's height down to its bottom edge, over "TIME", along a smoothstep curve (alpha = 3t² − 2t³). No
  black band or line under the picture. The top of the lettering stays below the status bar. The fade stays on the
  header's bottom edge while the logo scrolls, so it is never cut into a hard line. This replaces the shared guide's
  "starts under the word TIME".
  While scrolling, the sign also fades as a whole (gone at 55 % collapsed, before the title bar shows much) and the status-bar icons turn dark at 30 %.
- **Collapses on scroll** like One UI apps: the hero scrolls away, an app bar pins with a **centred title**
  `Name [printer icon] Name`, status-bar icons switch from light to dark (light theme).
- Content is **rounded cards** on the page background, 28 dp radius, no elevation (light: white on #F6F4FB, dark: #18181E on #000).
- Section headers: bold 20 sp, left aligned, optional tonal "chip" action on the right (e.g. `＋ Add`).
- **Dynamic lists** with an `＋ Add another …` dashed card at the end. Never show empty placeholder rows.
- Primary action = full-width gradient pill (cyan → blue), 64 dp high, white bold text with a glyph.
- Icon tiles: 52 dp rounded squares with gradients (cyan→blue, orange→pink, green→teal) and white glyphs.
- Support card: real brand logos (PayPal, Ko-fi, Reddit) on white rounded chips (work on light and dark).

## Colour
| token | light | dark |
|---|---|---|
| page | #F6F4FB | #000000 |
| card | #FFFFFF | #18181E |
| text | #181820 | #F5F5FA |
| secondary text | #70707F | #9696A6 |
| accent | #00A0E6 | #3CBEFA |
| gradients | cyan #19CDF5 → blue #2E78FF, orange #FF8E38 → pink #FF5478, green #3DDC97 → teal #12A58C |
| status | online #30D178, error #F25C6A |

## Type & shape
Inter / system sans. Titles 20-22 sp bold, body 15-17 sp, captions 12-13 sp. Corners: cards 28 dp, chips 20 dp, pills 40 dp.

## Icons
- Desktop app icon / sidebar logo: the full neon sign (logo.jpeg).
- Android launcher icon: the neon printer on the brick wall (`ic_launcher_foreground.png`).
- Android collapsed title: the neon printer on a transparent background, 34 dp, no circle. In light it has a thin
  `#0B2A3C` edge (`drawable-nodpi/title_neon.png`), in dark none (`drawable-night-nodpi/`).
- Tray, taskbar, notification and print window icon: the printer from the middle of the logo, with the red cup on
  its page (transparent), with a thin dark outline so it reads on light bars. Android status-bar icon = its white
  silhouette. All drawn by `app/packaging/icons/make.py`.
- Support card: the neon coffee cup.

## Big screens on Android (tablets, Samsung DeX)
One APK. The layout follows the window's size only (`BigScreen.kt`), never the device model, and rearranges as the
window is resized. All sizes are in dp, after any scaling.

| Window | Layout |
| --- | --- |
| at least 600 wide and 720 high, taller than wide | **dock**: sign on top as on a phone, menu along the bottom |
| otherwise at least 720 wide and 480 high | **side**: sign and menu at the side |
| otherwise at least 600 wide and 720 high | dock |
| anything smaller | phone layout (from 720 wide the sign sits beside the page) |

- **Side menu**: 260 wide, 16 padding. The sign in a black square, 228 with 24 corners, shrinking to 140 on low windows
  (window height - 250). Items 56 high at least, 20 corners, 36 icon tile with 11 corners, 15 bold text. The open page
  is a card with a gradient tile. "Made by ..." and the version at the bottom.
- **Dock**: a floating pill, 36 corners, 1 line-colour edge, 6 elevation, 16 above the navigation bar. Two items 200
  wide, 52 high at least; the open one has the chip colour. The page leaves 104 free under it.
- The menu has Home and Waiting prints and stays on both pages. The "Waiting prints" card leaves the home page.
- **Home**: two equal columns, 24 apart (servers; print service and support), when the page beside the menu is at
  least 600 wide. The page is at most 1200 wide with two columns, 600 with one; side edges at least 20.
- From 640 page width the update warning lies flat, button at the right. Beside the side menu it comes first and, with
  two columns, the scan button sits beside the tagline. Otherwise the order is the phone's, the scan button at most
  600 wide.
- In the dock layout the sign is at most 42 % of the window's height (60 % on phones), with the phone's fade.
- **Waiting prints**: one centred column, at most 720 wide.
- **Very big windows** are drawn larger: scale = the smaller of width / 1440 and height / 760, kept between 1 and 1.4
  (about 1.3 in a maximised DeX window on a 1080p screen). Home and Waiting prints only.
- **Print window**: see below. It and the add-server sheet are not scaled.

## Print window on Android
The window that opens from another app's Share menu. Page colour, 32 corners, 24-corner cards.

- **Phone, upright**: a sheet along the bottom with a grab handle; dragging the title down closes it.
- **Big windows** (above, at least 720 wide) **and short screens**: two columns in a window at most 720 wide. Server
  and switches on the left, the other options on the right, Print under the right column.
- Header: the printer sticker, "Print", and what is ready to print.
- Server and printer are rows with a drawn icon on a chip tile. Lists (server, printer, sides, paper size) open inside
  the card, one at a time. Copies has − and + around a number that can be typed. Pages per sheet is a 1 / 2 / 4 switch.
- Black & white, skip blank pages and hold are 54 × 30 switches, green when on. Print is the gradient pill, 60 high.

## Update page on Android
Follows "Update page" in the shared guide. TailPrint's own: the caption is "Your servers and settings stay as they are.",
the "‹ Back" pill shows from 600 dp wide (tablets, DeX, wide windows), and very big windows are drawn larger like the
home page. If the install box is closed the button says **Install**.

## Update window on Windows
The banner's "Get the update" opens a window of its own (the guide only describes the Android page so far). Linux and
Mac still open the Releases page. Code: `app/tailprint/update_ui.py`.

- 520 x 600, fixed, on top of the app. From the top: the page title "Update", "Version X is out. You have Y.", then one
  rounded card with every missed version, newest first: number and date in bold, then its notes. It scrolls with the
  wheel and has no scrollbar.
- One main pill at the bottom: **Download**, then **Downloading 46%** with a progress bar above it, then **Install**.
  A short line above it says what happens ("Windows asks for permission, and TailPrint closes while it updates.").
  Offline or a damaged download: one short line and **Try again**.
- Closing the window doesn't stop the download.
- Not yet like the Android page: no app sign card, no "New" chips, no fade, and the progress isn't inside the button.

## Desktop (CustomTkinter)
Shared with Attendance Time. `app/tailprint/theme.py` holds it and restyles CustomTkinter's defaults, so plain widgets
already match. Page #F4F4FB / #000, cards #FFF / #18181D with 22 dp corners. Sidebar: the neon sign, pages with icon
tiles (the open one is a card with a gradient tile), app name and version at the bottom. Status pages lead with a big
card, the main action is a cyan-to-blue pill (`GoButton`), other buttons are soft blue (small), quiet grey or warn.
Windows have one fixed size (920×640, drawn smaller on a screen it doesn't fit) and never show a scrollbar: a list
that outgrows its space uses `ui.Scroll` (mouse wheel, touchpad, arrow and Page keys).
