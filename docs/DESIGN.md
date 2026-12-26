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
- App icon / sidebar logo: the full neon sign (logo.jpeg).
- Tray, taskbar, notification and collapsed-title icon: the printer from the middle of the logo, with the red cup on
  its page (transparent), with a thin dark outline so it reads on light bars. Android status-bar icon = its white
  silhouette. All drawn by `app/packaging/icons/make.py`.
- Support card: the neon coffee cup.

## Desktop (CustomTkinter)
Shared with Attendance Time. `app/tailprint/theme.py` holds it and restyles CustomTkinter's defaults, so plain widgets
already match. Page #F4F4FB / #000, cards #FFF / #18181D with 22 dp corners. Sidebar: the neon sign, pages with icon
tiles (the open one is a card with a gradient tile), app name and version at the bottom. Status pages lead with a big
card, the main action is a cyan-to-blue pill (`GoButton`), other buttons are soft blue (small), quiet grey or warn.
Windows have one fixed size (920×640, drawn smaller on a screen it doesn't fit) and never show a scrollbar: a list
that outgrows its space uses `ui.Scroll` (mouse wheel, touchpad, arrow and Page keys).
