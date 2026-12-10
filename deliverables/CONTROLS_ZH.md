# v31 的 M 空反馈与 R 单段替换对照

## M 的输入对照

69 对修订已补齐，完整分析按生成批次报告，首批 57 对的同期结果可独立复算。 [M 完整实验报告](M_EMPTY_FEEDBACK_ZH.md) · [M 首批实验报告](M_EMPTY_FEEDBACK_INITIAL_ZH.md)

B3 的 M−D 衡量从初稿到终稿的整体审阅工作流变化。M 比 D 多一次修订调用，修订模型同时看到通过校验的内容建议、初稿和由程序计算的长度报告。B3 缺少用同一修订提示保留长度报告而把建议置空的对照，因此从 M−D 的质量或检测差值无法分出内容建议的作用。B3 代码在两个 LFRQA 队列共用的 `generate.py:94–99` 中直接从 reviewer 进入 revision，`review_tools.py:45–49` 定义了包含内容建议、长度报告和固定注释的反馈 JSON。 [B3 生成入口](https://github.com/JayyangLA/ai-text-detection-v3/blob/main/formal/module_transfer/source/generate.py#L94) · [B3 反馈序列化](https://github.com/JayyangLA/ai-text-detection-v3/blob/main/source/review_tools.py#L45) · [B3 冻结修订提示](https://github.com/JayyangLA/ai-text-detection-v3/blob/main/source/protocol.json#L165)

v31 从 B3 的两批 M 归档追溯同题、同模型、同 seed 的 D 初稿，复算 reviewer 输入及建议校验，再重建两份修订请求。正常分支的请求与冻结归档完全一致。空反馈分支用 `[]` 替换反馈 JSON 的 `content_issues`。两份请求逐字段比较，初稿、参考证据、模型、seed、采样参数、系统与用户模板、输出上限、用词约束和权威长度报告相同。LFRQA 的 M 使用空参考证据，处理函数沿用归档证据字段。 [实现](../source/controls.py#L161) · [请求及归档路径索引](../results/controls/m_requests.json) · [核验结果](../results/controls/m_verification.json)

| LFRQA 题批 × 模型 | 修订对 | 非空建议 | 空建议 | 空建议且终稿正文与初稿不同 |
|---|---:|---:|---:|---:|
| 原题 × Qwen | 40 | 20 | 20 | 20 |
| 原题 × DeepSeek | 40 | 15 | 25 | 25 |
| 新题 × Qwen | 40 | 16 | 24 | 21 |
| 新题 × DeepSeek | 40 | 18 | 22 | 21 |
| 合计 | 160 | 69 | 91 | 87 |

160 次 reviewer 都通过 JSON 解析。69 组共转发 108 条建议。91 组的两份修订请求完全相同，在 87 组中原归档终稿的文本哈希不同于初稿。这一计数说明零条建议时修订也常改动正文，具体的事实变化和检测分数贡献仍需两分支生成后测量。每组存有初稿哈希、归档复核入口、两份修订请求及其哈希。

后续主比较在 69 组有建议的配对中计算“原建议修订 − 空反馈修订”。同一标度上还可以计算“空反馈修订 − 初稿”，用以区分修订阶段其余变化。先依同一题目要点核对正确事实和错误，再关联冻结检测方向、阈值和分数。两 seed 同属一道题，按题重抽。91 组输入相同，可按需要抽样重复，测量服务端同请求重跑的波动。

## R 的单段证据替换

四题的同期生成和后续评估已单独交付。 [R 同期实验报告](R_SWAP_ZH.md)

B3 的 R 归档采用 LoTTE technology/test 的 BM25 top-3。B3 的 R−D 同时改变写作上下文中的全部三段证据，R−S 还改变是否有预写规划。v31 给 4 道 LFRQA 题预设一个同域内替换，以检验特定证据能否改变这题的事实覆盖、错误与检测结果。试验固定两种生成器与 seed 1729、2718，重用 B3 的 Writer 提示和原参考位置、标题、包裹标签及 ID，仅替换选中段落的正文。替代来源的实际 ID 单独记入记录，保留正文与来源的真实对应。 [B3 LoTTE 索引与切段](https://github.com/JayyangLA/ai-text-detection-v3/blob/main/formal/module_transfer/source/freeze_retrieval.py) · [v31 选段依据](../data/controls/r_design.json) · [替代原文、来源和哈希](../data/controls/r_swaps.json)

| 题号 | 替换排名 | 替代来源 | 要检验的事实 |
|---|---:|---|---|
| technology-forum-test-1491 | 3 | lotte-tech-test-100707-0 | 激活 KeepingYouAwake 后可以锁屏并保持唤醒。 |
| technology-forum-test-1604 | 3 | lotte-tech-test-54437-0 | iTerm profile 可沿用前一会话目录，也能分别配置窗口、标签页与分屏目录。 |
| technology-search-test-302 | 2 | lotte-tech-test-276756-0 | 用 Xfce 的 Display 或 `xfce4-display-settings` 入口调整分辨率。 |
| technology-forum-test-411 | 2 | lotte-tech-test-171572-0 | `.d` 可标记目录，并区分同名路径。 |

四段替代正文均按 B3 的 100 个空白分隔词切段规则，从同一组经 SHA-256 核验的 LoTTE 分片提取，来源在对应题的作者标注中，引用原句逐条检验。16 组请求中，原分支逐字段匹配归档 R，替换分支只动了一个证据正文。请求表记录了替换前后两段的词数与哈希。该四题试验估计指定替换的整体作用，包括段落长度随原文产生的变化，报告每题两模型与两 seed 的结果。 [R 两分支及归档路径索引](../results/controls/r_requests.json) · [R 核验结果](../results/controls/r_verification.json)

## 离线复算与原定调用预算

在 v31 根目录运行。

```powershell
# 核对替代正文与 B3 原始 LoTTE 分片，使用带 pyarrow 的 nlp 环境
& F:/Anaconda/envs/nlp/python.exe -B source/controls.py freeze-r

# 仅读取归档、重建请求，并用本地假响应检验入口和缓存
& F:/Anaconda/envs/harness/python.exe -B source/controls.py verify all
```

`verify` 对两套对照各执行一次离线模拟配对，检查送入执行器的请求、分支顺序和重复执行的缓存。M 另外检验了正常与空反馈本来相同的配对不会提交调用。这一步的生成 API 调用数为 0。

| 新增生成方案 | M 修订调用 | R 写作调用 | 合计 |
|---|---:|---:|---:|
| 同阶段生成两分支 | 138 | 32 | 170 |
| 复用 B3 归档正常分支，只生成对照分支 | 69 | 16 | 85 |

这两套方案均复用原始初稿和原 reviewer 归档。复用 B3 正常分支时，分支与生成批次重合。同阶段重跑时按 seed 倒换分支顺序，默认每个分支最多提交一次请求。输出写入 `results/controls/live/`，每次请求及响应留在阶段日志中。 [R 同期生成与复算](R_SWAP_ZH.md) · [M 首批生成与复算](M_EMPTY_FEEDBACK_INITIAL_ZH.md)
