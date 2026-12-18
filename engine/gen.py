"""Build a theme's stylesheets for Claude Desktop from its theme file.

A theme file (themes/<name>.json) names a palette by role, separately for
dark and light mode: backgrounds from deepest to raised, greys, text, seven
accents, and optionally a background tint for each accent. This turns it
into:

  theme.css      the theme, in every app page
  glass.css      translucent surfaces for the transparent main window
  code.css       code-block colours, inside the code components' shadow roots
  terminal.json  the terminal's colours, which main.js swaps in as it draws

The app's UI takes most colours from one palette: --cds-<hue>-<step> hex
ramps (steps 0 = lightest .. 900 = darkest) plus --cds-hsl-* triplets for
older components. Dark mode reads the dark end of the gray ramp for surfaces
and the light end for text; light mode the reverse. Each ramp is anchored at
the steps each mode reads and interpolated in OKLab between them. A few
surface and text colours the app sets directly are overridden as well.

Usage: python3 gen.py THEME.json OUTDIR
"""
import json
import math
import os
import sys

STEPS = [0, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100, 150, 200, 250, 300, 350,
         400, 450, 500, 550, 600, 650, 700, 750, 800, 810, 820, 830, 840, 850,
         860, 870, 880, 890, 900]

# Where each role sits on the app's gray ramp, per mode.
DARK_ROLES = {"bg_dim": 900, "bg0": 850, "bg1": 830, "bg2": 800, "bg3": 750,
              "bg4": 700, "bg5": 650, "grey0": 600, "grey1": 500, "grey2": 400,
              "fg_dim": 200, "fg": 50, "fg_bright": 0}
LIGHT_ROLES = {"bg_raised": 0, "bg0": 10, "bg1": 20, "bg2": 50, "bg3": 100,
               "bg4": 200, "bg5": 300, "grey1": 400, "grey2": 600,
               "fg_dim": 750, "fg": 900}
ACCENTS = ["red", "orange", "yellow", "green", "aqua", "blue", "purple"]
# The app's hues and the accent each takes; magenta has its own tint.
HUES = {"red": "red", "orange": "orange", "yellow": "yellow", "green": "green",
        "aqua": "aqua", "blue": "blue", "violet": "purple", "magenta": "purple"}

# The app offers no way to pick a theme's code colours, so code blocks and the
# terminal are themed from the Nord code theme (set in Settings), whose
# colours are swapped for the theme's by role.
NORD_CODE = {  # Nord colour -> theme role
    "81a1c1": "red",      # keywords, operators
    "88c0d0": "green",    # functions
    "8fbcbb": "yellow",   # types, classes
    "a3be8c": "aqua",     # strings
    "b48ead": "purple",   # numbers, constants
    "616e88": "grey1",    # comments
    "d08770": "orange",   # annotations
    "ebcb8b": "yellow",   # escapes, regexps
    "bf616a": "red",      # errors, deletions
    "5e81ac": "blue",
    "d8dee9": "fg",       # plain text
    "e5e9f0": "fg",
    "eceff4": "fg",       # punctuation
    "4c566a": "grey0",    # dim
}
NORD_BG = "2e3440"
NORD_TERMINAL = {  # Nord terminal colour -> theme role
    "3b4252": "bg3",      # black
    "bf616a": "red",
    "a3be8c": "green",
    "ebcb8b": "yellow",
    "81a1c1": "blue",
    "b48ead": "purple",   # magenta
    "88c0d0": "aqua",     # cyan
    "8fbcbb": "aqua",     # bright cyan
    "e5e9f0": "fg",       # white
    "4c566a": "grey0",    # bright black
    "eceff4": "fg_bright",
    "d8dee9": "fg",       # foreground, cursor
    "434c5e": "bg3",      # selection
}


def hex2rgb(h):
    h = h.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]


def rgb2hex(rgb):
    return "#" + "".join(f"{round(min(1, max(0, c)) * 255):02x}" for c in rgb)


def _lin(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _gam(c):
    return 12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055


def to_oklch(h):
    r, g, b = (_lin(c) for c in hex2rgb(h))
    l = (0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b) ** (1 / 3)
    m = (0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b) ** (1 / 3)
    s = (0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b) ** (1 / 3)
    L = 0.2104542553 * l + 0.7936177850 * m - 0.0040720468 * s
    a = 1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * s
    bb = 0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * s
    return L, math.hypot(a, bb), math.atan2(bb, a)


def from_oklch(L, C, H):
    a, b = C * math.cos(H), C * math.sin(H)
    # reduce chroma until the colour fits in sRGB
    for _ in range(40):
        l = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3
        m = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3
        s = (L - 0.0894841775 * a - 1.2914855480 * b) ** 3
        rgb = [4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
               -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
               -0.0041960771 * l - 0.7034186147 * m + 1.7076147010 * s]
        if all(-1e-4 <= c <= 1 + 1e-4 for c in rgb):
            break
        a, b = a * 0.95, b * 0.95
    return rgb2hex([_gam(min(1, max(0, c))) for c in rgb])


def mix(h1, h2, t):
    """Interpolate in OKLab."""
    L1, C1, H1 = to_oklch(h1)
    L2, C2, H2 = to_oklch(h2)
    a = (1 - t) * C1 * math.cos(H1) + t * C2 * math.cos(H2)
    b = (1 - t) * C1 * math.sin(H1) + t * C2 * math.sin(H2)
    return from_oklch((1 - t) * L1 + t * L2, math.hypot(a, b), math.atan2(b, a))


def ramp_from_anchors(anchors):
    keys = sorted(anchors)
    out = {}
    for s in STEPS:
        if s in anchors:
            out[s] = anchors[s]
            continue
        lo = max(k for k in keys if k < s)
        hi = min(k for k in keys if k > s)
        out[s] = mix(anchors[lo], anchors[hi], (s - lo) / (hi - lo))
    return out


def hsl_triplet(h):
    r, g, b = hex2rgb(h)
    mx, mn = max(r, g, b), min(r, g, b)
    l = (mx + mn) / 2
    if mx == mn:
        return f"0 0% {l * 100:.2f}%"
    d = mx - mn
    s = d / (2 - mx - mn) if l > 0.5 else d / (mx + mn)
    if mx == r:
        hh = (g - b) / d + (6 if g < b else 0)
    elif mx == g:
        hh = (b - r) / d + 2
    else:
        hh = (r - g) / d + 4
    return f"{hh * 60:.2f} {s * 100:.2f}% {l * 100:.2f}%"


def rgba(h, a):
    r, g, b = (round(c * 255) for c in hex2rgb(h))
    return f"rgba({r},{g},{b},{a})"


def grain(h, alpha):
    """Tiling SVG noise in colour h: the frosted grain."""
    r, g, b = hex2rgb(h)
    svg = ("<svg xmlns='http://www.w3.org/2000/svg' width='180' height='180'>"
           "<filter id='n'><feTurbulence type='fractalNoise' baseFrequency='.9' numOctaves='3' stitchTiles='stitch'/>"
           f"<feColorMatrix values='0 0 0 0 {r:.3f} 0 0 0 0 {g:.3f} 0 0 0 0 {b:.3f} 0 0 0 {alpha} 0'/></filter>"
           "<rect width='100%' height='100%' filter='url(%23n)'/></svg>")
    return f'url("data:image/svg+xml,{svg}")'


# A missing accent tint is the accent mixed into the main background, in
# about the proportion Everforest's own tints have.
TINT = {"dark": 0.8, "light": 0.89}


def load(path):
    """The theme file, checked for every role the build reads, with any
    missing accent tints filled in."""
    with open(path) as f:
        theme = json.load(f)
    if "name" not in theme:
        sys.exit(f"{path}: no name")
    for mode, roles in (("dark", DARK_ROLES), ("light", LIGHT_ROLES)):
        p = theme.get(mode, {})
        missing = [r for r in list(roles) + ACCENTS if r not in p]
        if missing:
            sys.exit(f"{path}: {mode} is missing {', '.join(missing)}")
        for a in ACCENTS:
            p.setdefault(f"bg_{a}", mix(p[a], p["bg0"], TINT[mode]))
    return theme


def tint(p, hue):
    return p.get(f"bg_{hue}", p[f"bg_{HUES[hue]}"])


def dark_hue_ramp(accent, tint_, d, l):
    """Dark mode reads 300-400 as text, 450 as a fill, 700 as a border, 800 as a chip."""
    return ramp_from_anchors({
        0: mix(accent, l[0], 0.85), 150: mix(accent, l[0], 0.4),
        300: accent, 400: accent, 450: mix(accent, "#000000", 0.3), 600: mix(accent, tint_, 0.6),
        700: mix(tint_, accent, 0.3), 800: tint_, 850: mix(tint_, d[850], 0.5),
        900: d[900],
    })


def light_hue_ramp(accent, tint_, d, l):
    """Light mode reads 100 as a chip, 250 as a border, 450 as a fill, 600 as text."""
    return ramp_from_anchors({
        0: l[0], 100: tint_, 250: mix(accent, tint_, 0.55), 450: accent,
        600: mix(accent, "#000000", 0.2), 800: mix(accent, d[850], 0.6),
        900: d[850],
    })


def block(selector, ramps, brand):
    lines = []
    for hue, ramp in ramps.items():
        for s in STEPS:
            lines.append(f"--cds-{hue}-{s}:{ramp[s]}")
    for hue, ramp in ramps.items():
        for s in STEPS:
            lines.append(f"--cds-hsl-{hue}-{s}:{hsl_triplet(ramp[s])}")
    lines += [f"--cds-clay:{brand}", f"--cds-clay-emphasized:{mix(brand, '#000000', 0.15)}",
              f"--cds-hsl-clay:{hsl_triplet(brand)}",
              f"--cds-hsl-clay-emphasized:{hsl_triplet(mix(brand, '#000000', 0.15))}"]
    # !important: the theme arrives as an injected sheet, which loses ties
    # with the page's own rules.
    return f"{selector}{{\n  " + " !important;\n  ".join(lines) + " !important;\n}\n"


def semantic_tokens(g, fg, dark):
    """Colours the live site sets on every .cds-root element directly instead
    of from the palette (its "unthemed" default)."""
    if dark:
        return {
            "surface-1": g[850], "surface-sidebar": g[900],
            "surface-2": g[830], "surface-3": g[830],
            "surface-popover": g[800], "on-primary": g[850],
            "fill-primary": fg, "fill-primary-hover": g[0],
            "wash-ink": fg, "border": fg + "14",
            "text-primary": fg, "text-secondary": g[400],
            "text-muted": g[400], "text-placeholder": g[500],
            "text-button-disabled": fg + "66", "text-button-icon-disabled": fg + "66",
            "fill-secondary": fg + "26", "fill-secondary-hover": fg + "37",
            "fill-ghost-hover": fg + "13", "fill-ghost-hover--mix": fg + " 7.5%",
            "fill-ghost-selected": fg + "26", "fill-ghost-selected--mix": fg + " 15%",
            "fill-disabled": fg + "0d", "bg-neutral-hover": fg + "13",
            "fill-dot": "var(--cds-blue-300)",
        }
    return {
        "surface-1": g[10], "surface-sidebar": g[20],
        "surface-2": g[0], "surface-3": g[0],
        "surface-popover": g[0], "on-primary": g[0],
        "fill-primary": fg, "fill-primary-hover": g[750],
        "wash-ink": fg, "border": fg + "24",
        "text-primary": fg, "text-secondary": g[600],
        "text-muted": g[600], "text-placeholder": g[400],
        "text-button-disabled": fg + "77", "text-button-icon-disabled": fg + "66",
        "fill-secondary": fg + "0d", "fill-secondary-hover": fg + "13",
        "fill-ghost-hover": fg + "0d", "fill-ghost-hover--mix": fg + " 5%",
        "fill-ghost-selected": fg + "1a", "fill-ghost-selected--mix": fg + " 10%",
        "fill-disabled": fg + "06", "bg-neutral-hover": fg + "13",
        "fill-dot": "var(--cds-blue-450)",
    }


def semantic(selector, tokens):
    body = ";\n  ".join(f"--cds-{k}:{v} !important" for k, v in tokens.items())
    return f"{selector}{{\n  {body};\n}}\n"


def frost_vars(selector, fg, ice, accent, grain_alpha):
    """Frost layers for one mode, as variables the rules below use."""
    return (f"{selector}{{\n"
            f"  --ct-frost:radial-gradient(120% 55% at 0% 0%,{rgba(ice, .13)},transparent 62%),"
            f"radial-gradient(90% 40% at 100% 100%,{rgba(ice, .06)},transparent 70%),"
            f"linear-gradient(180deg,{rgba(fg, .045)},transparent 35%),{grain(fg, grain_alpha)} !important;\n"
            f"  --ct-frost-edge:{rgba(fg, .09)} !important;\n"
            f"  --ct-frost-glow:{rgba(accent, .28)} !important;\n"
            "}\n")


# Solid (not see-through) frost on the sidebar and the chat bar.
FROST_RULES = """
.dframe-root .dframe-sidebar{
  --df-web-sidebar-bg-image:var(--ct-frost) !important;
  box-shadow:inset -1px 0 0 var(--ct-frost-edge) !important;
}
.shadow-composer{
  background-image:var(--ct-frost) !important;
  --tw-shadow:inset 0 1px 0 var(--ct-frost-edge),0 .25rem 1.25rem rgba(0,0,0,.12),
    inset 0 0 0 var(--cds-ring-inner) var(--cds-composer-ring,var(--cds-ring-color)),
    0 0 0 var(--cds-ring-outer) var(--cds-composer-ring,var(--cds-ring-color)) !important;
  transition:box-shadow .25s ease;
}
.shadow-composer:focus-within,.group\\/box:focus-within .shadow-composer,
.focus-within\\:shadow-composer-focus:focus-within{
  --tw-shadow:inset 0 1px 0 var(--ct-frost-edge),0 0 0 1px var(--ct-frost-glow),
    0 0 1.5rem var(--ct-frost-glow),0 .25rem 1.25rem rgba(0,0,0,.16) !important;
}
"""

# Code panes (code view, terminal) take their ground from the chosen code
# theme. The theme's forced surfaces would override that, so this comes last
# in both sheets and hands those surfaces back to the code theme.
CODE_GROUND = """
[data-code-theme-ground],[data-code-theme-ground].cds-root,[data-code-theme-ground] .cds-root:not([data-cds-portal]){
  --cds-surface-1:var(--code-theme-bg) !important;
  --cds-surface-2:var(--code-theme-bg) !important;
  --cds-surface-3:var(--code-theme-bg) !important;
  --cds-page-bg:var(--code-theme-bg) !important;
  --cds-surface-popover:var(--code-theme-raised-bg) !important;
}
"""


def nord_rules(scope, code, bg):
    sel = lambda hexval: ",".join(f"{sc} [style*='{hexval}' i]" for sc in scope)
    rules = [f"{sel(n)}{{color:{e} !important;--shiki-dark:{e} !important}}" for n, e in code.items()]
    rules.append(f"{sel(NORD_BG)}{{background-color:{bg} !important;--shiki-dark-bg:{bg} !important}}")
    rules.append(",".join(f"{sc} [data-code-theme-ground],{sc}[data-code-theme-ground]" for sc in scope)
                 + f"{{--code-theme-bg:{bg} !important}}")
    return "\n".join(rules) + "\n"


def dark_only(rules, code, bg, host=False):
    """Code colours apply in dark mode: as set, or as the system's."""
    wrap = (lambda m: f":host-context([data-mode={m}])") if host else (lambda m: f"[data-mode={m}]")
    return (nord_rules([wrap("dark")], code, bg)
            + "@media (prefers-color-scheme: dark){\n" + nord_rules([wrap("system")], code, bg) + "}\n")


def theme_css(t, d, l, dark, light, code):
    dp, lp = t["dark"], t["light"]
    out = [f"/* {t['name']} for Claude Desktop. Generated by claude-desktop-themes. */\n"]
    out.append(block("html.cds-root,:root,[data-mode=light]", light, lp["orange"]))
    out.append(block("html[data-mode=dark],[data-mode=dark]", dark, dp["orange"]))
    out.append("@media (prefers-color-scheme: dark){\n"
               + block(":root:not([data-mode=light]),[data-mode=system]", dark, dp["orange"]) + "}\n")
    ds, ls = semantic_tokens(d, d[50], True), semantic_tokens(l, l[900], False)
    out.append(semantic(".cds-root", ls))
    out.append(semantic("[data-mode=dark] .cds-root,.cds-root[data-mode=dark]", ds))
    out.append("@media (prefers-color-scheme: dark){\n"
               + semantic("[data-mode=system] .cds-root,.cds-root[data-mode=system]", ds) + "}\n")
    out.append(semantic("[data-mode=dark] .cds-root[data-mode=light],[data-mode=system] .cds-root[data-mode=light]", ls))
    out.append(frost_vars(":root,.cds-root", l[900], lp["aqua"], lp["green"], .07))
    out.append(frost_vars("[data-mode=dark],[data-mode=dark] .cds-root", d[50], dp["aqua"], dp["green"], .085))
    out.append("@media (prefers-color-scheme: dark){\n"
               + frost_vars("[data-mode=system],[data-mode=system] .cds-root", d[50], dp["aqua"], dp["green"], .085) + "}\n")
    out.append(FROST_RULES)
    # Text selection in the theme's green.
    out.append("::selection{background:color-mix(in srgb,var(--cds-green-400) 30%,transparent)}\n")
    out.append(CODE_GROUND)
    out.append(dark_only(None, code, dp["bg0"]))
    return "".join(out)


# Glass: only in the main window, which is transparent so the desktop (and a
# compositor blur) shows behind it. Surfaces become partly see-through;
# popovers stay nearly solid and blur the app beneath them.
GLASS_ALPHA = {"surface-0": .42, "surface-1": .5, "surface-sidebar": .38,
               "surface-2": .72, "surface-3": .72, "surface-popover": .88}


def glass_block(selector, tokens, surface0):
    base = {"surface-0": surface0, **tokens}
    body = ";\n  ".join(f"--cds-{k}:{rgba(base[k], a)} !important" for k, a in GLASS_ALPHA.items())
    return (f"{selector}{{\n  {body};\n"
            "  --df-web-sidebar-bg:var(--cds-surface-sidebar) !important;\n"
            "  --df-sidebar-bg:var(--cds-surface-sidebar) !important;\n}\n")


def glass_gradients(selector, panel, sidebar):
    """A diagonal wash on the chat panel and a milky fade on the sidebar."""
    return (f"{selector}{{\n"
            f"  --ct-glass-panel:linear-gradient(135deg,{','.join(panel)}) !important;\n"
            f"  --ct-glass-sidebar:linear-gradient(180deg,{','.join(sidebar)}) !important;\n"
            "}\n")


# The glass window's own minimise/maximise/close buttons and theme picker
# (main.js adds them), with room kept for them at the right of the title bar.
WINDOW_CONTROLS = """
.dframe-root{--df-traffic-light-spacer-end:148px !important}
/* The startup page under the main view keeps its loading skeleton; through
   the glass it shows as faint rectangles. Hidden, but kept in place. */
html[data-boot-placeholder-frame] body>*{opacity:0 !important}
"""


def glass_css(t, d, l):
    dp, lp = t["dark"], t["light"]
    ds, ls = semantic_tokens(d, d[50], True), semantic_tokens(l, l[900], False)
    pane = rgba(d[850], GLASS_ALPHA["surface-1"])
    dark_glass = (
        [rgba(d[850], .1) + " 0%", rgba(dp["bg_blue"], .2) + " 55%", rgba(dp["bg_green"], .32) + " 100%"],
        [rgba(d[50], .11) + " 0%", rgba(dp["aqua"], .09) + " 60%", rgba(dp["blue"], .07) + " 100%"],
    )
    light_glass = (
        [rgba(l[10], .1) + " 0%", rgba(lp["bg_blue"], .3) + " 55%", rgba(lp["bg_green"], .4) + " 100%"],
        [rgba("#ffffff", .3) + " 0%", rgba(lp["bg_aqua"], .25) + " 60%", rgba(lp["bg_blue"], .2) + " 100%"],
    )
    return "".join([
        f"/* {t['name']} glass for Claude Desktop's main window. Generated by claude-desktop-themes. */\n",
        "html,body{background:transparent !important}\n",
        glass_block(".cds-root", ls, l[20]),
        glass_block("[data-mode=dark] .cds-root,.cds-root[data-mode=dark]", ds, d[900]),
        "@media (prefers-color-scheme: dark){\n"
        + glass_block("[data-mode=system] .cds-root,.cds-root[data-mode=system]", ds, d[900]) + "}\n",
        # The app stacks the same surface several layers deep, which adds up to
        # nearly solid. One tinted layer per area: the content panel and the
        # sidebar; everything between them and the window is clear.
        ".dframe-root,div.grid.w-full:has(> .dframe-content),div.grid.w-full:has(.dframe-sidebar),"
        ".dframe-content .tiles-shell,.dframe-sidebar .dframe-sidebar-body,.dframe-sidebar .dframe-nav-scroll"
        "{background-color:transparent !important}\n",
        glass_gradients(".cds-root", *light_glass),
        glass_gradients("[data-mode=dark] .cds-root,.cds-root[data-mode=dark]", *dark_glass),
        "@media (prefers-color-scheme: dark){\n"
        + glass_gradients("[data-mode=system] .cds-root,.cds-root[data-mode=system]", *dark_glass) + "}\n",
        "main.dframe-content{background-image:var(--ct-glass-panel) !important}\n",
        ".dframe-root .dframe-sidebar{--df-web-sidebar-bg-image:var(--ct-glass-sidebar),var(--ct-frost) !important}\n",
        WINDOW_CONTROLS,
        "[role=menu],[role=listbox],[role=dialog],[data-radix-popper-content-wrapper]>*{\n"
        "  backdrop-filter:blur(20px) saturate(1.3);\n}\n",
        CODE_GROUND,
        ".xterm,.xterm .xterm-viewport,.xterm .xterm-screen,.xterm .xterm-scrollable-element"
        "{background-color:transparent !important}\n",
        # Panes that carry Nord's background inline (the terminal's) are clear
        # here, so the glass shows; the dark-mode code rule would make them solid.
        f"[data-mode] [style*='{NORD_BG}' i],[data-mode][style*='{NORD_BG}' i]{{background-color:transparent !important;"
        f"--code-theme-bg:{pane} !important}}\n",
        # Code panes and the terminal are glass too.
        "[data-mode=dark] [data-code-theme-ground],[data-mode=dark][data-code-theme-ground]"
        f"{{--code-theme-bg:{pane} !important}}\n",
        "@media (prefers-color-scheme: dark){[data-mode=system] [data-code-theme-ground],"
        f"[data-mode=system][data-code-theme-ground]{{--code-theme-bg:{pane} !important}}}}\n",
    ])


# The theme's own controls (window buttons, theme picker), drawn by main.js
# in every theme; this sheet goes in with each.
CONTROLS_CSS = """
#ct-wc{position:fixed;top:6px;right:14px;z-index:2147483647;display:flex;gap:6px;-webkit-app-region:no-drag}
/* Without glass the app draws its own window buttons; the picker sits left of them. */
#ct-wc.ct-solo{right:calc(100vw - env(titlebar-area-x, 0px) - env(titlebar-area-width, 100vw) + 14px)}
#ct-wc button{width:28px;height:28px;display:grid;place-items:center;border:0;border-radius:999px;cursor:default;
  color:var(--cds-text-secondary);background:var(--cds-fill-ghost-hover);transition:background .15s,color .15s}
#ct-wc button:hover,#ct-wc button[aria-expanded=true]{color:var(--cds-text-primary);background:var(--cds-fill-secondary-hover)}
#ct-wc .ct-wc-close:hover{color:var(--ct-on-danger);background:var(--ct-danger)}
#ct-menu{position:fixed;top:40px;right:14px;z-index:2147483647;min-width:180px;padding:4px;border-radius:10px;
  background:var(--cds-surface-popover);color:var(--cds-text-primary);box-shadow:0 8px 24px #0000004d;
  border:1px solid var(--cds-border);font:13px var(--cds-font-sans,sans-serif);-webkit-app-region:no-drag}
#ct-menu[hidden]{display:none}
#ct-menu button{display:flex;align-items:center;gap:8px;width:100%;padding:6px 10px;border:0;border-radius:6px;
  background:none;color:inherit;font:inherit;text-align:left;cursor:default}
#ct-menu button:hover{background:var(--cds-fill-ghost-hover)}
#ct-menu button[aria-checked=true]::after{content:"\\2713";margin-left:auto;color:var(--cds-text-accent)}
#ct-menu .ct-swatch{width:12px;height:12px;border-radius:999px;box-shadow:inset 0 0 0 1px #0003}
"""


def controls_vars(t):
    dark = f"{{--ct-danger:{t['dark']['red']};--ct-on-danger:{t['dark']['bg0']}}}"
    return (f":root,.cds-root{{--ct-danger:{t['light']['red']};--ct-on-danger:{t['light']['bg_raised']}}}\n"
            f"html[data-mode=dark],[data-mode=dark] .cds-root{dark}\n"
            f"@media (prefers-color-scheme: dark){{html[data-mode=system],[data-mode=system] .cds-root{dark}}}\n")


def build(t):
    d = ramp_from_anchors({DARK_ROLES[r]: t["dark"][r] for r in DARK_ROLES})
    l = ramp_from_anchors({LIGHT_ROLES[r]: t["light"][r] for r in LIGHT_ROLES})
    dark, light = {"gray": d}, {"gray": l}
    for hue, accent in HUES.items():
        dark[hue] = dark_hue_ramp(t["dark"][accent], tint(t["dark"], hue), d, l)
        light[hue] = light_hue_ramp(t["light"][accent], tint(t["light"], hue), d, l)
    code = {n: t["dark"][r] for n, r in NORD_CODE.items()}
    header = f"/* {t['name']} code colours for Claude Desktop. Generated by claude-desktop-themes. */\n"
    return {
        "theme.css": theme_css(t, d, l, dark, light, code) + controls_vars(t) + CONTROLS_CSS,
        "glass.css": glass_css(t, d, l),
        "code.css": header + dark_only(None, code, t["dark"]["bg0"], host=True),
        "terminal.json": json.dumps({n: t["dark"][r] for n, r in NORD_TERMINAL.items()}, indent=2) + "\n",
        "meta.json": json.dumps({"name": t["name"], "swatch": [t["dark"]["bg0"], t["dark"]["green"]]}) + "\n",
    }


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    theme = load(sys.argv[1])
    os.makedirs(sys.argv[2], exist_ok=True)
    for name, text in build(theme).items():
        with open(os.path.join(sys.argv[2], name), "w") as f:
            f.write(text)


if __name__ == "__main__":
    main()
