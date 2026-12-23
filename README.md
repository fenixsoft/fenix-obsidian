# fenix-obsidian

以 Obsidian vault（放在 USB 外接磁盘上）为个人资料唯一真相源，让任何 harness（DSH / Claude Code / Codex …）里的 agent 都能**本地直查**或**经 frp 远程查询**，并在浏览器里以真正的 Obsidian 界面阅读与编辑。

- **资料**在 USB 盘上，**代码**在这个仓库；仓库永不包含任何资料、索引或证书。
- 查询层 `fob`：jieba + BM25、trigram 子串、本地向量（可降级）三路召回，RRF 融合，片段带页码 / 幻灯片 / 标题定位与可点开的查看器链接。
- 鉴权：TLS（自签 + 指纹固定）、设备 token（哈希存储、scope、可撤销）、浏览器会话、防爆破、审计。
- 查看器：[markport](https://github.com/MusiCode1/markport) 把 Obsidian 原版渲染器跑在浏览器里，经网关鉴权。

设计文档（已定稿）：[`docs/superpowers/specs/2026-12-23-fenix-obsidian-design.md`](docs/superpowers/specs/2026-12-23-fenix-obsidian-design.md)

状态：立项开发中（Fenix Loop）。
