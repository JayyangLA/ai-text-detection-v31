# v31 LFRQA SR−R 同期实验

**加入规划后，正确事实覆盖由 385 次降至 357 次。** 160 对中，关键事实新增 21 次、失去 48 次，占全部 28 次净减少中的 27 次。确认错误由 51 项降至 46 项。检测变化依模型和检测器而异，Qwen 的 MAGE 和 DeepSeek 的 SuperAnnotate 的 AUROC 差值区间完全为负。 [40 题逐题表](../results/controls/sr/live_analysis/QUESTION_PAIRS_ZH.html) · [完整配对数据](../results/controls/sr/live_analysis/paired_analysis.json)

## 同期生成与验收

2026 年 12 月 4 日 16:07–16:14（北京时间），沿用 B3 的阿里云百炼配置完成 480 次提交。40 题 × 2 生成器 × 2 seed，共 160 次 Planner、160 次 R Writer 和 160 次 SR Writer。提交与响应一一对应，模型名、全文哈希、原 top-3 的 ID、顺序和内容、Writer 参数及请求正文均已逐对核验。成功响应合计报告 408,507 tokens。 [生成与请求验收](../results/controls/sr/live_analysis/generation_verification.json)

同一批次最多四对并行，请求发送入口设 0.75 秒间隔。每对的两份 Writer 请求按 seed 倒换顺序，1729 先 R，2718 先 SR。两臂日志中的提交时间相隔 2.19–4.64 秒，中位数 3.12 秒。R 保持 `(none)`，SR 仅在预写区加入 v31 校验通过的规划。

| 样本状态 | 配对数 |
|---|---:|
| 同期完成且写入有效规划 | 160 |
| 规划无效而回退 | 0 |
| 跨批次补齐 | 0 |
| 调用失败或检测不可比 | 0 |

160 份规划全部通过结束状态、JSON 结构和来源 ID 校验，76 份达到 60–90 个内容词的软目标。规划的事实准确性和片段适用性通过下文的判读和案例检查。 [离线设计与门控口径](LFRQA_SR_ZH.md)

## 原要点盲评

320 份初稿按题匿名，每份由一位审阅者使用原 150 个关键要点和 62 个补充要点判读。完整覆盖、部分覆盖、遗漏、确认错误和待核实说法分别记录。定稿后才关联臂别、模型、seed 和检测分数。下表只统计完整正确覆盖，同一要点能在多个配对中分别出现。

| 生成器 | 配对 | 正确覆盖 R→SR | 全部要点 新增 / 失去 | 关键要点 新增 / 失去 | 确认错误 R→SR |
|---|---:|---:|---:|---:|---:|
| Qwen | 80 | 176 → 161 | 21 / 36 | 14 / 21 | 25 → 21 |
| DeepSeek | 80 | 209 → 196 | 24 / 37 | 7 / 27 | 26 → 25 |
| 合计 | 160 | 385 → 357 | 45 / 73 | 21 / 48 | 51 → 46 |

39 对至少新增一项正确事实，58 对至少失去一项。21 对的错误数增加，26 对减少。原 20 题的覆盖为 195 → 187，新增 20 题为 190 → 170。 [原要点与逐份判读](../results/controls/sr/live_analysis/QUESTION_PAIRS_ZH.html)

21 次关键事实新增和 48 次失去已逐条对照原 top-3、Planner 及两份初稿。 [逐条追溯与规划改进](LFRQA_SR_FACT_TRACE_ZH.md)

## 六个检测器

沿用 B3 的前至多 128 个 GPT-2 tokens 主视图、分数方向和冻结 LFRQA 阈值。定向分数严格大于阈值才报警。12 个锚点全部与 B3 原值一致。本轮核对 1,920 个原始分数和 960 项配对比较，产生 146 次报警翻转。

| 检测器 | 报警数 R→SR（每臂 160） | 漏检→报警 | 报警→漏检 |
|---|---:|---:|---:|
| Fast-GPT2 | 45 → 51 | 27 | 21 |
| Desklib | 68 → 63 | 9 | 14 |
| RoBERTa | 75 → 74 | 28 | 29 |
| SuperAnnotate | 1 → 1 | 1 | 1 |
| RADAR | 0 → 0 | 0 | 0 |
| MAGE | 24 → 16 | 4 | 12 |

### 按模型的配对区间

每个生成器比较 80 对，AUROC 使用 B3 同一组 100 份人类测试答案。差值为 SR 减 R，单位为百分点。10,000 次按题配对重抽保留双 seed 和该题对应的人类答案，另 60 份人类答案独立重抽。区间为未调整的 95% 百分位区间。所有 FNR 差值区间均包含 0，RADAR 在当前冻结阈值上两臂都未报警。 [完整分数、阈值与区间](../results/controls/sr/live_analysis/paired_analysis.json)

| 检测器 | 生成器 | ΔAUROC [95% 区间] | ΔFNR [95% 区间] |
|---|---|---:|---:|
| Fast-GPT2 | Qwen | +2.74 [−1.81, 7.40] | −2.50 [−13.75, 10.00] |
| Fast-GPT2 | DeepSeek | +2.46 [−2.76, 7.49] | −5.00 [−18.75, 7.50] |
| Desklib | Qwen | −0.89 [−3.55, 1.51] | +1.25 [−8.75, 11.25] |
| Desklib | DeepSeek | −1.40 [−6.95, 4.13] | +5.00 [−2.50, 13.75] |
| RoBERTa | Qwen | −1.94 [−7.26, 3.67] | +2.50 [−12.50, 17.50] |
| RoBERTa | DeepSeek | +1.15 [−2.93, 5.40] | −1.25 [−15.00, 12.50] |
| SuperAnnotate | Qwen | +0.71 [−2.89, 3.91] | 0.00 [−3.75, 3.75] |
| SuperAnnotate | DeepSeek | −4.15 [−7.90, −0.47] | 0.00 [0.00, 0.00] |
| RADAR | Qwen | −0.75 [−4.42, 2.96] | 0.00 [0.00, 0.00] |
| RADAR | DeepSeek | +0.35 [−1.21, 2.26] | 0.00 [0.00, 0.00] |
| MAGE | Qwen | −12.14 [−20.55, −3.97] | +8.75 [0.00, 20.00] |
| MAGE | DeepSeek | −5.04 [−12.27, 2.03] | +1.25 [−3.75, 6.25] |

## 配对案例

- **第 24 题，iTerm 新标签复用当前目录。** DeepSeek、seed 1729。规划把 profile 的 `Reuse previous session’s directory` 标为模型知识，SR 给出了该设置，去掉了 R 把分屏快捷键当作新标签、以及设置只对新窗口生效等错误。Fast-GPT2 从 1.506 降至 0.774，RoBERTa 从 8.614 降至 2.285，均由报警转为漏检。 [第 24 题](../results/controls/sr/live_analysis/QUESTION_PAIRS_ZH.html#q24)
- **第 14 题，用键盘激活按钮。** DeepSeek、seed 1729。规划从片段里取了 PAE 和键盘布局设置，SR 把它们写成激活界面按钮的步骤，带入了三项错误。R 的普通按键导航内容较完整。MAGE 从 0.943846 升至 0.999987602，由漏检转为报警。 [第 14 题](../results/controls/sr/live_analysis/QUESTION_PAIRS_ZH.html#q14)
- **第 40 题，从大文件读指定行。** Qwen、seed 1729。规划指出单行命令里的退出操作，SR 把退出条件单独放在 Y 行，补齐了打印区间和及时退出两个要点。R 把退出写在范围块里，会在首个匹配行停下。Desklib 从 7.879 降至 5.002，由报警转为漏检。 [第 40 题](../results/controls/sr/live_analysis/QUESTION_PAIRS_ZH.html#q40)

## 离线复算

在 v31 根目录执行。用现有生成日志与冻结盲评重算评分和表格。

```powershell
& F:/Anaconda/envs/harness/python.exe -B source/sr_live_archive.py --verify
& F:/Anaconda/envs/harness/python.exe -B source/sr_live_analysis.py
& F:/Anaconda/envs/harness/python.exe -B source/sr_live_report.py
```
