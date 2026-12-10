# B3 缺陷与 v31 改动清单

## R 检索到了什么

**B3 的评估缺项。** 检索入口从 LoTTE technology/test 取 BM25 排名前三的切段，归档 B3 Writer 的段落 ID。LFRQA 两批各有 5/20 题的前三段命中作者标注来源，合计 10/40。文档 ID 命中衡量来源重合，事实支持要核对实际进入提示词的段落。B3 的流程和检测复算没有逐题对照参考答案、实际切段与 D/S/R 正文。 [冻结检索算法](https://github.com/JayyangLA/ai-text-detection-v3/blob/main/formal/module_transfer/source/freeze_retrieval.py#L70) · [原题 top-3](https://github.com/JayyangLA/ai-text-detection-v3/blob/main/formal/module_transfer/data/lfrqa_retrieval.json) · [新题 top-3](https://github.com/JayyangLA/ai-text-detection-v3/blob/main/formal/module_transfer_40/data/lfrqa_retrieval.json) · [B3 检测复算](https://github.com/JayyangLA/ai-text-detection-v3/blob/main/formal/module_transfer_40/source/compare_factors.py#L73)

**影响的结论。** B3 的 R−D 与 R−S 数字衡量归档工作流的可检测性差异。解释哪些事实来自实际片段、R 有没有多答对要点、哪些变化与漏检一起出现，需要逐题事实判读。R−D 同时带入三段上下文，R−S 还涉及规划条件差异，单段内容的作用需要同域内对照。

**v31 改动与验收。** 每题的事实要点先标片段支持，记录来源 ID 和短原句。对同题的 D、S、R 统一标正确覆盖、遗漏和错误，判读后再连接六个检测器的原始分数及报警。复算时在同题、同模型、同 seed 键上比较 R−D 与 R−S，主视图按前至多 128 个 GPT-2 tokens，分数按各检测器的冻结方向统一，按 B3 域内阈值读报警。AUROC 与 FNR 区间按题重抽并保留双 seed。另实现 4 题、16 组的单段替换请求，两个分支逐字段比对，只改变所选段落正文。 [审计与复算入口](../source/audit.py) · [审计结果](../results/audit/) · [R 对照报告](CONTROLS_ZH.md#r-的单段证据替换)

## S 计划内容及无效计划的转发

**B3 的评估缺项。** 单模块队列的 S 对应较早的 P，带检索的 SR 对应 RP。B3 较早的规划链语义抽查在预选 5 题、两 seed、有无检索的 20 条链上记录提纲命题在初稿中的采纳。该抽查按提纲命题计数，S−D 与 SR−R 的答案事实增删需要各自成对比较。 [旧条件与共享初稿](https://github.com/JayyangLA/ai-text-detection-v3/blob/main/source/workflow.py#L15) · [单模块队列条件](https://github.com/JayyangLA/ai-text-detection-v3/blob/main/formal/module_transfer/source/generate.py#L89) · [既有提纲到初稿抽查](https://github.com/JayyangLA/ai-text-detection-v3/blob/main/runs/test20_two_seeds/plan_audit.json) · [ASQA DeepSeek 的 SR 队列](https://github.com/JayyangLA/ai-text-detection-v3/blob/main/formal/module_context_asqa_deepseek/README.md)

**B3 的实现问题。** B3 会给无效计划打标，但生产路径仍将其原样送给 Writer。这是 B3 协议显式配置的原文转发策略。原 LFRQA DeepSeek 的两组计划确实发生了这一情况，分别为 `technology-forum-test-239`、seed 1729 和 `technology-forum-test-1833`、seed 2718。两者都以 `stop` 停止，校验记录均为 `invalid_json`，Writer 的预写区保留非法 JSON 原文。前者在字符串内保留未转义的组名双引号，后者包含 JSON 不支持的反斜杠加空格。 [B3 无效计划策略](https://github.com/JayyangLA/ai-text-detection-v3/blob/main/source/protocol.json#L225) · [旧主流程转发](https://github.com/JayyangLA/ai-text-detection-v3/blob/main/source/workflow.py#L391) · [单模块转发](https://github.com/JayyangLA/ai-text-detection-v3/blob/main/formal/module_transfer/source/generate.py#L89) · [两例的 Writer 请求、校验及路径](../results/planning/plan_gate_verification.json)

**影响的结论。** 两条原 B3 S 归档答案属于“调用了 Planner 并把它的输出交给 Writer”的结果，其中两个 Writer 接收的是无效结构。S−D 归档结果仍可按实际工作流复算，判断“已通过结构校验的规划”时应显式标记两组。规划的 60–90 内容词是软目标。LFRQA 有 73/158 份结构有效提纲落在软目标以外，ASQA 原 Qwen 的 P/RP 有 56/80 份落在软目标以外。结构有效只反映格式、结束状态和来源 ID 约束，实际事实和采纳要在成对初稿中判断。 [B3 Planner 目标及使用规则](https://github.com/JayyangLA/ai-text-detection-v3/blob/main/source/protocol.json#L144) · [v31 规划输入核验](../results/planning/plan_gate_rows.json)

**v31 改动与验收。** 归档侧用同一要点评价配对初稿中新增的正确事实、遗漏和新带入的错误。新生成侧在计划结构无效或输出被截断时把预写区置为 `(none)`，保留原问题、参考段落、Writer 提示、模型及参数，并记录 `invalid_plan_fallback`。保留原 Planner 原文与校验作为证据，退回直接写入分支无需新增调用。计划调用本身失败时保留阻断路径。离线对照 440 份 B3 规划和实际 Writer 请求，通过 438 份有效计划的逐字段一致性核验，两份无效计划从 v31 Writer 预写区移除。另用模拟输入检查未知来源 ID、截断和调用失败。 [两类归档初稿的比较](../source/planning_audit.py) · [新 Writer 请求入口](../source/plan_gate.py#L16) · [核验结果](../results/planning/plan_gate_verification.json)

## M 审阅建议和修订步骤混在一起

**B3 的对照缺项。** M 将同一 D 初稿、程序长度报告和审阅建议送给一次新修订。修订提示要求重新写作，建议可为空。B3 缺少保留修订调用但置空已接受内容建议的成对结果。两个 LFRQA 队列合计 160 组，69 组有可转发建议，91 组的内容建议已经为空。空建议的 91 组中有 87 份终稿正文哈希与初稿不同。 [M 阶段实现](https://github.com/JayyangLA/ai-text-detection-v3/blob/main/formal/module_transfer/source/generate.py#L94) · [反馈构造](https://github.com/JayyangLA/ai-text-detection-v3/blob/main/source/review_tools.py#L45) · [160 组归档核验](../results/controls/m_verification.json)

**影响的结论。** M−D 归档差值反映整条审阅和修订路线。正文在空建议下也会改变，因而需要“有建议修订 − 空反馈修订”区分内容建议贡献。“空反馈修订 − 初稿”估计这套提示下修订的其余变化。新分支的事实质量和检测效果需要生成并评分。

**v31 改动与验收。** 用归档中的同一 D 初稿、证据和已校验建议重建 M 请求，把 `content_issues` 改成 `[]` 生成空反馈分支。160 个正常请求匹配 B3 阶段缓存，单字段替换后与空反馈请求完全匹配。69 组可比较两个不同输入，91 组记录为输入相同。两分支执行入口已用本地假响应核验实际请求和重复调用缓存。下一阶段生成预算为 M 138 次修订加 R 32 次写作。复用 B3 正常分支时为 M 69 次和 R 16 次。 [输入核验与复算命令](CONTROLS_ZH.md)

## 归档连接和验收

逐题分析从 B3 的题单、参考、检索片段、生成全文、检测分数和冻结阈值读取。检查 40 个题号、480 个题号 × 模型 × seed × 条件答案键及全文 SHA-256，复核 160 个 R 请求的三个检索 ID，按唯一键连接每个检测器并核对视图。逐题表记录事实判断、证据与成对的分数，统计表记录样本数和配对区间。 [归档读取](../source/archive.py) · [审计与配对复算](../source/audit.py) · [内部审计产物](../results/audit/)

离线复算规划门控及 R/M 两类未来实验输入。

```powershell
& F:/Anaconda/envs/harness/python.exe -B source/plan_gate.py
& F:/Anaconda/envs/harness/python.exe -B source/controls.py verify all
```
