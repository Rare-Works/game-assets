// Game Assets for VS Code: gives the editor's own agent the tools, and opens the browse page in a tab.
// It runs the game-assets command line (uvx game-assets), so licenses are checked the same way everywhere.
const vscode = require("vscode");
const {spawn} = require("child_process");
const fs = require("fs");
const os = require("os");
const path = require("path");

const ENGINES = {Godot: "godot", Unity: "unity", Unreal: "unreal", Roblox: "roblox", "A web game": "web", "Something else": "other"};
const KEYS = {"Poly Pizza": "poly-pizza", Sketchfab: "sketchfab", Smithsonian: "smithsonian", "itch.io": "itch"};
const pages = new Map(); // folder: its open tab

/** [program, ...arguments] that starts game-assets, or nothing when uv is not installed. */
function command() {
  const own = vscode.workspace.getConfiguration("gameAssets").get("command", "").trim();
  if (own) return [own];
  const name = process.platform === "win32" ? "uvx.exe" : "uvx";
  // An editor started from a menu often has a short PATH.
  const folders = [...(process.env.PATH || "").split(path.delimiter), path.join(os.homedir(), ".local", "bin"), path.join(os.homedir(), ".cargo", "bin"), "/opt/homebrew/bin", "/usr/local/bin"];
  const uvx = folders.filter(Boolean).map(f => path.join(f, name)).find(f => fs.existsSync(f));
  return uvx && [uvx, "game-assets@latest"];
}

async function needsUv() {
  if (await vscode.window.showErrorMessage("Game Assets needs uv, a free program that runs it. Install it, then start VS Code again.", "How to install uv"))
    vscode.env.openExternal(vscode.Uri.parse("https://docs.astral.sh/uv/getting-started/installation/"));
}

/** The engine this folder's game is made with, read from its files, or "". */
function engineOf(folder) {
  const names = fs.readdirSync(folder);
  if (names.includes("project.godot")) return "godot";
  if (names.includes("ProjectSettings") && names.includes("Assets")) return "unity";
  if (names.some(n => n.endsWith(".project.json"))) return "roblox";  // Rojo keeps a Roblox game in files
  return names.some(n => n.endsWith(".uproject")) ? "unreal" : "";
}

function hasStyle(folder) {
  try {
    return Boolean(JSON.parse(fs.readFileSync(path.join(folder, "game-assets.json"), "utf8")).style.engine);
  } catch {
    return false;
  }
}

async function pickFolder() {
  const all = vscode.workspace.workspaceFolders || [];
  if (all.length < 2) return all[0];
  return vscode.window.showWorkspaceFolderPick({placeHolder: "Which game is the art for?"});
}

async function browse() {
  if (vscode.env.remoteName && vscode.env.remoteName !== "wsl") // the page runs where the folder is, and this window can't reach it there
    return vscode.window.showErrorMessage("Browsing works for folders on this computer only. Your agent's tools work here as always.");
  const start = command();
  if (!start) return needsUv();
  const picked = await pickFolder();
  if (!picked && vscode.workspace.workspaceFolders?.length) return;
  const folder = picked?.uri.fsPath || "";
  if (pages.has(folder)) return pages.get(folder).reveal();

  const args = [...start.slice(1), "browse", "--no-open"];
  if (folder) {
    args.push("--project", folder);
    if (!hasStyle(folder)) {
      const engine = engineOf(folder) || ENGINES[await vscode.window.showQuickPick(Object.keys(ENGINES), {placeHolder: "What is this game made with?"})];
      if (!engine) return;
      args.push("--engine", engine);
    }
  }
  // Scripts are for the browse page inside; the tab around it allows none of its own.
  const tab = vscode.window.createWebviewPanel("gameAssets", "Game Assets", vscode.ViewColumn.Active, {enableScripts: true, retainContextWhenHidden: true});
  pages.set(folder, tab);
  tab.webview.html = page("<p>Starting. The first time takes a little longer.</p>");
  const running = spawn(start[0], args, {windowsHide: true, stdio: ["ignore", "pipe", "pipe"]});
  let said = "", open = true;
  const forget = () => pages.get(folder) === tab && pages.delete(folder); // a newer tab may have taken its place
  const listen = data => {
    said = (said + data).slice(-4000);
    const address = said.match(/http:\/\/127\.0\.0\.1:\d+\/\?key=[\w-]+/);
    if (address && open && !tab.webview.html.includes("<iframe"))
      tab.webview.html = page(`<iframe src="${address[0]}"></iframe>`);
  };
  running.stdout.setEncoding("utf8").on("data", listen);
  running.stderr.setEncoding("utf8").on("data", listen);
  const ended = why => {
    if (open) tab.webview.html = page(`<p>Game Assets stopped. ${escape(why)}</p>`);
    forget();
  };
  running.on("error", e => ended(e.message));
  running.on("exit", () => ended(said.trim().split("\n").pop()));
  tab.onDidDispose(() => {
    open = false;
    forget();
    stop(running);
  });
}

/** uvx starts the tool as a program of its own, and on Windows that one goes on when only uvx is ended. */
function stop(running) {
  if (running.exitCode !== null || !running.pid) return;
  if (process.platform === "win32") spawn("taskkill", ["/pid", String(running.pid), "/t", "/f"], {windowsHide: true, stdio: "ignore"}).on("error", () => running.kill());
  else running.kill();
}

const escape = text => text.replace(/[&<>"]/g, c => `&#${c.charCodeAt(0)};`);

const page = body => `<!DOCTYPE html><html><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; frame-src http://127.0.0.1:*; style-src 'unsafe-inline'">
<style>html, body { height: 100%; margin: 0; padding: 0 } p { padding: 20px } iframe { border: 0; width: 100%; height: 100%; display: block }</style></head><body>${body}</body></html>`;

async function saveKey() {
  const start = command();
  if (!start) return needsUv();
  const site = KEYS[await vscode.window.showQuickPick(Object.keys(KEYS), {placeHolder: "A key for which site? You type it in the terminal, where it stays hidden."})];
  if (!site) return;
  const terminal = vscode.window.createTerminal({name: "Game Assets key", shellPath: start[0], shellArgs: [...start.slice(1), "key", site]});
  terminal.show();
}

exports.activate = context => {
  const changed = new vscode.EventEmitter();
  context.subscriptions.push(
    changed,
    vscode.commands.registerCommand("gameAssets.browse", browse),
    vscode.commands.registerCommand("gameAssets.key", saveKey),
    vscode.workspace.onDidChangeConfiguration(e => e.affectsConfiguration("gameAssets.command") && changed.fire()),
    vscode.lm.registerMcpServerDefinitionProvider("game-assets", {
      onDidChangeMcpServerDefinitions: changed.event,
      provideMcpServerDefinitions: () => {
        const start = command();
        return start ? [new vscode.McpStdioServerDefinition("Game Assets", start[0], start.slice(1), {}, context.extension.packageJSON.version)] : [];
      },
    }),
    {dispose: () => pages.forEach(tab => tab.dispose())},
  );
};
