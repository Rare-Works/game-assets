#!/usr/bin/env node
// Starts the real tool, the Python package game-assets, with uv. Installs and downloads nothing by itself.
// stdout belongs to the MCP client, so anything for people goes to stderr.
const { spawn } = require("node:child_process");
const { delimiter, join } = require("node:path");

// Desktop apps often start without the terminal's PATH, so also look where uv's installer, Homebrew and cargo put it.
const home = process.env.HOME || process.env.USERPROFILE;
const usual = [home && join(home, ".local", "bin"), "/opt/homebrew/bin", "/usr/local/bin", home && join(home, ".cargo", "bin")];
process.env.PATH = [process.env.PATH, ...usual].filter(Boolean).join(delimiter);

const child = spawn("uvx", ["game-assets@latest", ...process.argv.slice(2)], { stdio: "inherit" });
child.on("error", (e) => {
  console.error(e.code === "ENOENT"
    ? "game-assets needs uv, a free tool that runs it. Install uv: https://docs.astral.sh/uv/getting-started/installation/\nThen restart your terminal and your AI app, and try again."
    : `game-assets could not start: ${e.message}`);
  process.exitCode = 1;
});
child.on("exit", (code, signal) => { process.exitCode = code ?? (signal ? 1 : 0); });
for (const s of ["SIGINT", "SIGTERM"]) process.on(s, () => child.kill(s));
