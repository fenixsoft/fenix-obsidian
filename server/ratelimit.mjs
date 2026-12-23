// 按 IP 的鉴权失败指数退避（30s 起、翻倍、上限 1h）+ 很高的全局限流兜底。
// 单个来源的失败绝不锁住其他来源（每 IP 独立计数）。

export class RateLimiter {
  constructor({
    threshold = 10,
    windowMs = 60_000,
    baseMs = 30_000,
    maxMs = 3_600_000,
    globalPerSec = 200,
  } = {}) {
    this.threshold = threshold;
    this.windowMs = windowMs;
    this.baseMs = baseMs;
    this.maxMs = maxMs;
    this.globalPerSec = globalPerSec;
    this.failures = new Map(); // ip -> [timestamps]
    this.penaltyUntil = new Map(); // ip -> until (ms)
    this.penaltyCount = new Map(); // ip -> 轮次
    this.globalStamps = [];
  }

  _prune(now) {
    const cutoff = now - this.windowMs;
    for (const [ip, stamps] of this.failures) {
      const keep = stamps.filter((t) => t > cutoff);
      if (keep.length) this.failures.set(ip, keep);
      else this.failures.delete(ip);
    }
  }

  /** 返回 {allowed, retryAfterS}；退避期内直接拒绝。 */
  check(ip) {
    const now = Date.now();
    // 全局兜底
    this.globalStamps = this.globalStamps.filter((t) => t > now - 1000);
    if (this.globalStamps.length >= this.globalPerSec) {
      return { allowed: false, retryAfterS: 1 };
    }
    this.globalStamps.push(now);
    const until = this.penaltyUntil.get(ip) ?? 0;
    if (until > now) {
      return { allowed: false, retryAfterS: Math.max(1, Math.ceil((until - now) / 1000)) };
    }
    this._prune(now);
    return { allowed: true, retryAfterS: 0 };
  }

  /** 登记一次鉴权失败；达到阈值后进入指数退避。返回 retryAfterS（0 = 未触发）。 */
  recordFailure(ip) {
    const now = Date.now();
    this._prune(now);
    const stamps = this.failures.get(ip) ?? [];
    stamps.push(now);
    this.failures.set(ip, stamps);
    if (stamps.length >= this.threshold) {
      const round = (this.penaltyCount.get(ip) ?? 0) + 1;
      this.penaltyCount.set(ip, round);
      const delay = Math.min(this.maxMs, this.baseMs * 2 ** (round - 1));
      this.penaltyUntil.set(ip, now + delay);
      this.failures.set(ip, []);
      return Math.ceil(delay / 1000);
    }
    return 0;
  }

  recordSuccess(ip) {
    this.failures.delete(ip);
    this.penaltyUntil.delete(ip);
    this.penaltyCount.delete(ip);
  }
}
