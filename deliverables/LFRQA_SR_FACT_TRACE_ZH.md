# LFRQA SR−R 的 69 次关键事实变化

160 对里，加入规划后新增 21 次、失去 48 次关键事实完整覆盖，净少 27 次。48 次失去中，Planner 完全未列 23 次、只列出一部分 20 次、写错 5 次。按本轮口径，规划已完整写对、到 SR 才丢失的事件为 0 次。优先改 Planner 对问题和证据的筛选，以及条件、名称和命令的精确表述。 [逐条追溯表](../results/controls/sr/fact_trace/FACT_TRACE_ZH.html) · [汇总数据](../results/controls/sr/fact_trace/summary.json)

## 判读口径

每次变化由题号、生成器、seed、方向和事实 ID 唯一确定。沿用 320 份初稿的冻结盲评。只有从部分覆盖或遗漏变为完整正确，或从完整正确变为部分覆盖或遗漏，才计入。69 次涉及 27 题、59 对和 38 个不同的题内要点。逐条追查时已知臂别，因为要把 SR 初稿与它实际收到的规划对齐。

原 top-3 按能否支撑同一个完整要点分为完整、部分、无实质支持。Planner 只在 `unresolved` 提问、或在 `target` 重述题目，按有效作答内容判断。若答案点只含要点的一部分，归入“只列一部分”。只有答案点对同一事实作出冲突或不适用的断言，才归入“写错”。当答案点已完整写对而 SR 未覆盖，才归入“Writer 未完整采纳”。

本轮对照实际输入的原句判定证据强度，并保留上一轮题级审计的标签。两套标签有 6 条事件不同。例如第 15 题原段落说明默认启动卷的作用，菜单名称却用了 `Startup Partition`，因此对完整要点只给部分支持。初稿盲评、事实计数和六个检测器的归档结果沿用原值。 [本轮逐条数据](../results/controls/sr/fact_trace/audit.json) · [原同期结果](LFRQA_SR_LIVE_ZH.md)

## 增减发生在哪里

| 覆盖变化与阶段 | 次数 | top-3 完整支持 | top-3 部分支持 | top-3 无实质支持 |
|---|---:|---:|---:|---:|
| 失去 · Planner 完全未列或只列一部分 | 43 | 5 | 12 | 26 |
| 失去 · Planner 写错 | 5 | 0 | 5 | 0 |
| 失去 · Planner 完整写对，Writer 未完整采纳 | 0 | 0 | 0 | 0 |
| **失去合计** | **48** | **5** | **17** | **26** |
| 新增 · Planner 完整列出，SR 写入 | 10 | 7 | 2 | 1 |
| 新增 · SR 补齐不完整的规划 | 10 | 1 | 6 | 3 |
| 新增 · 规划未列，SR 写入 | 1 | 0 | 0 | 1 |
| **新增合计** | **21** | **8** | **8** | **5** |

48 次失去里，SR 仍部分覆盖 23 次，遗漏 25 次，其中 8 次有明确的冲突表述。43 次规划完全或部分漏列中，有 5 次本可从 top-3 找齐，另有 26 次原片段无实质支持。仅改片段提取能直接对付前一种情况。后者需要保留与题目直接相关的可靠常识，或明确说明不确定。21 次新增里，11 次由 SR 补齐或自行写入，说明这批初稿也会补足规划。以上是归档中的阶段分布，改动的实际效果要靠后续配对对照估计。 [完整计数](../results/controls/sr/fact_trace/summary.json)

## 原句对照

| 题号与配对 | 原 top-3、Planner 和两份初稿 |
|---|---|
| [02 · DeepSeek 1729 等三个配对](../results/controls/sr/fact_trace/FACT_TRACE_ZH.html#q02) | 第 1 段 `lotte-tech-test-225733-1` 明列 “Asciio - Graphical user interface for ASCII Charts”。三份规划和 SR 都保留了名称和用途，配对 R 未列 Asciio。这个案例可以检验改版是否保住已有的证据提取能力。 |
| [29 · DeepSeek 两个 seed](../results/controls/sr/fact_trace/FACT_TRACE_ZH.html#q29) | 第 1 段 `lotte-tech-test-370653-0` 记载 KDE 把防撕裂设为 “Full screen repaints” 后撕裂减轻。两份 R 都覆盖合成器同步或配置这一因素。两份 Planner 都列了 X11、工具包等因素，漏掉合成器这一层，SR 也漏掉。 |
| [20 · Qwen 2718](../results/controls/sr/fact_trace/FACT_TRACE_ZH.html#q20) | 第 3 段 `lotte-tech-test-381032-1` 讨论程序自己注册的 SIGHUP 处理器可覆盖 `nohup` 的保护。Planner 写成 “prevents SIGHUP signals”，SR 进一步说进程收不到信号。配对 R 写的是“忽略 SIGHUP”。 |
| [21 · DeepSeek 2718、Qwen 1729](../results/controls/sr/fact_trace/FACT_TRACE_ZH.html#q21) | 第 3 段 `lotte-tech-test-106279-0` 给出 Python 3.6.5 的命令和 commit URL。两份 Planner 都没在操作点把目标版本绑到对应提交，SR 沿用泛指的旧公式，配对 R 保留了目标提交链接或明确指向目标版本。 |
| [24 · DeepSeek 1729](../results/controls/sr/fact_trace/FACT_TRACE_ZH.html#q24) | 第 1 段 `lotte-tech-test-70837-0` 只说明新标签可复用目录。Planner 将 `Reuse previous session’s directory` 和 profile 路径标为 `model_knowledge`，SR 给出了可执行设置。R 则把它错误地限于新窗口。这条增益适合验证严格核对引用后还能否保留来源之外的正确步骤。 |
| [40 · DeepSeek 1729、Qwen 1729](../results/controls/sr/fact_trace/FACT_TRACE_ZH.html#q40) | 第 2 段 `lotte-tech-test-293511-0` 说明单行打印后可退出。DeepSeek 规划把 `X,Yp` 当提前退出，并给出缺结束地址的写法，SR 沿用了后者。Qwen 的规划只列了单行退出，SR 补上区间打印和在 Y 行退出，新增两个要点。 |

## 下一版规划怎样验证

两项改进的离线实现、归档案例和同期预算已整理到独立对照。 [两项 Planner 独立对照](LFRQA_PLANNER_CONTROLS_ZH.md)

| 改动 | 离线验收 | 生成对照中的判据 |
|---|---|---|
| **先列题目要求，再按要求取证。** 在规划提示里先拆开直接问题、适用对象和必要条件，再给每项写出作答点。证据支持的点附片段 ID 和原句。对整题无关的片段记录无关，独立保留有把握的 `model_knowledge`；证据弱且把握不足的内容放进 `unresolved`。 | 用第 29 题检查能否发现合成器层、第 14 题检查能否过滤与 macOS 键盘导航无关的 Ubuntu/PAE；同时用第 02 题 Asciio、第 24 题 iTerm 设置检查两类已有增益是否仍允许进入 Writer。逐点检查“所问子项→答案点→证据或知识来源”能否接起来。 | 只改 Planner 提示，比较完整遗漏和部分遗漏次数。另报完全有据、部分有据和无实质支持的三个范围，检查遗漏减少是否伴随无依据断言增多。 |
| **把关系和条件绑在同一答案点。** 名称按实际界面写，命令、目标版本、适用条件和退出位置一起写。对带证据的计划点核对引文和片段归属，再检查点中的动作、否定和适用范围是否越出引文。 | 用第 15 题检查 `Startup Disk` 面板名、第 20 题检查“忽略”和“阻止接收”的区别、第 21 题检查版本和 commit 的绑定。第 40 题用六行合成输入，分别验收只打印 2–4 行、在第 4 行退出、拒绝错误命令。第 38 题检查按题设规模作答时是否把个案错当频率数据。 | 用同一批已生成的规划比较“原结构校验”和“结构加证据核对”，记录保留、删点和回退。评价 Planner 同一事实写错的次数、SR 的确认错误和正确覆盖。 |

第 40 题的命令验收可用输出断言区间，再用输入管道或执行跟踪检查是否及时退出。只检查输出无法分辨打印后继续读和到 Y 行立即停止。第 38 题的原片段只有小团队个案，不能用于估计 15 人团队的发生频率。 [第 38 题](../results/controls/sr/fact_trace/FACT_TRACE_ZH.html#q38) · [第 40 题](../results/controls/sr/fact_trace/FACT_TRACE_ZH.html#q40)

后续把新旧规划同期比较，固定题目、top-3、模型、seed、Writer 提示和字数限制。先单测规划提示，再单测证据核对。上表案例用于诊断，另报告未用于调规则的题。按原要点匿名判读，检查关键事实完整覆盖是否增加、确认错误是否增加，并给出配对差和区间。同题的两模型、两个 seed 一起重抽。回退计入原分组，并单列回退率和配对差。若后续归档出现“规划完整写对但初稿没写全”的事件，再用同一份冻结规划单独比较 Writer 提示。本轮只完成离线追查和验收设计，新增调用 0 次。

## 离线复算

```powershell
Set-Location -LiteralPath 'F:/Codex_workspace/nlp_pre/ai-text-detection-v31'
& F:/Anaconda/envs/harness/python.exe -B -X utf8 source/sr_fact_trace.py --analyze
& F:/Anaconda/envs/harness/python.exe -B -X utf8 source/sr_fact_trace.py --view 02 20 21 24 29 40
```

第一条核对 160 对的原 top-3、480 个阶段记录的文本与请求哈希、规划传入关系、320 条冻结盲评，核验 69 条人工判读的引文并重建汇总和 HTML。第二条按题读取原文、规划和两份初稿。事实与证据的语义判断保存在四份人工标注中，复算检查归档连接和引文对应。 [标注 01–16](../data/annotations/sr_fact_trace_01_16.json) · [18–23](../data/annotations/sr_fact_trace_18_23.json) · [24–31](../data/annotations/sr_fact_trace_24_31.json) · [32–40](../data/annotations/sr_fact_trace_32_40.json)
