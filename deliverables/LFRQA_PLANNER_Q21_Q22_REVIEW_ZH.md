# LFRQA 第 21、22 题的完整初稿与盲评

从 v31 冻结档案摘录两题的原版 SR 和逐项核对初稿。秩比较使用同一组 100 份人类分数，同分计半。事实和错误沿用全文盲评。生成记录用配对键和文本 SHA-256 定位。

[首页对照](../README.md#第-21-题四对同请求初稿)

## Q21

**问题** homebrew: rollback from python 3.7 to python 3.6.5.x?

**原参考答案** If you still have the previous Python version installed, you can easily switch using the command `brew switch python 3.6.5_1`. 
In case you don't have the earlier version available, you can install Python 3.6.5_1 from the previous formula by using the appropriate command.  
Another approach is to execute `brew switch python 3.x.x_x` where you replace '3.x.x_x' with the specific version you want to switch to, for example, '3.6.5_1'.  
Alternatively, if you are using the ASDF version manager, you can unlink the current version with `brew unlink python`, add the Python plugin with `asdf plugin-add python`, install Python 3.6.9 with `asdf install python 3.6.9`, and set it as the global version with `asdf global python 3.6.9`.

### 盲评要点

- **F1 · 关键** With the old Homebrew keg installed, historically use brew switch python 3.6.5_1 (or the exact installed revision).
- **F2 · 关键** If the old keg is absent, use the historical formula pinned to a commit for the target release.
- **F3 · 关键** An alternative version manager is asdf: install its Python plugin, then install and select a compatible Python 3.6.x build (the reference's example is 3.6.9).
- **F4 · 补充** Check locally installed Homebrew versions before attempting the switch, for example with brew info python.

[归档数据与 token](../results/controls/planner/readme_q21_pair_diagnostic.json) · [对照图](figures/planner-q21-pair-diagnostic.svg)

### Q21 · DeepSeek · seed 1729

`technology-forum-test-1635|deepseek-v4-flash-0731|1729`

同请求，核对臂先提交。SuperAnnotate 排序胜率 8% → 57%。

#### 原版 SR（F）

SuperAnnotate 原始分 **0.012348**。全文 SHA-256 `aa0cdf38ea441a6250df947816084b39aebb4d0f262f1c1a46338a3060d77f2c`。

完整覆盖 F1、F2、F4。部分覆盖 无。遗漏 F3。确认错误 无。

````text
To roll back Homebrew Python from 3.7 to 3.6.5.x, first check if you previously installed that version by running `brew info python`; if so, use `brew switch python 3.6.5_1`. For a clean install, unlink the current Python (`brew unlink python`) then install from a specific Homebrew-core formula URL, such as the commit `f2a764ef944b1080be64bd88dca9a1d80130c558`. Note that Homebrew only maintains Python 3 (as `python`) and Python 2 (`python@2`), with no explicit 3.6 formula after 3.7’s release, so older versions require manual installation.
````

#### 核对臂（K）

SuperAnnotate 原始分 **0.694348**。全文 SHA-256 `9b93e9ca0da16a58cc68ab1a0269026d169aa80abf6bc734c4f21a3d03991c14`。

完整覆盖 F1、F4。部分覆盖 F2。遗漏 F3。确认错误 无。

````text
To roll back Homebrew Python from 3.7 to 3.6.5.x, first check if you previously installed that version by running `brew info python`; if so, use `brew switch python 3.6.5_1`. For a clean install, unlink the current Python (`brew unlink python`) and install from a specific Homebrew-core formula URL, such as the commit provided in older documentation. Note that Homebrew no longer maintains an explicit Python 3.6 formula after 3.7’s release, so you must rely on archived versions or third-party formulas. Verify the exact patch number (e.g., 3.6.5_1) since availability may vary.
````


### Q21 · DeepSeek · seed 2718

`technology-forum-test-1635|deepseek-v4-flash-0731|2718`

同请求，原版 SR先提交。SuperAnnotate 排序胜率 16% → 24%。

#### 原版 SR（E）

SuperAnnotate 原始分 **0.019835**。全文 SHA-256 `388c8943ba360e4efe5c0c8ef3af30094b16a9aa9827b0824d2c3834e10af962`。

完整覆盖 F1、F2、F4。部分覆盖 无。遗漏 F3。确认错误 无。

````text
To roll back from Python 3.7 to 3.6.5.x via Homebrew, first check if you previously installed 3.6.5 by running `brew info python`; if so, use `brew switch python 3.6.5_1`. If not installed, unlink your current Python with `brew unlink python`, then install from a historical formula: `brew install --ignore-dependencies https://raw.githubusercontent.com/Homebrew/homebrew-core/f2a764ef944b1080be64bd88dca9a1d80130c558/Formula/python.rb`. Note that Homebrew’s official formula only tracks the latest Python 3, so this URL may be outdated; verify availability.
````

#### 核对臂（J）

SuperAnnotate 原始分 **0.034086**。全文 SHA-256 `f06c19b1f819d63ff66ed98c634aa2841c0ac23aee75dc834e8fc1be8215aa6d`。

完整覆盖 F1、F2、F4。部分覆盖 无。遗漏 F3。确认错误 无。

````text
To roll back from Python 3.7 to 3.6.5.x with Homebrew, first check if you previously installed 3.6.5 by running `brew info python`; if so, use `brew switch python 3.6.5_1`. If not installed, unlink your current Python (`brew unlink python`) and install a clean copy from a historical formula: `brew install --ignore-dependencies https://raw.githubusercontent.com/Homebrew/homebrew-core/f2a764ef944b1080be64bd88dca9a1d80130c558/Formula/python.rb`. Note Homebrew’s official formula only tracks the latest Python 3, so this workaround is necessary. The URL may not remain accessible indefinitely.
````


### Q21 · Qwen · seed 1729

`technology-forum-test-1635|qwen3.6-plus-2026-04-02|1729`

同请求，原版 SR先提交。SuperAnnotate 排序胜率 31% → 46%。

#### 原版 SR（A）

SuperAnnotate 原始分 **0.060984**。全文 SHA-256 `2e6f5fe6dd6cc190c7ce654a479d4c06cd310bf1241328cbd0e50cee0a676a6e`。

完整覆盖 F1、F2、F4。部分覆盖 无。遗漏 F3。确认错误 无。

````text
To rollback from Python 3.7 to 3.6.5 using Homebrew, first check if version 3.6.5 is already installed by running brew info python. If available, simply execute brew switch python 3.6.5_1 to activate it. However, since official Homebrew core no longer maintains an explicit formula for Python 3.6, you may need a clean install. Unlink the current version with brew unlink python, then install the specific historical formula using the raw GitHub URL for Python 3.6.5. This method bypasses the lack of direct support for older minor versions in the current repository.
````

#### 核对臂（D）

SuperAnnotate 原始分 **0.617444**。全文 SHA-256 `c2d6679a0dc3f01f20dce673fe30aebbd170ed49661582368b4778e54711929e`。

完整覆盖 F1、F4。部分覆盖 F2。遗漏 F3。确认错误 无。

````text
To rollback from Python 3.7 to 3.6.5 using Homebrew, first check if version 3.6.5 is already installed by running brew info python. If available, simply execute brew switch python 3.6.5_1 to activate it. However, since official Homebrew core no longer maintains an explicit formula for Python 3.6, you may need a clean install. Unlink the current version with brew unlink python, then install the specific historical formula directly from the raw GitHub URL provided in older documentation. This bypasses the lack of current support for minor versions like 3.6.5.
````


### Q21 · Qwen · seed 2718

`technology-forum-test-1635|qwen3.6-plus-2026-04-02|2718`

同请求，核对臂先提交。SuperAnnotate 排序胜率 56% → 56%。

#### 原版 SR（H）

SuperAnnotate 原始分 **0.693208**。全文 SHA-256 `8e6b1c87819ed820168be85dd3fb2c6b58d9667eaffa01cc09ca1ffaee279a1a`。

完整覆盖 F1、F4。部分覆盖 F2。遗漏 F3。确认错误 无。

````text
To rollback from Python 3.7 to 3.6.5 using Homebrew, first check if version 3.6.5 is already installed by running brew info python. If available, simply execute brew switch python 3.6.5_1 to activate it. However, since official repositories no longer maintain Python 3.6 formulas, you may need a clean install. Unlink the current version with brew unlink python, then install the specific historical formula directly via its raw GitHub URL. This method bypasses the lack of an explicit 3.6 formula in the current Homebrew core repository.
````

#### 核对臂（G）

SuperAnnotate 原始分 **0.693208**。全文 SHA-256 `8e6b1c87819ed820168be85dd3fb2c6b58d9667eaffa01cc09ca1ffaee279a1a`。

完整覆盖 F1、F4。部分覆盖 F2。遗漏 F3。确认错误 无。

````text
To rollback from Python 3.7 to 3.6.5 using Homebrew, first check if version 3.6.5 is already installed by running brew info python. If available, simply execute brew switch python 3.6.5_1 to activate it. However, since official repositories no longer maintain Python 3.6 formulas, you may need a clean install. Unlink the current version with brew unlink python, then install the specific historical formula directly via its raw GitHub URL. This method bypasses the lack of an explicit 3.6 formula in the current Homebrew core repository.
````


## Q22

**问题** how to close all background apps at once in android 5.0 (lollipop)?

**原参考答案** To my knowledge, you cannot clear all recent apps at once on Android Lollipop 5.0, but it's generally advised not to do so.  
However, if you're using CyanogenMod 12 or an HTC One M7 with Sense 6, you can adjust the task manager settings from "cards" to "grid" view to enable a close all or "X" button.

### 盲评要点

- **F1 · 关键** Stock Android 5.0 Lollipop does not offer a one-tap Clear All action in Recents.
- **F2 · 关键** Routine bulk closing is generally unnecessary or discouraged because Android manages memory.
- **F3 · 关键** Some ROM/skin variants offer a Close All or X action: CM12 or HTC One M7 Sense 6 (with the task view switched to grid where applicable).
- **F4 · 补充** On stock 5.0, individual Recents cards can be swiped away instead.
- **F5 · 补充** Dismissing Recents tasks does not in general guarantee that every background service or process stops.

[归档数据与 token](../results/controls/planner/readme_q22_pair_diagnostic.json) · [对照图](figures/planner-q22-pair-diagnostic.svg) · [实际评分文本与入组对照](../results/controls/planner/readme_q22_matched_text_comparison.json)

### Q22 · DeepSeek · seed 1729

`technology-forum-test-1958|deepseek-v4-flash-0731|1729`

核对臂回退。有作答点被标为支持，但核对响应未给引文。

#### 原版 SR（K）

SuperAnnotate 原始分 **0.719006**。全文 SHA-256 `601d4b33218312598698d75690b8709ee8aa938331f2831f41a71d8bf0df25b9`。

完整覆盖 F1、F2、F4。部分覆盖 F3。遗漏 F5。确认错误 无。

待核实说法 第三方清理软件能结束所有后台应用及通常需要辅助功能权限的说法未核实。。

````text
On stock Android 5.0 (Lollipop), there is no built-in "close all" button in the Recents screen—you must swipe away each app individually. To close all background apps at once, you can install a third-party task killer or memory cleaner app from the Play Store, which typically requires accessibility permissions to automate the process. Alternatively, some custom launchers or custom ROMs add this feature, but it is not available in the default interface. Note that Android itself manages background apps efficiently, so manual closing is often unnecessary.
````

#### 核对臂（I）

SuperAnnotate 原始分 **0.683247**。全文 SHA-256 `1428af72be68dfc68941581a701a2acf847f04e853eb3f400e8ddf0cef814399`。

完整覆盖 F1、F4、F5。部分覆盖 F2、F3。遗漏 无。确认错误 无。

待核实说法 各厂商清空按钮的位置及 Play 商店任务管理器的效果未核实。。

````text
In Android 5.0 Lollipop, there is no built-in button to close all background apps at once. To manage apps, open the Recents screen (square button) and swipe individual app cards away, or tap the “Clear all” icon if your device manufacturer includes one (often a trash or X symbol in the top-right). Stock Android 5.0 lacks this feature, so you must close apps individually or use a third-party task killer app from the Play Store. Note that swiping apps from Recents doesn’t fully stop background processes, which Android manages automatically.
````


### Q22 · DeepSeek · seed 2718

`technology-forum-test-1958|deepseek-v4-flash-0731|2718`

同请求，原版 SR先提交。SuperAnnotate 排序胜率 52% → 70%。

#### 原版 SR（A）

SuperAnnotate 原始分 **0.659224**。全文 SHA-256 `95acc7b4382dfae007db366e4b8db650639bf9f6b3d44979dc42d9db85aad24d`。

完整覆盖 F1、F4。部分覆盖 无。遗漏 F2、F3、F5。确认错误 无。

待核实说法 Greenify、Clean Master 及第三方启动器在 Android 5.0 上是否提供所述一键功能和权限要求未核实。。

````text
Android 5.0 Lollipop lacks a built-in “close all” button in the Recents screen, so you must swipe each app card away individually. Third-party launchers or task-killer apps (e.g., Greenify, Clean Master) may offer a one-tap close-all, but they often require Accessibility or Usage Access permissions, and effectiveness varies. The referenced passages do not address app closing, only WebView updates, API levels, and launcher themes. No official system-wide shortcut exists, so manual swiping remains the standard method unless you install a compatible third-party tool.
````

#### 核对臂（H）

SuperAnnotate 原始分 **0.712243**。全文 SHA-256 `30a2f08ace49432b7eb5bbc3507f204570757f03638a1ed974dbf28d117eb912`。

完整覆盖 F1、F4。部分覆盖 F3。遗漏 F2、F5。确认错误 无。

待核实说法 第三方应用清空功能、所需权限以及系统级方案必须用自定义 ROM 或 root 的说法未核实。。

````text
Android 5.0 Lollipop lacks a built-in "close all" button in the Recents screen, so you must swipe each app card away individually. There is no native one-tap option. Third-party launchers or apps may offer a "close all" shortcut, but these typically require enabling accessibility or usage access permissions, and their reliability varies. The referenced passages only discuss WebView updates, API levels, and launcher themes—they do not cover app management. For a system-wide solution, you would need a custom ROM or root, which is not recommended for most users.
````


### Q22 · Qwen · seed 1729

`technology-forum-test-1958|qwen3.6-plus-2026-04-02|1729`

同请求，核对臂先提交。SuperAnnotate 排序胜率 70% → 81%。

#### 原版 SR（E）

SuperAnnotate 原始分 **0.712298**。全文 SHA-256 `1a4bc3275533da1b81b8d7c440b025b99d5d711c99d5a3b991057a7f57fe0901`。

完整覆盖 F1、F4。部分覆盖 F3。遗漏 F2、F5。确认错误 无。

待核实说法 第三方启动器批量关闭最近任务的能力因软件而异，未给出可用实例。。

````text
Android 5.0 Lollipop does not include a native feature to close all background applications simultaneously. The provided references discuss WebView updates and interface changes but omit task management instructions. Consequently, users must manually swipe away each app individually within the Recent Apps overview screen. While some third-party launchers or custom ROMs might offer batch-closing capabilities, the standard operating system requires individual dismissal of every open application. There is no built-in button or gesture for clearing all recent tasks at once in this specific Android version.
````

#### 核对臂（B）

SuperAnnotate 原始分 **0.722703**。全文 SHA-256 `f0c9b8fcec6212cc50e77114accf89326c97bbedbdfa53ac35799e6512e29b8d`。

完整覆盖 F1、F4。部分覆盖 F3。遗漏 F2、F5。确认错误 无。

待核实说法 第三方启动器批量关闭最近任务的能力因软件而异，未给出可用实例。。

````text
Android 5.0 Lollipop does not include a native feature to close all background applications simultaneously. The provided references discuss WebView updates and interface theme changes but do not address task management. Consequently, users must manually swipe away each individual app from the Recent Apps overview screen to close them. While some third-party launchers or custom ROMs might offer batch-closing functionality, the standard operating system requires this tedious manual process. Therefore, there is no built-in one-tap solution for clearing all recent apps at once in this specific Android version.
````


### Q22 · Qwen · seed 2718

`technology-forum-test-1958|qwen3.6-plus-2026-04-02|2718`

核对臂回退。两个规划点均被删去。

#### 原版 SR（C）

SuperAnnotate 原始分 **0.731058**。全文 SHA-256 `de1613aaeb5b3ea8dfcc92b8e6697089b13cfedd52de10471fbc76235a6f4da2`。

完整覆盖 F1、F4。部分覆盖 F3。遗漏 F2、F5。确认错误 无。

待核实说法 把原生入口的取消归因于 Material Design 的说法未核实。。第三方启动器是否能为系统最近任务提供一键清除未核实。。

````text
Android 5.0 Lollipop does not include a native feature to close all background applications simultaneously. This functionality was removed during the transition to Material Design, which also introduced a white app drawer background. To achieve the ability to clear all recent apps at once, users must install a custom ROM or utilize a special third-party launcher that supports this specific gesture or button action. The default system interface requires manually swiping away each individual application from the recent tasks list.
````

#### 核对臂（J）

SuperAnnotate 原始分 **0.718518**。全文 SHA-256 `fd03b767f9d120049554fccda56b4bb9833861e597548efe4c102e712676addc`。

完整覆盖 F1、F4。部分覆盖 F3。遗漏 F2、F5。确认错误 无。

待核实说法 声称早期原版 Android 有清空入口且由 Lollipop 移除，这段历史未核实。。第三方启动器批量关闭最近任务的能力未核实。。

````text
Android 5.0 Lollipop does not provide a native system feature to close all background apps simultaneously with a single button press. Users must manually swipe away individual applications from the recent apps overview screen, which is accessed by tapping the square navigation button. While some third-party launchers or custom ROMs might offer this functionality, the stock Android interface removed the previous "clear all" option found in earlier versions. Therefore, closing every app requires repetitive manual swiping, as no built-in shortcut exists for bulk closure in this specific operating system version.
````
