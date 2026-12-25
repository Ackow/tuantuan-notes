const { app, BrowserWindow, shell } = require("electron");
const { spawn } = require("child_process");
const fs = require("fs");
const http = require("http");
const path = require("path");

const BACKEND_URL = "http://127.0.0.1:5054/";
const HEALTH_URL = "http://127.0.0.1:5054/api/health";
let pyProcess = null;

function resolvePythonBin() {
  if (process.env.PYTHON_BIN && fs.existsSync(process.env.PYTHON_BIN)) {
    return process.env.PYTHON_BIN;
  }
  const candidates =
    process.platform === "win32"
      ? [
          path.join(__dirname, "backend", ".venv", "Scripts", "python.exe"),
          "python",
          "py",
        ]
      : [
          path.join(__dirname, "backend", ".venv", "bin", "python3"),
          "/usr/local/bin/python3",
          "/opt/homebrew/bin/python3",
          "/Library/Frameworks/Python.framework/Versions/3.12/bin/python3",
          "/Library/Frameworks/Python.framework/Versions/3.11/bin/python3",
          "/usr/bin/python3",
          "python3",
        ];

  for (const bin of candidates) {
    if (!path.isAbsolute(bin) || fs.existsSync(bin)) {
      return bin;
    }
  }
  return process.platform === "win32" ? "python" : "python3";
}

function checkHealth() {
  return new Promise((resolve) => {
    const req = http.get(HEALTH_URL, (res) => {
      res.resume();
      resolve(res.statusCode === 200);
    });
    req.on("error", () => resolve(false));
    req.setTimeout(800, () => {
      req.destroy();
      resolve(false);
    });
  });
}

async function ensureBackendRunning() {
  if (await checkHealth()) return true;

  const backendScript = path.join(__dirname, "backend", "app.py");
  const pyBin = resolvePythonBin();
  let exitedEarly = false;

  try {
    pyProcess = spawn(pyBin, [backendScript], {
      cwd: path.join(__dirname, "backend"),
      env: { ...process.env, PYTHONUNBUFFERED: "1" },
      stdio: ["ignore", "pipe", "pipe"],
      windowsHide: true,
    });
    pyProcess.stdout.on("data", (chunk) => {
      process.stdout.write(`[backend] ${chunk}`);
    });
    pyProcess.stderr.on("data", (chunk) => {
      process.stderr.write(`[backend] ${chunk}`);
    });
    pyProcess.on("error", (err) => {
      console.error("[backend] failed to start:", err.message);
      exitedEarly = true;
      pyProcess = null;
    });
    pyProcess.on("exit", (code) => {
      if (code !== 0 && code !== null) {
        console.error(`[backend] exited with code ${code}`);
      }
      exitedEarly = true;
      pyProcess = null;
    });
  } catch (err) {
    console.error("[backend] spawn exception:", err.message);
    return false;
  }

  // ChromaDB 首次冷启动可能需要 3~8 秒，最多等待 15 秒
  for (let i = 0; i < 50; i += 1) {
    if (exitedEarly) return false;
    await new Promise((r) => setTimeout(r, 300));
    if (await checkHealth()) return true;
  }
  return false;
}

function stopBackend() {
  if (pyProcess && !pyProcess.killed) {
    try {
      pyProcess.kill();
    } catch (_) {}
    pyProcess = null;
  }
}

async function createWindow() {
  const isMac = process.platform === "darwin";
  const win = new BrowserWindow({
    width: 1280,
    height: 820,
    minWidth: 420,
    minHeight: 600,
    title: "团团笔记",
    icon: path.join(__dirname, "frontend", "static", "img", "logo_squircle.png"),
    backgroundColor: "#F5F4EF",
    titleBarStyle: isMac ? "hiddenInset" : "default",
    trafficLightPosition: isMac ? { x: 14, y: 14 } : undefined,
    vibrancy: isMac ? "under-window" : undefined,
    webPreferences: {
      contextIsolation: true,
      nodeIntegration: false,
    },
  });

  // 注入桌面壳标记，让 CSS 自动留出 macOS 红绿灯与拖拽区
  win.webContents.on("did-finish-load", () => {
    win.webContents
      .executeJavaScript(
        `document.body.classList.add('is-electron', 'platform-${process.platform}');`
      )
      .catch(() => {});
  });

  // 外部链接统一用系统默认浏览器打开
  win.webContents.setWindowOpenHandler(({ url }) => {
    if (!url.startsWith("http://127.0.0.1:5054")) {
      shell.openExternal(url);
      return { action: "deny" };
    }
    return { action: "allow" };
  });

  const ok = await ensureBackendRunning();
  if (ok) {
    await win.loadURL(BACKEND_URL);
  } else {
    const distHtml = path.join(__dirname, "frontend", "dist", "index.html");
    await win.loadFile(fs.existsSync(distHtml) ? distHtml : path.join(__dirname, "frontend", "index.html"));
  }
}

app.whenReady().then(() => {
  createWindow();
  app.on("activate", () => {
    if (BrowserWindow.getAllWindows().length === 0) createWindow();
  });
});

app.on("before-quit", stopBackend);
app.on("window-all-closed", () => {
  if (process.platform !== "darwin") {
    stopBackend();
    app.quit();
  }
});
