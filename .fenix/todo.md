## 2026-12-23

- 自上次自省以来无 SPEC 活动，跳过自省。

### 可改进
- **[arbiter:add-feni] judge 重跑计数口径未区分归因重合成等框架质量轮**
  - 影响：框架自身质量控制轮（归因字段重写）与实质性判定轮共用同一 5 轮上限，加速重跑预算与生命周期豁免的耗尽，使 spec 在产品无新缺陷的情况下提前触发 judge_rerun_cap 冻结。
  - 证据：fenix-harness.log 08:37:50「批量归因查重拒绝采纳（第 1 次，已重合成 0 轮）—派发轻量重合成 judge run（只重写被拒场景归因字段，禁止复现/调查/改判定）」产生 run 1798015070 并计入 _judge_rerun_count（STATE=7、_judge_real_dispatches=7、归档恰 7 个 planner-judge run 互证）。；触发 run_id=arbiter-add-fenix-obsidian-v1-1798018541（签名 add-fenix-obsidian-v1::judge_rerun_cap，来源 chain-handoff:escalation-alert）
  - 调查评估：触发信号 judge_rerun_cap（spec=add-fenix-obsidian-v1）：'add-fenix-obsidian-v1' judge 重跑超上限（7/5 轮）— 已冻结，已冻结等待人工裁决。Arbiter 调查判定为框架缺口——修复涉及框架代码或产品面变更，超出处置白名单，记 todo 由自进化统一立项。
  - 建议：轻量重合成轮不计入 rerun 主计数（单设子计数+独立小上限）；或仅对产生新执行证据（fresh report fingerprint）的 judge 轮计数；或归因重写走独立质量通道不占判定预算。
- **[arbiter:add-feni] 验证窗口预算与资源组互斥的结构性饥饿（fob-server 组场景连续多轮零执行）**
  - 影响：含大型串行资源组的 spec 尾部场景系统性无法获得执行槽：验证轮被 env-error 占据、judge 归因轮被反复触发，judge 重跑预算被无产品缺陷的轮次耗尽直至 judge_rerun_cap 冻结上升人工——本 spec 即因此冻结，同类 spec 会复现同形态假性升级。
  - 证据：report.json@09:35:41 五场景 step 证据：signal=15、stdout/stderr 全空、mutex_wait_batches=5–9；fenix-harness.log 09:35:20–09:35:41 批次 4–13 逐批互斥顺延（每批仅执行 1 个该组场景直至窗口截止）；第 7 轮 judge 归档 1798017370 自述「连续两轮未获执行（窗口预算结构性截断）」并建议为 fob-server 组追加验证窗口或提前排期单独重验；上一轮 verification-report.md 同五场景同归因（env warning）。；触发 run_id=arbiter-add-fenix-obsidian-v1-1798018541（签名 add-fenix-obsidian-v1::judge_rerun_cap，来源 chain-handoff:escalation-alert）
  - 调查评估：触发信号 judge_rerun_cap（spec=add-fenix-obsidian-v1）：'add-fenix-obsidian-v1' judge 重跑超上限（7/5 轮）— 已冻结，已冻结等待人工裁决。Arbiter 调查判定为框架缺口——修复涉及框架代码或产品面变更，超出处置白名单，记 todo 由自进化统一立项。
  - 建议：窗口预算按资源组队列动态延长（仍有排队场景时不截窗）；或按 judge 建议为互斥组提供单独排期重验轮；或互斥组场景在窗口内整组串行执行并计入窗口预算，而非整批顺延到窗口尾部。
