// PROXY protocol v2 前置层：在 TLS 握手前读取并解析 PROXY v2 头，
// 把剩余字节 unshift 回 socket 后交给 httpsServer（emit('connection')）。
// 无 PROXY 头（本机直连）时退回 socket 地址。
// 真实来源 IP 写在 socket.__fobRealIp 上，供限流 / 审计 / 转发头使用。

import net from "node:net";

export const PROXY_V2_SIGNATURE = Buffer.from([
  0x0d, 0x0a, 0x0d, 0x0a, 0x00, 0x0d, 0x0a, 0x51, 0x55, 0x49, 0x54, 0x0a,
]);

/** 解析一个完整的 PROXY v2 头（16 + len 字节）。
 * 返回 { srcIp, dstIp, srcPort, dstPort, consumed }；协议不合法返回 null。 */
export function parseProxyV2(buf) {
  if (!Buffer.isBuffer(buf) || buf.length < 16) return null;
  if (!buf.subarray(0, 12).equals(PROXY_V2_SIGNATURE)) return null;
  const verCmd = buf[12];
  const ver = verCmd >> 4;
  const cmd = verCmd & 0x0f;
  if (ver !== 2) return null;
  if (cmd !== 0 && cmd !== 1) return null; // 0=LOCAL 1=PROXY
  const familyProto = buf[13];
  const family = familyProto >> 4;
  const len = buf.readUInt16BE(14);
  const total = 16 + len;
  if (buf.length < total) return { incomplete: true, needed: total };
  if (cmd === 0) {
    return { srcIp: null, consumed: total };
  }
  const body = buf.subarray(16, total);
  if (family === 0x1) {
    // INET：src(4) dst(4) sport(2) dport(2)
    if (body.length < 12) return null;
    const srcIp = `${body[0]}.${body[1]}.${body[2]}.${body[3]}`;
    const dstIp = `${body[4]}.${body[5]}.${body[6]}.${body[7]}`;
    return { srcIp, dstIp, srcPort: body.readUInt16BE(8), dstPort: body.readUInt16BE(10), consumed: total };
  }
  if (family === 0x2) {
    // INET6：src(16) dst(16) sport(2) dport(2)
    if (body.length < 36) return null;
    const groups = [];
    for (let i = 0; i < 16; i += 2) groups.push(body.readUInt16BE(i).toString(16));
    const srcIp = groups.join(":");
    const dgroups = [];
    for (let i = 16; i < 32; i += 2) dgroups.push(body.readUInt16BE(i).toString(16));
    return { srcIp, dstIp: dgroups.join(":"), srcPort: body.readUInt16BE(32), dstPort: body.readUInt16BE(34), consumed: total };
  }
  // UNSPEC / UNIX：取不到 IP
  return { srcIp: null, consumed: total };
}

/** 真实来源 IP 解析器：以 TCP 连接的 (地址:端口) 为键（front 侧中继 socket 与
 * 下游 accept 到的 socket 是不同对象，但共享同一条连接的四元组）。 */
export function makeRealIpResolver() {
  const map = new Map();
  return {
    set(sock, ip) {
      if (!ip) return;
      const key = () => `${sock.localAddress}:${sock.localPort}`;
      const cleanup = () => {
        try {
          map.delete(`${sock.localAddress}:${sock.localPort}`);
        } catch {}
      };
      if (sock.localPort) {
        map.set(key(), ip);
        sock.once("close", cleanup);
      } else {
        sock.once("connect", () => map.set(`${sock.localAddress}:${sock.localPort}`, ip));
        sock.once("close", cleanup);
      }
    },
    get(sock) {
      let s = sock;
      for (let i = 0; i < 3 && s; i++) {
        if (s.remotePort != null) {
          const hit = map.get(`${s.remoteAddress}:${s.remotePort}`);
          if (hit) return hit;
        }
        s = s._parent; // TLSSocket → 原始 socket
      }
      return null;
    },
  };
}

/** 前置 TCP 层：解析 PROXY v2 头后把连接**中继**到真实监听的 TLS 服务。
 *
 * Node ≥ 19 起 tls.Server 不再支持 emit('connection', rawSocket) 注入，
 * 故用中继模式：front 解析头 → net.connect 到 TLS 端口 → 双向 pipe；
 * 真实来源 IP 经 resolver（WeakMap）随中继 socket 传递。
 * opts.requireProxy = true 时拒绝无 PROXY 头的连接（默认 false：本机直连退回 socket 地址）。
 * opts.connect 可注入中继建连函数（签名同 net.connect(port, host)，返回 net.Socket；
 * 缺省 net.connect）——测试用以控制 relay 就绪时机。
 */
export function createProxyProtocolFront(tlsHost, tlsPort, resolver, opts = {}) {
  const requireProxy = Boolean(opts.requireProxy);
  const front = net.createServer((sock) => {
    let buf = Buffer.alloc(0);
    let settled = false;

    const cleanup = () => {
      sock.removeListener("data", onData);
      sock.removeListener("close", onClose);
      sock.removeListener("error", onError);
    };

    const handOff = (realIp) => {
      if (settled) return;
      settled = true;
      // data 监听保留到 relay 连上为止：PROXY 头与 ClientHello 分段到达时，relay
      // 建连期间到达的字节必须继续经 onData 缓冲（settled 态只追加不解析）。
      // 若此刻就摘掉 data 监听，后到字节会滞留在 socket 内部缓冲——pipe() 挂上
      // 监听后也拉不起来（flowing 仍为 true，resume 不触发 flow）——TLS 服务
      // 永远收不到 ClientHello，握手挂死。
      sock.removeListener("close", onClose);
      sock.removeListener("error", onError);
      const relay = (opts.connect ?? net.connect)(tlsPort, tlsHost);
      relay.setNoDelay(true);
      resolver.set(relay, realIp);
      relay.on("connect", () => {
        if (buf.length) {
          relay.write(buf);
          buf = Buffer.alloc(0);
        }
        sock.pipe(relay);
        relay.pipe(sock);
        // pipe 已接管读取后再摘 data 监听（先接后摘，socket 全程不缺 data 监听）
        sock.removeListener("data", onData);
      });
      const die = () => {
        relay.destroy();
        sock.destroy();
      };
      relay.on("error", die);
      sock.on("error", die);
      sock.on("close", () => relay.destroy());
      relay.on("close", () => sock.destroy());
    };

    const fail = () => {
      if (settled) return;
      settled = true;
      cleanup();
      sock.destroy();
    };

    const onData = (chunk) => {
      buf = Buffer.concat([buf, chunk]);
      if (settled) return;
      const looksProxy = buf.length >= 12 && buf.subarray(0, 12).equals(PROXY_V2_SIGNATURE);
      if (!looksProxy) {
        if (buf.length < 12) return; // 可能是头的开头：等满 12 字节再判定
        if (requireProxy) {
          fail();
          return;
        }
        handOff(null); // 本机直连：全部字节（含已缓冲）原样交给 TLS
        return;
      }
      const parsed = parseProxyV2(buf);
      if (!parsed) {
        fail();
        return;
      }
      if (parsed.incomplete) return; // 等齐 16 + len 字节
      buf = buf.subarray(parsed.consumed); // 剥掉 PROXY 头，剩余字节才进 TLS
      if (parsed.srcIp === null) {
        handOff(null); // LOCAL 命令 / 无地址族
        return;
      }
      handOff(parsed.srcIp);
    };

    const onClose = () => {
      settled = true;
      cleanup();
    };
    const onError = () => {
      fail();
    };

    sock.on("data", onData);
    sock.on("close", onClose);
    sock.on("error", onError);
  });
  return front;
}

/** 构造 PROXY v2 头（测试客户端用）。 */
export function buildProxyV2(srcIp, dstIp = "127.0.0.1", srcPort = 40000, dstPort = 27123) {
  const head = Buffer.alloc(16);
  PROXY_V2_SIGNATURE.copy(head, 0);
  head[12] = 0x21; // ver 2, cmd PROXY
  head[13] = 0x11; // family INET(1), proto STREAM(1)
  head.writeUInt16BE(12, 14);
  const body = Buffer.alloc(12);
  const s = srcIp.split(".").map((x) => parseInt(x, 10));
  const d = dstIp.split(".").map((x) => parseInt(x, 10));
  body[0] = s[0]; body[1] = s[1]; body[2] = s[2]; body[3] = s[3];
  body[4] = d[0]; body[5] = d[1]; body[6] = d[2]; body[7] = d[3];
  body.writeUInt16BE(srcPort, 8);
  body.writeUInt16BE(dstPort, 10);
  return Buffer.concat([head, body]);
}
