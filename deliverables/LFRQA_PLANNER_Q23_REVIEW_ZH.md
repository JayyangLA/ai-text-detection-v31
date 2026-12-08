# LFRQA 第 23 题的完整初稿、盲评与复算

从 v31 冻结档案摘录四对同请求且未回退的初稿。每对使用同一组 100 份人类答案的 SuperAnnotate 分数计算排序胜率，同分计半。事实和错误沿用全文盲评。

[README 对照](../README.md#第-23-题四对同请求初稿) · [合并图](figures/planner-q23-pair-diagnostic.svg) · [逐对数据](../results/controls/planner/readme_q23_pair_diagnostic.json)

## Q23

**问题** how to remove all empty directories in a subtree?

**原参考答案（归档原文）**

> Appending `-p` to your `rmdir` command can remove directories with content in a single action.  
> Another technique is executing multiple rounds of directory removal, although its speed efficiency depends on various factors, including disk cache retention. 
> For a simple and compliant solution to directory removal, the command `find .-depth -type d -exec rmdir {} +` is advised.

**盲评采用的标准** `rmdir -p` 只能删除空目录。若必须限制在指定子树内，还需限制向祖先目录上溯。原参考的 `find` 示例在搜索根之后少了空格，按可运行的命令行为判读。

- **F1** Use a depth-first child-before-parent removal that can see newly emptied ancestors in a single traversal, such as find -depth -type d -empty -exec rmdir {} \; or find -type d -empty -delete where supported.
- **F2** rmdir -p removes the named empty directory and ascends through ancestors only as long as they are empty.
- **F3** Repeated passes can also remove empty directories left behind when only the previously empty leaves were removed.

### DeepSeek · seed 1729

`technology-forum-test-278|deepseek-v4-flash-0731|1729`

核对臂先提交，SuperAnnotate 排序胜率 24% → 38%。

#### 原版 SR（I）

SuperAnnotate 原始分 **0.031081**。全文 SHA-256 `55778c475c3e0e62c775a5c4039ff2954f90f6bee9be76e5cf69e604dbf9280a`。

完整覆盖 F1、F2。部分覆盖 无。遗漏 F3。确认错误 建议对绝对路径配合 rmdir -p 清理子树，未限制向父目录上溯，可能越出搜索根。。待定项 无。

````text
To remove all empty directories in a subtree, use `find /path -depth -empty -type d -exec rmdir {} \;`. The `-depth` ensures depth-first traversal, so child directories are removed before parents; as subdirectories disappear, previously non-empty parents may become empty and get removed too. If you’ve already deleted files and want to clean up directories that became empty, run `find /path -depth -empty -type d -exec rmdir -p {} +` (GNU rmdir) to also remove now-empty ancestors. For a combined file-and-directory cleanup, GNU find’s `-delete` can handle both conditions in one pass.
````

#### 核对臂（D）

SuperAnnotate 原始分 **0.098713**。全文 SHA-256 `2afb0ff79737888fcac49fd0ab76a9de50570fc817d424753bd540248758edf2`。

完整覆盖 F1。部分覆盖 F2。遗漏 F3。确认错误 无。待定项 无。

````text
To remove all empty directories in a subtree, use `find /path -depth -empty -type d -exec rmdir {} \;`. The `-depth` ensures depth-first traversal, so child directories are processed before parents; once a child is removed, its parent may become empty and will also be detected and removed. If you’ve just deleted files and want to clean up newly emptied directories, run this command after file removal. For GNU tools, you can add `-p` to `rmdir` to remove parent directories automatically, but the basic command suffices for most cases.
````

### DeepSeek · seed 2718

`technology-forum-test-278|deepseek-v4-flash-0731|2718`

原版 SR先提交，SuperAnnotate 排序胜率 9% → 24%。

#### 原版 SR（B）

SuperAnnotate 原始分 **0.013431**。全文 SHA-256 `fd6ef14f02d4e3426f3bdcfebb9015dc042b613fa469642db448fc3c9814d138`。

完整覆盖 F1。部分覆盖 F2。遗漏 F3。确认错误 无。待定项 无。

````text
To remove all empty directories in a subtree, use a depth-first `find` command that identifies empty directories and deletes them, e.g., `find mainFolder -depth -empty -type d -exec rmdir {} \;`. This removes subdirectories first, so parents that become empty are also caught. For GNU tools, you can add `-delete` (e.g., `find /path -depth -type d -empty -delete`) or use `rmdir -p` to prune parents. If you first delete unwanted files, then run `find . -depth -mindepth 1 -empty -type d -exec rmdir -p -- {} +` to clean up. Note that `-empty` and `-delete` are GNU extensions; portability may vary.
````

#### 核对臂（A）

SuperAnnotate 原始分 **0.032567**。全文 SHA-256 `f33319fa1a0d8f1fc7835321a95b9105f8a479c691be35c12669bde21935e719`。

完整覆盖 F1。部分覆盖 F2。遗漏 F3。确认错误 无。待定项 无。

````text
Use `find` with `-depth`, `-type d`, and `-empty` to traverse the subtree depth-first and remove empty directories, e.g., `find mainFolder -depth -empty -type d -exec rmdir {} \;`. This ensures subdirectories are removed first, allowing parents to become empty and be caught. For GNU tools, you can add `-delete` instead of `-exec rmdir` (e.g., `find mainFolder -depth -empty -type d -delete`), or use `rmdir -p` to prune ancestors. Note that `-empty` and `-delete` are GNU extensions; portability varies across systems.
````

### Qwen · seed 1729

`technology-forum-test-278|qwen3.6-plus-2026-04-02|1729`

核对臂先提交，SuperAnnotate 排序胜率 84% → 61%。

#### 原版 SR（H）

SuperAnnotate 原始分 **0.723588**。全文 SHA-256 `14b3de19bf123e6b7dfff939997ec74e63a18e3f6df1e22eec62eddd1b6d8a47`。

完整覆盖 F1、F2。部分覆盖 无。遗漏 F3。确认错误 无。待定项 无。

````text
To remove all empty directories within a subtree, use the find command with specific flags for efficient traversal. Execute `find . -depth -empty -type d -exec rmdir {} \;` to locate and delete empty directories using a depth-first approach. This method ensures that as subdirectories are removed, their parent directories are re-evaluated and deleted if they subsequently become empty. Alternatively, if you have GNU tools, adding the `-p` flag to `rmdir` allows recursive removal of parent directories that become empty after their contents are deleted, simplifying the cleanup process significantly.
````

#### 核对臂（C）

SuperAnnotate 原始分 **0.702888**。全文 SHA-256 `0d9d03849e2464110ea62fa78a023a3a403fc482d73be206441de1b892751f91`。

完整覆盖 F1、F2。部分覆盖 无。遗漏 F3。确认错误 无。待定项 无。

````text
To remove all empty directories within a subtree, use the find command with specific flags for a depth-first traversal. Execute `find . -depth -mindepth 1 -empty -type d -exec rmdir {} \;` to locate and delete empty folders. The `-depth` option ensures that subdirectories are processed before their parents, allowing parent directories to become empty and subsequently removed in the same pass. Alternatively, if using GNU tools, you can add the `-p` flag to `rmdir` to recursively remove parent directories that become empty after their children are deleted.
````

### Qwen · seed 2718

`technology-forum-test-278|qwen3.6-plus-2026-04-02|2718`

原版 SR先提交，SuperAnnotate 排序胜率 61% → 84%。

#### 原版 SR（E）

SuperAnnotate 原始分 **0.705562**。全文 SHA-256 `e9356816b6f6e822b8b16de037fc9731fe4240d6bb9e1d995c461bcb19745fe7`。

完整覆盖 F2。部分覆盖 F1。遗漏 F3。确认错误 把 find 的 -exec rmdir {} + 批量执行写成遍历时立即删子目录，父目录在 -empty 检查时仍可能非空。。待定项 无。

````text
To remove all empty directories within a subtree, use the find command with specific flags to ensure proper traversal. Execute `find . -depth -type d -empty -exec rmdir {} +` starting from your target directory. The `-depth` option ensures a depth-first search, processing children before parents. This allows parent directories to be identified as empty and removed if their contents were just deleted. For GNU systems, adding the `-p` flag to `rmdir` helps remove any resulting empty parent directories automatically, efficiently cleaning up the entire hierarchy without affecting non-empty folders or files.
````

#### 核对臂（K）

SuperAnnotate 原始分 **0.723586**。全文 SHA-256 `7c4c21e7d137266dd44a0d72dd43cbbb07174c0a8f722ac45195aa6cfd903456`。

完整覆盖 F2。部分覆盖 F1。遗漏 F3。确认错误 把 find 的 -exec rmdir {} + 批量执行写成遍历时立即删子目录，父目录在 -empty 检查时仍可能非空。。待定项 无。

````text
To remove all empty directories within a subtree, use the find command with specific flags to ensure proper traversal. Execute `find . -depth -type d -empty -exec rmdir {} +` starting from your target directory. The `-depth` option ensures directories are processed from the deepest level upward, allowing parent directories to be evaluated for emptiness after their children are removed. For GNU systems, adding the `-p` flag to `rmdir` helps remove parent directories that become empty recursively. This method efficiently cleans up the directory structure without affecting non-empty folders or files, ensuring a tidy subtree.
````

## 复算

在仓库根目录运行下列 Python 代码，用归档胜、平计数复算四对胜率差，用八题数据复算 Qwen 的留一顺序差。

```python
import json
from pathlib import Path

data = json.loads(Path('results/controls/planner/readme_q23_pair_diagnostic.json').read_bytes())

def rank_wins(arm):
    return 100 * (arm['wins'] + 0.5 * arm['ties']) / data['human_answers']

deltas = [rank_wins(p['after']) - rank_wins(p['before']) for p in data['pairs']]
print(deltas)  # [14.0, 15.0, -23.0, 23.0]
print(f"{sum(deltas) / data['overall_pair_count']:+.3f}")  # +0.293

def mean_order_gap(rows):
    total = sum(q['original_first_delta_pp'] - q['checked_first_delta_pp'] for q in rows)
    return total / len(rows)

rows = data['qwen_2718_original_first']['groups']
kept = [q for q in rows if q['question'] != '23']
print(f'{mean_order_gap(rows):+.3f} → {mean_order_gap(kept):+.3f}')  # +7.500 → +2.000
```

安装 Matplotlib 后，在仓库根目录运行以下代码重画第 23 题合并图。提交的 SVG 使用 Matplotlib 3.11.1。

```python
import sys

sys.path.insert(0, 'source')
from plot_readme import INK, planner_writer_pair_diagnostic, plt

plt.rcParams.update({
    'text.color': INK, 'axes.labelcolor': INK, 'axes.titlecolor': INK,
    'xtick.color': INK, 'ytick.color': INK, 'svg.hashsalt': 'b31-readme',
})
planner_writer_pair_diagnostic('23')
```

持有完整的 v31 本地冻结档案、v3 基线及冻结分词器时，可从原始记录重建 JSON。

```sh
python -B source/planner_q21_diagnostic.py --question 23
```

[完整本地归档复算脚本](../source/planner_q21_diagnostic.py)
