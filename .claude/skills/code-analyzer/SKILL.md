---
name: code-analyzer
description: Project code analysis toolkit for understanding code logic, extracting technical details, and building a code knowledge base. This skill should be used when Claude needs to understand project code structure, analyze algorithms, or ensure paper content matches actual code implementation. Can be called by paper-polisher skill.
---

# Code Analyzer - 项目代码分析

## Overview

This skill provides comprehensive code analysis capabilities for understanding project structure, algorithms, and implementation details. It builds a code knowledge base that can be referenced when writing or polishing academic papers, ensuring technical accuracy and consistency between paper content and actual code.

## When to Use This Skill

Use this skill when:
- Understanding project code structure before writing papers
- Extracting technical details from code for paper content
- Verifying paper descriptions match actual implementation
- Building a code knowledge base for reference
- Analyzing algorithms and methods implemented in code

## Code Repository Location

**Place your project code files in:** `assets/project_code/`

Supported file types:
- Python: `.py`
- MATLAB: `.m`
- Jupyter Notebook: `.ipynb`
- Configuration: `.yaml`, `.json`, `.toml`
- Documentation: `.md`, `.txt`

## Core Capabilities

### 1. Code Structure Analysis (代码结构分析)

Analyze and document:
- Project directory structure
- Module dependencies and imports
- Class and function definitions
- Data flow between components

### 2. Algorithm Extraction (算法提取)

Extract from code:
- Core algorithms and methods
- Mathematical formulas implemented
- Model architectures (neural networks, etc.)
- Training/optimization procedures

### 3. Parameter Documentation (参数文档)

Document:
- Hyperparameters and configurations
- Input/output specifications
- Data preprocessing steps
- Model parameters and dimensions

### 4. Code-to-Paper Mapping (代码到论文映射)

Map code elements to paper sections:
- Methods section: Algorithm implementations
- Results section: Evaluation metrics, experiments
- Figures: Visualization code
- Tables: Data processing and statistics

## Analysis Workflow

### Step 1: Scan Project Structure

```
assets/project_code/
├── models/           → 模型架构 → Methods section
├── training/         → 训练流程 → Methods section
├── evaluation/       → 评估指标 → Results section
├── data/            → 数据处理 → Methods section
├── visualization/    → 可视化 → Figures
└── config/          → 配置参数 → Experimental setup
```

### Step 2: Extract Key Information

For each code file, extract:

1. **Purpose**: What does this file do?
2. **Key Functions/Classes**: Main components
3. **Algorithms**: Core methods implemented
4. **Parameters**: Important hyperparameters
5. **Dependencies**: What it imports/uses
6. **Paper Relevance**: Which paper section it relates to

### Step 3: Build Knowledge Base

Generate structured documentation:

```markdown
## Code Knowledge Base

### Model Architecture
- File: `models/unet.py`
- Architecture: U-Net with residual connections
- Input: (batch, 3, 256, 256) - 3-channel material distribution
- Output: (batch, 3, 256, 256) - xyz displacement field
- Key layers: Encoder (4 blocks), Decoder (4 blocks), Skip connections

### Training Process
- File: `training/train.py`
- Optimizer: Adam (lr=1e-4)
- Loss: MSE + L1 regularization
- Epochs: 500
- Batch size: 32

### Evaluation Metrics
- File: `evaluation/metrics.py`
- Metrics: RMSE, MAE, R²
- Validation split: 20%
```

## Output Format

When analyzing code, provide output in this format:

### **📁 项目结构**

```
project_code/
├── file1.py    - [简要描述]
├── file2.py    - [简要描述]
└── ...
```

### **🔧 核心算法**

| 文件 | 算法/方法 | 描述 | 论文对应部分 |
|------|-----------|------|--------------|
| model.py | U-Net | 图像到图像回归 | Methods 3.2 |
| train.py | Adam优化 | 模型训练 | Methods 3.3 |

### **📊 关键参数**

| 参数名 | 值 | 来源文件 | 描述 |
|--------|-----|----------|------|
| learning_rate | 1e-4 | config.yaml | 学习率 |
| batch_size | 32 | train.py | 批次大小 |

### **🔗 代码-论文映射**

| 论文部分 | 对应代码 | 关键内容 |
|----------|----------|----------|
| Methods - Model | models/unet.py | 网络架构定义 |
| Methods - Training | training/train.py | 训练流程 |
| Results - Metrics | evaluation/metrics.py | 评估指标计算 |

### **📝 术语对照（代码变量 ↔ 论文术语）**

| 代码变量/函数 | 论文术语 (English) | 论文术语 (中文) |
|---------------|-------------------|-----------------|
| `material_field` | material distribution | 材料分布 |
| `displacement` | displacement field | 位移场 |
| `forward_model` | forward prediction | 正向预测 |

## Integration with Paper-Polisher

When called by paper-polisher, this skill provides:

1. **Technical Verification**: Verify paper descriptions match code
2. **Parameter Accuracy**: Ensure reported parameters match config
3. **Algorithm Description**: Provide accurate algorithm descriptions
4. **Terminology Consistency**: Map code variables to paper terms

### Usage in Paper-Polisher

```
润色时参考代码：
1. 检查 assets/project_code/ 中的代码
2. 验证论文中的技术描述是否与代码一致
3. 使用代码中的实际参数值
4. 保持术语与代码变量名的对应关系
```

## Best Practices

1. **Keep Code Updated**: Ensure code in `assets/project_code/` matches your latest implementation
2. **Include Config Files**: Add configuration files for parameter reference
3. **Add Comments**: Well-commented code helps extraction
4. **Organize by Function**: Group related files together
5. **Include Key Files Only**: Don't add unnecessary files, focus on paper-relevant code

## Example Analysis

### Input: Python Model File

```python
# models/forward_model.py
class ForwardUNet(nn.Module):
    """U-Net for predicting displacement from material distribution"""
    def __init__(self, in_channels=3, out_channels=3):
        super().__init__()
        self.encoder = Encoder(in_channels, [64, 128, 256, 512])
        self.decoder = Decoder([512, 256, 128, 64], out_channels)

    def forward(self, material_field):
        features = self.encoder(material_field)
        displacement = self.decoder(features)
        return displacement
```

### Output: Code Analysis

**📁 文件**: `models/forward_model.py`

**🎯 功能**: 正向预测模型，从材料分布预测位移场

**🔧 核心组件**:
- `ForwardUNet`: 主模型类
- `Encoder`: 编码器 (4层: 64→128→256→512)
- `Decoder`: 解码器 (4层: 512→256→128→64)

**📊 参数**:
| 参数 | 值 | 描述 |
|------|-----|------|
| in_channels | 3 | 输入通道数（材料分布） |
| out_channels | 3 | 输出通道数（xyz位移） |

**📝 术语映射**:
| 代码 | 论文术语 |
|------|----------|
| `material_field` | 材料分布场 (material distribution field) |
| `displacement` | 位移场 (displacement field) |
| `ForwardUNet` | 正向预测网络 (forward prediction network) |

**📄 论文对应**: Methods - 3.2 Network Architecture

## Quick Reference

### Supported Analysis Types

| 分析类型 | 描述 | 输出 |
|----------|------|------|
| Structure | 项目结构分析 | 目录树 + 文件描述 |
| Algorithm | 算法提取 | 算法列表 + 伪代码 |
| Parameter | 参数文档 | 参数表格 |
| Mapping | 代码-论文映射 | 映射表格 |
| Terminology | 术语对照 | 变量-术语对照表 |

### Common Code Patterns in ML Papers

| 代码模式 | 论文描述 |
|----------|----------|
| `model.train()` | "The model was trained using..." |
| `optimizer = Adam(lr=1e-4)` | "Adam optimizer with learning rate of 1×10⁻⁴" |
| `loss = MSELoss()` | "Mean squared error (MSE) loss function" |
| `epochs = 500` | "The model was trained for 500 epochs" |
| `batch_size = 32` | "with a batch size of 32" |
