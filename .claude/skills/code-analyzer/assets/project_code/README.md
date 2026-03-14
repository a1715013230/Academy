# Project Code Folder

此文件夹用于存放您的项目代码文件。

## 使用方法

1. 将您论文相关的代码文件放入此文件夹
2. 使用 `/code-analyzer` 分析代码结构和逻辑
3. 使用 `/paper-polisher` 润色论文时会自动参考这些代码

## 支持的文件类型

| 类型 | 扩展名 | 用途 |
|------|--------|------|
| Python | `.py` | 主要代码文件 |
| MATLAB | `.m` | MATLAB脚本 |
| Jupyter | `.ipynb` | 笔记本文件 |
| 配置文件 | `.yaml`, `.json`, `.toml` | 参数配置 |
| 文档 | `.md`, `.txt` | 说明文档 |

## 建议的文件组织

```
project_code/
├── models/              # 模型定义
│   ├── forward_model.py
│   └── inverse_model.py
├── training/            # 训练代码
│   ├── train.py
│   └── loss.py
├── evaluation/          # 评估代码
│   └── metrics.py
├── data/               # 数据处理
│   └── dataloader.py
├── config/             # 配置文件
│   └── config.yaml
└── README.md           # 项目说明
```

## 注意事项

- **只放关键代码**：不需要放入所有文件，只放与论文相关的核心代码
- **保持更新**：确保代码与您的最新实现一致
- **添加注释**：代码中的注释有助于分析
- **包含配置**：配置文件对于参数提取很重要

## 代码-论文映射示例

| 代码文件 | 论文部分 |
|----------|----------|
| `models/*.py` | Methods - Model Architecture |
| `training/*.py` | Methods - Training Process |
| `evaluation/*.py` | Results - Evaluation Metrics |
| `config/*.yaml` | Experimental Setup |
| `data/*.py` | Methods - Data Preprocessing |
