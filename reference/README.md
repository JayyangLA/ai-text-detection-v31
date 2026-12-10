# v31 随库归档

此目录随 v31 一起发布。工作流模块和检测器实现位于 [source](source/)，冻结输入和评分按原目录结构保存在 [analysis](analysis/)、[formal](formal/) 和 [runs](runs/)。[config.json](config.json) 与 [source/protocol.json](source/protocol.json) 保留原始字节，便于核对已发布分数、提示和请求的哈希。历史输出中的旧项目名是归档标签，由 v31 解析到本仓库。

## 离线核验与复算

在仓库根目录运行。建议使用 Python 3.11。

```sh
python -m pip install numpy==1.26.4 transformers==4.44.2
python -B source/controls.py verify all
python -B source/plan_gate.py
python -B source/sr_control.py --verify
python -B source/audit.py
```

这些命令使用冻结请求、分词文件和已有分数。合作方重新运行生成或检测推理时，可按以下方式配置外部资源。

- 检测模型权重放在 `assets/models/<模型键>/`，模型来源、文件版本及 SHA-256 见 [冻结配置](config.json)。可设 `V31_ASSETS` 使用其他目录，设 `V31_DEVICE` 选择推理设备。MAGE 模型放在 `shared_models/mage_0d82ca0/`。完整推理依赖见 [requirements-detection.txt](requirements-detection.txt)，SuperAnnotate 使用的 NLTK 数据放在 `assets/nltk_data/`。
- 如需从完整 LoTTE 技术域重新提取替换片段，将 [第 0 片](https://huggingface.co/datasets/mteb/LoTTE/resolve/f57e842/technology_forum-corpus/test-00000-of-00002.parquet) 和 [第 1 片](https://huggingface.co/datasets/mteb/LoTTE/resolve/f57e842/technology_forum-corpus/test-00001-of-00002.parquet) 分别保存为 `reference/formal/module_transfer/data/technology_test_0.parquet` 和 `technology_test_1.parquet`，环境中安装 `pyarrow` 后执行 `python -B source/controls.py freeze-r`。程序会校验两片的 SHA-256。
- 实时生成使用提供商的 API 凭据，通过环境变量传入。入口和各控制实验见 [工作区导航](../WORKSPACE_PATHS.md)。
