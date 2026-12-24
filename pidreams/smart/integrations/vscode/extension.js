// Smart PI panel for VS Code: talks to the open PI dreams through its local bridge
// (127.0.0.1 and the token in %LOCALAPPDATA%\PIDreams\smart\bridge.json). No dependencies, no build step.

const vscode = require("vscode");
const fs = require("fs");
const http = require("http");
const path = require("path");
const os = require("os");

const RETRY_MS = 3000;

function bridgeInfo() {
  const base = process.env.LOCALAPPDATA || path.join(os.homedir(), "AppData", "Local");
  try {
    return JSON.parse(fs.readFileSync(path.join(base, "PIDreams", "smart", "bridge.json"), "utf8"));
  } catch {
    return null;
  }
}

function call(method, route, body) {
  return new Promise((resolve) => {
    const info = bridgeInfo();
    if (!info) return resolve({ ok: false, body: { erro: "O PI dreams não está aberto." } });
    const data = body ? Buffer.from(JSON.stringify(body), "utf8") : null;
    const req = http.request({
      host: "127.0.0.1", port: info.porta, path: route, method,
      headers: { Authorization: `Bearer ${info.token}`, "Content-Type": "application/json",
                 "Content-Length": data ? data.length : 0 },
    }, (res) => {
      let text = "";
      res.setEncoding("utf8");
      res.on("data", (c) => (text += c));
      res.on("end", () => {
        let parsed = {};
        try { parsed = JSON.parse(text || "{}"); } catch { /* not JSON */ }
        resolve({ ok: res.statusCode < 300, body: parsed });
      });
    });
    req.on("error", () => resolve({ ok: false, body: { erro: "Não consegui falar com o PI dreams." } }));
    if (data) req.write(data);
    req.end();
  });
}

function projectFolder() {
  const editor = vscode.window.activeTextEditor;
  const folder = editor && vscode.workspace.getWorkspaceFolder(editor.document.uri);
  const first = vscode.workspace.workspaceFolders && vscode.workspace.workspaceFolders[0];
  return (folder || first) ? (folder || first).uri.fsPath : null;
}

class Panel {
  constructor(context) {
    this.context = context;
    this.view = null;
    this.stream = null;
    this.connected = false;
    this.pending = [];
  }

  resolveWebviewView(view) {
    this.view = view;
    view.webview.options = { enableScripts: true };
    view.webview.html = this.html(view.webview);
    view.webview.onDidReceiveMessage((m) => this.onMessage(m));
    view.onDidDispose(() => (this.view = null));
    this.pending.forEach((m) => view.webview.postMessage(m));
    this.pending = [];
    this.post({ type: "connection", connected: this.connected });
    this.showProject();
  }

  showProject() {
    const folder = projectFolder();
    if (this.view) this.view.webview.postMessage({ type: "project", name: folder ? path.basename(folder) : null });
  }

  post(message) {
    if (this.view) this.view.webview.postMessage(message);
    else if (message.type === "event") this.pending.push(message);
  }

  connect() {
    const info = bridgeInfo();
    if (!info) return this.retry();
    const req = http.get({
      host: "127.0.0.1", port: info.porta, path: "/eventos",
      headers: { Authorization: `Bearer ${info.token}` },
    }, (res) => {
      if (res.statusCode !== 200) { res.resume(); return this.retry(); }
      this.setConnected(true);
      res.setEncoding("utf8");
      let buffer = "";
      res.on("data", (chunk) => {
        buffer += chunk;
        let end;
        while ((end = buffer.indexOf("\n\n")) >= 0) {
          const block = buffer.slice(0, end);
          buffer = buffer.slice(end + 2);
          const kind = (block.match(/^event: (.*)$/m) || [])[1];
          const data = (block.match(/^data: (.*)$/m) || [])[1];
          if (kind && data) this.onEvent(kind, JSON.parse(data));
        }
      });
      res.on("end", () => this.retry());
      res.on("error", () => this.retry());
    });
    req.on("error", () => this.retry());
    this.stream = req;
  }

  retry() {
    this.setConnected(false);
    clearTimeout(this.timer);
    this.timer = setTimeout(() => this.connect(), RETRY_MS);
  }

  setConnected(value) {
    if (this.connected === value) return;
    this.connected = value;
    this.post({ type: "connection", connected: value });
  }

  onEvent(kind, data) {
    this.post({ type: "event", kind, data });
    if (kind === "file_written" && vscode.workspace.getConfiguration("smartPi").get("abrirArquivosMudados")) {
      call("GET", "/estado").then((r) => {
        if (r.ok && r.body.pasta) this.openFile(path.join(r.body.pasta, data.nome), true);
      });
    }
  }

  async openFile(file, preserveFocus) {
    try {
      const doc = await vscode.workspace.openTextDocument(file);
      await vscode.window.showTextDocument(doc, { preview: true, preserveFocus });
    } catch { /* deleted meanwhile */ }
  }

  async ask(text) {
    if (!text || !text.trim()) return;
    const folder = projectFolder();
    this.post({ type: "asked", text });
    const r = await call("POST", "/pedido", { texto: text, pasta: folder });
    if (!r.ok) {
      this.post({ type: "error", text: r.body.erro || "O pedido não foi aceito." });
      vscode.window.showWarningMessage(`Smart PI: ${r.body.erro || "o pedido não foi aceito."}`);
    }
  }

  async onMessage(m) {
    if (m.type === "ask") return this.ask(m.text);
    if (m.type === "stop") return call("POST", "/parar", {});
    if (m.type === "undo") {
      const r = await call("POST", "/desfazer", {});
      vscode.window.showInformationMessage(r.body.ok ? "Smart PI: pedido desfeito." : "Smart PI: não há pedido para desfazer.");
    }
    if (m.type === "openUrl") return vscode.env.openExternal(vscode.Uri.parse(m.url));
    if (m.type === "openFile") {
      const r = await call("GET", "/estado");
      if (r.ok && r.body.pasta) this.openFile(path.join(r.body.pasta, m.name), false);
    }
  }

  html(webview) {
    const nonce = Math.random().toString(36).slice(2);
    const page = fs.readFileSync(path.join(this.context.extensionPath, "media", "panel.html"), "utf8");
    return page.replace(/{{nonce}}/g, nonce).replace(/{{csp}}/g, webview.cspSource);
  }
}

function activate(context) {
  const panel = new Panel(context);
  context.subscriptions.push(
    vscode.window.registerWebviewViewProvider("smartPi.panel", panel, { webviewOptions: { retainContextWhenHidden: true } }),
    vscode.commands.registerCommand("smartPi.ask", async () => {
      const text = await vscode.window.showInputBox({ prompt: "Smart PI: o que você quer que eu faça neste projeto?" });
      panel.ask(text);
      vscode.commands.executeCommand("smartPi.panel.focus");
    }),
    vscode.commands.registerCommand("smartPi.askSelection", async () => {
      const editor = vscode.window.activeTextEditor;
      if (!editor) return;
      const text = await vscode.window.showInputBox({ prompt: "Smart PI: o que fazer com o trecho selecionado?" });
      if (!text) return;
      const doc = editor.document;
      const sel = editor.selection;
      const folder = projectFolder();
      const name = folder ? path.relative(folder, doc.uri.fsPath) : doc.fileName;
      panel.ask(`${text}\n\nArquivo: ${name} (linhas ${sel.start.line + 1} a ${sel.end.line + 1})\n` +
                "```\n" + doc.getText(sel) + "\n```");
      vscode.commands.executeCommand("smartPi.panel.focus");
    }),
    vscode.commands.registerCommand("smartPi.stop", () => call("POST", "/parar", {})),
    vscode.commands.registerCommand("smartPi.undo", () => panel.onMessage({ type: "undo" })),
    vscode.window.onDidChangeActiveTextEditor(() => panel.showProject()),
    vscode.workspace.onDidChangeWorkspaceFolders(() => panel.showProject()),
    { dispose: () => { clearTimeout(panel.timer); if (panel.stream) panel.stream.destroy(); } },
  );
  panel.connect();
}

function deactivate() {}

module.exports = { activate, deactivate };
