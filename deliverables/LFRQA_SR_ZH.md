# v31 LFRQA 的 SR−R 对照

按同期两臂方案生成的结果见 [SR−R 同期实验](LFRQA_SR_LIVE_ZH.md)。

固定 LFRQA 原 20 题和新增 20 题、两个生成器、seed 1729 和 2718，共 **160 个配对**。每对比较两份未审阅的初稿。R 直接使用原 top-3，SR 在同样的写作输入里加入通过 v31 校验的规划。复用归档 R 的标准预算为 **320 次**，同期重跑两臂为 **480 次**。本轮执行离线输入核验和评估设计，生成调用数为 0。 [配对输入](../results/controls/sr/requests.json) · [离线核验](../results/controls/sr/verification.json)

## 两臂输入

| 项目 | R | SR |
|---|---|---|
| 题单与配对键 | `qid × model × seed` | 与 R 一一对应 |
| Writer 所见证据 | 冻结原 top-3 的顺序、ID、标题和正文 | 同左 |
| Writer 的系统提示、用户模板、参数和长度要求 | B3 归档请求。温度 0.7，关闭 thinking，`max_tokens=256`，建议 70–90 词、允许 40–120 词 | 同左 |
| Writer 的 `<prewriting_material>` 正文 | `(none)` | v31 校验通过的 Planner 原文 |
| 上游阶段 | 直接 Writer | 同模型、同 seed 的 Planner 读同一问题和 top-3，再接 Writer |

生成器使用 `qwen3.6-plus-2026-04-02` 和 `deepseek-v4-flash-0731`。Planner 沿用 B3 的提示和参数，输出上限为 384 tokens。每个 R 请求从 B3 阶段归档复原，核对 Writer 请求、正文哈希、检索段落及既有评分索引。同一配对用结构有效的离线规划样例填入 SR 请求，逐字段比较；把预写区恢复为 `(none)` 后应与该对的归档 R 完全相同。样例只用于验证输入通路，实际规划和 SR 初稿将在生成时产生。 [原题归档](https://github.com/JayyangLA/ai-text-detection-v3/blob/main/formal/module_transfer/README.md) · [40 题设计](https://github.com/JayyangLA/ai-text-detection-v3/blob/main/formal/module_transfer_40/data/design.json) · [B3 冻结提示](https://github.com/JayyangLA/ai-text-detection-v3/blob/main/source/protocol.json) · [v31 校验入口](../source/plan_gate.py)

离线检查通过 160 个 R 请求、480 个按序挂入请求的证据段落和 960 个既有 R 分数。160 个有效规划样例均只改变预写区。对每个配对各模拟一次非法 JSON、未知来源和截断，三类均返回与 R 完全相同的 Writer 请求。160 次模拟 Planner 失败均阻断了 SR Writer。 [逐项核验](../results/controls/sr/verification.json)

### 无效规划怎么处理

- **结构通过。** 只将规划原文填进预写区。检查完整结束、JSON 键和类型、来源 ID。60–90 个规划内容词是软目标。事实准确性和来源实际支持度由后续判读检验。
- **调用成功但结构无效或截断。** 记录 `invalid_plan_fallback`，预写区回到 `(none)`。该 Writer 请求与 R 相同。结果可用于整个门控流程的描述，有效规划的 SR−R 比较使用确实送入规划的配对。
- **Planner 调用失败。** 记录 `planner_failed`，该配对的 SR Writer 暂无可用输入。数据表保留缺失键、失败原因、实际调用和补发轮次。写作失败或过短无法评分时，同样保留质量与检测各自的可用分母。

### 调用量

下表按每个计划阶段提交一次、160 对全数到达 Writer 计算，单位为生成请求。故障补发单独记账。若 Planner 调用失败，依赖它的 Writer 请求尚未提交。

| 方案 | 新 Planner | 新 SR Writer | 新 R Writer | 合计 | R 的来源 |
|---|---:|---:|---:|---:|---|
| 复用归档 R | 160 | 160 | 0 | **320** | 160 份原 R 正文和六检测器冻结分数 |
| 同期重跑两臂 | 160 | 160 | 160 | **480** | 同一批生成的新 R 正文和本地评分 |

320 次方案适合先做归档配对。原 20 题和新增 20 题的 R 初稿分别生成于 2026 年 11 月 20 日和 11 月 27 日，结果带有 R 与 SR 的生成批次差异。480 次方案用于同期比较。每对先完成 Planner 和门控，然后在同一配对内连续提交两条 Writer 请求。seed 1729 按 R→SR，seed 2718 按 SR→R，记录提交时间和返回模型。发生中断时保留成功响应与失败日志，单列跨批次补齐的配对。R 的两种来源对应两套对照结果。 [复用 R 的原始评分入口](https://github.com/JayyangLA/ai-text-detection-v3/blob/main/formal/module_transfer/source/score.py) · [v31 归档连接](../source/archive.py)

## 原要点盲评方案

1. 冻结 [LFRQA 逐题原要点](../results/audit/question_audit.json)，共 150 个关键要点、62 个补充要点。计划完整时每题 8 份初稿，每个生成器与 seed 组合各有 R 和 SR 两份。评阅端只显示题目、参考答案、原事实要点和随机编号的正文，隐藏臂别、模型、seed、规划文本、旧 R 标注及检测分数。选择复用 R 时也将它和新 SR 一起匿名判读。
2. 用同一题的要点逐份记录完全正确、部分覆盖、遗漏、确认错误和待核实说法。完全正确才计入覆盖。给同题语义相同的错误使用同一编号，必要时附原句，以便统计新增和去掉的错误。记下参考答案的历史版本和原有特殊判读口径。
3. 冻结匿名标签、文件哈希和每份正文哈希后揭盲。按配对键列出 `SR 覆盖集合 − R 覆盖集合`、反向丢失、错误增删与净变化。分别汇总关键和补充事实，按模型、题批和门控状态列分母。抽查典型增益和新增错误是否在规划里出现，带规划原句、片段来源和 Writer 是否采用的标注。先报告实际送入有效规划的配对，另列回退配对和全部可用流程结果。

## 六检测器配对方案

- **冻结视图与阈值。** 沿用 B3 的 `primary`，取前至多 128 个 GPT-2 tokens，全文最少 16 个 tokens 才进入检测。生成全文和评分视图分别算 SHA-256。六个检测器为 Fast-DetectGPT（GPT-2）、Desklib、RoBERTa、SuperAnnotate、RADAR 和 MAGE。Fast-GPT2 和 RoBERTa 的原分数乘 −1，其余保留正向。使用冻结的 LFRQA 阈值，定向分数严格大于阈值才报警。评分沿用 B3 本地模型，并逐检测器在冻结锚点上复验。复用 R 时核验并载入 960 个归档分数，本地新算 960 个 SR 分数。同期方案本地新算 1,920 个分数。 [阈值与方向](https://github.com/JayyangLA/ai-text-detection-v3/blob/main/formal/module_transfer_40/results/comparison.json) · [v31 锚点核验入口](../source/r_live_analysis.py)
- **逐对输出。** 每个检测器保存 R 和 SR 的原始分数、定向分数、阈值、定向差 `SR − R` 和报警翻转。完整时有 320 个初稿键、1,920 条分数记录和 960 项配对差。按模型汇总报警→漏检、漏检→报警、FNR 差和 AUROC 差。FNR 差以两种报警翻转的数量差除以有效配对数。分别列有效规划和回退组，标明配对成功率及每项指标的分母。
- **汇总与区间。** 对各生成器用 B3 冻结的 100 条 LFRQA 人类测试参照计算 AUROC，同分计半。沿用 10,000 次按题配对 bootstrap、随机种子 20261127 及未调整的 95% 百分位区间。保留 B3 的 LFRQA 抽样顺序，两臂共用题权重，双 seed 留在同一个单位。与 40 个实验题对应的人类答案跟题一起抽，其余 60 条测试人类答案独立重抽。阈值和 100 条校准参照固定。子组出现缺失配对时，每次重抽按抽中的有效配对数归一，并报告可用题数、配对数及无法估计的抽样数。 [B3 统计实现](https://github.com/JayyangLA/ai-text-detection-v3/blob/main/formal/module_transfer_40/source/compare_factors.py) · [v31 复算实现](../source/audit.py)

## 离线复算

在 v31 根目录执行，读取冻结归档并重建配对输入。

```powershell
& F:/Anaconda/envs/harness/python.exe -B source/sr_control.py --verify
```
