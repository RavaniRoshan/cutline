import { execFileSync } from "node:child_process";
import fs from "node:fs";
import http from "node:http";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const SITE_DIR = path.resolve(__dirname, "site", "dist");
const SITE_INDEX = path.join(SITE_DIR, "index.html");
const BUILD_SCRIPT = path.resolve(__dirname, "site", "build.py");
const PORT = Number(process.env.PORT || 3000);
const HOST = process.env.HOST || "0.0.0.0";

const MIME_TYPES = {
  ".html": "text/html; charset=utf-8",
  ".css": "text/css; charset=utf-8",
  ".js": "text/javascript; charset=utf-8",
  ".mjs": "text/javascript; charset=utf-8",
  ".json": "application/json; charset=utf-8",
  ".svg": "image/svg+xml",
  ".png": "image/png",
  ".jpg": "image/jpeg",
  ".jpeg": "image/jpeg",
  ".webp": "image/webp",
  ".ico": "image/x-icon",
  ".xml": "application/xml; charset=utf-8",
  ".txt": "text/plain; charset=utf-8",
  ".woff": "font/woff",
  ".woff2": "font/woff2",
};

function hasBuiltSite() {
  return fs.existsSync(SITE_INDEX);
}

function getBuildCandidates() {
  const candidates = [];
  const venvPython = path.resolve(__dirname, ".venv", "bin", "python");
  if (fs.existsSync(venvPython)) {
    candidates.push([venvPython, [BUILD_SCRIPT]]);
  }
  const localUv = path.join(os.homedir(), ".local", "bin", "uv");
  if (fs.existsSync(localUv)) {
    candidates.push([localUv, ["run", "python", BUILD_SCRIPT]]);
  }
  candidates.push(["uv", ["run", "python", BUILD_SCRIPT]]);
  candidates.push(["python3", [BUILD_SCRIPT]]);
  return candidates;
}

function ensureUvAndSync() {
  const localUv = path.join(os.homedir(), ".local", "bin", "uv");
  const env = {
    ...process.env,
    PATH: `${path.join(os.homedir(), ".local", "bin")}:${process.env.PATH || ""}`,
  };
  if (!fs.existsSync(localUv)) {
    execFileSync("sh", ["-c", "curl -LsSf https://astral.sh/uv/install.sh | sh"], {
      cwd: __dirname,
      stdio: "inherit",
      env,
    });
  }
  execFileSync(localUv, ["sync", "--frozen"], {
    cwd: __dirname,
    stdio: "inherit",
    env,
  });
  execFileSync(localUv, ["run", "python", BUILD_SCRIPT], {
    cwd: __dirname,
    stdio: "inherit",
    env,
  });
}

function hasReactHome() {
  if (!hasBuiltSite()) return false;
  try {
    const html = fs.readFileSync(SITE_INDEX, "utf8");
    if (!html.includes('id="root"')) return false;
    const bundle = html.match(/react-assets\/[^"]+\.js/)?.[0];
    if (!bundle) return false;
    const js = fs.readFileSync(path.join(SITE_DIR, bundle), "utf8");
    return js.includes("revenueos-for-subscription-root") && js.includes("footer-root");
  } catch {
    return false;
  }
}

function buildReactHome() {
  const siteDir = path.resolve(__dirname, "site");
  const viteBin = path.join(siteDir, "node_modules", "vite", "bin", "vite.js");
  if (!fs.existsSync(viteBin)) {
    const npm = process.platform === "win32" ? "npm.cmd" : "npm";
    execFileSync(npm, ["--prefix", siteDir, "install"], {
      cwd: __dirname,
      stdio: "inherit",
      shell: process.platform === "win32",
    });
  }
  execFileSync(process.execPath, [viteBin, "build"], {
    cwd: siteDir,
    stdio: "inherit",
  });
}

function buildSite({ allowExistingFallback = false } = {}) {
  const errors = [];
  const finishBuild = () => {
    buildReactHome();
    return hasReactHome();
  };
  for (const [cmd, args] of getBuildCandidates()) {
    try {
      execFileSync(cmd, args, {
        cwd: __dirname,
        stdio: "inherit",
      });
      if (hasBuiltSite() && finishBuild()) {
        return true;
      }
      errors.push(`${cmd}: React homepage build did not produce the expected bundle.`);
    } catch (err) {
      errors.push(`${cmd}: ${err instanceof Error ? err.message : String(err)}`);
    }
  }

  try {
    ensureUvAndSync();
    if (hasBuiltSite() && finishBuild()) {
      return true;
    }
    errors.push("uv-bootstrap: React homepage build did not produce the expected bundle.");
  } catch (err) {
    errors.push(`uv-bootstrap: ${err instanceof Error ? err.message : String(err)}`);
  }

  if (allowExistingFallback && hasReactHome()) {
    console.warn(
      "Cutline preview server: using prebuilt site/dist/ (Python build environment unavailable)."
    );
    return true;
  }

  throw new Error(
    `Failed to build Cutline static site.\n${errors.join("\n")}`
  );
}

function resolveFilePath(urlPathname) {
  let decoded;
  try {
    decoded = decodeURIComponent(urlPathname);
  } catch {
    return { status: 400, filePath: null };
  }

  const normalized = decoded.replace(/^\/+/, "");
  const candidate = path.resolve(SITE_DIR, normalized);

  if (candidate !== SITE_DIR && !candidate.startsWith(SITE_DIR + path.sep)) {
    return { status: 403, filePath: null };
  }

  if (fs.existsSync(candidate)) {
    const stat = fs.statSync(candidate);
    if (stat.isDirectory()) {
      const indexFile = path.join(candidate, "index.html");
      if (fs.existsSync(indexFile) && fs.statSync(indexFile).isFile()) {
        return { status: 200, filePath: indexFile };
      }
      return { status: 404, filePath: null };
    }
    if (stat.isFile()) {
      return { status: 200, filePath: candidate };
    }
  }

  if (!path.extname(candidate)) {
    const htmlCandidate = `${candidate}.html`;
    if (
      htmlCandidate.startsWith(SITE_DIR + path.sep) &&
      fs.existsSync(htmlCandidate) &&
      fs.statSync(htmlCandidate).isFile()
    ) {
      return { status: 200, filePath: htmlCandidate };
    }
  }

  return { status: 404, filePath: null };
}

function sendFile(res, filePath, statusCode, method) {
  const ext = path.extname(filePath).toLowerCase();
  const contentType = MIME_TYPES[ext] || "application/octet-stream";
  const body = fs.readFileSync(filePath);
  res.writeHead(statusCode, {
    "Content-Type": contentType,
    "Content-Length": body.length,
    "Cache-Control": "no-cache",
  });
  if (method === "HEAD") {
    res.end();
    return;
  }
  res.end(body);
}

function isBuildStale() {
  if (!hasReactHome()) return true;
  const distMtime = fs.statSync(SITE_INDEX).mtimeMs;
  const watchPaths = [
    BUILD_SCRIPT,
    path.resolve(__dirname, "site", "index.html"),
    path.resolve(__dirname, "site", "package.json"),
    path.resolve(__dirname, "site", "vite.config.js"),
    path.resolve(__dirname, "site", "src"),
    path.resolve(__dirname, "site", "scripts", "scope-css.mjs"),
    path.resolve(__dirname, "docs"),
  ];
  const anyNewer = (target) => {
    const stat = fs.statSync(target);
    if (stat.isFile()) return stat.mtimeMs > distMtime;
    return fs.readdirSync(target, { withFileTypes: true }).some((entry) => {
      if (entry.name === "node_modules") return false;
      return anyNewer(path.join(target, entry.name));
    });
  };
  for (const target of watchPaths) {
    if (!fs.existsSync(target)) continue;
    if (anyNewer(target)) return true;
  }
  return false;
}

if (process.argv.includes("--build-only")) {
  buildSite({ allowExistingFallback: true });
  process.exit(0);
}

if (!hasReactHome()) {
  buildSite({ allowExistingFallback: false });
} else if (isBuildStale()) {
  buildSite({ allowExistingFallback: true });
}

const server = http.createServer((req, res) => {
  const method = req.method || "GET";
  if (method !== "GET" && method !== "HEAD") {
    res.writeHead(405, { "Content-Type": "text/plain; charset=utf-8" });
    res.end("Method Not Allowed");
    return;
  }

  let parsedUrl;
  try {
    parsedUrl = new URL(req.url || "/", `http://127.0.0.1:${PORT}`);
  } catch {
    res.writeHead(400, { "Content-Type": "text/plain; charset=utf-8" });
    res.end("Bad Request");
    return;
  }

  const { status, filePath } = resolveFilePath(parsedUrl.pathname);

  if (status === 200 && filePath) {
    sendFile(res, filePath, 200, method);
    return;
  }

  if (status === 404) {
    const notFoundPage = path.join(SITE_DIR, "404.html");
    if (fs.existsSync(notFoundPage)) {
      sendFile(res, notFoundPage, 404, method);
      return;
    }
  }

  res.writeHead(status, { "Content-Type": "text/plain; charset=utf-8" });
  res.end(status === 400 ? "Bad Request" : status === 403 ? "Forbidden" : "Not Found");
});

server.on("error", (err) => {
  console.error("Cutline preview server error:", err);
  process.exit(1);
});

server.listen(PORT, HOST, () => {
  console.log(`Cutline preview server listening on http://${HOST}:${PORT}`);
});

function shutdown() {
  server.close(() => process.exit(0));
}

process.on("SIGINT", shutdown);
process.on("SIGTERM", shutdown);
