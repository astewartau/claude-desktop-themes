// Inserts everforest.css into Claude Desktop's own pages: claude.ai and the
// app's local windows, in every frame, never sites in the browser pane.
// Makes the main window transparent and adds everforest-glass.css to it, so
// KWin can blur the desktop behind it. Errors go to
// ~/.config/Claude/logs/everforest.log.
const electron = require("electron");
const Module = require("module");
const fs = require("fs");
const os = require("os");
const path = require("path");

const { app } = electron;
const CSS = path.join(__dirname, "everforest.css");
const GLASS_CSS = path.join(__dirname, "everforest-glass.css");
const SHADOW_CSS = path.join(__dirname, "everforest-shadow.css");
const LOG = path.join(os.homedir(), ".config/Claude/logs/everforest.log");

function log(msg) {
  try {
    fs.appendFileSync(LOG, `${new Date().toISOString()} ${msg}\n`);
  } catch {}
}

function isAppPage(url) {
  try {
    const u = new URL(url);
    return u.hostname === "claude.ai" || u.protocol === "file:";
  } catch {
    return false;
  }
}

function readCss(file = CSS) {
  try {
    return fs.readFileSync(file, "utf8");
  } catch (err) {
    log(`cannot read ${file}: ${err.message}`);
    return null;
  }
}

// The main window is the one whose preload is mainWindow.js. It is created
// transparent, and keeps a transparent background whatever the app sets
// later. Glass is off when everforest-glass.css is missing.
const glassWindows = new Set();

class GlassBrowserWindow extends electron.BrowserWindow {
  constructor(options = {}) {
    const preload = options.webPreferences?.preload || "";
    const glass = preload.endsWith("mainWindow.js") && fs.existsSync(GLASS_CSS);
    if (glass) options = { ...options, transparent: true, backgroundColor: "#00000000" };
    super(options);
    if (!glass) return;
    glassWindows.add(this);
    this.once("closed", () => glassWindows.delete(this));
    const setBackgroundColor = this.setBackgroundColor.bind(this);
    this.setBackgroundColor = () => setBackgroundColor("#00000000");
  }
}

// The app's code gets electron through require, so it is handed a view of
// the module with BrowserWindow swapped for the glass one.
// It wraps an empty object, so no property of the real module constrains it.
const pick = (prop) => (prop === "BrowserWindow" ? GlassBrowserWindow : electron[prop]);
const electronView = new Proxy({}, {
  get: (_t, prop) => pick(prop),
  has: (_t, prop) => prop in electron,
  ownKeys: () => Reflect.ownKeys(electron),
  getOwnPropertyDescriptor: (_t, prop) =>
    prop in electron ? { configurable: true, enumerable: true, get: () => pick(prop) } : undefined,
});
const load = Module._load;
Module._load = function (request, ...rest) {
  return request === "electron" ? electronView : load.call(this, request, ...rest);
};

function glassWindowOf(contents) {
  for (const win of glassWindows) {
    if (win.isDestroyed()) continue;
    if (win.webContents === contents) return win;
    if (win.contentView.children.some((v) => v.webContents === contents)) return win;
  }
  return null;
}

const inGlassWindow = (contents) => glassWindowOf(contents) !== null;

// A transparent window gets no title-bar overlay, so the glass window draws
// its own minimise/maximise/close buttons. A click logs a fixed message,
// which the main process turns into the action on that window.
const WC_MESSAGE = "__everforest_window_control__:";
const ICONS = {
  minimize: "<path d='M3 8h10'/>",
  maximize: "<rect x='3.5' y='3.5' width='9' height='9' rx='1.5'/>",
  close: "<path d='M4 4l8 8M12 4l-8 8'/>",
};
const WC_JS = `(() => {
  const add = () => {
    if (document.getElementById("ef-wc") || !document.body) return;
    const bar = document.createElement("div");
    bar.id = "ef-wc";
    for (const [action, icon] of ${JSON.stringify(Object.entries(ICONS))}) {
      const b = document.createElement("button");
      b.className = "ef-wc-" + action;
      b.setAttribute("aria-label", action);
      b.innerHTML = "<svg viewBox='0 0 16 16' width='14' height='14' fill='none' stroke='currentColor' stroke-width='1.4' stroke-linecap='round'>" + icon + "</svg>";
      b.addEventListener("click", () => console.log(${JSON.stringify(WC_MESSAGE)} + action));
      bar.appendChild(b);
    }
    document.body.appendChild(bar);
  };
  add();
  new MutationObserver(add).observe(document.documentElement, { childList: true, subtree: true });
})()`;

const controlled = new WeakSet();

function addWindowControls(contents) {
  if (new URL(contents.getURL()).hostname !== "claude.ai") return;
  contents.executeJavaScript(WC_JS).catch((err) => log(`window controls failed: ${err && err.message}`));
  if (controlled.has(contents)) return;
  controlled.add(contents);
  contents.on("console-message", (event, ...rest) => {
    const message = event.message ?? rest[1];
    if (typeof message !== "string" || !message.startsWith(WC_MESSAGE)) return;
    const win = glassWindowOf(contents);
    if (!win) return;
    const action = message.slice(WC_MESSAGE.length);
    if (action === "minimize") win.minimize();
    else if (action === "maximize") win.isMaximized() ? win.unmaximize() : win.maximize();
    else if (action === "close") win.close();
  });
}

// insertCSS reaches only the top frame, so frames get a <style> instead.
const FRAME_JS = (css) => `(() => {
  const id = "everforest-theme";
  const put = () => {
    if (document.getElementById(id)) return;
    const s = document.createElement("style");
    s.id = id;
    s.textContent = ${JSON.stringify(css)};
    (document.head || document.documentElement).appendChild(s);
  };
  put();
  new MutationObserver(put).observe(document.documentElement, { childList: true, subtree: true });
})()`;

function theme(contents, framesOnly) {
  const url = contents.getURL();
  if (!isAppPage(url)) return;
  let css = readCss();
  if (!css) return;
  // Glass goes after the theme in one sheet, so it wins where both set a value.
  const glass = !framesOnly && inGlassWindow(contents) ? readCss(GLASS_CSS) : null;
  if (glass) {
    css = css + "\n" + glass;
    addWindowControls(contents);
  }
  if (!framesOnly) {
    themeShadows(contents);
    themeTerminal(contents);
    contents.insertCSS(css).catch((err) => log(`insertCSS failed for ${url}: ${err.message}`));
  }
  for (const frame of contents.mainFrame.framesInSubtree) {
    if (frame === contents.mainFrame || !isAppPage(frame.url)) continue;
    frame.executeJavaScript(FRAME_JS(css)).catch((err) => log(`frame insert failed for ${frame.url}: ${err && err.message}`));
  }
}

// Code blocks draw inside shadow roots, which page CSS doesn't reach: add the
// shadow sheet to each open shadow root as it appears.
const SHADOW_JS = (css) => `(() => {
  if (window.__everforestShadow) return;
  window.__everforestShadow = true;
  const sheet = new CSSStyleSheet();
  sheet.replaceSync(${JSON.stringify(css)});
  const done = new WeakSet();
  const scan = (root) => {
    for (const el of root.querySelectorAll("*")) {
      const sr = el.shadowRoot;
      if (!sr || done.has(sr)) continue;
      done.add(sr);
      sr.adoptedStyleSheets = [...sr.adoptedStyleSheets, sheet];
      watch(sr);
      scan(sr);
    }
  };
  let queued = false;
  const later = () => { if (!queued) { queued = true; requestAnimationFrame(() => { queued = false; scan(document); }); } };
  const watch = (root) => new MutationObserver(later).observe(root, { childList: true, subtree: true });
  watch(document);
  scan(document);
})()`;

// The terminal draws on a canvas, in the code theme's colours, which the
// theme can't select. Text drawn on 2D canvases has Nord's terminal palette
// swapped for Everforest's, and gets the Nerd Font icon font as a fallback. Only text: the terminal draws each glyph on its
// cell background and then cuts that exact colour back out, so backgrounds
// must keep their colour. Its background is made transparent on the GPU.
const NORD_TERMINAL = {
  "3b4252": "#475258", // black
  "bf616a": "#e67e80", // red
  "a3be8c": "#a7c080", // green
  "ebcb8b": "#dbbc7f", // yellow
  "81a1c1": "#7fbbb3", // blue
  "b48ead": "#d699b6", // magenta
  "88c0d0": "#83c092", // cyan
  "8fbcbb": "#83c092", // bright cyan
  "e5e9f0": "#d3c6aa", // white
  "4c566a": "#7a8478", // bright black
  "eceff4": "#e5dcc5", // bright white
  "d8dee9": "#d3c6aa", // foreground, cursor
  "434c5e": "#475258", // selection
};
const TERMINAL_JS = `(() => {
  if (window.__everforestTerminal) return;
  window.__everforestTerminal = true;
  const map = ${JSON.stringify(NORD_TERMINAL)};
  // Nerd Font icons (eza, lsd, prompts) are private-use characters, which
  // Chromium never takes from a fallback font, so the font is named.
  const ICON_FONTS = '"Symbols Nerd Font Mono", "Symbols Nerd Font"';
  const hex = (n) => (+n).toString(16).padStart(2, "0");
  const swap = (v) => {
    if (typeof v !== "string") return v;
    const s = v.trim().toLowerCase();
    let m = s.match(/^#([0-9a-f]{6})([0-9a-f]{2})?$/);
    if (m && map[m[1]]) return map[m[1]] + (m[2] || "");
    m = s.match(/^rgba?\\((\\d+),\\s*(\\d+),\\s*(\\d+)(?:,\\s*([\\d.]+))?\\)$/);
    const to = m && map[hex(m[1]) + hex(m[2]) + hex(m[3])];
    if (to) return m[4] === undefined ? to : to + hex(Math.round(+m[4] * 255));
    return v;
  };
  for (const C of [window.CanvasRenderingContext2D, window.OffscreenCanvasRenderingContext2D]) {
    if (!C) continue;
    for (const [draw, prop] of [["fillText", "fillStyle"], ["strokeText", "strokeStyle"]]) {
      const original = C.prototype[draw];
      C.prototype[draw] = function (...args) {
        const before = this[prop], after = swap(before);
        const font = this.font, icons = font.includes("Nerd Font") ? font : font + ", " + ICON_FONTS;
        if (after === before && icons === font) return original.apply(this, args);
        this[prop] = after;
        this.font = icons;
        try { return original.apply(this, args); } finally { this[prop] = before; this.font = font; }
      };
    }
  }
  // On the GPU renderer the terminal paints a rectangle in the theme's
  // background behind every cell, sent to the GPU as RGBA floats. Rectangles
  // in Nord's background become fully transparent, so the pane shows.
  const BG = [0x2e / 255, 0x34 / 255, 0x40 / 255];
  const clear = (data) => {
    if (!(data instanceof Float32Array)) return;
    for (let i = 0; i + 3 < data.length; i++) {
      if (Math.abs(data[i] - BG[0]) < 0.002 && Math.abs(data[i + 1] - BG[1]) < 0.002 &&
          Math.abs(data[i + 2] - BG[2]) < 0.002 && data[i + 3] > 0.99) {
        data[i] = data[i + 1] = data[i + 2] = data[i + 3] = 0;
        i += 3;
      }
    }
  };
  for (const G of [window.WebGLRenderingContext, window.WebGL2RenderingContext]) {
    if (!G) continue;
    const clearColor = G.prototype.clearColor;
    G.prototype.clearColor = function (r, g, b, a) {
      const nord = Math.abs(r - BG[0]) < 0.002 && Math.abs(g - BG[1]) < 0.002 && Math.abs(b - BG[2]) < 0.002;
      return nord ? clearColor.call(this, 0, 0, 0, 0) : clearColor.call(this, r, g, b, a);
    };
    for (const upload of ["bufferData", "bufferSubData"]) {
      const original = G.prototype[upload];
      G.prototype[upload] = function (...args) {
        clear(args[upload === "bufferData" ? 1 : 2]);
        return original.apply(this, args);
      };
    }
  }
})()`;

function themeTerminal(contents) {
  if (new URL(contents.getURL()).hostname !== "claude.ai") return;
  contents.mainFrame.executeJavaScript(TERMINAL_JS)
    .catch((err) => log(`terminal theme failed: ${err && err.message}`));
}

function themeShadows(contents) {
  if (new URL(contents.getURL()).hostname !== "claude.ai") return;
  const css = readCss(SHADOW_CSS);
  if (!css) return;
  contents.mainFrame.executeJavaScript(SHADOW_JS(css)).catch((err) => log(`shadow theme failed: ${err && err.message}`));
}

app.on("web-contents-created", (_event, contents) => {
  contents.on("dom-ready", () => theme(contents, false));
  contents.on("did-frame-finish-load", (_e, isMainFrame) => {
    if (!isMainFrame) theme(contents, true);
  });
});
