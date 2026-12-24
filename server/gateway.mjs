#!/usr/bin/env node
// fenix-obsidian TLS 网关（Node ≥ 18，零 npm 依赖）。
// TLS 终结 + PROXY v2 真实来源 IP + 会话登录（HttpOnly; Secure; SameSite=Strict）
// + /api/* 精确白名单反代 fob API + 其余路径（含 WebSocket upgrade）反代 markport
// + viewer.writable 写策略 + 资料库离线页。

import fs from "node:fs";
import http from "node:http";
import https from "node:https";
import crypto from "node:crypto";
import { fileURLToPath } from "node:url";
import { createProxyProtocolFront, makeRealIpResolver } from "./proxy-protocol.mjs";
import { RateLimiter } from "./ratelimit.mjs";

// fob API 精确路径白名单（markport 同占 /api/*，按精确路径区分两个上游）
const API_PROXY_PATHS = new Set([
  "/api/search", "/api/read", "/api/render", "/api/list", "/api/tags",
  "/api/links", "/api/backlinks", "/api/open", "/api/add", "/api/index", "/api/status",
]);
function isApiProxyPath(pathname) {
  if (API_PROXY_PATHS.has(pathname)) return true;
  return pathname === "/api/auth/session" || pathname.startsWith("/api/auth/session/");
}

// markport 写动词（viewer.writable=false 时拦截；POST /api/vaults/open 除外）
function isViewerWriteVerb(method, pathname) {
  if (method === "POST" && pathname === "/api/vaults/open") return false;
  if ((method === "PUT" || method === "POST" || method === "DELETE") && pathname.startsWith("/api/fs/")) return true;
  if (method === "POST" && (pathname === "/api/vaults/move" || pathname === "/api/vaults/remove")) return true;
  return false;
}

// ── 极简 YAML 子集解析（server.yaml 是两层内嵌映射 + 标量，够用）──
function parseScalar(v) {
  if (/^-?\d+$/.test(v)) return parseInt(v, 10);
  if (v === "true") return true;
  if (v === "false") return false;
  if ((v.startsWith('"') && v.endsWith('"')) || (v.startsWith("'") && v.endsWith("'"))) {
    return v.slice(1, -1);
  }
  return v;
}

export function parseSimpleYaml(text) {
  const root = {};
  const stack = [{ indent: -1, obj: root }];
  for (const rawLine of text.split(/\r?\n/)) {
    const line = rawLine.replace(/(^|\s)#.*$/, "").replace(/\t/g, "  ");
    if (!line.trim() || line.trim().startsWith("#")) continue;
    const indent = line.match(/^ */)[0].length;
    const m = line.trim().match(/^"?([^":]+?)"?\s*:\s*(.*)$/);
    if (!m) continue;
    const key = m[1].trim();
    const val = m[2].trim();
    while (stack.length > 1 && indent <= stack[stack.length - 1].indent) stack.pop();
    const top = stack[stack.length - 1].obj;
    if (val === "") {
      const child = {};
      top[key] = child;
      stack.push({ indent, obj: child });
    } else {
      top[key] = parseScalar(val);
    }
  }
  return root;
}

function expandTilde(p) {
  if (!p) return p;
  const home = process.env.HOME || "";
  return p.startsWith("~/") ? home + p.slice(1) : p;
}

export function loadConfig(configPath) {
  const raw = fs.readFileSync(configPath, "utf8");
  const cfg = parseSimpleYaml(raw);
  return {
    gateway: {
      host: cfg.gateway?.host ?? "127.0.0.1",
      port: cfg.gateway?.port ?? 27123,
    },
    api: {
      host: cfg.api?.host ?? "127.0.0.1",
      port: cfg.api?.port ?? 27124,
    },
    viewer: {
      host: cfg.viewer?.host ?? "127.0.0.1",
      port: cfg.viewer?.port ?? 27125,
      writable: cfg.viewer?.writable !== false,
    },
    tls: {
      cert: expandTilde(cfg.tls?.cert),
      key: expandTilde(cfg.tls?.key),
    },
    internalSecret: cfg.internal_secret ?? "",
  };
}

// ── 会话校验（正向结果缓存 30s；撤销后 ≤30s 失效）──────────────────
export class SessionCache {
  constructor(apiCfg, internalSecret, ttlMs = 30_000) {
    this.apiCfg = apiCfg;
    this.internalSecret = internalSecret;
    this.ttlMs = ttlMs;
    this.cache = new Map(); // sid -> {ok, until}
  }

  invalidate(sid) {
    this.cache.delete(sid);
  }

  async check(sid) {
    if (!sid) return false;
    const now = Date.now();
    const hit = this.cache.get(sid);
    if (hit && hit.until > now) return hit.ok;
    const ok = await this._checkRemote(sid);
    this.cache.set(sid, { ok, until: now + this.ttlMs });
    return ok;
  }

  _checkRemote(sid) {
    return new Promise((resolve) => {
      const req = http.request(
        {
          host: this.apiCfg.host,
          port: this.apiCfg.port,
          method: "GET",
          path: `/api/auth/session/${encodeURIComponent(sid)}`,
          headers: { "X-Fob-Internal": this.internalSecret },
          timeout: 5000,
        },
        (res) => {
          res.resume();
          resolve(res.statusCode === 200);
        }
      );
      req.on("error", () => resolve(false));
      req.on("timeout", () => {
        req.destroy();
        resolve(false);
      });
      req.end();
    });
  }
}

// ── 离线轮询（≤10s）─────────────────────────────────────────────────
export class DiskMonitor {
  constructor(apiCfg, internalSecret, intervalMs = 10_000) {
    this.apiCfg = apiCfg;
    this.internalSecret = internalSecret;
    this.intervalMs = intervalMs;
    this.diskOnline = true; // 未知时假定在线，第一次轮询后修正
    this.timer = null;
  }

  pollOnce() {
    return new Promise((resolve) => {
      const req = http.request(
        {
          host: this.apiCfg.host,
          port: this.apiCfg.port,
          method: "GET",
          path: "/api/status",
          headers: { "X-Fob-Internal": this.internalSecret },
          timeout: 5000,
        },
        (res) => {
          let data = "";
          res.on("data", (c) => (data += c));
          res.on("end", () => {
            try {
              const payload = JSON.parse(data);
              this.diskOnline = payload.disk === "ok";
              resolve(this.diskOnline);
            } catch {
              resolve(null);
            }
          });
        }
      );
      req.on("error", () => resolve(null));
      req.on("timeout", () => {
        req.destroy();
        resolve(null);
      });
      req.end();
    });
  }

  start() {
    const tick = async () => {
      await this.pollOnce();
      this.timer = setTimeout(tick, this.intervalMs);
    };
    tick();
  }

  stop() {
    if (this.timer) clearTimeout(this.timer);
  }
}

// ── 网关 ────────────────────────────────────────────────────────────
const LOGIN_PAGE = `<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>资料库登录</title>
<meta name="viewport" content="width=device-width, initial-scale=1"></head>
<body style="font-family:system-ui,sans-serif;max-width:22rem;margin:15vh auto;text-align:center">
<h2>fenix-obsidian 资料库</h2>
<form method="post" action="/login">
<p><input name="username" type="text" placeholder="用户名" autocomplete="username" style="width:100%;padding:.5rem" autofocus required></p>
<p><input name="password" type="password" placeholder="密码" autocomplete="current-password" style="width:100%;padding:.5rem" required></p>
<p style="text-align:left;font-size:.9rem"><label><input type="checkbox" name="remember" value="on"> 记住我（30 天内免登录）</label></p>
<p><button type="submit" style="width:100%;padding:.5rem">登录</button></p>
</form>
<p style="color:#888;font-size:.85rem">凭据由服务器管理员设置：fob passwd &lt;用户名&gt;</p>
</body></html>`;

const OFFLINE_PAGE = `<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>资料库离线</title>
<meta http-equiv="refresh" content="15"></head>
<body style="font-family:system-ui,sans-serif;margin:20vh auto;max-width:24rem;text-align:center">
<h2>资料库离线</h2>
<p>USB 资料盘未插在服务器上；插回后本页自动恢复。</p>
</body></html>`;

export async function createGateway(cfg, deps = {}) {
  const limiter = deps.limiter ?? new RateLimiter({});
  const sessions = deps.sessions ?? new SessionCache(cfg.api, cfg.internalSecret);
  const disk = deps.disk ?? new DiskMonitor(cfg.api, cfg.internalSecret);
  const now = () => new Date().toISOString();

  function getSid(req) {
    const cookie = req.headers.cookie ?? "";
    const m = cookie.match(/(?:^|;\s*)fob_session=([A-Za-z0-9_\-]+)/);
    return m ? m[1] : null;
  }

  function send(res, status, body, headers = {}) {
    res.writeHead(status, { "Content-Length": Buffer.byteLength(body), ...headers });
    res.end(body);
  }

  function sendJson(res, status, payload, headers = {}) {
    send(res, status, JSON.stringify(payload), { "Content-Type": "application/json; charset=utf-8", ...headers });
  }

  async function proxyTo(upstream, req, res, realIp, rid) {
    const headers = { ...req.headers };
    // 覆盖写入（防伪造审计 IP），不透传客户端自带同名头
    headers["x-fob-forwarded-for"] = realIp;
    headers["x-fob-request-id"] = rid;
    headers.host = `${upstream.host}:${upstream.port}`;
    const preq = http.request(
      {
        host: upstream.host,
        port: upstream.port,
        method: req.method,
        path: req.url,
        headers,
      },
      (pres) => {
        res.writeHead(pres.statusCode ?? 502, pres.headers);
        pres.pipe(res);
      }
    );
    preq.on("error", () => {
      if (!res.headersSent) {
        send(res, 502, `<!doctype html><html lang="zh-CN"><meta charset="utf-8"><h2>上游服务不可用</h2>`);
      } else {
        res.destroy();
      }
    });
    req.pipe(preq);
  }

  function apiJson(payload, { headers } = {}) {
    // 调 API 内部端点的 JSON POST
    return new Promise((resolve) => {
      const body = JSON.stringify(payload);
      const req = http.request(
        {
          host: cfg.api.host,
          port: cfg.api.port,
          method: "POST",
          path: "/api/auth/session",
          headers: {
            ...headers,
            "Content-Type": "application/json",
            "Content-Length": Buffer.byteLength(body),
            "X-Fob-Internal": cfg.internalSecret,
          },
          timeout: 5000,
        },
        (res) => {
          let data = "";
          res.on("data", (c) => (data += c));
          res.on("end", () => {
            try {
              resolve({ status: res.statusCode, payload: JSON.parse(data) });
            } catch {
              resolve({ status: res.statusCode, payload: null });
            }
          });
        }
      );
      req.on("error", () => resolve({ status: 0, payload: null }));
      req.on("timeout", () => {
        req.destroy();
        resolve({ status: 0, payload: null });
      });
      req.end(body);
    });
  }

  async function handleRequest(req, res) {
    const rid = crypto.randomUUID().replaceAll("-", "").slice(0, 12);
    const realIp = resolver.get(req.socket) ?? req.socket.remoteAddress ?? "127.0.0.1";
    const u = new URL(req.url, "http://internal");
    const pathname = u.pathname;
    const gate = limiter.check(realIp);
    if (!gate.allowed) {
      sendJson(res, 429, { error: { code: "rate_limited", message: "触发限流 / 防爆破退避", retry_after_s: gate.retryAfterS } },
        { "Retry-After": String(gate.retryAfterS), "X-Fob-Request-Id": rid });
      return;
    }

    // 1) 健康检查（免鉴权）
    if (pathname === "/healthz") {
      sendJson(res, 200, { ok: true }, { "X-Fob-Request-Id": rid });
      return;
    }

    // 2) 登录 / 登出
    if (pathname === "/login" && req.method === "GET") {
      send(res, 200, LOGIN_PAGE, { "Content-Type": "text/html; charset=utf-8", "X-Frame-Options": "DENY", "X-Fob-Request-Id": rid });
      return;
    }
    if (pathname === "/login" && req.method === "POST") {
      const chunks = [];
      let size = 0;
      for await (const c of req) {
        size += c.length;
        if (size > 8192) break;
        chunks.push(c);
      }
      const body = Buffer.concat(chunks).toString("utf8");
      const form = new URLSearchParams(body);
      const username = form.get("username") ?? "";
      // 浏览器登录：用户名/密码（remember 决定会话时长）；兼容旧客户端直接提交 token
      // 带上真实来源 IP：登录会话与审计记录的是客户端而非网关自己的 127.0.0.1
      const fwd = { headers: { "X-Fob-Forwarded-For": realIp } };
      const result = username
        ? await apiJson({ username, password: form.get("password") ?? "", remember: form.get("remember") === "on" }, fwd)
        : await apiJson({ token: form.get("token") ?? "" }, fwd);
      if (result.status === 200 && result.payload?.sid) {
        const sid = result.payload.sid;
        limiter.recordSuccess(realIp);
        const maxAge = Number.isFinite(result.payload.max_age_s) ? result.payload.max_age_s : 7 * 86400;
        send(res, 302, "", {
          Location: await vaultEntryPath(),
          "Set-Cookie": `fob_session=${sid}; HttpOnly; Secure; SameSite=Strict; Path=/; Max-Age=${maxAge}`,
          "X-Fob-Request-Id": rid,
        });
        return;
      }
      const delay = limiter.recordFailure(realIp);
      sendJson(res, result.status === 401 ? 401 : 502,
        { error: { code: "unauthorized", message: username ? "用户名或密码错误" : "token 无效或已撤销", retry_after_s: delay || undefined } },
        { "X-Fob-Request-Id": rid, ...(delay ? { "Retry-After": String(delay) } : {}) });
      return;
    }
    if (pathname === "/logout" && req.method === "POST") {
      const sid = getSid(req);
      if (sid) {
        sessions.invalidate(sid);
        await new Promise((resolve) => {
          const preq = http.request(
            {
              host: cfg.api.host,
              port: cfg.api.port,
              method: "DELETE",
              path: `/api/auth/session/${encodeURIComponent(sid)}`,
              headers: { "X-Fob-Internal": cfg.internalSecret },
              timeout: 5000,
            },
            (pres) => {
              pres.resume();
              pres.on("end", resolve);
            }
          );
          preq.on("error", resolve);
          preq.end();
        });
      }
      send(res, 302, "", {
        Location: "/login",
        "Set-Cookie": "fob_session=; HttpOnly; Secure; SameSite=Strict; Path=/; Max-Age=0",
        "X-Fob-Request-Id": rid,
      });
      return;
    }

    // 3) fob API 精确白名单：要求带 Authorization: Bearer（API 自行校验值），透传
    if (isApiProxyPath(pathname)) {
      if (!/^Bearer\s+\S/.test(req.headers.authorization ?? "")) {
        sendJson(res, 401, { error: { code: "unauthorized", message: "缺少 Bearer token" } }, { "X-Fob-Request-Id": rid });
        return;
      }
      proxyTo(cfg.api, req, res, realIp, rid);
      return;
    }

    // 4) 其余路径：会话 cookie 必须
    const sid = getSid(req);
    const sessionOk = sid ? await sessions.check(sid) : false;
    if (!sessionOk) {
      send(res, 302, "", { Location: "/login", "X-Fob-Request-Id": rid });
      return;
    }

    // 5) markport 写策略
    if (!cfg.viewer.writable && isViewerWriteVerb(req.method, pathname)) {
      sendJson(res, 403, { error: { code: "forbidden", message: "查看器处于只读模式" } }, { "X-Fob-Request-Id": rid });
      return;
    }

    // 6) 资料库离线页
    if (!disk.diskOnline) {
      send(res, 503, OFFLINE_PAGE, { "Content-Type": "text/html; charset=utf-8", "Retry-After": "15", "X-Fob-Request-Id": rid });
      return;
    }

    // 7) 透传 markport（含 /api/* 的 markport 自身路径）
    proxyTo(cfg.viewer, req, res, realIp, rid);
  }

  async function handleUpgrade(req, socket, head) {
    const realIp = resolver.get(socket) ?? socket.remoteAddress ?? "127.0.0.1";
    const u = new URL(req.url, "http://internal");
    const sid = getSid(req);
    const sessionOk = sid ? await sessions.check(sid) : false;
    if (!sessionOk) {
      socket.write("HTTP/1.1 302 Found\r\nLocation: /login\r\nConnection: close\r\n\r\n");
      socket.destroy();
      return;
    }
    if (!disk.diskOnline) {
      socket.write("HTTP/1.1 503 Service Unavailable\r\nConnection: close\r\n\r\n");
      socket.destroy();
      return;
    }
    const headers = { ...req.headers };
    headers["x-fob-forwarded-for"] = realIp;
    headers["x-fob-request-id"] = crypto.randomUUID().replaceAll("-", "").slice(0, 12);
    headers.host = `${cfg.viewer.host}:${cfg.viewer.port}`;
    const preq = http.request({
      host: cfg.viewer.host,
      port: cfg.viewer.port,
      method: req.method,
      path: req.url,
      headers,
    });
    preq.on("upgrade", (pres, upstreamSocket, upstreamHead) => {
      const lines = ["HTTP/1.1 101 Switching Protocols"];
      for (const [k, v] of Object.entries(pres.headers)) {
        if (v !== undefined) lines.push(`${k}: ${Array.isArray(v) ? v.join(", ") : v}`);
      }
      socket.write(lines.join("\r\n") + "\r\n\r\n");
      if (upstreamHead?.length) socket.write(upstreamHead);
      upstreamSocket.pipe(socket);
      socket.pipe(upstreamSocket);
      const die = () => {
        upstreamSocket.destroy();
        socket.destroy();
      };
      upstreamSocket.on("error", die);
      socket.on("error", die);
    });
    preq.on("response", (pres) => {
      // 上游拒绝 upgrade：原样回写状态
      const lines = [`HTTP/1.1 ${pres.statusCode} ${pres.statusMessage ?? ""}`];
      for (const [k, v] of Object.entries(pres.headers)) {
        if (v !== undefined) lines.push(`${k}: ${Array.isArray(v) ? v.join(", ") : v}`);
      }
      socket.write(lines.join("\r\n") + "\r\n\r\n");
      socket.destroy();
    });
    preq.on("error", () => socket.destroy());
    preq.end();
  }

  const tlsServer = https.createServer(
    { cert: fs.readFileSync(cfg.tls.cert), key: fs.readFileSync(cfg.tls.key) },
    (req, res) => {
      handleRequest(req, res).catch((e) => {
        if (!res.headersSent) {
          send(res, 500, `<!doctype html><html lang="zh-CN"><meta charset="utf-8"><h2>网关内部错误</h2>`);
        } else {
          res.destroy();
        }
      });
    }
  );
  tlsServer.on("upgrade", handleUpgrade);
  // TLS 服务真实监听内部回环端口；front 解析 PROXY v2 后中继（Node ≥ 19 不支持 emit 注入）
  const resolver = makeRealIpResolver();
  await new Promise((resolve, reject) => {
    tlsServer.once("error", reject);
    tlsServer.listen(0, "127.0.0.1", () => {
      tlsServer.removeListener("error", reject);
      resolve();
    });
  });
  const tlsPort = tlsServer.address().port;
  const front = createProxyProtocolFront("127.0.0.1", tlsPort, resolver);

  // 登录后的落点：viewer 注册表恰有一个已打开的 vault 时直接给 /vault/<id> 深链。
  // 否则 Obsidian 移动端首开落在引导页，用户一点「Create new vault」就会在浏览器
  // 本地（OPFS）建出一个与资料库无关的空 vault，并被记为「上次打开」——之后访问
  // / 永远进的是那个空壳。注册表为空 / 多个 vault / viewer 不可达时保持落 /。
  function vaultEntryPath() {
    return new Promise((resolve) => {
      const req = http.request(
        { host: cfg.viewer.host, port: cfg.viewer.port, method: "GET", path: "/api/vaults/list", timeout: 2000 },
        (pres) => {
          let data = "";
          pres.on("data", (c) => (data += c));
          pres.on("end", () => {
            try {
              const list = JSON.parse(data);
              // 兼容 {id: {...}} 映射与 {vaults: [{id, ...}]} 数组两种形态
              const items = Array.isArray(list?.vaults)
                ? list.vaults
                : Object.entries(list || {}).filter(([k]) => k !== "vaults").map(([id, v]) => ({ id, ...v }));
              const open = items.filter((v) => v && v.id && v.open !== false);
              resolve(open.length === 1 ? `/vault/${encodeURIComponent(open[0].id)}` : "/");
            } catch {
              resolve("/");
            }
          });
        }
      );
      req.on("error", () => resolve("/"));
      req.on("timeout", () => {
        req.destroy();
        resolve("/");
      });
      req.end();
    });
  }

  return { tlsServer, front, sessions, disk, limiter, resolver };
}

export async function main(argv = process.argv.slice(2)) {
  let configPath = process.env.FOBSERVER_CONFIG;
  for (let i = 0; i < argv.length; i++) {
    if (argv[i] === "--config") configPath = argv[i + 1];
  }
  if (!configPath) {
    configPath = expandTilde("~/.config/fenix-obsidian/server.yaml");
  }
  const cfg = loadConfig(configPath);
  const gw = await createGateway(cfg);
  gw.disk.start();
  await new Promise((resolve, reject) => {
    gw.front.listen(cfg.gateway.port, cfg.gateway.host, resolve);
    gw.front.on("error", reject);
  });
  const actualPort = gw.front.address().port;
  const close = () => {
    gw.disk.stop();
    gw.front.close();
    gw.tlsServer.close();
  };
  process.on("SIGTERM", close);
  process.on("SIGINT", close);
  console.log(JSON.stringify({
    ok: true,
    listening: `${cfg.gateway.host}:${actualPort}`,
    api: `${cfg.api.host}:${cfg.api.port}`,
    viewer: `${cfg.viewer.host}:${cfg.viewer.port}`,
    writable: cfg.viewer.writable,
  }));
}

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) {
  main().catch((e) => { console.error(e); process.exit(1); });
}
