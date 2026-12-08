# AI Text Detection v31 工作区导航

v31 复用 [AI Text Detection v3 冻结基线](https://github.com/JayyangLA/ai-text-detection-v3/blob/main/WORKSPACE_PATHS.md)。下方是源码、档案和报告入口。

## 报告

| 入口 | 内容 |
|---|---|
| [B3 缺陷与 B31 改动清单](deliverables/DEFECTS_ZH.md) | R、S、M 各项问题、源码和档案证据、受影响的结论、改动和验收 |
| [LFRQA 40 题审计报告](deliverables/LFRQA_AUDIT_ZH.md) | 片段实际支持、答案质量、双 seed 配对区间和典型案例 |
| [40 题内部逐题表](results/audit/QUESTION_AUDIT_ZH.html) | 展开题号查看参考、片段 ID 和原句、12 份盲评结果、六个检测器的分数和报警翻转 |
| [ASQA 归档规划对照](deliverables/PLANNING_ZH.md) | 原 20 题 Qwen 的 P−D 和 RP−R、事实增删、错误从提纲到初稿的追溯 |
| [M 空反馈、R 单段证据替换](deliverables/CONTROLS_ZH.md) | 离线验证、可运行的实验请求和下一阶段调用量 |
| [R 单段替换同期实验](deliverables/R_SWAP_ZH.md) | 四题 16 对正文的盲评、逐对六检测器分数及报警变化 |
| [M 空反馈对照首批结果](deliverables/M_EMPTY_FEEDBACK_INITIAL_ZH.md) | 57 对同批生成的盲评、六检测器配对和 12 个缺失配对的提交记录 |
| [M 空反馈对照完整结果](deliverables/M_EMPTY_FEEDBACK_ZH.md) | 按生成批次分开报告首批 57 对、跨日 11 对与两臂同次补发 1 对 |
| [LFRQA 的 SR−R 对照](deliverables/LFRQA_SR_ZH.md) | 160 对冻结输入、320 / 480 次调用预算、原要点盲评和六检测器配对方案 |
| [LFRQA SR−R 同期结果](deliverables/LFRQA_SR_LIVE_ZH.md) | 160 对同期初稿的盲评、六检测器及按题配对区间 |
| [SR−R 关键事实追溯与规划改进](deliverables/LFRQA_SR_FACT_TRACE_ZH.md) | 逐条解释 21 次新增与 48 次失去，给出规划改版的案例和验收方法 |
| [LFRQA 两项 Planner 独立对照](deliverables/LFRQA_PLANNER_CONTROLS_ZH.md) | 对照臂、160 组冻结输入、归档案例、同期调用量和原要点盲评方案 |

## 源码和结构化结果

| 工作 | 入口 |
|---|---|
| LFRQA 归档连接、主视图和配对复算 | [归档连接](source/archive.py) · [统计入口](source/audit.py) · [输入与哈希核验](results/audit/archive_verification.json) · [逐题审计 JSON](results/audit/question_audit.json) · [逐对 JSON](results/audit/answer_pairs.json) · [配对统计 JSON](results/audit/paired_statistics.json) |
| 盲评标注 | [LFRQA 01–14](data/annotations/01-14.json) · [15–28](data/annotations/15-28.json) · [29–40](data/annotations/29-40.json) · [ASQA 01–10](data/annotations/planning-qwen-01-10.json) · [11–20](data/annotations/planning-qwen-11-20.json) · [ASQA 错误追溯](data/annotations/planning_error_traces.json) |
| S 的归档质量与新 Writer 请求 | [ASQA 初稿复算](source/planning_audit.py) · [初稿明细](results/planning/asqa_qwen20.json) · [规划结构校验入口](source/plan_gate.py) · [440 条规划的核验](results/planning/plan_gate_verification.json) |
| R 和 M 对照 | [请求构造和运行入口](source/controls.py) · [R 替代来源选择](data/controls/r_design.json) · [R 替代片段](data/controls/r_swaps.json) · [R 请求](results/controls/r_requests.json) · [M 请求](results/controls/m_requests.json) · [R 核验](results/controls/r_verification.json) · [M 核验](results/controls/m_verification.json) |
| R 同期生成后的分析 | [生成验收和匿名答案](source/r_live_archive.py) · [生成核验](results/controls/r_live/generation_verification.json) · [盲评 01、24](data/annotations/r_live_01_24.json) · [盲评 25、32](data/annotations/r_live_25_32.json) · [评分源码](source/r_live_analysis.py) · [配对明细](results/controls/r_live/paired_analysis.json) |
| M 首批同期对照 | [提交与补发入口](source/m_live_run.py) · [归档验收和匿名答案](source/m_live_archive.py) · [首批核验](results/controls/m_live/generation_verification_initial.json) · [评分源码](source/m_live_analysis.py) · [首批逐题表](results/controls/m_live/QUESTION_PAIRS_ZH_INCOMPLETE.html) · [首批配对明细](results/controls/m_live/paired_analysis_incomplete.json) |
| M 完整对照 | [完整生成核验](results/controls/m_live/generation_verification.json) · [34 题逐题表](results/controls/m_live/QUESTION_PAIRS_ZH.html) · [69 对完整明细](results/controls/m_live/paired_analysis.json) · [逐题表源码](source/m_live_report.py) |
| LFRQA SR−R | [输入核验脚本](source/sr_control.py) · [160 对输入](results/controls/sr/requests.json) · [离线核验与预算](results/controls/sr/verification.json) |
| SR−R 同期结果 | [生成入口](source/sr_live_run.py) · [验收和匿名视图](source/sr_live_archive.py) · [生成验收](results/controls/sr/live_analysis/generation_verification.json) · [评分和统计](source/sr_live_analysis.py) · [40 题逐题表](results/controls/sr/live_analysis/QUESTION_PAIRS_ZH.html) · [160 对完整数据](results/controls/sr/live_analysis/paired_analysis.json) |
| SR−R 关键事实追溯 | [复算入口](source/sr_fact_trace.py) · [69 次变化逐条表](results/controls/sr/fact_trace/FACT_TRACE_ZH.html) · [完整数据](results/controls/sr/fact_trace/audit.json) · [机制计数与输入哈希](results/controls/sr/fact_trace/summary.json) |
| Planner 改进对照 | [离线入口](source/planner_controls.py) · [逐项证据核对](source/planner_evidence_gate.py) · [归档用例](data/controls/planner_archived_cases.json) · [联合输入](results/controls/planner/requests.json) · [联合核验](results/controls/planner/verification.json) · [仅先列要求](results/controls/planner/requirements/verification.json) · [仅逐项核对](results/controls/planner/evidence/verification.json) |
| Planner 第 21 题四对初稿 | [README 对照](README.md#第-21-题四对同请求初稿) · [逐对数据](results/controls/planner/readme_q21_pair_diagnostic.json) · [复算源码](source/planner_q21_diagnostic.py) · [原稿和盲评](deliverables/LFRQA_PLANNER_Q21_Q22_REVIEW_ZH.md#q21) |
| Planner 第 22 题两对初稿 | [README 对照](README.md#第-22-题两对同请求初稿) · [逐对数据和双 seed 入组记录](results/controls/planner/readme_q22_pair_diagnostic.json) · [原稿和盲评](deliverables/LFRQA_PLANNER_Q21_Q22_REVIEW_ZH.md#q22) |
| Planner 第 23 题四对初稿 | [README 对照](README.md#第-23-题四对同请求初稿) · [逐对数据和留一](results/controls/planner/readme_q23_pair_diagnostic.json) · [全文盲评与复算](deliverables/LFRQA_PLANNER_Q23_REVIEW_ZH.md#q23) |

## 离线复算

在 PowerShell 执行。逐题判断来自定稿的人工盲评标注，命令重做归档连接、输入核验和统计。

```powershell
Set-Location -LiteralPath 'F:/Codex_workspace/nlp_pre/ai-text-detection-v31'
& F:/Anaconda/envs/harness/python.exe -B source/audit.py
& F:/Anaconda/envs/harness/python.exe -B source/planning_audit.py
& F:/Anaconda/envs/harness/python.exe -B source/plan_gate.py
& F:/Anaconda/envs/nlp/python.exe -B source/controls.py freeze-r
& F:/Anaconda/envs/harness/python.exe -B source/controls.py verify all
& F:/Anaconda/envs/harness/python.exe -B source/sr_control.py --verify
& F:/Anaconda/envs/harness/python.exe -B -X utf8 source/sr_fact_trace.py --analyze
& F:/Anaconda/envs/harness/python.exe -B -X utf8 source/planner_controls.py --verify
```

## 对照的生成状态

- **R 的证据作用**已在四道 LFRQA 题完成 16 对同期生成和配对分析。日志记录 32 个成功回答和 1 次首发连接失败。 [同期实验](deliverables/R_SWAP_ZH.md)
- **M 的建议贡献**首批提交 138 次，后续只补发失败的 13 个请求。69 对修订稿的盲评和检测已完成，首批同期和补齐配对分开汇报。 [完整实验](deliverables/M_EMPTY_FEEDBACK_ZH.md) · [首批快照](deliverables/M_EMPTY_FEEDBACK_INITIAL_ZH.md)
- **LFRQA 在检索背景下的规划增益**已完成 480 次同期提交，160 对均使用有效规划并生成两臂。在 320 份初稿上完成盲评和六检测器配对比较。 [同期结果与复算](deliverables/LFRQA_SR_LIVE_ZH.md) · [离线设计](deliverables/LFRQA_SR_ZH.md)
