# Dashboard design

For business owners and support managers who build an assistant, check it, and decide who
may change it. The style follows Linear: quiet, dense, dark first, one accent color, hairline
borders instead of shadows. It is our own drawing of that style, not Linear's assets.

Tokens live in [`apps/dashboard/src/app/globals.css`](../../apps/dashboard/src/app/globals.css).
Change a value there and here together.

## Colors

| Role | Dark (default) | Light |
|---|---|---|
| Sidebar | `#08090A` | `#F5F5F7` |
| Content background | `#0C0D0E` | `#FCFCFD` |
| Card / popover | `#121315` / `#17181B` | `#FFFFFF` |
| Text | `#F7F8F8` | `#1B1C1F` |
| Muted text | `#8F949E` | `#646870` |
| Border | white at 8% | `#E6E6EA` |
| Accent (indigo) | `#5E6AD2` | `#5E6AD2` |
| Danger | `#F2777A` | `#C62A2F` |
| Success | `#4CC38A` | `#18794E` |

Green and red are kept for outcomes (saved, failed, and later eval pass and fail). Status is
always written out, never color alone.

## Type and shape

Inter, 14px for the interface, 12px for secondary detail, headings 16 to 20px with slightly
tight tracking. Sentence case everywhere. 8px base radius, 1px borders, no card shadows.

## Layout

- **Signed out:** logo and one narrow centered form, with a faint accent glow above it.
- **Signed in:** sidebar (account switcher, sections, user menu) beside an inset content
  surface. On narrow screens the sidebar is a slide-out sheet.
- Lists are full-width rows, not a grid of cards.
- Theme: dark, light or system, chosen in the user menu.

## Logo

An answer bubble with a check: only what passed gets said. `components/shared/logo.tsx` and
`app/icon.svg` hold the same drawing.

## Do and don't

- One accent button per screen; destructive actions ask for confirmation in a dialog.
- An empty list says what to do next.
- Never show a control or a status the product does not have yet.
