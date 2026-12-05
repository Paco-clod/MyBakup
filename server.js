"use strict";

const http = require("http");
const fs = require("fs");
const path = require("path");
const { PRACTITIONERS, extractRequest, missingInformation, detectEmergency, rankPractitioners } = require("./src/core");

const publicDir = path.join(__dirname, "public");
const port = Number(process.env.PORT) || 3000;

const mimeTypes = {
  ".html": "text/html; charset=utf-8",
  ".css": "text/css; charset=utf-8",
  ".js": "application/javascript; charset=utf-8",
  ".png": "image/png",
  ".jpg": "image/jpeg",
  ".jpeg": "image/jpeg",
  ".svg": "image/svg+xml",
};

function sendJson(res, status, value) {
  res.writeHead(status, { "Content-Type": "application/json; charset=utf-8" });
  res.end(JSON.stringify(value));
}

function readJson(req) {
  return new Promise((resolve, reject) => {
    let body = "";
    req.on("data", chunk => { body += chunk; if (body.length > 1e6) req.destroy(); });
    req.on("end", () => {
      try { resolve(body ? JSON.parse(body) : {}); } catch (error) { reject(error); }
    });
  });
}

const server = http.createServer(async (req, res) => {
  const url = new URL(req.url, `http://${req.headers.host || "localhost"}`);

  if (req.method === "POST" && url.pathname === "/api/intake") {
    try {
      const body = await readJson(req);
      const request = extractRequest(body.message || "", body.request || {});
      const missing = missingInformation(request);
      sendJson(res, 200, { request, missing, emergency: detectEmergency(body.message || "") || Boolean(request.emergency) });
    } catch {
      sendJson(res, 400, { error: "JSON invalide" });
    }
    return;
  }

  if (req.method === "POST" && url.pathname === "/api/match") {
    try {
      const body = await readJson(req);
      sendJson(res, 200, { practitioners: rankPractitioners(body.practitioners || PRACTITIONERS, body.request || {}) });
    } catch {
      sendJson(res, 400, { error: "JSON invalide" });
    }
    return;
  }

  if (req.method === "GET" && url.pathname === "/api/practitioners") {
    sendJson(res, 200, { practitioners: PRACTITIONERS });
    return;
  }

  if (req.method === "GET" && url.pathname === "/favicon.ico") {
    const favicon = path.join(publicDir, "assets", "mybakup_logo.png");
    res.writeHead(200, { "Content-Type": "image/png" });
    fs.createReadStream(favicon).pipe(res);
    return;
  }

  const requested = url.pathname === "/" ? "index.html" : url.pathname.slice(1);
  const file = path.join(publicDir, requested);
  if (!file.startsWith(publicDir) || !fs.existsSync(file) || fs.statSync(file).isDirectory()) {
    sendJson(res, 404, { error: "Page non trouvée" });
    return;
  }
  res.writeHead(200, {
    "Content-Type": mimeTypes[path.extname(file).toLowerCase()] || "application/octet-stream",
  });
  fs.createReadStream(file).pipe(res);
});

if (require.main === module) {
  server.listen(port, () => console.log(`MyBakup available at http://localhost:${port}`));
}

module.exports = server;
