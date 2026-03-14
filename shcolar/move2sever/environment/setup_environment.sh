#!/bin/bash
# 环境迁移脚本 - 在服务器端执行
# 自动检测 CUDA 版本并安装对应的 PyTorch

set -e  # 遇到错误立即退出

echo "========================================"
echo "开始环境迁移..."
echo "========================================"

# 0. 检测 CUDA 版本
echo ""
echo "[0/6] 检测 CUDA 版本..."
if command -v nvidia-smi &> /dev/null; then
    CUDA_VERSION=$(nvidia-smi | grep "CUDA Version" | awk '{print $9}' | cut -d'.' -f1,2)
    echo "✓ 检测到 CUDA 版本: $CUDA_VERSION"

    # 根据 CUDA 版本选择 PyTorch CUDA 版本
    if (( $(echo "$CUDA_VERSION >= 12.3" | bc -l) )); then
        PYTORCH_CUDA="12.4"
        echo "→ 将安装 PyTorch CUDA 12.4"
    elif (( $(echo "$CUDA_VERSION >= 12.0" | bc -l) )); then
        PYTORCH_CUDA="12.1"
        echo "→ 将安装 PyTorch CUDA 12.1"
    elif (( $(echo "$CUDA_VERSION >= 11.7" | bc -l) )); then
        PYTORCH_CUDA="11.8"
        echo "→ 将安装 PyTorch CUDA 11.8"
    else
        echo "❌ CUDA 版本过低 ($CUDA_VERSION < 11.7)"
        echo "   请升级显卡驱动或使用 CPU 版本"
        exit 1
    fi
else
    echo "❌ 未检测到 NVIDIA GPU 或 nvidia-smi"
    echo "   将安装 CPU 版本的 PyTorch"
    PYTORCH_CUDA="cpu"
fi

# 1. 创建 conda 环境
echo ""
echo "[1/6] 创建 conda 环境 DL (Python 3.9)..."
conda create -n DL python=3.9 -y

# 激活环境
source activate DL

# 2. 配置镜像源
echo ""
echo "[2/6] 配置清华镜像源..."
conda config --add channels https://mirrors.tuna.tsinghua.edu.cn/anaconda/pkgs/main
conda config --add channels https://mirrors.tuna.tsinghua.edu.cn/anaconda/pkgs/free
conda config --add channels https://mirrors.tuna.tsinghua.edu.cn/anaconda/cloud/pytorch
conda config --set show_channel_urls yes

pip config set global.index-url https://pypi.tuna.tsinghua.edu.cn/simple

# 3. 安装科学计算基础包（conda）
echo ""
echo "[3/6] 安装科学计算基础包..."
conda install -y \
    numpy=1.23.5 \
    scipy=1.10.1 \
    pandas=2.0.3 \
    scikit-learn=1.6.1 \
    matplotlib=3.7.2 \
    openpyxl=3.1.5 \
    mkl=2023.1.0

# 4. 安装 PyTorch
echo ""
echo "[4/6] 安装 PyTorch (CUDA $PYTORCH_CUDA)..."
if [ "$PYTORCH_CUDA" == "cpu" ]; then
    conda install -y pytorch torchvision torchaudio cpuonly -c pytorch
else
    conda install -y pytorch torchvision torchaudio pytorch-cuda=$PYTORCH_CUDA -c pytorch -c nvidia
fi

# 5. 验证 CUDA
echo ""
echo "[5/6] 验证环境..."
python -c "
import torch
print('✓ PyTorch version:', torch.__version__)
print('✓ CUDA available:', torch.cuda.is_available())
if torch.cuda.is_available():
    print('✓ CUDA device count:', torch.cuda.device_count())
    print('✓ CUDA device name:', torch.cuda.get_device_name(0))
"

# 6. 安装其他 pip 包
echo ""
echo "[6/6] 安装其他依赖包..."
pip install -r requirements_clean.txt

# 最终验证
echo ""
echo "========================================"
echo "环境验证..."
echo "========================================"
python -c "
import torch
import numpy
import scipy
import pandas
import sklearn
import matplotlib

print('✓ PyTorch version:', torch.__version__)
print('✓ CUDA available:', torch.cuda.is_available())
if torch.cuda.is_available():
    print('✓ GPU device:', torch.cuda.get_device_name(0))
print('✓ NumPy version:', numpy.__version__)
print('✓ SciPy version:', scipy.__version__)
print('✓ Pandas version:', pandas.__version__)
print('✓ Scikit-learn version:', sklearn.__version__)
print('✓ Matplotlib version:', matplotlib.__version__)
"

echo ""
echo "========================================"
echo "✓ 环境迁移完成！"
echo "========================================"
echo ""
echo "激活环境命令："
echo "  conda activate DL"
echo ""
