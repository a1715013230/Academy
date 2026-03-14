@echo off
REM Environment setup script - Windows server
REM Auto-detect CUDA version and install corresponding PyTorch

setlocal enabledelayedexpansion

echo ========================================
echo Starting environment setup...
echo ========================================

REM 0. Detect CUDA version
echo.
echo [0/6] Detecting CUDA version...
where nvidia-smi >nul 2>nul
if %errorlevel% equ 0 (
    for /f "tokens=9" %%i in ('nvidia-smi ^| findstr "CUDA Version"') do set CUDA_VERSION=%%i
    echo [OK] Detected CUDA version: !CUDA_VERSION!

    REM Extract major and minor version
    for /f "tokens=1,2 delims=." %%a in ("!CUDA_VERSION!") do (
        set CUDA_MAJOR=%%a
        set CUDA_MINOR=%%b
    )

    REM Select PyTorch CUDA version based on detected CUDA
    if !CUDA_MAJOR! gtr 12 (
        set PYTORCH_CUDA=12.4
        echo    Will install PyTorch CUDA 12.4
    ) else if !CUDA_MAJOR! equ 12 (
        if !CUDA_MINOR! geq 3 (
            set PYTORCH_CUDA=12.4
            echo    Will install PyTorch CUDA 12.4
        ) else (
            set PYTORCH_CUDA=12.1
            echo    Will install PyTorch CUDA 12.1
        )
    ) else if !CUDA_MAJOR! equ 11 (
        set PYTORCH_CUDA=11.8
        echo    Will install PyTorch CUDA 11.8
    ) else (
        echo [ERROR] CUDA version too old
        echo         Please upgrade GPU driver or use CPU version
        exit /b 1
    )
) else (
    echo [WARN] NVIDIA GPU or nvidia-smi not detected
    echo        Will install CPU version of PyTorch
    set PYTORCH_CUDA=cpu
)

REM 1. Configure mirror sources (avoid repo.anaconda.com TOS)
echo.
echo [1/6] Configuring Tsinghua mirror sources...
call conda config --remove-key channels
call conda config --set show_channel_urls yes

call pip config set global.index-url https://pypi.tuna.tsinghua.edu.cn/simple

REM 2. Create conda environment
echo.
echo [2/6] Creating conda environment DL (Python 3.9)...
call conda create -n DL python=3.9 -y --override-channels -c https://mirrors.tuna.tsinghua.edu.cn/anaconda/pkgs/main -c https://mirrors.tuna.tsinghua.edu.cn/anaconda/pkgs/free
if errorlevel 1 goto :error

REM Activate environment (avoid requiring conda init)
for /f "usebackq tokens=* delims=" %%i in (`conda info --base`) do set CONDA_BASE=%%i
if not defined CONDA_BASE (
    echo [ERROR] Failed to locate conda base
    goto :error
)
call "%CONDA_BASE%\Scripts\activate.bat" DL
if errorlevel 1 goto :error

REM 3. Install scientific computing packages (conda) - Split to avoid conflicts
echo.
echo [3/6] Installing scientific computing packages...
call conda install -y numpy scipy pandas scikit-learn matplotlib mkl --override-channels -c https://mirrors.tuna.tsinghua.edu.cn/anaconda/pkgs/main -c https://mirrors.tuna.tsinghua.edu.cn/anaconda/pkgs/free
if errorlevel 1 (
    echo [WARN] Conda install failed, trying pip...
    call pip install numpy scipy pandas scikit-learn matplotlib openpyxl
)

REM 4. Install PyTorch using conda (Tsinghua mirror)
echo.
echo [4/6] Installing PyTorch (CUDA %PYTORCH_CUDA%)...
if "%PYTORCH_CUDA%"=="cpu" (
    call conda install -y pytorch torchvision torchaudio --override-channels -c https://mirrors.tuna.tsinghua.edu.cn/anaconda/cloud/pytorch -c https://conda.anaconda.org/nvidia -c https://mirrors.tuna.tsinghua.edu.cn/anaconda/pkgs/main -c https://mirrors.tuna.tsinghua.edu.cn/anaconda/pkgs/free
) else if "%PYTORCH_CUDA%"=="12.4" (
    call conda install -y pytorch torchvision torchaudio pytorch-cuda=12.4 --override-channels -c https://mirrors.tuna.tsinghua.edu.cn/anaconda/cloud/pytorch -c https://conda.anaconda.org/nvidia -c https://mirrors.tuna.tsinghua.edu.cn/anaconda/pkgs/main -c https://mirrors.tuna.tsinghua.edu.cn/anaconda/pkgs/free
    if errorlevel 1 (
        echo [WARN] PyTorch CUDA 12.4 not available on mirror, falling back to 12.1...
        call conda install -y pytorch torchvision torchaudio pytorch-cuda=12.1 --override-channels -c https://mirrors.tuna.tsinghua.edu.cn/anaconda/cloud/pytorch -c https://conda.anaconda.org/nvidia -c https://mirrors.tuna.tsinghua.edu.cn/anaconda/pkgs/main -c https://mirrors.tuna.tsinghua.edu.cn/anaconda/pkgs/free
    )
) else if "%PYTORCH_CUDA%"=="12.1" (
    call conda install -y pytorch torchvision torchaudio pytorch-cuda=12.1 --override-channels -c https://mirrors.tuna.tsinghua.edu.cn/anaconda/cloud/pytorch -c https://conda.anaconda.org/nvidia -c https://mirrors.tuna.tsinghua.edu.cn/anaconda/pkgs/main -c https://mirrors.tuna.tsinghua.edu.cn/anaconda/pkgs/free
) else if "%PYTORCH_CUDA%"=="11.8" (
    call conda install -y pytorch torchvision torchaudio pytorch-cuda=11.8 --override-channels -c https://mirrors.tuna.tsinghua.edu.cn/anaconda/cloud/pytorch -c https://conda.anaconda.org/nvidia -c https://mirrors.tuna.tsinghua.edu.cn/anaconda/pkgs/main -c https://mirrors.tuna.tsinghua.edu.cn/anaconda/pkgs/free
)
if errorlevel 1 goto :error

REM 5. Verify CUDA
echo.
echo [5/6] Verifying environment...
python -c "import torch; print('[OK] PyTorch version:', torch.__version__); print('[OK] CUDA available:', torch.cuda.is_available()); print('[OK] GPU:', torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'N/A')"
if errorlevel 1 goto :error

REM 6. Install other pip packages
echo.
echo [6/6] Installing other dependencies...
call pip install -r requirements_clean.txt
if errorlevel 1 goto :error

REM Final verification
echo.
echo ========================================
echo Environment verification...
echo ========================================
python -c "import torch, numpy, scipy, pandas, sklearn, matplotlib; print('[OK] PyTorch:', torch.__version__); print('[OK] CUDA:', torch.cuda.is_available()); print('[OK] GPU:', torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'N/A'); print('[OK] NumPy:', numpy.__version__); print('[OK] SciPy:', scipy.__version__); print('[OK] Pandas:', pandas.__version__); print('[OK] Scikit-learn:', sklearn.__version__); print('[OK] Matplotlib:', matplotlib.__version__)"

echo.
echo ========================================
echo [SUCCESS] Environment setup completed!
echo ========================================
echo.
echo To activate the environment:
echo   conda activate DL
echo.
goto :end

:error
echo.
echo [ERROR] Error occurred during installation!
echo.
exit /b 1

:end
endlocal
