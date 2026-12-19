# openhhkb brand

Koil, the openhhkb mascot, is a Topre keycap sitting on its conical spring. The coil mark is the spring seen from above.
Both use Mirae Research's colours: ink `#15171A`, paper `#F6F5F2` and red `#9F0000`.

| File | Use |
|---|---|
| `koil.svg` | Mascot, ink on light grounds |
| `koil-on-ink.svg` | Mascot, paper on dark grounds |
| `koil-mono.svg` | Mascot, one colour (etching, print) |
| `koil-app-icon.svg` | Mascot on the red app-icon tile |
| `coil.svg` | Small mark, ink on light grounds |
| `coil-on-ink.svg` | Small mark, paper on dark grounds |
| `coil-tile.svg` | Small mark on a red tile (favicons, 16–48 px) |

### Dark mode

| File | Use |
|---|---|
| `koil-auto.svg` | Mascot that switches itself: ink in light mode, paper in dark mode (follows the viewer's system setting) |
| `coil-auto.svg` | Small mark, switches itself the same way |
| `koil-mono-on-ink.svg` | Mascot, one colour paper on dark grounds |
| `coil-mono.svg` | Small mark, one colour ink |
| `coil-mono-on-ink.svg` | Small mark, one colour paper on dark grounds |
| `koil-ink-tile.svg` | Mascot on an ink tile, readable on any ground (avatars, social previews) |
| `coil-ink-tile.svg` | Small mark on an ink tile, readable on any ground |

On GitHub, pick by GitHub's own theme with `<picture>`, as the root README does:

```html
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="brand/koil-on-ink.svg">
  <img src="brand/koil.svg" width="140" alt="Koil, the openhhkb mascot">
</picture>
```

The `-auto` files follow the operating system's setting instead, which can differ from GitHub's theme; use them
where `<picture>` isn't available. On dark grounds the red node stays a filled square; never draw red lines on ink.

Use Koil at 48 px and up. Below that, use the coil mark.

## Licence

The files in this folder are **not** covered by the repository's CC0 licence. See [LICENSE](LICENSE). In short:
you may use them unchanged for anything, including commercial use, and you don't have to credit anyone. You may not
modify them or use them to suggest that Mirae Research endorses something. Copyright © 2026 Mirae Research.
