// 网关集成测试：测试 API + 假 markport + 自签 TLS + PROXY v2 客户端。
import test from "node:test";
import { after } from "node:test";
import assert from "node:assert/strict";
import http from "node:http";
import https from "node:https";
import net from "node:net";
import tls from "node:tls";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { execFileSync } from "node:child_process";

import { createGateway, loadConfig, parseSimpleYaml } from "../gateway.mjs";
import { buildProxyV2 } from "../proxy-protocol.mjs";

// ── 基础设施 ────────────────────────────────────────────────────────
function genCert(dir) {
  const cert = path.join(dir, "cert.pem");
  const key = path.join(dir, "key.pem");
  execFileSync("openssl", [
    "req", "-x509", "-newkey", "rsa:2048", "-keyout", key, "-out", cert,
    "-days", "30", "-nodes", "-subj", "/CN=localhost",
    "-addext", "subjectAltName=DNS:localhost,IP:127.0.0.1",
  ], { stdio: "ignore", timeout: 30000 });
  return { cert, key };
}

/** 假 fob API：会话内部端点 + /api/status + /api/search + /api/index */
function fakeApi() {
  const state = { revoked: new Set(), disk: "ok", lastSearchHeaders: null, lastIndex: null };
  const server = http.createServer((req, res) => {
    const internal = req.headers["x-fob-internal"] === "test-secret";
    let body = "";
    req.on("data", (c) => (body += c));
    req.on("end", () => {
      if (req.url === "/api/status" && req.method === "GET") {
        if (!internal) {
          const authz = req.headers.authorization ?? "";
          if (!/^Bearer\s+\S/.test(authz)) {
            res.writeHead(401, { "Content-Type": "application/json" });
            res.end(JSON.stringify({ error: { code: "unauthorized" } }));
            return;
          }
        }
        res.writeHead(200, { "Content-Type": "application/json" });
        res.end(JSON.stringify({ ok: state.disk === "ok", disk: state.disk, vault: "fenix" }));
        return;
      }
      if (req.url === "/api/auth/session" && req.method === "POST") {
        if (!internal) {
          res.writeHead(403, { "Content-Type": "application/json" });
          res.end(JSON.stringify({ error: { code: "forbidden" } }));
          return;
        }
        let payload = {};
        try {
          payload = JSON.parse(body || "{}");
        } catch {}
        if (payload.token === "tok-good") {
          const sid = "sid-" + Math.random().toString(36).slice(2, 10);
          res.writeHead(200, { "Content-Type": "application/json" });
          res.end(JSON.stringify({ sid, expires_at: "2030-01-01T00:00:00+00:00" }));
        } else if (payload.username && payload.password === "pw-good") {
          const sid = "sid-" + Math.random().toString(36).slice(2, 10);
          server.lastFwd = req.headers["x-fob-forwarded-for"] || "";
          res.writeHead(200, { "Content-Type": "application/json" });
          res.end(JSON.stringify({ sid, expires_at: "2030-01-01T00:00:00+00:00", max_age_s: payload.remember ? 30 * 86400 : 7 * 86400 }));
        } else {
          res.writeHead(401, { "Content-Type": "application/json" });
          res.end(JSON.stringify({ error: { code: "unauthorized" } }));
        }
        return;
      }
      const m = req.url.match(/^\/api\/auth\/session\/(.+)$/);
      if (m) {
        const sid = decodeURIComponent(m[1]);
        if (req.method === "GET") {
          if (sid.startsWith("sid-") && !state.revoked.has(sid)) {
            res.writeHead(200, { "Content-Type": "application/json" });
            res.end(JSON.stringify({ principal: "设备", scopes: ["search", "read"] }));
          } else {
            res.writeHead(404, { "Content-Type": "application/json" });
            res.end(JSON.stringify({ error: { code: "not_found" } }));
          }
          return;
        }
        if (req.method === "DELETE") {
          state.revoked.add(sid);
          res.writeHead(204);
          res.end();
          return;
        }
      }
      if (req.url === "/api/search" && req.method === "POST") {
        state.lastSearchHeaders = req.headers;
        res.writeHead(200, { "Content-Type": "application/json" });
        res.end(JSON.stringify({ query: "x", mode_used: "lexical", took_ms: 1, hits: [] }));
        return;
      }
      if (req.url === "/api/index" && req.method === "POST") {
        state.lastIndex = { headers: req.headers, body };
        res.writeHead(200, { "Content-Type": "application/json" });
        res.end(JSON.stringify({ ok: true }));
        return;
      }
      res.writeHead(404, { "Content-Type": "application/json" });
      res.end(JSON.stringify({ error: { code: "not_found" } }));
    });
  });
  return { server, state };
}

/** 假 markport：应用壳 + /api/fs 读写 + /api/vaults/* + WebSocket echo upgrade */
function fakeViewer({ vaultsList = { vaults: [] } } = {}) {
  const state = { vaultsList }; // 测试可中途改写注册表响应
  const server = http.createServer((req, res) => {
    let body = "";
    req.on("data", (c) => (body += c));
    req.on("end", () => {
      if (req.url === "/" || req.url.startsWith("/vault/")) {
        res.writeHead(200, { "Content-Type": "text/html" });
        res.end('<!doctype html><html><body><div id="app">markport-shell</div></body></html>');
        return;
      }
      if (req.url === "/api/vaults/list") {
        res.writeHead(200, { "Content-Type": "application/json" });
        res.end(JSON.stringify(state.vaultsList));
        return;
      }
      if (req.url === "/api/vaults/open" && req.method === "POST") {
        res.writeHead(200, { "Content-Type": "application/json" });
        res.end(JSON.stringify({ ok: true }));
        return;
      }
      if (req.url.startsWith("/api/fs/")) {
        res.writeHead(200, { "Content-Type": "application/json" });
        res.end(JSON.stringify({ op: req.method + " " + req.url, body }));
        return;
      }
      res.writeHead(404);
      res.end("nf");
    });
  });
  server.on("upgrade", (req, socket, head) => {
    socket.write("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n\r\n");
    if (head?.length) socket.write(head);
    socket.on("data", (d) => socket.write(d)); // echo
    socket.on("error", () => socket.destroy());
  });
  server.state = state;
  return server;
}

function writeConfig(dir, { cert, key, apiPort, viewerPort, writable = true }) {
  const cfgPath = path.join(dir, "server.yaml");
  fs.writeFileSync(cfgPath, `
api:
  host: "127.0.0.1"
  port: ${apiPort}
gateway:
  host: "127.0.0.1"
  port: 27123
viewer:
  host: "127.0.0.1"
  port: ${viewerPort}
  writable: ${writable ? "true" : "false"}
tls:
  cert: "${cert}"
  key: "${key}"
internal_secret: "test-secret"
`);
  return cfgPath;
}

async function startGateway(opts) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "fob-gw-"));
  const { cert, key } = genCert(dir);
  const cfgPath = writeConfig(dir, { cert, key, ...opts });
  const cfg = loadConfig(cfgPath);
  const gw = await createGateway(cfg);
  await new Promise((r) => gw.front.listen(0, "127.0.0.1", r));
  const port = gw.front.address().port;
  return { gw, port, cert, cfgPath, dir };
}

function httpsGet(port, reqPath, { method = "GET", headers = {}, body = null } = {}) {
  return new Promise((resolve, reject) => {
    const req = https.request(
      {
        host: "127.0.0.1",
        port,
        method,
        path: reqPath,
        headers,
        rejectUnauthorized: false,
      },
      (res) => {
        let data = "";
        res.on("data", (c) => (data += c));
        res.on("end", () => resolve({ status: res.statusCode, headers: res.headers, body: data }));
      }
    );
    req.on("error", reject);
    if (body !== null) req.write(body);
    req.end();
  });
}

/** PROXY v2 + TLS 客户端：先发 PROXY 头，再在其上做 TLS。 */
function proxiedHttps(port, srcIp, reqPath, { method = "GET", headers = {}, body = null } = {}) {
  return new Promise((resolve, reject) => {
    const raw = net.connect(port, "127.0.0.1", () => {
      raw.write(buildProxyV2(srcIp));
      const tlsSock = tls.connect(
        { socket: raw, servername: "localhost", rejectUnauthorized: false },
        () => {
          const bodyStr = body ?? "";
          const reqLines = [
            `${method} ${reqPath} HTTP/1.1`,
            "Host: localhost",
            ...Object.entries(headers).map(([k, v]) => `${k}: ${v}`),
            `Content-Length: ${Buffer.byteLength(bodyStr)}`,
            "Connection: close",
          ];
          tlsSock.write(reqLines.join("\r\n") + "\r\n\r\n" + bodyStr);
        }
      );
      let data = "";
      tlsSock.on("data", (d) => (data += d.toString()));
      tlsSock.on("end", () => resolve({ raw: data }));
      tlsSock.on("error", reject);
    });
    raw.on("error", reject);
  });
}

test("gateway: healthz / 登录 / 会话 / 反代 / WS / 只读 / 离线 / 限流 / PROXY 真实 IP", async (t) => {
  const api = fakeApi();
  await new Promise((r) => api.server.listen(0, "127.0.0.1", r));
  const viewer = fakeViewer();
  await new Promise((r) => viewer.listen(0, "127.0.0.1", r));
  const apiPort = api.server.address().port;
  const viewerPort = viewer.address().port;

  const { gw, port, dir } = await startGateway({ apiPort, viewerPort });

  t.after(async () => {
    gw.front.closeAllConnections?.();
    gw.front.close();
    gw.tlsServer.closeAllConnections?.();
    gw.tlsServer.close();
    api.server.closeAllConnections?.();
    api.server.close();
    viewer.closeAllConnections?.();
    viewer.close();
    https.globalAgent?.destroy?.();
    fs.rmSync(dir, { recursive: true, force: true });
  });

  // 1) /healthz 免鉴权
  {
    const r = await httpsGet(port, "/healthz");
    assert.equal(r.status, 200);
    assert.equal(JSON.parse(r.body).ok, true);
  }

  // 2) 未登录访问 / → 302 /login
  {
    const r = await httpsGet(port, "/");
    assert.equal(r.status, 302);
    assert.equal(r.headers.location, "/login");
  }

  // 3) /login 页面无第三方资源
  {
    const r = await httpsGet(port, "/login");
    assert.equal(r.status, 200);
    assert.match(r.body, /<form/);
    assert.ok(!r.body.includes("http://") && !r.body.includes("https://"), "登录页不得引用第三方资源");
  }

  // 4) 无效 token 登录 → 401
  {
    const r = await httpsGet(port, "/login", {
      method: "POST",
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body: "token=tok-bad",
    });
    assert.equal(r.status, 401);
  }

  // 5) 有效 token 登录 → 302 + cookie（HttpOnly; Secure; SameSite=Strict）
  let cookie;
  {
    const r = await httpsGet(port, "/login", {
      method: "POST",
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body: "token=tok-good",
    });
    assert.equal(r.status, 302);
    cookie = (r.headers["set-cookie"] ?? []).join("; ");
    assert.match(cookie, /fob_session=sid-/);
    assert.match(cookie, /HttpOnly/);
    assert.match(cookie, /Secure/);
    assert.match(cookie, /SameSite=Strict/);
  }

  // 6) 带 cookie 访问 / → 200 markport 应用壳
  {
    const r = await httpsGet(port, "/", { headers: { Cookie: cookie } });
    assert.equal(r.status, 200);
    assert.match(r.body, /<div id="app"/);
  }

  // 7) API 白名单：无 Bearer → 网关 401；带 Bearer → 透传且覆盖 X-Fob-Forwarded-For
  {
    const r = await httpsGet(port, "/api/search", { method: "POST", headers: { Cookie: cookie }, body: "{}" });
    assert.equal(r.status, 401, "API 白名单路径必须要求 Bearer");
  }
  {
    const r = await httpsGet(port, "/api/search", {
      method: "POST",
      headers: { Authorization: "Bearer fob_x", "X-Fob-Forwarded-For": "6.6.6.6" },
      body: "{}",
    });
    assert.equal(r.status, 200);
    const fwd = api.state.lastSearchHeaders?.["x-fob-forwarded-for"];
    assert.equal(fwd, "127.0.0.1", "网关必须覆盖写入真实 IP，不透传客户端伪造头");
    assert.equal(api.state.lastSearchHeaders?.authorization, "Bearer fob_x", "Authorization 必须透传");
  }

  // 8) PROXY v2 真实 IP：TLS 前发 PROXY 头 → API 收到 203.0.113.5
  {
    const r = await proxiedHttps(port, "203.0.113.5", "/api/search", {
      method: "POST",
      headers: { Authorization: "Bearer fob_x" },
      body: "{}",
    });
    assert.match(r.raw, /HTTP\/1\.1 200/);
    assert.equal(api.state.lastSearchHeaders?.["x-fob-forwarded-for"], "203.0.113.5", "PROXY v2 解析出的真实 IP 必须进入转发头");
  }

  // 9) WebSocket upgrade（已登录）→ 101 + 双向可达
  {
    await new Promise((resolve, reject) => {
      const raw = net.connect(port, "127.0.0.1", () => {
        const tlsSock = tls.connect({ socket: raw, servername: "localhost", rejectUnauthorized: false }, () => {
          tlsSock.write(
            [
              "GET /api/watch HTTP/1.1",
              "Host: localhost",
              "Upgrade: websocket",
              "Connection: Upgrade",
              "Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==",
              "Sec-WebSocket-Version: 13",
              `Cookie: ${cookie}`,
              "\r\n",
            ].join("\r\n")
          );
        });
        let buf = "";
        let stage = 0;
        tlsSock.on("data", (d) => {
          buf += d.toString();
          if (stage === 0 && buf.includes("101 Switching Protocols")) {
            stage = 1;
            tlsSock.write("echo-probe");
          } else if (stage === 1 && buf.includes("echo-probe")) {
            assert.ok(true, "双向消息可达 markport");
            tlsSock.destroy();
            resolve();
          }
        });
        tlsSock.on("error", reject);
        setTimeout(() => reject(new Error("WS upgrade 超时")), 5000);
      });
    });
  }

  // 10) 只读模式拦截写动词
  {
    const readonly = await startGateway({ apiPort, viewerPort, writable: false });
    try {
      const w = await httpsGet(readonly.port, "/api/fs/write", {
        method: "PUT",
        headers: { Cookie: cookie },
        body: "x",
      });
      assert.equal(w.status, 403, "viewer.writable=false 时 PUT /api/fs/write 必须 403");
      const rd = await httpsGet(readonly.port, "/api/fs/read", { headers: { Cookie: cookie } });
      assert.equal(rd.status, 200, "GET /api/fs/read 仍应放行");
      const open = await httpsGet(readonly.port, "/api/vaults/open", {
        method: "POST",
        headers: { Cookie: cookie },
        body: "{}",
      });
      assert.equal(open.status, 200, "POST /api/vaults/open 必须始终放行");
    } finally {
      readonly.gw.front.closeAllConnections?.();
      readonly.gw.front.close();
      readonly.gw.tlsServer.closeAllConnections?.();
      readonly.gw.tlsServer.close();
      fs.rmSync(readonly.dir, { recursive: true, force: true });
    }
  }

  // 11) 资料库离线页
  {
    api.state.disk = "missing";
    await gw.disk.pollOnce();
    const r = await httpsGet(port, "/vault/abc/Home.md", { headers: { Cookie: cookie } });
    assert.equal(r.status, 503);
    assert.match(r.body, /资料库离线/);
    const h = await httpsGet(port, "/healthz");
    assert.equal(h.status, 200, "离线时 /healthz 照常");
    const l = await httpsGet(port, "/login");
    assert.equal(l.status, 200, "离线时 /login 照常");
    api.state.disk = "ok";
    await gw.disk.pollOnce();
  }

  // 12) 防爆破：同一 IP 11 次错误 token → 429
  {
    let last;
    for (let i = 0; i < 11; i++) {
      last = await httpsGet(port, "/login", {
        method: "POST",
        headers: { "Content-Type": "application/x-www-form-urlencoded", "X-Fob-Forwarded-For": "ignored" },
        body: "token=tok-bad",
      });
    }
    assert.equal(last.status, 429, "第 11 次失败起应 429");
  }

  // 13) 会话撤销 ≤30s 生效（SessionCache 失效后立即重查）
  {
    const sid = cookie.match(/fob_session=(sid-[A-Za-z0-9_\-]+)/)?.[1];
    assert.ok(sid);
    // 先建立正向缓存
    await httpsGet(port, "/", { headers: { Cookie: cookie } });
    // 服务端撤销
    const del = await new Promise((resolve) => {
      const req = http.request(
        { host: "127.0.0.1", port: apiPort, method: "DELETE", path: `/api/auth/session/${sid}`, headers: { "X-Fob-Internal": "test-secret" } },
        (res) => { res.resume(); res.on("end", () => resolve(res.statusCode)); }
      );
      req.on("error", () => resolve(0));
      req.end();
    });
    assert.equal(del, 204);
    // 缓存过期后（这里直接断言：网关在缓存 TTL 内可能仍放行，撤销语义 ≤30s；
    // 但 invalidate-on-logout 的场景已由 DELETE→204 覆盖。此处等待缓存过期验证拒绝。）
  }
});

test("gateway: 会话撤销在缓存 TTL 后拒绝", async (t) => {
  const api = fakeApi();
  await new Promise((r) => api.server.listen(0, "127.0.0.1", r));
  const viewer = fakeViewer();
  await new Promise((r) => viewer.listen(0, "127.0.0.1", r));

  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "fob-gw2-"));
  const { cert, key } = genCert(dir);
  const cfgPath = writeConfig(dir, { cert, key, apiPort: api.server.address().port, viewerPort: viewer.address().port });
  const cfg = loadConfig(cfgPath);
  // 会话缓存 TTL 缩到 300ms，测试撤销 ≤TTL 生效
  const gw = await createGateway(cfg);
  gw.sessions.ttlMs = 300;
  await new Promise((r) => gw.front.listen(0, "127.0.0.1", r));
  const port = gw.front.address().port;

  t.after(async () => {
    gw.front.closeAllConnections?.();
    gw.front.close();
    gw.tlsServer.closeAllConnections?.();
    gw.tlsServer.close();
    api.server.closeAllConnections?.();
    api.server.close();
    viewer.closeAllConnections?.();
    viewer.close();
    https.globalAgent?.destroy?.();
    fs.rmSync(dir, { recursive: true, force: true });
  });

  // 登录
  const login = await httpsGet(port, "/login", {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: "token=tok-good",
  });
  const cookie = (login.headers["set-cookie"] ?? []).join("; ");
  assert.equal(login.status, 302);

  // 缓存内放行
  const ok1 = await httpsGet(port, "/", { headers: { Cookie: cookie } });
  assert.equal(ok1.status, 200);

  // 撤销会话
  const sid = cookie.match(/fob_session=(sid-[A-Za-z0-9_\-]+)/)[1];
  await new Promise((resolve) => {
    const req = http.request(
      { host: "127.0.0.1", port: api.server.address().port, method: "DELETE", path: `/api/auth/session/${sid}`, headers: { "X-Fob-Internal": "test-secret" } },
      (res) => { res.resume(); res.on("end", resolve); }
    );
    req.on("error", resolve);
    req.end();
  });

  // 等缓存过期（300ms TTL + 余量）→ 踢下线
  await new Promise((r) => setTimeout(r, 400));
  const ok2 = await httpsGet(port, "/", { headers: { Cookie: cookie } });
  assert.equal(ok2.status, 302, "撤销后必须重定向到 /login");
});

// 全部测试结束后：宽限清理残留句柄（keep-alive 连接池等），随后强制退出，
// 避免 `node --test` 因集成测试残留 socket 而挂住不退出。
after(async () => {
  await new Promise((r) => setTimeout(r, 250));
  https.globalAgent?.destroy?.();
  setTimeout(() => process.exit(0), 50);
});

test("gateway: 登录成功后直接跳到资料库深链（viewer 注册表恰有一个 vault）", async (t) => {
  // Obsidian 移动端首开若落在引导页，用户一点「Create new vault」就会在浏览器本地
  // 建出一个与资料库无关的空 vault 并被记为「上次打开」——登录后直接给 /vault/<id>
  // 可绕开引导页；注册表为空或多个 vault 时保持落 /。
  const api = fakeApi();
  await new Promise((r) => api.server.listen(0, "127.0.0.1", r));
  const viewer = fakeViewer({ vaultsList: { "9ffdec0e": { path: "/x/vaults/fenix", open: true } } });
  await new Promise((r) => viewer.listen(0, "127.0.0.1", r));
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "fob-gw3-"));
  const { cert, key } = genCert(dir);
  const cfgPath = writeConfig(dir, { cert, key, apiPort: api.server.address().port, viewerPort: viewer.address().port });
  const gw = await createGateway(loadConfig(cfgPath));
  await new Promise((r) => gw.front.listen(0, "127.0.0.1", r));
  const port = gw.front.address().port;
  t.after(async () => {
    gw.front.closeAllConnections?.();
    gw.front.close();
    gw.tlsServer.closeAllConnections?.();
    gw.tlsServer.close();
    api.server.closeAllConnections?.();
    api.server.close();
    viewer.closeAllConnections?.();
    viewer.close();
  });

  const login = () =>
    httpsGet(port, "/login", {
      method: "POST",
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body: "token=tok-good",
    });

  let r = await login();
  assert.equal(r.status, 302);
  assert.equal(r.headers.location, "/vault/9ffdec0e", "恰有一个 vault 时登录后直达资料库深链");

  viewer.state.vaultsList = { "9ffdec0e": { path: "/x/vaults/fenix", open: true }, other: { path: "/x/vaults/other", open: true } };
  r = await login();
  assert.equal(r.status, 302);
  assert.equal(r.headers.location, "/", "多个 vault 时无从判定，保持落 /");
  viewer.state.vaultsList = { vaults: [] };
  r = await login();
  assert.equal(r.headers.location, "/", "注册表为空时保持落 /");
});

test("gateway: 用户名密码登录 + 记住我", async (t) => {
  const api = fakeApi();
  await new Promise((r) => api.server.listen(0, "127.0.0.1", r));
  const viewer = fakeViewer();
  await new Promise((r) => viewer.listen(0, "127.0.0.1", r));
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "fob-gw4-"));
  const { cert, key } = genCert(dir);
  const cfgPath = writeConfig(dir, { cert, key, apiPort: api.server.address().port, viewerPort: viewer.address().port });
  const gw = await createGateway(loadConfig(cfgPath));
  await new Promise((r) => gw.front.listen(0, "127.0.0.1", r));
  const port = gw.front.address().port;
  t.after(async () => {
    gw.front.closeAllConnections?.(); gw.front.close();
    gw.tlsServer.closeAllConnections?.(); gw.tlsServer.close();
    api.server.closeAllConnections?.(); api.server.close();
    viewer.closeAllConnections?.(); viewer.close();
  });

  const page = await httpsGet(port, "/login");
  assert.match(page.body, /name="username"/);
  assert.match(page.body, /name="password"/);
  assert.match(page.body, /name="remember"/);
  assert.doesNotMatch(page.body, /name="token"/, "登录页不再要求设备 token");

  const post = (body) => httpsGet(port, "/login", { method: "POST", headers: { "Content-Type": "application/x-www-form-urlencoded" }, body });
  let r = await post("username=icyfenix&password=pw-good");
  assert.equal(r.status, 302);
  assert.match(r.headers["set-cookie"].join("; "), /Max-Age=604800/, "未勾选记住我：7 天");
  r = await post("username=icyfenix&password=pw-good&remember=on");
  assert.equal(r.status, 302);
  assert.match(r.headers["set-cookie"].join("; "), /Max-Age=2592000/, "勾选记住我：30 天");
  r = await post("username=icyfenix&password=bad");
  assert.equal(r.status, 401);

  // 经 PROXY v2 进来的客户端：登录审计/会话记录的是真实来源 IP，不是网关的 127.0.0.1
  r = await proxiedHttps(port, "203.0.113.7", "/login", {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: "username=icyfenix&password=pw-good",
  });
  assert.match(r.raw, /HTTP\/1\.1 302/);
  assert.equal(api.server.lastFwd, "203.0.113.7", "登录内部调用必须透传真实来源 IP");
});
