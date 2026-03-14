# 环境迁移包

## 📦 文件说明

| 文件名 | 用途 | 必需 |
|--------|------|------|
| `setup_environment.sh` | Linux/Mac 一键安装脚本（自动检测GPU） | ✅ |
| `setup_environment.bat` | Windows 一键安装脚本（自动检测GPU） | ✅ |
| `requirements_clean.txt` | pip 依赖列表（已排除 conda 包） | ✅ |
| **`Windows安装指南.md`** | **⭐ Windows 完整指南（含所有坑点和解决方案）** | 📖 **推荐** |
| `快速参考.md` | 快速使用指南 | 📖 |
| `环境迁移正确流程.md` | 详细原理和步骤说明 | 📖 |

---

## 🚀 快速开始

### 1. 上传文件到服务器

将整个 `environment` 文件夹上传到服务器

### 2. 执行安装脚本

**Linux/Mac:**
```bash
cd /path/to/environment/
chmod +x setup_environment.sh
./setup_environment.sh
```

**Windows:**
```cmd
cd C:\path\to\environment\
setup_environment.bat
```

### 3. 激活环境

```bash
conda activate DL
```

---

## ✨ 特性

### ✅ 自动检测 GPU

脚本会自动检测服务器 CUDA 版本并安装对应的 PyTorch：

| 服务器 CUDA | 安装 PyTorch |
|------------|--------------|
| 12.3+ | CUDA 12.4 |
| 12.0-12.2 | CUDA 12.1 |
| 11.7-11.8 | CUDA 11.8 |
| 无 GPU | CPU 版本 |

### ✅ 避免 conda/pip 冲突

- 科学计算包（numpy, scipy, pandas）用 conda 安装
- PyTorch 明确指定 CUDA 版本
- 其他工具包用 pip 安装
- 绝不混用同一个包

### ✅ 自动验证安装

脚本会在安装完成后自动验证：
- PyTorch 版本
- CUDA 是否可用
- GPU 设备信息
- 所有核心包版本

---

## 📝 手动排查

如果安装失败，参考 `快速参考.md` 中的常见问题部分。

---

## 🔧 已测试的环境

- ✅ CUDA 12.2 + RTX 3060
- ✅ CUDA 11.8 + RTX 3090
- ✅ CPU only (无 GPU)

---

**生成时间**: 2025-10-02
**Python 版本**: 3.9
**PyTorch 版本**: 2.x (根据 CUDA 版本自动选择)
