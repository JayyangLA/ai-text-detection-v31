# Route B31 · 检索、规划与审阅对照

B31 沿用 B3 的生成流程和六个检测器，在 LFRQA 上逐题核对三个问题：检索片段支持了哪些事实，规划让初稿多答对或漏答了什么，审阅建议让同一份初稿改对或改错了什么。 [B3 基线](https://github.com/JayyangLA/route-b3-ai-text-detection) · [工作区导航](WORKSPACE_PATHS.md)

## 相对 B3 的改进

| 环节 | B31 的改动 | 核验证据 |
|---|---|---|
| 检索 | 逐题标注 Writer 收到的 top-3 片段能支持哪些事实，再做一次只替换其中一段的对照。 | LFRQA 40 题中，10 题命中标注文档，21 题的片段完整支持至少一个关键事实。审计覆盖 480 份答案，含直接写作、规划后写作和检索后写作。 [逐题报告](deliverables/LFRQA_AUDIT_ZH.md) |
| 规划 | Writer 收到规划前先检查结束状态、JSON 结构和来源 ID。规划无效或被截断时，Writer 直接根据原问题和证据作答。 | 复核 440 份 B3 规划。438 份有效规划对应的 Writer 请求与 B3 逐字段一致。另有 2 份非法 JSON，B31 会将它们从预写区移除。 [改动与验收](deliverables/DEFECTS_ZH.md) |
| 审阅 | 同一份初稿都修订一轮，一臂保留内容建议，一臂清空建议。两臂使用相同的修订提示、长度约束和采样设置。 | 160 组归档请求中，69 组原本有内容建议，可用于两臂对照。同期、跨日补齐和两臂同次补发分别统计。 [完整结果](deliverables/M_EMPTY_FEEDBACK_ZH.md) |

## 三个对照测到了什么

![三个 LFRQA 对照各自的完整事实覆盖。单段替换 10 到 24，反馈建议 92 到 98，加入规划 385 到 357。](deliverables/figures/coverage.svg)

每个面板用自己的计数轴。R 只数预先指定的目标事实，M 和 SR 数全部关键与补充要点。同一个要点在不同答案里答对时分别计数。

![SR−R 新增 21 次关键事实完整覆盖，失去 48 次。新增按写入路径拆分，失去按规划问题拆分。](deliverables/figures/sr-core-fact-changes.svg)

这张图只数关键事实的完整覆盖变化。SR 新增 21 次，其中规划完整列出后写入 10 次、Writer 补齐部分规划 10 次、Writer 自行补入 1 次。SR 失去 48 次，其中规划漏列 23 次、只列一部分 20 次、写错 5 次。 [逐条追溯](deliverables/LFRQA_SR_FACT_TRACE_ZH.md)

![按生成器拆分 SR−R 关键事实的完整覆盖变化。上条是新增路径，下条是失去原因。Qwen 新增 14 次、失去 21 次。DeepSeek 新增 7 次、失去 27 次。](deliverables/figures/sr-core-fact-changes-by-generator.svg)

两个生成器各比较 80 对。加规划后，Qwen 新增 14 次、失去 21 次关键事实完整覆盖，失去的部分是规划漏列 9 次、只列一部分 9 次、写错 3 次。DeepSeek 新增 7 次、失去 27 次，其中漏列 14 次、只列一部分 11 次、写错 2 次。 [分生成器结果](deliverables/LFRQA_SR_LIVE_ZH.md#原要点盲评)

按逐条追溯的新增路径，Qwen 有 6 次在规划里完整列出并写入初稿，7 次由 Writer 补齐不完整的规划，1 次由 Writer 自行补入。DeepSeek 分别为 4 次、3 次和 0 次。 [69 条事实变化的追溯](deliverables/LFRQA_SR_FACT_TRACE_ZH.md)

| 对照 | 样本 | 事实完整覆盖 | 确认错误 |
|---|---:|---:|---:|
| R 原段落 → 替换一段证据 | 4 题 · 16 对 | 目标事实 10/28 → 24/28 | 2 → 4 |
| M 空反馈 → 保留建议 | 首批同期 57 对 | 92 → 98 | 27 → 24 |
| M 空反馈 → 保留建议 | 跨日补齐 11 对 | 12 → 15 | 7 → 8 |
| M 空反馈 → 保留建议 | 两臂同次补发 1 对 | 1 → 0 | 1 → 1 |
| R → SR，固定证据再加规划 | 40 题 · 160 对 | 385 → 357 | 51 → 46 |

- **替换一段证据后，答案答对了更多目标事实，错误也多了两个。** 这项结果来自表中的 4 道题。 [证据替换](deliverables/R_SWAP_ZH.md)
- **同期保留审阅建议后，多答对的是补充事实。** 关键事实新增 7 次、失去 8 次。 [审阅反馈](deliverables/M_EMPTY_FEEDBACK_ZH.md)
- **加规划后，答案答对的事实更少，确认错误也更少。** 关键事实新增 21 次、失去 48 次。失去的事实中，规划漏列 23 次、只列部分 20 次、写错 5 次。 [规划对照](deliverables/LFRQA_SR_LIVE_ZH.md) · [69 条事实变化的追溯](deliverables/LFRQA_SR_FACT_TRACE_ZH.md)

### 六个检测器的变化

![R 的 16 对单段证据替换和 M 首批同期的 57 对，分别展示六个检测器在两臂的报警率。](deliverables/figures/rm-alarm-rates.svg)

R 比较原段落和替换一段证据后的报警率，每臂 16 份答案。M 比较空反馈和保留建议后的报警率，每臂是首批同期的 57 份答案。条形长度表示该臂触发报警的答案占比，判定阈值沿用 B3 的冻结设定。两项对照里，Fast-GPT2 的报警率都上升，MAGE 都下降。 [R 报警数与翻转](deliverables/R_SWAP_ZH.md#六个检测器的报警变化) · [M 首批报警数与翻转](deliverables/M_EMPTY_FEEDBACK_INITIAL_ZH.md)

![SR 相对 R 的 AUROC 差值。六个检测器各画两种生成器的点估计与区间。](deliverables/figures/sr-auroc.svg)

加入规划后，MAGE 对 Qwen 答案的 AUROC 下降 12.14 个百分点，SuperAnnotate 对 DeepSeek 答案下降 4.15 个百分点。这两项的 95% 区间均低于零，所有漏检率差值的区间都包含零。每个生成器比较 80 对答案，使用同一组 100 份人类答案作为参照。区间按题重抽，同题的两个 seed 一起抽，未作多重比较校正。 [完整点估计、区间和报警数](deliverables/LFRQA_SR_LIVE_ZH.md#六个检测器)

![六个检测器对 Qwen 和 DeepSeek 的漏检率差值及 95% 按题配对置信区间。正值表示加规划后漏检增多。](deliverables/figures/sr-fnr.svg)

漏检率图按生成器和检测器分别画出 SR 减 R 的差值，单位是百分点。**正值表示加规划后漏检增多。** 横线是 95% 按题配对置信区间，同一题的两个 seed 一起重抽。两臂用相同的冻结阈值。

### 新版 Planner 的进度

两个新版 Planner 各有 160 对输入通过离线验收。一版让 Planner 先列清题目要求再取证，另一版逐项核对证据、动作和适用条件。两版对初稿质量的影响还要用同期生成和盲评来测。 [对照设计、验收和预算](deliverables/LFRQA_PLANNER_CONTROLS_ZH.md)

## 阅读与复算

- [工作区导航](WORKSPACE_PATHS.md)汇总源码、盲评标注、逐题表、检测分数和生成日志。
- 用仓库内的归档 JSON 重画首页图表。安装 Matplotlib 后在 B31 根目录运行 `python -B source/plot_readme.py`。
- 完整实验复算从同级 `route_b3` 读取冻结协议及归档，按报告中的输入哈希核对本地副本。 [复算入口](WORKSPACE_PATHS.md#离线复算)
