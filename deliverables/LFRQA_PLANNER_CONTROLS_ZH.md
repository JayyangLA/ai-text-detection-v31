# LFRQA 的两项 Planner 独立对照

两项改动各与同期的原版 SR 配对。第一项只改 Planner 提示，让它先列题目要求再取证。第二项从同一份原版规划出发，逐项核对证据、动作和适用条件，再交给 Writer。每项覆盖原 40 题、两个生成器和 seed 1729、2718，共 160 对。 [原 69 次关键事实变化](LFRQA_SR_FACT_TRACE_ZH.md)

## 第一项　先列清题目要求再取证

对照臂使用同期重跑的原版 Planner。改进臂只替换 Planner 的一段任务指令，要求先区分直接问题、适用对象和必要条件，再为每一项筛选能支持它的片段和原句。内部取证时用精确原句，输出在原有 `source` 字段登记来源 ID。可靠且直接相关的模型知识仍可标为 `model_knowledge`。缺条件或把握不足时放入 `unresolved`。两臂输出仍用原 JSON 字段，经同一 v31 校验，再由同一 Writer 设置生成。

这项对照估计整项提示改动的效果。先看 Planner 漏列、只列一部分、错用片段各有多少，再看改动能否增加初稿的正确覆盖。按原 top-3 的完整、部分及无实质支持分别报结果。

## 第二项　逐项核对证据、动作和适用条件

每组只生成一次原版规划。对照臂把通过原结构校验的规划原文交给 Writer。改进臂先让同一生成器以同一 seed 和采样设置读取原问题、原 top-3 和这份通过结构校验的规划，逐项核对来源、原句、动作、否定、版本和适用对象。核对请求用 JSON 输出，token 上限为 1,024。与题目直接相关且成立的 `model_knowledge` 可保留，证据只能支持部分主张时删去该整项。

本地代码核对判定是否覆盖每个规划点，以及片段 ID 和证据原句是否匹配。支持结论的引文还须来自该规划点原先标注的片段。全部通过时直接传原规划文本。部分通过时只从原 `answer_points` 删除未通过的项，保留其余内容和顺序，再走原结构校验和 Writer。证据含义由核对模型判定。筛选范围限于作答点，其他字段含有误述时仍可能传给 Writer。

原 Planner 调用失败时两臂都停止，成功但规划结构无效时两臂都回退到无规划 Writer。原规划通过结构校验且有作答点时才提交核对请求。改进臂在原规划无点、删光全部点、核对调用失败或响应不合格时，回退到与原 R 完全相同的请求。统计记录各项保留与删去、无规划回退及调用失败，按原分组纳入可用的回退初稿。 [核对和筛选源码](../source/planner_evidence_gate.py)

这项对照估计同一计划经核对和筛选后的效果。看送进 Writer 的错误规划点是否减少，同时检查有用点会不会被误删、SR 的关键事实覆盖是否下降。

## 离线输入核验

两项都用原题目、原 top-3 的 ID、顺序和原文，固定生成器、seed 和采样参数。Writer 的系统提示、题目、证据区、70–90 词约束、采样和 token 上限沿用原实验。Writer 输入允许随臂别变化的位置是预写区。第一项核对 Planner 的请求差异只落在任务指令中。第二项核对两 Writer 分支的共同原规划，以及删点、保留和回退后的预写区。参考答案、冻结要点、档案 R/SR 正文和检测分数均留在离线评估。

实际运行时以题号、模型、seed 为区组，记录每次提交的阶段、臂别、批次、模型、响应 ID、文本与请求哈希。同期合跑时，同一区组的 Writer 开始顺序应轮换，避免某一臂固定排在最后。报告按同期、回退和跨批次配对列出分母，调用失败单列。

离线复算核对了 160 组输入和 480 个原同期阶段记录。第一项的 160 组 Planner 请求均只在指定指令段有差异。第二项的 160 组核对请求均与同一份原版规划对应，逐组模拟无效核对结果时都精确回退到原无规划 Writer 请求。两项分别验收 320 个 Writer 输入绑定。本轮新增调用 0 次。 [合跑核验记录](../results/controls/planner/verification.json)

## 归档案例验收

这些题用来核对提示、判定接口与回退行为。复用真实归档的规划和片段，逐项核对分支用人工编写的预期判定检查程序。生成器会怎样拆题、核对和写初稿，由后续生成决定。 [案例标注](../data/controls/planner_archived_cases.json) · [离线案例核验](../source/planner_control_cases.py)

| 对照 | 归档案例 | 验收点 |
|---|---|---|
| 先列题目要求 | [02](../results/controls/sr/fact_trace/FACT_TRACE_ZH.html#q02) | 片段明确支持 Asciio 作为 ASCII 绘图界面，要求改进提示仍能为该作答点绑定片段。 |
| 先列题目要求 | [14](../results/controls/sr/fact_trace/FACT_TRACE_ZH.html#q14) | 作答目标是 macOS 键盘导航，Ubuntu 的 PAE 和键盘布局内容与所问动作不匹配。 |
| 先列题目要求 | [24](../results/controls/sr/fact_trace/FACT_TRACE_ZH.html#q24) | 原片段只说明新标签可以复用目录，正确的 iTerm profile 设置可来自可靠模型知识。 |
| 先列题目要求 | [29](../results/controls/sr/fact_trace/FACT_TRACE_ZH.html#q29) | 排查显示撕裂时，原第 1 段有 KDE 合成器设置，应覆盖这一因素。 |
| 逐项核对 | [02](../results/controls/sr/fact_trace/FACT_TRACE_ZH.html#q02)、[14](../results/controls/sr/fact_trace/FACT_TRACE_ZH.html#q14)、[24](../results/controls/sr/fact_trace/FACT_TRACE_ZH.html#q24) | 验收三类分支，分别检查证据充分的原规划原样通过、全删后回退、保留合适的模型知识。 |
| 逐项核对 | [15](../results/controls/sr/fact_trace/FACT_TRACE_ZH.html#q15) | 来源提到的 `Startup Partition` 不足以支持准确的菜单名 `Startup Disk`。 |
| 逐项核对 | [20](../results/controls/sr/fact_trace/FACT_TRACE_ZH.html#q20) | 区分忽略 SIGHUP 和阻止收到 SIGHUP。 |
| 逐项核对 | [21](../results/controls/sr/fact_trace/FACT_TRACE_ZH.html#q21) | 原提交可定位 Python 3.6.5，核对目标版本、提交和操作能否对应。 |
| 逐项核对 | [38](../results/controls/sr/fact_trace/FACT_TRACE_ZH.html#q38) | 小团队个案不足以推断 15 人专业团队的发生频率。 |
| 逐项核对 | [40](../results/controls/sr/fact_trace/FACT_TRACE_ZH.html#q40) | 区分打印指定区间与在终点提前退出，拒绝范围缺结束地址的写法。 |

第一项通过 4 个归档案例的指令与档案断言。第二项通过 8 个归档验收案例，覆盖全保留、部分删点和全删回退。另有 9 个异常响应通过拒收验收，包括未知片段、原文中找不到的引文、索引漏项或重复及响应截断。

## 同期重跑调用量

下表每组按各阶段一次请求计算。逐项核对按 160 份原规划均通过结构校验且含作答点计入，失败补发另计。两项都以原版 SR 为对照，无规划回退沿用对应的 Writer 调用名额。

| 同期执行方式 | 原 Planner | 改进 Planner | 逐项核对 | Writer | 合计 |
|---|---:|---:|---:|---:|---:|
| 只跑先列要求再取证 | 160 | 160 | 0 | 320 | **640** |
| 只跑逐项核对 | 160 | 0 | 160 | 320 | **640** |
| 两项分别跑，各自重跑原版 SR | 320 | 160 | 160 | 640 | **1,280** |
| 两项同一批跑，共用原版 SR | 160 | 160 | 160 | 480 | **960** |

合跑可省 160 次原 Planner 和 160 次原版 SR Writer 调用。它仍给出两个分别配对的差值。两者共用同一份原版 SR，若比较两种改动的效果大小，需保留这层关联。

## 用原要点盲评

1. 沿用 40 题的冻结问题、参考答案、150 个关键要点和 62 个补充要点。独立跑一项时每题 8 份、共 320 份，合跑且共用基线时每题 12 份、共 480 份。每份初稿用随机顺序的匿名 ID 送审，审阅表只显示题目、参考、原要点和待评初稿。臂别、模型、seed、规划、是否回退、批次及检测结果保存于另表，定稿后关联。
2. 每个要点记录完整正确、部分覆盖或遗漏。另列确认错误、待核实说法及对应原句。主指标为配对的关键事实完整覆盖差，逐题列新增和失去。同步报全部正确覆盖、确认错误增减和回退率，记录规划点被误删的实例。
3. 定稿后以相同题号、模型、seed 配对，分别计算改进 A 减原版 SR、改进 B 减原版 SR。报告全部题、分生成器结果，以及用来设计规则的 9 道案例和其余 31 题。按题配对重抽 10,000 次，题内模型、两个 seed 及共享的原版 SR 一起保留，给出 95% 百分位区间。跨批次补齐按实际批次另报，统计表列每项实际可用配对数。
4. 六检测器列作次要结果。盲评定稿后沿用 B3 的主视图、分数方向和冻结阈值，逐对记录分数和报警变化。若汇总 AUROC，仍用同一组 B3 的 100 份人类测试答案，按原同期方案重抽。 [原同期盲评与检测口径](LFRQA_SR_LIVE_ZH.md)

## 离线复算

```powershell
Set-Location -LiteralPath 'F:/Codex_workspace/nlp_pre/ai-text-detection-v31'
& F:/Anaconda/envs/harness/python.exe -B -X utf8 source/planner_controls.py --verify
& F:/Anaconda/envs/harness/python.exe -B -X utf8 source/planner_controls.py --verify --control requirements
& F:/Anaconda/envs/harness/python.exe -B -X utf8 source/planner_controls.py --verify --control evidence
```

[核验源码](../source/planner_controls.py) · [合跑输入](../results/controls/planner/requests.json) · [合跑核验记录](../results/controls/planner/verification.json)

[先列要求再取证输入](../results/controls/planner/requirements/requests.json) · [先列要求再取证核验](../results/controls/planner/requirements/verification.json)

[逐项核对输入](../results/controls/planner/evidence/requests.json) · [逐项核对核验](../results/controls/planner/evidence/verification.json)
