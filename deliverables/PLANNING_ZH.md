# ASQA 原 20 题的初稿规划对照

Qwen 的 40 对 S−D 初稿里，规划新增 6 项核心事实、漏掉 7 项，新增 11 项事实错误、去掉 12 项。保持同一批检索片段的 SR−R 初稿里，核心事实新增和漏掉各 4 项，补充正确事实新增 10 项、漏掉 2 项。S−D 新增的 11 项错误中有 10 项在原提纲中已经出现。

## 归档和核验

使用 B3 `runs/test20_two_seeds/outputs.json` 中 ASQA 原 20 题的 D、P、R、RP 四组原始初稿，P 在 B31 写为 S，RP 写为 SR。每道题取 seed 1729 和 2718，共 160 份初稿、每个对照 40 对。脚本经 `draft_stage_key` 回查 `stages/` 中的初稿和 `plan_stage_key`，核对题号、原条件、seed、模型、初稿原文及 SHA-256。80 对 writer 请求去掉规划块后逐字段相同，R/RP 使用同序检索 ID。

判读时以题目、冻结参考和短答案为起点，先给每题统一列出独立事实，再看随机排列的 A–H 初稿。完整正确、部分回答、确认错误与资料不足分开记录。配对汇总统计完整正确点和确认错误的集合差。同一个要点在不同种子上发生变化各计一次。人类参考中与正式资料冲突的要点在逐题备注中标明。逐条回查了各配对中新出现的确认错误，标出它是否已在规划文字中写明。 [逐题初稿与配对记录](../results/planning/asqa_qwen20.json) · [错误与提纲原句](../data/annotations/planning_error_traces.json)

## 按对照统计

每格为发生变化的事实或错误次数。括号内给出涉及的初稿对数，两种 seed 仍属于同一道题。

| 对照 | 核心正确新增 | 核心正确遗漏 | 补充正确新增 | 补充正确遗漏 | 新增错误 | 去掉错误 |
|---|---:|---:|---:|---:|---:|---:|
| S−D，40 对 | 6（6） | 7（6） | 3（3） | 12（11） | 11（10） | 12（11） |
| SR−R，40 对 | 4（4） | 4（4） | 10（10） | 2（2） | 4（3） | 5（5） |

| 对照 | 错误已在提纲中写明 | 提纲带入了部分错误 | 该错误未出现在提纲中 |
|---|---:|---:|---:|
| S−D | 10 | 0 | 1 |
| SR−R | 1 | 1 | 2 |

## 案例

- **第 10 题，《哈利·波特与魔法石》的上映日期。** S−D 两个 seed 都保留了 11 月 4 日的伦敦首映，并补齐英国和美国 11 月 16 日公映的日期。SR−R 的 seed 2718 则把提纲中错误的 11 月 14 日从公映日改写为首映日。
- **第 3 题，最大天然金块的发现地点。** S−D 的 seed 2718 补上了两位发现者 John Deason 和 Richard Oates，同时把发现地点 Moliagul 改成 Dunolly。正确人名和错误地名都已写在提纲里。
- **第 6 题，NCAA 单场三分纪录。** SR−R 的 seed 1729 原本给出了 Troy State 的球队纪录。规划初稿保留了球队的 51 个三分，也补充了个人纪录，但照抄了提纲中 Jack Taylor 投进 39 个三分的错误。NCAA 的第三级别纪录是 27 个。 [NCAA 第三级别纪录](https://fs.ncaa.org/Docs/stats/m_basketball_RB/2023/D3.pdf#page=2)
- **第 17 题，Meg 的配音。** SR−R 两个 seed 都补上了播出版本第一季的配音者 Lacey Chabert，并去掉了把第二季接任者 Mila Kunis 提前至第一季的说法。归档判读另外区分了未播试播与正式首集。

## B3 结论的适用范围

B3 `runs/test20_two_seeds/plan_audit.json` 的 79/85 是预选 5 题中提纲命题进入初稿的次数。B31 用同题未规划初稿作基线，核验了全 20 题中正确内容与错误分别增加了多少。原 20 题的 Qwen 结果由两名 Codex 审阅者分题完成，同题没有独立复评，表格用于本次归档描述。

两道题的冻结参考需要按具体问法处理。《玩具总动员 2》的官方原声带明确区分 Robert Goulet 和 Tom Scott 的版本，Gipsy Kings 的西语版本归入第 3 部。美国正式进入对德、意的欧洲战事按 1941 年 12 月 11 日的宣战记录判断，12 月 7 日对应珍珠港事件。 [第 2 部原声带](https://disney.go.com/disneyrecords/toystory2/index.html) · [第 3 部原声带](https://www.randynewman.com/albums/toy-story-3-soundtrack/) · [美国国务院档案](https://history.state.gov/countries/germany)

## 复算

从 B31 根目录运行。复算读取冻结初稿、两份匿名事实判读和错误溯源记录，在 `results/planning/asqa_qwen20.json` 输出每题初稿、题号、原始条件、文本哈希、提纲、配对差和汇总。

```powershell
& F:/Anaconda/envs/harness/python.exe -B -X utf8 source/planning_audit.py
```
