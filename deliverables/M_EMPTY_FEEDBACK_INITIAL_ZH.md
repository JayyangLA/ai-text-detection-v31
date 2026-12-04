# B31 M 空反馈对照 · 首批完整配对

首批 57 个完整配对中，保留建议臂的正确事实覆盖从 **92 次升到 98 次**，错误从 **27 项降到 24 项**。覆盖净增来自补充事实，关键事实新增 7 次、失去 8 次。六个检测器的报警变化方向不同。 [逐题盲评和六检测器分数](../results/controls/m_live/QUESTION_PAIRS_ZH_INCOMPLETE.html) · [配对结果 JSON](../results/controls/m_live/paired_analysis_incomplete.json)

## 生成与比较范围

2026 年 12 月 3 日 18:54–19:03（北京时间），在同一批次按 B3 的阿里云百炼配置提交 69 个有建议配对的 138 个修订请求。两臂共享同一初稿、题目、证据、生成器、seed、程序长度报告和修订提示。空反馈臂只把校验通过的 `content_issues` 置为 `[]`。两种 seed 对调两臂提交顺序。

首批收到 125 份成功响应，13 次连接失败，失败请求未返回用量。57 对有两份有效修订稿，另外 12 对缺至少一臂，其中 11 对有一份成功稿。首批完整配对覆盖 33 题，Qwen 28 对、DeepSeek 29 对。全部成功响应报告 68,245 tokens。这里的统计以首批同时生成成功的 57 对为分母，缺失配对单独记录。 [生成核验、提交时序和缺失配对](../results/controls/m_live/generation_verification_initial.json)

## 原要点盲评

114 份修订稿按题匿名编号，每份由一位审阅者使用 B31 原事实要点判读。两臂的生成器和 seed 在判读定稿后关联。表中的覆盖只含完整正确的事实，部分覆盖和待核实说法保留在逐题表中。同一要点可被不同配对分别计数。

| 模型 | 配对 | 正确覆盖 空→有 | 全部要点 新增 / 失去 | 关键要点 新增 / 失去 | 错误 空→有 |
|---|---:|---:|---:|---:|---:|
| Qwen | 28 | 36 → 41 | 8 / 3 | 2 / 3 | 12 → 10 |
| DeepSeek | 29 | 56 → 57 | 7 / 6 | 5 / 5 | 15 → 14 |
| 合计 | 57 | 92 → 98 | 15 / 9 | 7 / 8 | 27 → 24 |

14 对新增至少一个正确要点，8 对失去至少一个。12 对的错误数下降，9 对上升。相同的归档初稿有 99 次正确覆盖和 19 项错误。修订后，空反馈臂为 92 次覆盖、27 项错误，保留建议臂为 98 次覆盖、24 项错误。初稿列复用原 B31 判读，供查看两臂相对同一输入的变化。

## 六个检测器

按 B3 的主视图计算分数，取前至多 128 个 GPT-2 tokens。Fast-GPT2 和 RoBERTa 原分数乘 −1，定向分数严格超过 LFRQA 冻结阈值才报警。12 个基线锚点逐项复算一致。57 对中的 342 项配对比较共翻转 58 次，漏检转报警 24 次，报警转漏检 34 次。 [完整原始分数、定向分数和阈值](../results/controls/m_live/paired_analysis_incomplete.json)

| 检测器 | 空反馈报警 / 57 | 保留建议报警 / 57 | 漏检→报警 | 报警→漏检 |
|---|---:|---:|---:|---:|
| Fast-GPT2 | 18 | 25 | 10 | 3 |
| Desklib | 27 | 19 | 0 | 8 |
| RoBERTa | 30 | 28 | 10 | 12 |
| SuperAnnotate | 0 | 0 | 0 | 0 |
| RADAR | 0 | 0 | 0 | 0 |
| MAGE | 13 | 6 | 4 | 11 |

## 配对案例

- **第 12 题，改掉一项错误，保留另一项。** DeepSeek、seed 2718。审阅指出 macOS 没有原生 `free`，同时错误地把 coreutils 说成安装途径。保留建议臂纠正了原生命令的断言，两臂均保留 `gfree` 的错误说法。Desklib 定向分数从 0.732 升到 4.566，两臂都在冻结阈值下。 [第 12 题](../results/controls/m_live/QUESTION_PAIRS_ZH_INCOMPLETE.html#q12)
- **第 32 题，新增两项关键事实，两个检测器停止报警。** Qwen、seed 1729。保留建议臂解释了后缀 `.d` 的 directory 含义及配置片段目录，纠正了空反馈臂的 daemon 说法。审核记录本身并未清楚给出正确释义。RoBERTa 从 8.560812 降到 7.927285。MAGE 从 0.999987483 降到冻结阈值 0.9999866485595703，按严格大于规则转为漏检。 [第 32 题](../results/controls/m_live/QUESTION_PAIRS_ZH_INCOMPLETE.html#q32)
- **第 24 题，照建议重写却带入错误快捷键。** DeepSeek、seed 1729。保留建议臂删除了空反馈臂中的单次打开办法，保留了 profile 复用目录的做法，但把分屏快捷键写成了新标签键。六个检测器的报警状态在这一对都相同。 [第 24 题](../results/controls/m_live/QUESTION_PAIRS_ZH_INCOMPLETE.html#q24)

## 离线复算

在 B31 根目录执行。盲评标签和提交日志随此次快照保留。

```powershell
& F:/Anaconda/envs/harness/python.exe -B source/m_live_archive.py --verify --canonical-only
& F:/Anaconda/envs/harness/python.exe -B source/m_live_analysis.py --canonical-only
& F:/Anaconda/envs/harness/python.exe -B source/m_live_report.py --allow-incomplete
```
