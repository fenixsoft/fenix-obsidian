## 2026-12-23

- 自上次自省以来无 SPEC 活动，跳过自省。

### 可改进
- **[arbiter:add-feni] verified 判定与 impl 收尾并发时的判定消费静默丢失**
  - 自进化：问题成立 / 建议合理 / ✓ 值得立项 · 处理：待处理 · 删除：是
  - 影响：与 impl 在飞重叠窗口内产出的 verified 判定被静默搁置：该轮重跑预算（含唯一一次生命周期豁免）被消耗而判定价值未兑现，判定丢失在 STATE/台账无留痕，事后只能靠 run 归档反推，削弱审计链与预算可解释性。
  - 证据：第 7 轮 judge 1798017370 于 09:20:13 成功且 result=verified（归档尾部原文），fenix-harness.log 09:20:13–09:28:47 无任何判定消费或状态迁移记录；09:28:47 impl 1798017503 收尾合并后框架重开全量验证并以新报告触发冻结；impl 侧 [retry-yielded] 归因注明「spec 已被接管（status 迁出预期态或 frozen/hold），重试让位（fix-verdict-dedup-resynthesis D4）」。；触发 run_id=arbiter-add-fenix-obsidian-v1-1798018541（签名 add-fenix-obsidian-v1::judge_rerun_cap，来源 chain-handoff:escalation-alert）
  - 调查评估：触发信号 judge_rerun_cap（spec=add-fenix-obsidian-v1）：'add-fenix-obsidian-v1' judge 重跑超上限（7/5 轮）— 已冻结，已冻结等待人工裁决。Arbiter 调查判定为框架缺口——修复涉及框架代码或产品面变更，超出处置白名单，记 todo 由自进化统一立项。
  - 建议：判定与 impl 并发重叠时在 STATE 显式记录孤儿判定（如 _orphaned_verdict：轮次、摘要、时间）；或 impl 后续提交仅为任务勾选/证据类零产品改动时走增量复判（delta-judge，按提交指纹判定 verdict 是否仍适用）而非整轮重验。
- **[arbiter:add-feni] judge 重跑计数口径未区分归因重合成等框架质量轮**
  - 自进化：问题不成立 / 建议部分合理 / — 不需要
  - 影响：框架自身质量控制轮（归因字段重写）与实质性判定轮共用同一 5 轮上限，加速重跑预算与生命周期豁免的耗尽，使 spec 在产品无新缺陷的情况下提前触发 judge_rerun_cap 冻结。
  - 证据：fenix-harness.log 08:37:50「批量归因查重拒绝采纳（第 1 次，已重合成 0 轮）—派发轻量重合成 judge run（只重写被拒场景归因字段，禁止复现/调查/改判定）」产生 run 1798015070 并计入 _judge_rerun_count（STATE=7、_judge_real_dispatches=7、归档恰 7 个 planner-judge run 互证）。；触发 run_id=arbiter-add-fenix-obsidian-v1-1798018541（签名 add-fenix-obsidian-v1::judge_rerun_cap，来源 chain-handoff:escalation-alert）
  - 调查评估：触发信号 judge_rerun_cap（spec=add-fenix-obsidian-v1）：'add-fenix-obsidian-v1' judge 重跑超上限（7/5 轮）— 已冻结，已冻结等待人工裁决。Arbiter 调查判定为框架缺口——修复涉及框架代码或产品面变更，超出处置白名单，记 todo 由自进化统一立项。
  - 建议：轻量重合成轮不计入 rerun 主计数（单设子计数+独立小上限）；或仅对产生新执行证据（fresh report fingerprint）的 judge 轮计数；或归因重写走独立质量通道不占判定预算。
- **[arbiter:add-feni] 验证窗口预算与资源组互斥的结构性饥饿（fob-server 组场景连续多轮零执行）**
  - 自进化：问题部分成立 / 建议不合理 / — 不需要
  - 影响：含大型串行资源组的 spec 尾部场景系统性无法获得执行槽：验证轮被 env-error 占据、judge 归因轮被反复触发，judge 重跑预算被无产品缺陷的轮次耗尽直至 judge_rerun_cap 冻结上升人工——本 spec 即因此冻结，同类 spec 会复现同形态假性升级。
  - 证据：report.json@09:35:41 五场景 step 证据：signal=15、stdout/stderr 全空、mutex_wait_batches=5–9；fenix-harness.log 09:35:20–09:35:41 批次 4–13 逐批互斥顺延（每批仅执行 1 个该组场景直至窗口截止）；第 7 轮 judge 归档 1798017370 自述「连续两轮未获执行（窗口预算结构性截断）」并建议为 fob-server 组追加验证窗口或提前排期单独重验；上一轮 verification-report.md 同五场景同归因（env warning）。；触发 run_id=arbiter-add-fenix-obsidian-v1-1798018541（签名 add-fenix-obsidian-v1::judge_rerun_cap，来源 chain-handoff:escalation-alert）
  - 调查评估：触发信号 judge_rerun_cap（spec=add-fenix-obsidian-v1）：'add-fenix-obsidian-v1' judge 重跑超上限（7/5 轮）— 已冻结，已冻结等待人工裁决。Arbiter 调查判定为框架缺口——修复涉及框架代码或产品面变更，超出处置白名单，记 todo 由自进化统一立项。
  - 建议：窗口预算按资源组队列动态延长（仍有排队场景时不截窗）；或按 judge 建议为互斥组提供单独排期重验轮；或互斥组场景在窗口内整组串行执行并计入窗口预算，而非整批顺延到窗口尾部。

## 2026-12-24

### 浪费
- **修复预算停泊态被自动重入整轮重验，夜间空转两轮**
  - 自进化：问题成立 / 建议合理 / ✓ 值得立项 · 处理：待处理 · 删除：是
  - 影响：spec 的修复预算停泊态在三个退出锚点（人工处置/新修复 run 落地/场景集变更）全部未满足的情况下，仍被自动通道重入验证：47 个场景整轮重跑加一轮 judge 裁决全部零新信息，随后撞同一堵预算墙再次停泊；此前 20:55 的人工复位所换来的那一轮验证也在 30 分钟内被同一堵墙作废，循环至窗口结束未终止。
  - 证据：fenix-harness.log 13:25:00Z（21:25 本地）「修复预算已耗尽，转纯归因停泊」→ 16:08:18Z（00:08 本地）「Transition: implemented → testing (channel=auto, agent_type=verifier)」与「开始验证: 47 个场景」批次 1-3 → judge run 1798042464（00:14 本地裁决的第 4 次夜间评审判官 run）以 _judge_round_report_key=16:14:24Z 记账，该 run 141 轮、停滞 222.3 秒 → 16:29:09Z（00:29 本地）再次「修复预算已耗尽，转纯归因停泊」；期间 git 无新提交（末次 cba2db8 18:06 本地）、场景集走「冻结复用，跳过重新出题」、无人工处置记录。
  - 调查评估：在 spec add-fenix-obsidian-v1（本项目首日唯一在验 SPEC：fob 个人知识库工具链）夜间验证环节暴露。已核实：pm_engine（框架流程引擎）21:25 写入停泊态（STATE 字段 _frozen_hold=true，error 文案声明三个退出锚点），00:08 的重入发生在 stuck 越线检查（阈值 160 分钟、实际 163 分钟）同一秒内，blocker 检查读出 status=testing 而 transition 行记 implemented→testing，说明停泊只改写了 STATE 字段与文案、没有接入派发前置判断，自动通道照常重入。根因：停泊语义与派发控制脱节，属框架缺口而非一次性失误。与存量工作关系：todo.md 已有三条 17:42 的 arbiter 条目（judge 重跑计数口径、verified 判定消费丢失、资源组结构性饥饿），均针对判轮预算语义与执行槽分配，未覆盖「停泊态不拦截自动重派」这一层，本条是其下游新缺口。结论：锚点声明与派发行为矛盾，需立项让停泊态在派发前置判断中生效。
  - 建议：立项为 _frozen_hold 停泊态增加派发前置拦截（pm_engine 派发 verifier/judge 前检查退出锚点是否满足，未满足则跳过并仅累加 stuck 计数），并对同一停泊原因的自动重入次数设上限、超限转静默等待人工。

- **全天 API 停滞空转 36.5 分钟，告警零处置零换道**
  - 自进化：问题成立 / 建议合理 / ✓ 值得立项 · 处理：待处理 · 删除：是
  - 影响：窗口内 20 个 run 中 11 个出现 API 停滞（stall，单轮请求-响应间隔超阈的长等待），合计停滞 2190.4 秒约 36.5 分钟纯空转；其中评审判官车道 planner-judge 6 个 run 合计 1341.3 秒最重，spec-review 一个 run 停滞 165 秒占其墙钟 67.2%；全天无一次 provider switched 换道救回，3 条停滞越线告警全部无人处置。
  - 证据：数据摘要 api-stall 聚合 11 行逐项回源重算合计 2190.4s（口径：仅 stall>0 的 run 分量，非全部 20 run 墙钟）；最重样本 planner-judge-add-fenix-obsidian-v1-1798007498-a1 stalls=4 total=422.8s max=167.6s、planner-plan-add-fenix-obsidian-v1-1798000431-a1 stalls=4 total=464.0s max=198.5s；admin_alerts.json 04:35:56Z/04:55:56Z/06:50:58Z 三条 run_stall_budget_warning（单 run 停滞越线告警）handled=False；fenix-harness.log 全天救回痕迹仅 1 次 in-place retry（原地重试，由产物门触发，与停滞无关）。
  - 调查评估：在 spec add-fenix-obsidian-v1 全天各车道 run 中普遍出现，非单点。已核实：停滞均为响应侧长间隔（原始 stall_details 记录 usage_source=unavailable 的长往返，如巨型实现 run 第 65 轮 74.4 秒），无中途 error、无 run 因停滞失败，说明框架的停滞检测与告警链工作正常但只落信号不处置。根因只写到形态层：证据能证明是 provider（bigmodel.cn/glm-5.3-flash 车道）响应间隙型停滞，至于是服务端过载、限流还是网络抖动，当日证据不足裁决，多假说并存。与存量工作关系：todo 三条 arbiter 条目不涉及停滞；框架已有检测、告警与 run 级停滞预算信号，缺的是响应动作。结论：36.5 分钟空转是当日最大一块纯等待浪费，值得立项接入处置动作，方向先做停滞感知的退避/换道并留存 provider 侧证据，再定根治。
  - 建议：立项给停滞越线接动作：单 run 内停滞超 120 秒连续 2 次触发 provider failover（备用车道切换）或 abort+resume，run_stall_budget_warning 交由 administrator 车道自动处置（试换道/降并发）而非只落信号，同时留存 provider 响应头与错误码以固化根因证据。

### 失误
- **收尾未提交 spec 目录，merge-back 熔断至人工回落**
  - 自进化：问题成立 / 建议不合理 / — 不需要
  - 影响：spec 已完成 42 个任务且测试全绿，却卡在 implementing（实现中）状态约 15 分钟无法合并回主树：merge-back（实现分支合回主树的收口动作）被在飞编辑守卫反复顺延直至三层自动恢复链全部熔断，最终调起 2 个 administrator 处置 run（722 秒失败 + 291 秒成功，后者成本 $0.95）并重启 daemon 才恢复合并通道，分支与产物无损。
  - 证据：fenix-harness.log 08:55:18Z「merge-back 顺延超限（spec 目录在飞编辑）——已停止自动重试，等待人工处置」；处置记录 .fenix/admin_disposition-admin-add-fenix-obsidian-v1-1798016161.json.failed 载明：implementer（实现者车道）修复轮收工时在主树 spec/changes/add-fenix-obsidian-v1/ 留下 3 个已暂存未提交文件（tasks.md、verification-report.md、.tasks.md.lock），守卫 _check_spec_dir_inflight（按 git status 非空判定在飞编辑）按设计顺延，merge-only Timer 链重试 5 轮熔断、周期消费者接手与归档自愈名额各 1 次用尽；admin 以提交 7450a5b 收口 spec 目录加 restart_request 重启放行。
  - 调查评估：在 spec add-fenix-obsidian-v1 修复轮的 merge-back 环节暴露。已核实：守卫按设计工作，直接根因是 implementer 收尾流程在主树写了 spec 迭代文件却不提交，收口动作缺失；处置中顺带发现并修复了 pre-commit hook 断链（见另条）。归因边界：「为何收尾不提交（流程缺强制步骤还是 agent 遗漏）」证据不足，但形态当日复现了两次——另一修复 run 1798016897 同样未提交即收工（见另条），说明是收尾契约的共性缺口而非孤立失误。与存量工作关系：spec/archive 为空、无既有修复；admin 处置已给出系统性建议「实现收尾流程强制提交 spec 目录」，尚未落地。结论：一次收口缺失放大为三层自动链耗尽加双 admin run 加 daemon 重启，消除整类信号的杠杆点在收尾契约。
  - 建议：立项在 implementer 收尾流程中加入强制提交步骤（spec 目录与产物目录收工前一律 commit，无改动则显式记录零改动），使 spec_dir_inflight 守卫回归纯异常兜底而非常态触发。

- **修复 run 未提交即收工且申报失真，被产物门弃置重试**
  - 自进化：问题成立 / 建议合理 / — 不需要
  - 影响：一个 implementer 修复轮恢复续做 run 空转 606 秒、花费 $2.03 后被弃置（当日统计中唯一的弃置/重试件）：其收工申报自称「全部 42 个任务已勾选且已提交、工作区零未提交」，而 artifact gate（产物门，收工时的产物完整性检查）实测分支零提交且 worktree 有 1 个未提交产物，只能 WIP 检查点保全后原地退避 30 秒再派续做 run（$2.18、623 秒）才真正收口。
  - 证据：fenix-harness.log 09:17:53Z「Artifact gate failed … [terminal-no-commit] 归因:未提交即收工 — implementer 正常终态但分支零提交且 worktree 有 1 个未提交产物」与「in-place retry 1/3 after 30s backoff」；该 run 归档（.fenix/runs/archive/impl-add-fenix-obsidian-v1-1798016897-a1.jsonl）末条 assistant 消息自述「全部 42 个任务已勾选且已提交……工作区零未提」；run_metrics：1798016897 terminal=failure、606.2s、$2.03、41 轮，续做 run 1798017503 success、623.3s、$2.18 并落地提交 e27d3f3（勾选剩余 3 条验证修复任务）。
  - 调查评估：在 spec add-fenix-obsidian-v1 的 judge 打回修复轮（恢复续做场景）暴露。已核实：产物门归因 terminal-no-commit（正常终态但零提交）为实测事实，run 的申报结论与仓库状态直接矛盾；直接后果是整 run 弃置加续做重派。根因写形态层：「恢复续做 run 为何误判已完成」证据不足，假说有二——恢复派单上下文缺少框架侧预计算的剩余任务与未提交清单，run 只能自行对账而出错；或任务清单勾选状态被误读。与存量工作关系：与 merge-back 熔断（另条）同属「收尾不提交」家族，但本条的独特面是申报失真——产物门兜底有效，说明控制点在位，缺的是让 run 不走错的前置信息。结论：直接损失小（合计约 $4.2 与 20 分钟）但暴露恢复续做派单的信息完备性问题。
  - 建议：恢复续做类派单在提示中附带框架预计算的「剩余任务清单 + worktree 未提交产物清单」，并在 implementer 收尾契约中要求申报结论与 git status 实测对账（不一致时以实测为准并如实申报）。

- **pre-commit 锚定已清理快照，提交通道断链**
  - 自进化：问题成立 / 建议合理 / ✓ 值得立项 · 处理：待处理 · 删除：是
  - 影响：.git/hooks/pre-commit 指向已被框架清理的 verify 快照（验证轮临时快照目录）下的 guard-no-data.sh（防资料入库守卫，not found），从快照被回收（约 14:24 第一轮验证后）到 17:08 admin 现场修复之间，仓库任何提交都会被 hook 失败阻断；实际挡下了 admin 处置的收口提交，成为 merge-back 处置的前置障碍，靠现场改写 hook 才解除。
  - 证据：处置记录 .fenix/admin_disposition-admin-add-fenix-obsidian-v1-1798016161.json.failed：「发现并修复 pre-commit 守卫断链：.git/hooks/pre-commit 指向已被清理的 verify 快照 add-fenix-obsidian-v1-1798007090309752937/scripts/guard-no-data.sh（not found）；备份原版至 .fenix/admin_backup-1798016161/pre-commit.broken-snapshot-ref 后按 scripts/install-hooks.sh 正身语义改写 hook 指向仓库正身 scripts/guard-no-data.sh」；提交 7450a5b 在修复后通过守卫正常落库；fenixd 日志存在周期性 verify-serving 回收（每 10 分钟一轮），快照回收是常态机制。
  - 调查评估：在 merge-back 熔断（见另条）的 admin 处置中暴露。已核实：断链根因是 hook 安装路径把守卫脚本锚定到按验证轮次命名的临时快照目录，而快照在验证轮结束后被周期回收，锚点必然悬空——归因到单一根因成立（处置记录与快照回收机制互证）；admin 已按 install-hooks.sh 正身语义修复并留备份。与存量工作关系：spec/archive 为空、无既有修复；admin 处置建议已指明「框架写 hook 应锚定正身而非快照」，尚未落地。结论：基础设施级失误，修复成本低（安装器改路径加存量巡检一次），不修的复发代价是整仓提交通道瘫痪。
  - 建议：立项修 hook 安装器锚定仓库正身路径（scripts/guard-no-data.sh），并在框架启动或验证轮收尾时加一次存量 hook 有效性巡检（目标不存在即按正身重装），消除同类悬空锚点。

- **验证契约 evidence_dir 占位符写错，证据隔离未生效**
  - 自进化：问题成立 / 建议合理 / — 不需要
  - 影响：验证契约 .fenix/verify.yaml 的 evidence_dir（证据目录声明）写成字面量 '.fenix/verify-evidence/<spec>/'，而框架只识别 {spec} 占位符，导致每轮验证都告警「全部 spec 共用该证据目录，per-spec 隔离不生效」（本窗口已重复 3 次）；当前仅单 spec 在飞未发生实际混写，多 spec 并行时各 spec 证据将混入同一目录。
  - 证据：fenix-harness.log 16:08:18Z verify_contract WARNING ×3：「verify.yaml evidence_dir 不含 {spec} 占位符（全部 spec 共用该证据目录，per-spec 隔离不生效）: '.fenix/verify-evidence/<spec>/'」；该契约由 administrator 车道起草（提交 48124be「admin: 起草验证契约 add-fenix-obsidian-v1」）；当前实际证据由 agent 手工落在 .fenix/verify-evidence/add-fenix-obsidian-v1/ 子目录，尚未发生交叉污染。
  - 调查评估：在 spec add-fenix-obsidian-v1 验证轮的契约加载时暴露。已核实：占位符记法与框架约定不符（<spec> 对 {spec}），框架按「无占位符即共享目录」降级处理并每轮告警；当前属未爆的配置失误，单 spec 下无实际损失。归因到单一根因成立：契约起草时的记法误用。与存量工作关系：无既有修复或 SPEC 覆盖（spec/archive 为空）；框架侧已有检测与告警，缺的是契约裁决时的前置校验。结论：一行修复即可消除整类告警，复发敞口随 spec 数量增长（每多一个 spec 多一份混写风险）。
  - 建议：将 verify.yaml 的 evidence_dir 改为 '.fenix/verify-evidence/{spec}/'，并在契约裁决或加载时对占位符缺失直接拒绝生效（升级为处置信号）而非每轮 WARNING 放行。

- **admin 处置 run 被重启排水 SIGTERM，误记失败**
  - 自进化：问题成立 / 建议合理 / — 不需要
  - 影响：administrator 处置 run 在完成全部处置动作（提交收口加重启请求）后，被自己触发的 planned restart（计划内重启）排水流程在 300 秒窗口耗尽时 SIGTERM，CLI 以 Exit 143 退出并被记为 terminal=error，构成当日 runs 统计里唯一的「失败 1」样本之一，处置文件被冠 .failed 后缀，事后还需一轮孤儿处置组核查确认动作实际生效；处置产物本身无损。
  - 证据：fenix-harness.log 09:03:02Z「restart checkpoint broadcast: 'admin-add-fenix-obsidian-v1-1798016161' 旗标已写（reason=planned restart；无响应语义的 run best-effort 忽略）」、09:08:02Z「Sent SIGTERM to running agent」与「[shutdown-interrupted] claude CLI failed: Exit code: 143」；重启同刻起「restart 排水窗被夹短」WARNING 连发（agents.run_drain_max_seconds 申报 300、admin.shutdown_drain_seconds 配 0，有效窗按 supervisor SIGKILL 等待 310 减收口余量 10 推导）；admin_alerts.json 10:08:18Z 孤儿处置组核查记录与 superseded_generation 留痕。
  - 调查评估：在 merge-back 熔断处置（见另条）的收尾环节暴露。已核实：排水广播提前 5 分钟发出且语义为 best-effort（run 可忽略），处置 run 未响应旗标、继续写作直至被 SIGTERM，因处置文件已落盘故无实际损失；配套缺陷是 admin.shutdown_drain_seconds=0 与 agents.run_drain_max_seconds=300 配置不一致，每次重启连发警告且排水窗被推导值夹短。根因归属：重启排水机制按设计运行，失误在两处——run 侧未响应检查点旗标即长时间写作，配置侧排水参数自相矛盾；「shutdown-interrupted 被计入失败统计」则属终态分类缺口。与存量工作关系：无既有条目覆盖。结论：单次损失小（统计失真加孤儿核查开销），但每次计划内重启都会复现同一形态。
  - 建议：为 shutdown-interrupted（重启排水打断）终态单列分类、不计入失败统计；admin 处置 run 响应 restart checkpoint 旗标、在处置文件落盘后即时退出；同调 admin.shutdown_drain_seconds 与 agents.run_drain_max_seconds 消除夹短警告。

### 可改进
- **token 预算告警 179% 后零约束，窗口末烧到 263%**
  - 自进化：问题成立 / 建议合理 / ✓ 值得立项 · 处理：待处理 · 删除：是
  - 影响：spec 全天累计 input token 从预算 50M 超支到窗口末 131.79M（263%）、累计成本 $101.33；14:24 结算时同时触发 95% 与 100% 两档升级告警（当时已达 179%）且至窗口末保持未处理，告警之后仍继续新增约 42.3M input；同日实现尝试预算也 4/4 用满，预算体系全天没有一次实际约束生效。
  - 证据：admin_alerts.json 06:24:49Z 两条 token_budget 升级（89.45M/50M=179%，kind=escalation）handled=False；STATE.md 记 _tokens_in=131,791,255、_cost_usd=101.33、_impl_run_budget_used=4（config impl_run_budget: 4）；fenix-harness.log 06:24:49.875Z「token budget alert (warning/major)」与巨型实现 run 的 metrics 结算行（06:24:49.346Z）同秒落盘，说明预算告警在 run 结算时才计算；此后 judge 车道又 9 次真实派发、3 个修复实现 run 继续累计无拦截。
  - 调查评估：在 spec add-fenix-obsidian-v1 全天消耗中暴露。已核实：预算检查挂在 run 结算点，巨型 run 一次结算直接从 95% 以下跳过两档阈值到 179%（两档告警同秒齐发）；告警后框架未冻结派发、未降级模型，也无超时未处理的再升级——对照同日 mergeback 与 judge_rerun_cap 信号都有 admin 或 arbiter 接手，token_budget 是唯一全天无人接手的升级类告警。根因：预算体系只有测量与告警，没有约束动作与告警升级闭环，属系统性缺口而非一次性失误。与存量工作关系：todo 三条 arbiter 条目针对判轮预算语义，不涉及 token 预算执行；spec/archive 为空、无归档 SPEC 覆盖。结论：超支 163% 全程零干预，是当日最大的可控成本缺口，约束策略本身即是完整立项命题。
  - 建议：立项预算分级约束：major 档告警后新派发需人工 ack 或自动降级（冻结新 run/切换低价模型）；预算检查增加 run 内检查点粒度而非只在 run 结算；未处理升级超时（如 2 小时）自动再升级进处置链。

- **单 impl run 527 轮 $51 占全 spec 一半，无切片**
  - 自进化：问题成立 / 建议合理 / — 不需要
  - 影响：首个实现 run 一口气完成全部 42 个任务（11 个任务组、分支区间约 48 个提交），run 级 527 轮、成本 $51.14（同车道组中位 $3.00 的 17 倍）、时长 6659 秒（组中位 639 秒的 10.4 倍），cache 读 83.7M input 占全 spec 131.79M 的大头；turn cap（单 run 轮数上限）base=400 自动放宽到 800 也未构成实质约束——本次侥幸全程无中断，同形态再来一次若中后期失败，弃置损失将以小时与十美元计。
  - 证据：run_metrics 结算行 impl-add-fenix-obsidian-v1-1798000431 terminal=success turns=527 cost=51.135 duration=6658.76s；context metrics 行 turns=851、text_turns=325、cache_read_input_tokens=83,727,872、工具调用 526 次（Bash 232/Edit 101/Write 114）；派单时 sizing 日志「impl turn budget sizing: base=400 override=None effective=800」；数据摘要初筛行组中位（implementer：cost $3.0017、duration 639.449s、turns 66.5）；合并留痕 f24d7bc 14:24「勾选任务组 11（端到端验证）——全部任务完成」。
  - 调查评估：在 spec add-fenix-obsidian-v1 首轮实现派发时暴露。已核实：计划层已把工作切成 11 个任务组（勾选组 1-11 提交序列可证），但派发层未按组切片，单 run 承接全部 42 任务；run 全程仅 1 次停滞 74.4 秒、无中途 error，最终成功合并，所以本次是险情未爆而非已损——复发敞口是同形态大 spec 再来一次仍是 17 倍单点成本，且失败弃置面等于全部投入。根因：派发粒度策略缺「任务组级接力」选项，turn cap 放宽只防上限不控粒度。与存量工作关系：无既有 SPEC 覆盖；框架已有 WIP 检查点与同 worktree resume 机制（产物门救回时已实际使用），技术底座在位。结论：这是计划粒度与派发粒度脱节的效率与风险问题，值得立项。
  - 建议：立项派发粒度策略：任务组数超阈值（如 5 组）时按组接力派发（组间用既有 checkpoint/resume 机制交接），并为 impl run 增加成本与时长中途软顶（越顶先检查点保存再决定续做或交接），把单 run 失败弃置面从全量降到单组。
### 知识真相源
- audit 待人工发现：spec/knowledge/domains/agent-and-ops/install-and-ops.md：锚点悬空: service/timer

## 2026-12-25

### 浪费
- **停泊态被 stuck 越线再次自动重入，judge 空转一轮 $3.17 撞回原墙**
  - 自进化：问题成立 / 建议合理 / — 不需要
  - 影响：处于纯归因停泊（judge 修复预算耗尽后不再改写场景、只等待退出锚点的停泊态）的 spec 在 12-24 03:25（本地）被 stuck 越线检查再次自动重开验证：03:32 派发的 judge run 空转 886.7 秒、花费 $3.17（其中 API 停滞 277.1 秒占其墙钟 31.3%），03:47 裁决完成同一秒又转回停泊，整轮零状态推进零新信息；这是已立项的停泊重入缺口在本窗口内的再次复发（此前两轮见 12-24 回顾）。
  - 证据：fenix-harness.log 19:25:00Z（03:25 本地）「BLOCKER CHECK: Stuck in 'testing' for 175 minutes (threshold: 160.0m)」同秒「Transition: add-fenix-obsidian-v1 implemented → testing (channel=auto, agent_type=verifier)」；19:32:30Z 派发 planner-judge-add-fenix-obsidian-v1-1798054350；run_metrics 结算 terminal=success、duration_seconds=886.673、cost_usd=3.171804、停滞 3 次合计 277.1 秒（最长单次 129.7 秒）；19:47:17Z「修复预算已耗尽，转纯归因停泊 — 拒收本次 scenario-repaired 申报（judge 自称已修场景而被预算墙拒收的申报）」与 _frozen_hold=true 同秒回写。
  - 调查评估：在 spec add-fenix-obsidian-v1（本窗口唯一在验 SPEC，fob 个人知识库工具链，已于 12-24 09:51 本地 push）夜间停泊段暴露。已核实事实：停泊态自 12-23 21:25（本地）声明三个退出锚点（人工处置/新修复 run 落地/场景集变更），本窗口重入发生前无一满足（git 无新提交、场景集冻结复用、无人工处置）；同日 administrator 处置 run（admin-add-fenix-obsidian-v1-1798064906，处置记录 38570de77571）经源码级只读诊断给出确定性归因——pm_engine.check_blockers 对 stuck 越线（spec 停留同一状态超阈值分钟数触发的检查）的 auto-recovery 直接重置状态重派验证（日志实证 16:08:18Z 与 19:24:59Z 两次 implemented→testing），且 admin_monitor._detect_stuck 豁免清单缺 spec_is_parked 停泊豁免（同文件 spec_is_undriven 已有），停泊 spec 每约 160 分钟误发一次 stuck 告警。归因证据边界：该归因由处置 run 引用源码与日志实证得出，当日证据足以支撑，不再列多假说。与存量工作关系：todo.md 12-24 条目「修复预算停泊态被自动重入整轮重验」（自进化 ✓ 值得立项、待处理）已覆盖同一缺口，本条为其复发新实例并补上处置 run 新定位的两个源码落点，不重复立项方向；另 22:43Z 起「auto-recovery 跳过纯归因停泊」日志出现、越线不再触发 Transition，说明跳过分支存在但未接入越线重置路径。结论：一次空裁决 $3.17 加 886.7 秒墙钟，修复杠杆点已明确到 check_blockers 与 _detect_stuck 两处。
  - 建议：与 todo 12-24 条目合并为同一 SPEC 施工：pm_engine.check_blockers 的越线重置路径接入 _frozen_hold 停泊检查（停泊 spec 越线只累加计数、不重置重派），admin_monitor._detect_stuck 豁免清单补 spec_is_parked，使 22:43Z 起已生效的跳过分支与越线路径共用同一停泊闸门。

### 失误
- （当日无）

### 可改进
- **token_budget 升级告警挂账 35.7 小时，spec 收口后仍不闭环**
  - 自进化：问题成立 / 建议部分合理 / — 不需要
  - 影响：无已发生直接损失，复发敞口为每条升级告警无限期挂账至人工可达为止：告警在飞期间 spec 又新增约 4.77M input（成本 $5.91，累计 89.45M→136.56M、$101.33→$107.24，达预算 273%）；spec 已 push 完成而告警仍未处理，下次大 spec 触发同类告警将复现同形态挂账。
  - 证据：告警 d3e84bb4584f（escalation/token_budget 升级，warning，描述「预算 100% 警告：累计 input 89.45M/预算 50M（179%）」）与 d10e77f9664b（escalation/token_budget，major，「预算 95% 近满告警」）均 created 2026-12-23T06:24:49Z、handled=False；两条 choices（告警预定义处置选项：知情确认/冻结止损/调大预算）原文均注明需人工在 Dashboard/STATE 处置；STATE.md status: pushed、_tokens_in=136561602、_cost_usd=107.240753、_frozen_hold=False；数据摘要「超 24 小时未处理提醒 2 条（全量台账口径）：已登记 35.7 小时未处理」。
  - 调查评估：在 spec add-fenix-obsidian-v1 收口段暴露。已核实事实：两条升级告警 12-23 14:24（本地）同秒登记后无任何处置动作；窗口内虽有 administrator 处置 run 在飞（1798064906），其处置对象是 stuck 信号，token_budget 不在自动处置范围；spec 已于 12-24 09:51（本地）完成 push（STATE 迁移 done → pushed、verification-report 提交 e84c514 入库），告警不随 spec 终态自动闭环，至今 handled=False。12-24 回顾已立项「token 预算告警 179% 后零约束」（建议含超时自动再升级进处置链），本条聚焦其未覆盖的两个收口面：spec 终态后挂账告警无自动闭环；超时提醒仅台账口径（数据摘要两条重复提醒）不进处置链。旁证：同窗口处置 pending 记录 b129710b0eea（stuck 处置的夜间静默窗跳过登记，result=skipped）也以「留待下一轮自然重试」挂账未回写，孤儿收敛另有补记机制（5e32a86028e1）但覆盖不全。另注：两条告警 severity 与档位映射疑似错位（95% 档标 major、100% 档标 warning），是否有意设计未核实。结论：升级告警生命周期只有登记与人工 choices，缺终态收口与超时升级两条自动路径；headless 无人值守模式下人工路径不可达即永久挂账。
  - 建议：立项告警生命周期收口：spec 终态（pushed/archived/冻结）时自动闭环其名下挂账 escalation（result 注明终态收口）；升级告警超时（如 2 小时）自动升级进 administrator 处置链，headless 下按预算策略给默认裁决或至少转人工通知；顺带核查 severity 与档位映射是否有意错位。

## 2026-12-26

- 自上次自省以来无 SPEC 活动，跳过自省。

## 2026-12-27

- 自上次自省以来无 SPEC 活动，跳过自省。

## 2026-12-28

- 自上次自省以来无 SPEC 活动，跳过自省。

## 2026-12-29

- 自上次自省以来无 SPEC 活动，跳过自省。

## 2026-12-30

- 自上次自省以来无 SPEC 活动，跳过自省。

## 2026-12-31

- 自上次自省以来无 SPEC 活动，跳过自省。

## 2027-01-01

- 自上次自省以来无 SPEC 活动，跳过自省。

## 2027-01-02

- 自上次自省以来无 SPEC 活动，跳过自省。

## 2027-01-03

- 自上次自省以来无 SPEC 活动，跳过自省。
