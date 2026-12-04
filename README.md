# Route B31 · 检索、规划与审阅对照

B31 在 [Route B3](https://github.com/JayyangLA/route-b3-ai-text-detection) 的生成工作流和六个 AI 文本检测器上增加了逐题证据审计、规划校验，以及能单独比较检索证据、规划和审阅建议的对照。问题、模型、seed、原检索片段和检测阈值因此可以逐项核查。 [工作区导航](WORKSPACE_PATHS.md)

## 相对 B3 的改进

| 环节 | B31 的改动 | 核验证据 |
|---|---|---|
| 检索 | 在文档命中之外，核查实际进入 Writer 的 top-3 片段能支持哪些事实。用单段替换检验新证据的作用。 | LFRQA 40 题中，10 题命中标注文档，21 题的片段完整支持至少一个关键事实。归档审计涵盖 480 份 D、S、R 答案。 [逐题报告](deliverables/LFRQA_AUDIT_ZH.md) |
| 规划 | 校验结束状态、JSON 结构和来源 ID。无效或截断的规划回退到无规划 Writer，记录原始输出和回退原因。 | 复核 440 份 B3 规划。438 份有效规划的 Writer 请求逐字段一致，另 2 份非法 JSON 从预写区移除。 [改动与验收](deliverables/DEFECTS_ZH.md) |
| 审阅 | 为同一初稿构造空反馈和保留建议两臂，固定修订提示、长度约束及其它设置。 | 160 组归档请求中有 69 组可比较两种不同输入。同期、跨日和同次补发的结果分别报告。 [完整结果](deliverables/M_EMPTY_FEEDBACK_ZH.md) |

## 已完成的实验

![三个 LFRQA 对照各自的完整事实覆盖。单段替换 10 到 24，反馈建议 92 到 98，加入规划 385 到 357。](deliverables/figures/coverage.svg)

图中各面板有独立的计数轴。R 面板统计预先指定的目标事实。M 和 SR 面板统计全部关键与补充要点的完整覆盖，同一要点可在不同答案中重复计数。

| 对照 | 样本 | 事实完整覆盖 | 确认错误 |
|---|---:|---:|---:|
| R 原段落 → 替换一段证据 | 4 题 · 16 对 | 目标事实 10/28 → 24/28 | 2 → 4 |
| M 空反馈 → 保留建议 | 首批同期 57 对 | 92 → 98 | 27 → 24 |
| M 空反馈 → 保留建议 | 跨日补齐 11 对 | 12 → 15 | 7 → 8 |
| M 空反馈 → 保留建议 | 两臂同次补发 1 对 | 1 → 0 | 1 → 1 |
| R → SR，固定证据再加规划 | 40 题 · 160 对 | 385 → 357 | 51 → 46 |

单段替换补到了目标事实，同时带入了两个额外错误。保留建议的同期净增来自补充事实，关键事实新增 7 次、失去 8 次。加入规划后关键事实新增 21 次、失去 48 次。48 次失去中，规划漏列 23 次、只列部分 20 次、写错 5 次。 [证据替换](deliverables/R_SWAP_ZH.md) · [审阅反馈](deliverables/M_EMPTY_FEEDBACK_ZH.md) · [规划对照](deliverables/LFRQA_SR_LIVE_ZH.md) · [69 条事实变化的追溯](deliverables/LFRQA_SR_FACT_TRACE_ZH.md)

### 六个检测器的变化

![SR 相对 R 的 AUROC 差值。六个检测器各画两种生成器的点估计与区间。](deliverables/figures/sr-auroc.svg)

SR−R 使用同一组 100 份人类答案，每个生成器比较 80 对。图中区间为按题配对重抽的未调整 95% 百分位区间，题内保留两个 seed。Qwen 的 MAGE 差值为 −12.14 个百分点，DeepSeek 的 SuperAnnotate 为 −4.15 个百分点，这两项的区间均低于零。所有 FNR 差值区间都包含零。 [完整点估计、区间和报警数](deliverables/LFRQA_SR_LIVE_ZH.md#六个检测器)

### 新版 Planner 的进度

“先列清题目要求再取证”和“逐项核对证据、动作与适用条件”都已完成 160 对的离线输入验收。两项改动对初稿质量的影响待同期生成与盲评。 [对照设计、验收和预算](deliverables/LFRQA_PLANNER_CONTROLS_ZH.md)

## 阅读与复算

- [工作区导航](WORKSPACE_PATHS.md)汇总源码、盲评标注、逐题表、检测分数和生成日志。
- 用仓库内的归档 JSON 重画首页图表。安装 Matplotlib 后在 B31 根目录运行 `python -B source/plot_readme.py`。
- 完整实验复算从同级 `route_b3` 读取冻结协议及归档，按报告中的输入哈希核对本地副本。 [复算入口](WORKSPACE_PATHS.md#离线复算)
