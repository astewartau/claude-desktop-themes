"""Generate the theme's stylesheets for Claude Desktop.

The app's UI takes most colours from one palette: --cds-<hue>-<step> hex
ramps (steps 0 = lightest .. 900 = darkest) plus --cds-hsl-* triplets for
older components. Dark mode reads the dark end of the gray ramp for
surfaces and the light end for text; light mode the reverse. Every ramp is
defined twice (Everforest Dark and Everforest Light), anchored at the steps
each mode reads and interpolated in OKLab between them. A few surface and
text colours the app sets directly are overridden as well.

  everforest.css         the theme, in every app page
  everforest-glass.css   translucent surfaces for the transparent main window
  everforest-shadow.css  code-block colours, inside the code components' shadow roots

Usage: python3 gen.py   (writes all three next to this script)
"""
import math
import os

STEPS = [0, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100, 150, 200, 250, 300, 350,
         400, 450, 500, 550, 600, 650, 700, 750, 800, 810, 820, 830, 840, 850,
         860, 870, 880, 890, 900]

# Everforest (medium contrast), https://github.com/sainnhe/everforest
DARK_GRAY = {   # dark mode: 900 = deepest surface, 0 = brightest text
    900: "#232a2e", 850: "#2d353b", 830: "#343f44", 800: "#3d484d",
    750: "#475258", 700: "#4f585e", 650: "#56635f", 600: "#7a8478",
    500: "#859289", 400: "#9da9a0", 200: "#bfb69c", 50: "#d3c6aa",
    0: "#e5dcc5",
}
LIGHT_GRAY = {  # light mode: 0 = lightest surface, 900 = text
    0: "#fffbef", 10: "#fdf6e3", 20: "#f4f0d9", 50: "#efebd4",
    100: "#e6e2cc", 200: "#e0dcc7", 300: "#bdc3af", 400: "#939f91",
    600: "#829181", 750: "#708089", 900: "#5c6a72",
}
# app hue -> Everforest (dark accent, dark bg tint, light accent, light bg tint)
ACCENTS = {
    "red": ("#e67e80", "#514045", "#f85552", "#fde3da"),
    "orange": ("#e69875", "#4f4740", "#f57d26", "#fbe6d2"),
    "yellow": ("#dbbc7f", "#4d4c43", "#dfa000", "#faedcd"),
    "green": ("#a7c080", "#425047", "#8da101", "#f0f1d2"),
    "aqua": ("#83c092", "#3c5049", "#35a77c", "#e6f0de"),
    "blue": ("#7fbbb3", "#3a515d", "#3a94c5", "#e9f0e9"),
    "violet": ("#d699b6", "#4a444e", "#df69ba", "#f6e4e6"),
    "magenta": ("#d699b6", "#543a48", "#df69ba", "#fbe3e6"),
}
BRAND = ("#e69875", "#f57d26")  # the app's clay orange -> Everforest orange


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


def dark_hue_ramp(accent, tint):
    """Dark mode reads 300-400 as text, 450 as a fill, 700 as a border, 800 as a chip."""
    return ramp_from_anchors({
        0: mix(accent, LIGHT_GRAY[0], 0.85), 150: mix(accent, LIGHT_GRAY[0], 0.4),
        300: accent, 400: accent, 450: mix(accent, "#000000", 0.3), 600: mix(accent, tint, 0.6),
        700: mix(tint, accent, 0.3), 800: tint, 850: mix(tint, DARK_GRAY[850], 0.5),
        900: DARK_GRAY[900],
    })


def light_hue_ramp(accent, tint):
    """Light mode reads 100 as a chip, 250 as a border, 450 as a fill, 600 as text."""
    return ramp_from_anchors({
        0: LIGHT_GRAY[0], 100: tint, 250: mix(accent, tint, 0.55), 450: accent,
        600: mix(accent, "#000000", 0.2), 800: mix(accent, DARK_GRAY[850], 0.6),
        900: DARK_GRAY[850],
    })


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


def block(selector, ramps, brand, extra=""):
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
    return f"{selector}{{\n  " + " !important;\n  ".join(lines) + " !important;" + extra + "\n}\n"


# The live site sets these on every .cds-root element directly instead of
# from the palette (its "unthemed" default), so they are overridden there.
FG_D, FG_L = DARK_GRAY[50], LIGHT_GRAY[900]
DARK_SEMANTIC = {
    "surface-1": DARK_GRAY[850], "surface-sidebar": DARK_GRAY[900],
    "surface-2": DARK_GRAY[830], "surface-3": DARK_GRAY[830],
    "surface-popover": DARK_GRAY[800], "on-primary": DARK_GRAY[850],
    "fill-primary": FG_D, "fill-primary-hover": DARK_GRAY[0],
    "wash-ink": FG_D, "border": FG_D + "14",
    "text-primary": FG_D, "text-secondary": DARK_GRAY[400],
    "text-muted": DARK_GRAY[400], "text-placeholder": DARK_GRAY[500],
    "text-button-disabled": FG_D + "66", "text-button-icon-disabled": FG_D + "66",
    "fill-secondary": FG_D + "26", "fill-secondary-hover": FG_D + "37",
    "fill-ghost-hover": FG_D + "13", "fill-ghost-hover--mix": FG_D + " 7.5%",
    "fill-ghost-selected": FG_D + "26", "fill-ghost-selected--mix": FG_D + " 15%",
    "fill-disabled": FG_D + "0d", "bg-neutral-hover": FG_D + "13",
    "fill-dot": "var(--cds-blue-300)",
}
LIGHT_SEMANTIC = {
    "surface-1": LIGHT_GRAY[10], "surface-sidebar": LIGHT_GRAY[20],
    "surface-2": LIGHT_GRAY[0], "surface-3": LIGHT_GRAY[0],
    "surface-popover": LIGHT_GRAY[0], "on-primary": LIGHT_GRAY[0],
    "fill-primary": FG_L, "fill-primary-hover": LIGHT_GRAY[750],
    "wash-ink": FG_L, "border": FG_L + "24",
    "text-primary": FG_L, "text-secondary": LIGHT_GRAY[600],
    "text-muted": LIGHT_GRAY[600], "text-placeholder": LIGHT_GRAY[400],
    "text-button-disabled": FG_L + "77", "text-button-icon-disabled": FG_L + "66",
    "fill-secondary": FG_L + "0d", "fill-secondary-hover": FG_L + "13",
    "fill-ghost-hover": FG_L + "0d", "fill-ghost-hover--mix": FG_L + " 5%",
    "fill-ghost-selected": FG_L + "1a", "fill-ghost-selected--mix": FG_L + " 10%",
    "fill-disabled": FG_L + "06", "bg-neutral-hover": FG_L + "13",
    "fill-dot": "var(--cds-blue-450)",
}


def semantic(selector, tokens):
    body = ";\n  ".join(f"--cds-{k}:{v} !important" for k, v in tokens.items())
    return f"{selector}{{\n  {body};\n}}\n"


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


def frost_vars(selector, fg, ice, accent, grain_alpha):
    """Frost layers for one mode, as variables the rules below use."""
    return (f"{selector}{{\n"
            f"  --ef-frost:radial-gradient(120% 55% at 0% 0%,{rgba(ice, .13)},transparent 62%),"
            f"radial-gradient(90% 40% at 100% 100%,{rgba(ice, .06)},transparent 70%),"
            f"linear-gradient(180deg,{rgba(fg, .045)},transparent 35%),{grain(fg, grain_alpha)} !important;\n"
            f"  --ef-frost-edge:{rgba(fg, .09)} !important;\n"
            f"  --ef-frost-glow:{rgba(accent, .28)} !important;\n"
            "}\n")


# Solid (not see-through) frost on the sidebar and the chat bar.
FROST_RULES = """
.dframe-root .dframe-sidebar{
  --df-web-sidebar-bg-image:var(--ef-frost) !important;
  box-shadow:inset -1px 0 0 var(--ef-frost-edge) !important;
}
.shadow-composer{
  background-image:var(--ef-frost) !important;
  --tw-shadow:inset 0 1px 0 var(--ef-frost-edge),0 .25rem 1.25rem rgba(0,0,0,.12),
    inset 0 0 0 var(--cds-ring-inner) var(--cds-composer-ring,var(--cds-ring-color)),
    0 0 0 var(--cds-ring-outer) var(--cds-composer-ring,var(--cds-ring-color)) !important;
  transition:box-shadow .25s ease;
}
.shadow-composer:focus-within,.group\\/box:focus-within .shadow-composer,
.focus-within\\:shadow-composer-focus:focus-within{
  --tw-shadow:inset 0 1px 0 var(--ef-frost-edge),0 0 0 1px var(--ef-frost-glow),
    0 0 1.5rem var(--ef-frost-glow),0 .25rem 1.25rem rgba(0,0,0,.16) !important;
}
"""


# Glass: only in the main window, which is transparent so KWin can blur the
# desktop behind it. Surfaces become partly see-through; popovers stay
# nearly solid and blur the app beneath them.
GLASS_ALPHA = {"surface-0": .42, "surface-1": .5, "surface-sidebar": .38,
               "surface-2": .72, "surface-3": .72, "surface-popover": .88}


def glass_gradients(selector, panel, sidebar):
    """A diagonal wash on the chat panel and a milky fade on the sidebar."""
    return (f"{selector}{{\n"
            f"  --ef-glass-panel:linear-gradient(135deg,{','.join(panel)}) !important;\n"
            f"  --ef-glass-sidebar:linear-gradient(180deg,{','.join(sidebar)}) !important;\n"
            "}\n")


DARK_GLASS = (
    [rgba(DARK_GRAY[850], .1) + " 0%", rgba("#3a515d", .2) + " 55%", rgba("#425047", .32) + " 100%"],
    [rgba(DARK_GRAY[50], .11) + " 0%", rgba("#83c092", .09) + " 60%", rgba("#7fbbb3", .07) + " 100%"],
)
LIGHT_GLASS = (
    [rgba(LIGHT_GRAY[10], .1) + " 0%", rgba("#e9f0e9", .3) + " 55%", rgba("#f0f1d2", .4) + " 100%"],
    [rgba("#ffffff", .3) + " 0%", rgba("#e6f0de", .25) + " 60%", rgba("#e9f0e9", .2) + " 100%"],
)


def glass_block(selector, grays, semantic):
    base = {"surface-0": grays[900] if grays is DARK_GRAY else grays[20], **semantic}
    body = ";\n  ".join(f"--cds-{k}:{rgba(base[k], a)} !important" for k, a in GLASS_ALPHA.items())
    return (f"{selector}{{\n  {body};\n"
            "  --df-web-sidebar-bg:var(--cds-surface-sidebar) !important;\n"
            "  --df-sidebar-bg:var(--cds-surface-sidebar) !important;\n}\n")


# The glass window's own minimise/maximise/close buttons (everforest-main.js
# adds them), with room kept for them at the right of the title bar.
WINDOW_CONTROLS = """
.dframe-root{--df-traffic-light-spacer-end:112px !important}
/* The startup page under the main view keeps its loading skeleton; through
   the glass it shows as faint rectangles. Hidden, but kept in place. */
html[data-boot-placeholder-frame] body>*{opacity:0 !important}
#ef-wc{position:fixed;top:6px;right:14px;z-index:2147483647;display:flex;gap:6px;-webkit-app-region:no-drag}
#ef-wc button{width:28px;height:28px;display:grid;place-items:center;border:0;border-radius:999px;cursor:default;
  color:var(--cds-text-secondary);background:var(--cds-fill-ghost-hover);transition:background .15s,color .15s}
#ef-wc button:hover{color:var(--cds-text-primary);background:var(--cds-fill-secondary-hover)}
#ef-wc .ef-wc-close:hover{color:#2d353b;background:#e67e80}
"""


# Code blocks: the app syncs its code theme from the account and only offers
# a fixed list without Everforest. With the Nord code theme selected, code is
# drawn with Nord's colours inline, which are mapped to Everforest's by role.
# Dark mode only. The terminal draws on a canvas: everforest-main.js maps its
# colours.
NORD_TO_EVERFOREST = {
    "81a1c1": "#e67e80",  # keywords, operators -> red
    "88c0d0": "#a7c080",  # functions -> green
    "8fbcbb": "#dbbc7f",  # types, classes -> yellow
    "a3be8c": "#83c092",  # strings -> aqua
    "b48ead": "#d699b6",  # numbers, constants -> purple
    "616e88": "#859289",  # comments -> grey
    "d08770": "#e69875",  # annotations -> orange
    "ebcb8b": "#dbbc7f",  # escapes, regexps -> yellow
    "bf616a": "#e67e80",  # errors, deletions -> red
    "5e81ac": "#7fbbb3",  # blue -> blue
    "d8dee9": "#d3c6aa",  # plain text -> foreground
    "e5e9f0": "#d3c6aa",
    "eceff4": "#d3c6aa",  # punctuation -> foreground
    "4c566a": "#7a8478",  # dim -> grey
}
NORD_BG = ("2e3440", "#2d353b")


def nord_rules(scope):
    sel = lambda hexval: ",".join(f"{sc} [style*='{hexval}' i]" for sc in scope)
    rules = [f"{sel(n)}{{color:{e} !important;--shiki-dark:{e} !important}}"
             for n, e in NORD_TO_EVERFOREST.items()]
    rules.append(f"{sel(NORD_BG[0])}{{background-color:{NORD_BG[1]} !important;--shiki-dark-bg:{NORD_BG[1]} !important}}")
    rules.append(",".join(f"{sc} [data-code-theme-ground],{sc}[data-code-theme-ground]" for sc in scope)
                 + f"{{--code-theme-bg:{NORD_BG[1]} !important}}")
    return "\n".join(rules) + "\n"


# The same rules for inside the code components' shadow roots, which page CSS
# doesn't reach; everforest-main.js adds this sheet to each one.
SHADOW_NORD_CSS = ("/* Everforest code colours for Claude Desktop. Generated by gen.py; edit that, not this. */\n"
                   + nord_rules([":host-context([data-mode=dark])"])
                   + "@media (prefers-color-scheme: dark){\n" + nord_rules([":host-context([data-mode=system])"]) + "}\n")

NORD_CSS = (nord_rules(["[data-mode=dark]"])
            + "@media (prefers-color-scheme: dark){\n" + nord_rules(["[data-mode=system]"]) + "}\n")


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


def glass_css():
    return "".join([
        "/* Everforest glass for Claude Desktop's main window. Generated by gen.py; edit that, not this. */\n",
        "html,body{background:transparent !important}\n",
        glass_block(".cds-root", LIGHT_GRAY, LIGHT_SEMANTIC),
        glass_block("[data-mode=dark] .cds-root,.cds-root[data-mode=dark]", DARK_GRAY, DARK_SEMANTIC),
        "@media (prefers-color-scheme: dark){\n"
        + glass_block("[data-mode=system] .cds-root,.cds-root[data-mode=system]", DARK_GRAY, DARK_SEMANTIC) + "}\n",
        # The app stacks the same surface several layers deep, which adds up to
        # nearly solid. One tinted layer per area: the content panel and the
        # sidebar; everything between them and the window is clear.
        ".dframe-root,div.grid.w-full:has(> .dframe-content),div.grid.w-full:has(.dframe-sidebar),"
        ".dframe-content .tiles-shell,.dframe-sidebar .dframe-sidebar-body,.dframe-sidebar .dframe-nav-scroll"
        "{background-color:transparent !important}\n",
        glass_gradients(".cds-root", *LIGHT_GLASS),
        glass_gradients("[data-mode=dark] .cds-root,.cds-root[data-mode=dark]", *DARK_GLASS),
        "@media (prefers-color-scheme: dark){\n"
        + glass_gradients("[data-mode=system] .cds-root,.cds-root[data-mode=system]", *DARK_GLASS) + "}\n",
        "main.dframe-content{background-image:var(--ef-glass-panel) !important}\n",
        ".dframe-root .dframe-sidebar{--df-web-sidebar-bg-image:var(--ef-glass-sidebar),var(--ef-frost) !important}\n",
        WINDOW_CONTROLS,
        "[role=menu],[role=listbox],[role=dialog],[data-radix-popper-content-wrapper]>*{\n"
        "  backdrop-filter:blur(20px) saturate(1.3);\n}\n",
        CODE_GROUND,
        ".xterm,.xterm .xterm-viewport,.xterm .xterm-screen,.xterm .xterm-scrollable-element"
        "{background-color:transparent !important}\n",
        # Panes that carry Nord's background inline (the terminal's) are clear
        # here, so the glass shows; the dark-mode Nord rule would make them solid.
        "[data-mode] [style*='2e3440' i],[data-mode][style*='2e3440' i]{background-color:transparent !important;"
        f"--code-theme-bg:{rgba(DARK_GRAY[850], GLASS_ALPHA['surface-1'])} !important}}\n",
        # Code panes and the terminal are glass too.
        "[data-mode=dark] [data-code-theme-ground],[data-mode=dark][data-code-theme-ground]"
        f"{{--code-theme-bg:{rgba(DARK_GRAY[850], GLASS_ALPHA['surface-1'])} !important}}\n",
        "@media (prefers-color-scheme: dark){[data-mode=system] [data-code-theme-ground],"
        f"[data-mode=system][data-code-theme-ground]{{--code-theme-bg:{rgba(DARK_GRAY[850], GLASS_ALPHA['surface-1'])} !important}}}}\n",
    ])


def theme_css():
    dark = {"gray": ramp_from_anchors(DARK_GRAY)}
    light = {"gray": ramp_from_anchors(LIGHT_GRAY)}
    for hue, (acc_d, tint_d, acc_l, tint_l) in ACCENTS.items():
        dark[hue] = dark_hue_ramp(acc_d, tint_d)
        light[hue] = light_hue_ramp(acc_l, tint_l)

    dark_sel = "html[data-mode=dark],[data-mode=dark]"
    light_sel = "html.cds-root,:root,[data-mode=light]"
    out = ["/* Everforest for Claude Desktop. Generated by gen.py; edit that, not this. */\n"]
    out.append(block(light_sel, light, BRAND[1]))
    out.append(block(dark_sel, dark, BRAND[0]))
    out.append("@media (prefers-color-scheme: dark){\n"
               + block(":root:not([data-mode=light]),[data-mode=system]", dark, BRAND[0]) + "}\n")
    out.append(semantic(".cds-root", LIGHT_SEMANTIC))
    out.append(semantic("[data-mode=dark] .cds-root,.cds-root[data-mode=dark]", DARK_SEMANTIC))
    out.append("@media (prefers-color-scheme: dark){\n" + semantic(
        "[data-mode=system] .cds-root,.cds-root[data-mode=system]",
        DARK_SEMANTIC) + "}\n")
    out.append(semantic("[data-mode=dark] .cds-root[data-mode=light],[data-mode=system] .cds-root[data-mode=light]",
                        LIGHT_SEMANTIC))
    out.append(frost_vars(":root,.cds-root", FG_L, "#35a77c", "#8da101", .07))
    out.append(frost_vars("[data-mode=dark],[data-mode=dark] .cds-root", FG_D, "#83c092", "#a7c080", .085))
    out.append("@media (prefers-color-scheme: dark){\n"
               + frost_vars("[data-mode=system],[data-mode=system] .cds-root", FG_D, "#83c092", "#a7c080", .085) + "}\n")
    out.append(FROST_RULES)
    # Text selection in Everforest's own style.
    out.append("::selection{background:color-mix(in srgb,var(--cds-green-400) 30%,transparent)}\n")
    out.append(CODE_GROUND)
    out.append(NORD_CSS)
    return "".join(out)


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    for name, css in [("everforest.css", theme_css()), ("everforest-glass.css", glass_css()),
                      ("everforest-shadow.css", SHADOW_NORD_CSS)]:
        with open(os.path.join(here, name), "w") as f:
            f.write(css)


if __name__ == "__main__":
    main()
