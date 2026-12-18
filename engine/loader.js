// Claude Desktop themes: run the engine's main-process code, then start the
// app. The engine lives outside the archive (root-owned), so changing it or
// its themes needs no new patch; any error in it never stops the app.
try {
  require("/usr/local/share/claude-themes/main.js");
} catch (err) {
  try {
    require("fs").appendFileSync(
      require("path").join(require("os").homedir(), ".config/Claude/logs/claude-themes.log"),
      `${new Date().toISOString()} loader failed: ${err && err.stack}\n`);
  } catch {}
}

require(__REAL_MAIN__);
