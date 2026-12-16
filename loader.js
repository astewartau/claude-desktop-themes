// Everforest for Claude Desktop: run the theme's main-process code, then
// start the app. The theme code lives outside the archive (root-owned), so
// changing it needs no new patch; any error in it never stops the app.
try {
  require("/usr/local/share/claude-everforest/everforest-main.js");
} catch (err) {
  try {
    require("fs").appendFileSync(
      require("path").join(require("os").homedir(), ".config/Claude/logs/everforest.log"),
      `${new Date().toISOString()} loader failed: ${err && err.stack}\n`);
  } catch {}
}

require(__REAL_MAIN__);
