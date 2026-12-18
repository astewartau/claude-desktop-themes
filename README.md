# Claude Desktop themes

Themes for the Claude Desktop app on Linux, with an in-app theme picker and optional frosted glass on KDE Plasma. A new theme is one file of colours.

| Theme | Dark | Light |
|---|---|---|
| [Catppuccin](https://github.com/catppuccin/catppuccin) | Mocha | Latte |
| [Everforest](https://github.com/sainnhe/everforest) (the default) | Dark | Light |
| [Gruvbox](https://github.com/morhetz/gruvbox) | Dark | Light |
| [Nord](https://www.nordtheme.com) | Polar Night | Snow Storm |
| [Rosé Pine](https://rosepinetheme.com) | Main | Dawn |
| [Solarized](https://ethanschoonover.com/solarized) | Dark | Light |

- **The whole app themed** in the theme's dark and light palettes: surfaces, text, accents, buttons, menus. It follows the app's light/dark setting.
- **A theme picker** in the title bar switches themes instantly.
- **Frosted sidebar and chat bar**: fine grain, a soft bloom, a glow while you type.
- **Glass window**: the main window turns translucent, with a gradient over the chat panel, so a blur behind it shows through. On KDE Plasma 6 (Wayland), `kwin-blur` adds that blur.
- **Code blocks and the terminal** in the theme's colours, including Nerd Font icons in the terminal.

This is an unofficial modification, not affiliated with Anthropic. It patches the installed app, so an app update can break it until it's adjusted; the installer keeps the original and can put it back.

## Requirements

- Claude Desktop from the Arch package `claude-desktop` (it expects the app in `/usr/lib/claude-desktop`).
- `python3`.
- For the blur: KDE Plasma 6 on Wayland and the AUR package `kwin-effects-better-blur-dx`.
- For terminal icons: a Nerd Font symbols font, e.g. `ttf-nerd-fonts-symbols-mono`.

## Install

```bash
git clone https://github.com/astewartau/claude-desktop-themes.git
cd claude-desktop-themes
sudo ./claude-themes install
```

Quit Claude Desktop completely and start it again.

Then, in **Settings → Claude Code → Appearance**, set **Dark code theme** to **Nord**. The app's code-theme list can't be extended, so themes recolour Nord's colours to their own in code blocks and the terminal (dark mode only).

The installer adds a pacman hook, so the themes are applied again after every `claude-desktop` upgrade.

### Frosted blur (KDE Plasma 6, Wayland)

```bash
yay -S kwin-effects-better-blur-dx
./kwin-blur on        # optional strength 1-15, default 7
```

`kwin-blur` turns off KWin's own blur effect, which conflicts with Better Blur DX, and blurs only the Claude window. Other windows that ask for blur, like panels, still get it. `./kwin-blur off` switches back.

## Using it

Pick a theme with the half-filled circle in the title bar. Or from a terminal:

```bash
claude-themes list            # installed themes; * marks yours
claude-themes use everforest  # takes effect when the app restarts
sudo claude-themes glass off  # a solid window instead of glass; restart the app
```

Text already in an open terminal keeps its colours until it's redrawn; new output uses the new theme.

## Uninstall

```bash
sudo claude-themes uninstall
./kwin-blur off
```

This restores the original app and removes the hook. Restart Claude Desktop afterwards.

## Adding a theme

A theme is one file in `themes/`, named for the theme (`themes/gruvbox.json` appears as `gruvbox`). It gives the theme's name and its palette by role, for `dark` and `light`. [`themes/everforest.json`](themes/everforest.json) is a complete example.

| Role | Meaning | Needed in |
|---|---|---|
| `bg_dim` | the deepest background: sidebar, the darkest glass | dark |
| `bg_raised` | the lightest background: cards, popovers | light |
| `bg0` | the main background | both |
| `bg1` … `bg5` | backgrounds stepping towards the text colour | both |
| `grey0` | the dimmest text, e.g. a terminal's bright black | dark |
| `grey1`, `grey2` | muted text: placeholders, comments | both |
| `fg_dim`, `fg` | secondary and main text | both |
| `fg_bright` | the brightest text | dark |
| `red` `orange` `yellow` `green` `aqua` `blue` `purple` | accents | both |
| `bg_red` … `bg_purple` | optional; a background tint for each accent, for chips and highlights (left out, the accent is mixed into `bg0`) | both |
| `bg_magenta` | optional; a second purple tint (defaults to `bg_purple`) | both |

Where each role is used: `green` is the focus glow and selection, `aqua` the frost and the strings in code, `red` the keywords and the close button, `orange` the brand colour (Claude's own orange), and `blue`, `bg_blue` and `bg_green` the glass gradients.

To try a theme without a pull request:

```bash
sudo claude-themes add path/to/mytheme.json
```

It shows up in the picker after the app restarts. To share it, add the file to `themes/` and open a pull request.

## How it works

The app's window loads claude.ai, so a stylesheet can't simply be dropped into its files. Instead:

- `engine/patch_asar.py` adds a small loader to the app's `app.asar` and makes it the entry point. The rest of the archive is unchanged, and the original is kept as `/usr/local/share/claude-themes/app.asar.orig`.
- The loader runs `engine/main.js` from `/usr/local/share/claude-themes`, then starts the app as usual. That script:
  - inserts the chosen theme into the app's own pages (claude.ai and the app's local windows, never sites in the built-in browser);
  - creates the main window transparent for the glass, and draws its own minimise/maximise/close buttons, which a transparent window doesn't get;
  - draws the theme picker, and swaps themes in place when one is picked;
  - adds the code colours inside the code-block components;
  - recolours the terminal's text, adds the Nerd Font to it, and clears its background.
- `engine/gen.py` builds each theme file into the stylesheets `main.js` reads (`/usr/local/share/claude-themes/built/<theme>/`), so adding or switching a theme never touches the app again.

Your theme choice is kept in `~/.config/Claude/claude-themes.json`. Errors go to `~/.config/Claude/logs/claude-themes.log`.

## Licence

MIT. Each palette belongs to its authors, linked above and in its theme file; all are MIT too.
