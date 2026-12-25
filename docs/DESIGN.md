# TailPrint Time design language (reuse for future apps)

A playful neon-night look on top of a One UI-style layout. Not "office-y".

## Layout
- **Hero header**: the neon logo fills a square at the top (as wide as the screen), fading into the page colour over
  its lower ~40 % (gradient: transparent until ~30 % of the fade, then to the page colour).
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
