// PROXY v2 解析与前置层字节级测试。
import test from "node:test";
import assert from "node:assert/strict";
import net from "node:net";
import {
  parseProxyV2,
  createProxyProtocolFront,
  makeRealIpResolver,
  buildProxyV2,
  PROXY_V2_SIGNATURE,
} from "../proxy-protocol.mjs";

function buildInet6(srcGroups, srcPort = 40001) {
  const head = Buffer.alloc(16);
  PROXY_V2_SIGNATURE.copy(head, 0);
  head[12] = 0x21; // ver 2, cmd PROXY
  head[13] = 0x21; // family INET6(2), proto STREAM(1)
  head.writeUInt16BE(36, 14);
  const body = Buffer.alloc(36);
  for (let i = 0; i < 8; i++) body.writeUInt16BE(srcGroups[i], i * 2);
  body.writeUInt16BE(srcPort, 32);
  return Buffer.concat([head, body]);
}

test("parse: INET 头字段与 consumed", () => {
  const hdr = buildProxyV2("203.0.113.5");
  const parsed = parseProxyV2(Buffer.concat([hdr, Buffer.from("TLS-CH")]));
  assert.ok(parsed);
  assert.equal(parsed.srcIp, "203.0.113.5");
  assert.equal(parsed.dstIp, "127.0.0.1");
  assert.equal(parsed.srcPort, 40000);
  assert.equal(parsed.dstPort, 27123);
  assert.equal(parsed.consumed, 28);
});

test("parse: 不完整头标记 incomplete", () => {
  const hdr = buildProxyV2("203.0.113.5");
  const half = hdr.subarray(0, 20);
  const parsed = parseProxyV2(half);
  assert.ok(parsed && parsed.incomplete);
});

test("parse: 非 PROXY 头返回 null", () => {
  assert.equal(parseProxyV2(Buffer.from("GET / HTTP/1.1\r\n\r\n")), null);
  assert.equal(parseProxyV2(Buffer.alloc(0)), null);
});

test("parse: INET6 源地址", () => {
  const hdr = buildInet6([0x2001, 0x0db8, 0, 0, 0, 0, 0, 0x0001]);
  const parsed = parseProxyV2(hdr);
  assert.ok(parsed);
  assert.equal(parsed.srcIp, "2001:db8:0:0:0:0:0:1");
  assert.equal(parsed.srcPort, 40001);
});

test("front: 剥头 + 中继剩余字节 + 真实 IP", async () => {
  const received = { data: [], realIp: null };
  const resolver = makeRealIpResolver();
  const downstream = net.createServer((sock) => {
    sock.on("data", (d) => {
      received.realIp = resolver.get(sock) ?? null;
      received.data.push(d);
    });
  });
  await new Promise((r) => downstream.listen(0, "127.0.0.1", r));
  const dport = downstream.address().port;
  const front = createProxyProtocolFront("127.0.0.1", dport, resolver);
  await new Promise((r) => front.listen(0, "127.0.0.1", r));
  const port = front.address().port;

  const sock = net.connect(port, "127.0.0.1");
  sock.write(Buffer.concat([buildProxyV2("203.0.113.5"), Buffer.from("TLS-CLIENT-HELLO")]));
  await new Promise((r) => setTimeout(r, 250));
  sock.destroy();

  assert.equal(received.realIp, "203.0.113.5", "真实 IP 应写入 socket 标记");
  const joined = Buffer.concat(received.data).toString();
  assert.equal(joined, "TLS-CLIENT-HELLO", "PROXY 头必须被剥掉、剩余字节原样交回");

  downstream.closeAllConnections?.();
  downstream.close();
  front.closeAllConnections?.();
  front.close();
});

test("front: 无 PROXY 头回退（原样交回）", async () => {
  const received = { data: [], realIp: undefined };
  const resolver = makeRealIpResolver();
  const downstream = net.createServer((sock) => {
    sock.on("data", (d) => {
      received.realIp = resolver.get(sock) ?? null;
      received.data.push(d);
    });
  });
  await new Promise((r) => downstream.listen(0, "127.0.0.1", r));
  const dport = downstream.address().port;
  const front = createProxyProtocolFront("127.0.0.1", dport, resolver);
  await new Promise((r) => front.listen(0, "127.0.0.1", r));
  const port = front.address().port;

  const sock = net.connect(port, "127.0.0.1");
  sock.write(Buffer.from("RAW-TLS-STREAM"));
  await new Promise((r) => setTimeout(r, 250));
  sock.destroy();

  assert.equal(received.realIp, null, "无 PROXY 头时退回 socket 地址（不设标记）");
  assert.equal(Buffer.concat(received.data).toString(), "RAW-TLS-STREAM");

  downstream.closeAllConnections?.();
  downstream.close();
  front.closeAllConnections?.();
  front.close();
});

test("front: requireProxy 拒绝无头连接", async () => {
  const resolver = makeRealIpResolver();
  const downstream = net.createServer(() => {});
  await new Promise((r) => downstream.listen(0, "127.0.0.1", r));
  const dport = downstream.address().port;
  const front = createProxyProtocolFront("127.0.0.1", dport, resolver, { requireProxy: true });
  await new Promise((r) => front.listen(0, "127.0.0.1", r));
  const port = front.address().port;

  const sock = net.connect(port, "127.0.0.1");
  sock.write(Buffer.from("NO-HEADER-HERE"));
  const destroyed = await new Promise((resolve) => {
    sock.on("close", () => resolve(true));
    setTimeout(() => resolve(false), 500);
  });
  assert.ok(destroyed, "requireProxy 下无头连接应被销毁");
  sock.destroy();
  downstream.closeAllConnections?.();
  downstream.close();
  front.closeAllConnections?.();
  front.close();
});

test("front: LOCAL 命令剥头且不设 IP", async () => {
  const received = { data: [], realIp: undefined };
  const resolver = makeRealIpResolver();
  const downstream = net.createServer((sock) => {
    sock.on("data", (d) => {
      received.realIp = resolver.get(sock) ?? null;
      received.data.push(d);
    });
  });
  await new Promise((r) => downstream.listen(0, "127.0.0.1", r));
  const dport = downstream.address().port;
  const front = createProxyProtocolFront("127.0.0.1", dport, resolver);
  await new Promise((r) => front.listen(0, "127.0.0.1", r));
  const port = front.address().port;

  // cmd=0（LOCAL）：只有 16 字节固定头
  const local = Buffer.alloc(16);
  PROXY_V2_SIGNATURE.copy(local, 0);
  local[12] = 0x20; // ver 2 cmd LOCAL
  local[13] = 0x00;
  local.writeUInt16BE(0, 14);

  const sock = net.connect(port, "127.0.0.1");
  sock.write(Buffer.concat([local, Buffer.from("AFTER-LOCAL")]));
  await new Promise((r) => setTimeout(r, 250));
  sock.destroy();

  assert.equal(received.realIp, null);
  assert.equal(Buffer.concat(received.data).toString(), "AFTER-LOCAL");
  downstream.closeAllConnections?.();
  downstream.close();
  front.closeAllConnections?.();
  front.close();
});
