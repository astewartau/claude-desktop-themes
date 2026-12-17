// Claude Desktop themes: the part that runs inside the app. It inserts the
// active theme into the app's own pages (claude.ai and the app's local
// windows, in every frame, never sites in the browser pane), makes the main
// window transparent for the theme's glass, draws window buttons and a theme
// picker, and themes code blocks and the terminal. Themes are built by
// gen.py into built/<id>/ next to this file; the picker's choice is kept in
// ~/.config/Claude/claude-themes.json. Errors go to
// ~/.config/Claude/logs/claude-themes.log.
const electron = require("electron");
const Module = require("module");
const fs = require("fs");
const os = require("os");
const path = require("path");

const { app } = electron;
const BUILT = path.join(__dirname, "built");
const CHOICE = path.join(os.homedir(), ".config/Claude/claude-themes.json");
const LOG = path.join(os.homedir(), ".config/Claude/logs/claude-themes.log");
const GLASS = !fs.existsSync(path.join(__dirname, "no-glass"));
const MESSAGE = "__claude_themes__:";

function log(msg) {
  try {
    fs.appendFileSync(LOG, `${new Date().toISOString()} ${msg}\n`);
  } catch {}
}

function read(file) {
  try {
    return fs.readFileSync(file, "utf8");
  } catch {
    return null;
  }
}

// The installed themes, by id (their folder in built/).
function installed() {
  let ids = [];
  try {
    ids = fs.readdirSync(BUILT).sort();
  } catch {}
  return ids.flatMap((id) => {
    try {
      return [{ id, ...JSON.parse(read(path.join(BUILT, id, "meta.json"))) }];
    } catch {
      return [];
    }
  });
}

function chosen() {
  const ids = installed().map((t) => t.id);
  let id = null;
  try {
    id = JSON.parse(read(CHOICE)).theme;
  } catch {}
  if (!ids.includes(id)) id = (read(path.join(__dirname, "default")) || "").trim();
  return ids.includes(id) ? id : ids[0] || null;
}

let current = chosen();

function files(id) {
  const dir = path.join(BUILT, id || "");
  let terminal = {};
  try {
    terminal = JSON.parse(read(path.join(dir, "terminal.json")));
  } catch {}
  return {
    theme: read(path.join(dir, "theme.css")),
    glass: read(path.join(dir, "glass.css")),
    code: read(path.join(dir, "code.css")) || "",
    terminal,
  };
}

// The main window is the one whose preload is mainWindow.js. With glass on,
// it is created transparent and keeps a transparent background whatever the
// app sets later.
const mainWindows = new Map(); // window -> { glass }

class ThemedBrowserWindow extends electron.BrowserWindow {
  constructor(options = {}) {
    const main = (options.webPreferences?.preload || "").endsWith("mainWindow.js");
    const glass = main && GLASS && current !== null;
    if (glass) options = { ...options, transparent: true, backgroundColor: "#00000000" };
    super(options);
    if (!main) return;
    mainWindows.set(this, { glass });
    this.once("closed", () => mainWindows.delete(this));
    if (!glass) return;
    const setBackgroundColor = this.setBackgroundColor.bind(this);
    this.setBackgroundColor = () => setBackgroundColor("#00000000");
  }
}

// The app's code gets electron through require, so it is handed a view of
// the module with BrowserWindow swapped for the themed one. It wraps an empty
// object, so no property of the real module constrains it.
const pick = (prop) => (prop === "BrowserWindow" ? ThemedBrowserWindow : electron[prop]);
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

function mainWindowOf(contents) {
  for (const [win, info] of mainWindows) {
    if (win.isDestroyed()) continue;
    if (win.webContents === contents || win.contentView.children.some((v) => v.webContents === contents)) {
      return { win, ...info };
    }
  }
  return null;
}

function isAppPage(url) {
  try {
    const u = new URL(url);
    return u.hostname === "claude.ai" || u.protocol === "file:";
  } catch {
    return false;
  }
}

const isClaude = (contents) => {
  try {
    return new URL(contents.getURL()).hostname === "claude.ai";
  } catch {
    return false;
  }
};

// Runs in claude.ai pages (injected as source, with its options). Everything
// it installs is kept on window.__claudeThemes, so a theme switch only swaps
// the data.
function pageSide(opts) {
  const ct = window.__claudeThemes || (window.__claudeThemes = {});
  ct.opts = opts;
  const send = (msg) => console.log(opts.message + msg);

  // Code blocks draw inside shadow roots, which page CSS doesn't reach: each
  // open shadow root gets the code sheet as it appears.
  if (!ct.sheet) {
    ct.sheet = new CSSStyleSheet();
    const done = new WeakSet();
    const scan = (root) => {
      for (const el of root.querySelectorAll("*")) {
        const sr = el.shadowRoot;
        if (!sr || done.has(sr)) continue;
        done.add(sr);
        sr.adoptedStyleSheets = [...sr.adoptedStyleSheets, ct.sheet];
        watch(sr);
        scan(sr);
      }
    };
    let queued = false;
    const later = () => {
      if (queued) return;
      queued = true;
      requestAnimationFrame(() => { queued = false; scan(document); });
    };
    const watch = (root) => new MutationObserver(later).observe(root, { childList: true, subtree: true });
    watch(document);
    scan(document);
  }
  ct.sheet.replaceSync(opts.code);

  // The terminal draws on a canvas, in the Nord code theme's colours. Text
  // has Nord's terminal palette swapped for the theme's, and gets the Nerd
  // Font icon font as a fallback (icons are private-use characters, which
  // Chromium never takes from a fallback font, so the font is named). Only
  // text: the terminal draws each glyph on its cell background and then cuts
  // that exact colour back out, so backgrounds keep their colour. Its own
  // background, Nord's, is made transparent on the GPU.
  if (!ct.terminal) {
    ct.terminal = {};
    const ICON_FONTS = '"Symbols Nerd Font Mono", "Symbols Nerd Font"';
    const hex = (n) => (+n).toString(16).padStart(2, "0");
    const swap = (v) => {
      if (typeof v !== "string") return v;
      const s = v.trim().toLowerCase();
      let m = s.match(/^#([0-9a-f]{6})([0-9a-f]{2})?$/);
      if (m && ct.terminal[m[1]]) return ct.terminal[m[1]] + (m[2] || "");
      m = s.match(/^rgba?\((\d+),\s*(\d+),\s*(\d+)(?:,\s*([\d.]+))?\)$/);
      const to = m && ct.terminal[hex(m[1]) + hex(m[2]) + hex(m[3])];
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
    // background behind every cell, sent to the GPU as RGBA floats.
    const BG = [0x2e / 255, 0x34 / 255, 0x40 / 255];
    const near = (r, g, b) => Math.abs(r - BG[0]) < 0.002 && Math.abs(g - BG[1]) < 0.002 && Math.abs(b - BG[2]) < 0.002;
    const clear = (data) => {
      if (!(data instanceof Float32Array)) return;
      for (let i = 0; i + 3 < data.length; i++) {
        if (near(data[i], data[i + 1], data[i + 2]) && data[i + 3] > 0.99) {
          data[i] = data[i + 1] = data[i + 2] = data[i + 3] = 0;
          i += 3;
        }
      }
    };
    for (const G of [window.WebGLRenderingContext, window.WebGL2RenderingContext]) {
      if (!G) continue;
      const clearColor = G.prototype.clearColor;
      G.prototype.clearColor = function (r, g, b, a) {
        return near(r, g, b) ? clearColor.call(this, 0, 0, 0, 0) : clearColor.call(this, r, g, b, a);
      };
      for (const upload of ["bufferData", "bufferSubData"]) {
        const original = G.prototype[upload];
        G.prototype[upload] = function (...args) {
          clear(args[upload === "bufferData" ? 1 : 2]);
          return original.apply(this, args);
        };
      }
    }
  }
  for (const k of Object.keys(ct.terminal)) delete ct.terminal[k];
  Object.assign(ct.terminal, opts.terminal);

  // The theme picker, and in the glass window (which gets no title-bar
  // overlay) minimise/maximise/close buttons. A click logs a message, which
  // the main process acts on.
  if (!opts.picker) return;
  const svg = (inner) => "<svg viewBox='0 0 16 16' width='14' height='14' fill='none' stroke='currentColor' " +
    "stroke-width='1.4' stroke-linecap='round' stroke-linejoin='round'>" + inner + "</svg>";
  const ICONS = {
    theme: "<circle cx='8' cy='8' r='5.5'/><path d='M8 2.5a5.5 5.5 0 0 0 0 11z' fill='currentColor'/>",
    minimize: "<path d='M3 8h10'/>",
    maximize: "<rect x='3.5' y='3.5' width='9' height='9' rx='1.5'/>",
    close: "<path d='M4 4l8 8M12 4l-8 8'/>",
  };
  const render = () => {
    if (!document.body) return;
    document.getElementById("ct-wc")?.remove();
    document.getElementById("ct-menu")?.remove();
    const o = ct.opts;
    const bar = document.createElement("div");
    bar.id = "ct-wc";
    if (!o.windowButtons) bar.className = "ct-solo";
    const menu = document.createElement("div");
    menu.id = "ct-menu";
    menu.hidden = true;
    menu.setAttribute("role", "menu");
    for (const t of o.themes) {
      const item = document.createElement("button");
      item.setAttribute("role", "menuitemradio");
      item.setAttribute("aria-checked", String(t.id === o.current));
      const dot = document.createElement("span");
      dot.className = "ct-swatch";
      dot.style.background = `linear-gradient(135deg, ${t.swatch[0]} 50%, ${t.swatch[1]} 50%)`;
      item.append(dot, t.name);
      item.addEventListener("click", () => { menu.hidden = true; send("use:" + t.id); });
      menu.appendChild(item);
    }
    for (const action of ["theme", ...(o.windowButtons ? ["minimize", "maximize", "close"] : [])]) {
      const b = document.createElement("button");
      b.className = "ct-wc-" + action;
      b.setAttribute("aria-label", action === "theme" ? "Theme" : action);
      b.innerHTML = svg(ICONS[action]);
      b.addEventListener("click", () => {
        if (action !== "theme") return send(action);
        menu.hidden = !menu.hidden;
        b.setAttribute("aria-expanded", String(!menu.hidden));
      });
      bar.appendChild(b);
    }
    document.body.append(bar, menu);
  };
  render();
  if (!ct.watching) {
    ct.watching = true;
    new MutationObserver(() => { if (!document.getElementById("ct-wc")) render(); })
      .observe(document.documentElement, { childList: true, subtree: true });
    document.addEventListener("pointerdown", (e) => {
      const menu = document.getElementById("ct-menu");
      if (menu && !menu.hidden && !e.target.closest("#ct-menu, .ct-wc-theme")) {
        menu.hidden = true;
        document.querySelector(".ct-wc-theme")?.setAttribute("aria-expanded", "false");
      }
    }, true);
  }
}

// Frames (insertCSS reaches only the top frame) get a <style> instead.
function frameSide(css) {
  const put = () => {
    let s = document.getElementById("claude-themes");
    if (!s) {
      s = document.createElement("style");
      s.id = "claude-themes";
      (document.head || document.documentElement).appendChild(s);
    }
    if (s.textContent !== css) s.textContent = css;
  };
  put();
  if (!window.__claudeThemesFrame) {
    window.__claudeThemesFrame = true;
    new MutationObserver(() => { if (!document.getElementById("claude-themes")) put(); })
      .observe(document.documentElement, { childList: true, subtree: true });
  }
}

const inserted = new Map(); // web contents -> key of its inserted sheet

async function style(contents, framesOnly) {
  const url = contents.getURL();
  if (!isAppPage(url) || current === null) return;
  const f = files(current);
  if (!f.theme) return log(`theme ${current} has no theme.css`);
  const main = mainWindowOf(contents);
  // Glass goes after the theme in one sheet, so it wins where both set a value.
  const css = main?.glass && f.glass ? f.theme + "\n" + f.glass : f.theme;
  if (!framesOnly) {
    if (isClaude(contents)) {
      const opts = {
        message: MESSAGE, code: f.code, terminal: f.terminal, current,
        picker: main !== null, windowButtons: !!main?.glass,
        themes: installed().map(({ id, name, swatch }) => ({ id, name, swatch })),
      };
      contents.mainFrame.executeJavaScript(`(${pageSide})(${JSON.stringify(opts)})`)
        .catch((err) => log(`page script failed for ${url}: ${err && err.message}`));
    }
    try {
      const before = inserted.get(contents);
      inserted.set(contents, await contents.insertCSS(css));
      if (before) await contents.removeInsertedCSS(before);
    } catch (err) {
      log(`insertCSS failed for ${url}: ${err.message}`);
    }
  }
  for (const frame of contents.mainFrame.framesInSubtree) {
    if (frame === contents.mainFrame || !isAppPage(frame.url)) continue;
    frame.executeJavaScript(`(${frameSide})(${JSON.stringify(css)})`)
      .catch((err) => log(`frame insert failed for ${frame.url}: ${err && err.message}`));
  }
}

function use(id) {
  if (id === current || !installed().some((t) => t.id === id)) return;
  current = id;
  try {
    fs.writeFileSync(CHOICE, JSON.stringify({ theme: id }) + "\n");
  } catch (err) {
    log(`cannot save the theme choice: ${err.message}`);
  }
  for (const contents of inserted.keys()) {
    if (contents.isDestroyed()) inserted.delete(contents);
    else style(contents, false);
  }
}

function onMessage(contents, message) {
  const action = message.slice(MESSAGE.length);
  if (action.startsWith("use:")) return use(action.slice(4));
  const main = mainWindowOf(contents);
  if (!main?.glass) return;
  if (action === "minimize") main.win.minimize();
  else if (action === "maximize") main.win.isMaximized() ? main.win.unmaximize() : main.win.maximize();
  else if (action === "close") main.win.close();
}

app.on("web-contents-created", (_event, contents) => {
  contents.on("dom-ready", () => style(contents, false));
  contents.on("did-frame-finish-load", (_e, isMainFrame) => {
    if (!isMainFrame) style(contents, true);
  });
  contents.on("console-message", (event, ...rest) => {
    const message = event.message ?? rest[1];
    if (typeof message === "string" && message.startsWith(MESSAGE) && isClaude(contents)) onMessage(contents, message);
  });
  contents.once("destroyed", () => inserted.delete(contents));
});
