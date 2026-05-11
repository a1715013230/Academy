# 给并行窗口的 Prompt：D0 全量标签回传与 D1 500 批量运行

## 你的角色

你只负责远端 Abaqus 批量运行和轻量结果回传。不要改 demo 设计、不要改 ML 模型、不要打包 `.odb/.cae/.inp/.sim` heavy files。

## 固定环境

| 项目 | 设置 |
|---|---|
| 远端项目根目录 | `C:\Academy\shcolar\3D_LCE_MAGNET` |
| Abaqus | `C:\SIMULIA\Commands\abaqus.bat` |
| production 网格 | `6×4×4 C3D8H / voxel` |
| 边界 | `left_clamped` |
| 最佳并行组合 | `workers=16, job_cpus=2` |
| D1 manifest | `thick_bar\data\d1_500_cases\d1_500_manifest.csv` |
| D1 design dir | `thick_bar\data\d1_500_cases` |
| D1 result dir | `thick_bar\result\d1_500_cases` |

## A. 先回传 D0 全量标签

目的：本地 D0 数据打包目前只能打出 17 个样本，因为本地缺 Stage 0b 全量 production 标签。先回传 99 个 completed production 的轻量标签。

运行：

```powershell
cd C:\Academy\shcolar\3D_LCE_MAGNET
python thick_bar\scripts\package_stage0b_completed_labels.py `
  --output thick_bar\result\remote_sync_small\stage0b_completed_production_labels.zip
```

检查 zip：

```powershell
python - <<'PY'
import zipfile
from pathlib import Path
p = Path(r"thick_bar\result\remote_sync_small\stage0b_completed_production_labels.zip")
with zipfile.ZipFile(p) as z:
    names = z.namelist()
print("file_count", len(names))
print("heavy_files", [n for n in names if n.lower().endswith((".odb", ".cae", ".inp", ".sim"))])
print("\n".join(names[:20]))
PY
```

通过标准：

```text
heavy_files []
```

回传：

```text
thick_bar\result\remote_sync_small\stage0b_completed_production_labels.zip
```

## B. 确认 D1 设计集存在

运行：

```powershell
Test-Path thick_bar\data\d1_500_cases\d1_500_manifest.csv
Get-ChildItem thick_bar\data\d1_500_cases\*.npy | Measure-Object
```

通过标准：

```text
True
Count = 500
```

若不存在，先运行：

```powershell
python thick_bar_ml\scripts\generate_d1_500_cases.py --count 500
```

## C. D1 smoke test

先只跑前 5 个 smoke case，验证 D1 manifest、Abaqus、label extraction 全链路。

```powershell
python thick_bar\scripts\run_manifest_parallel_queue.py `
  --manifest thick_bar\data\d1_500_cases\d1_500_manifest.csv `
  --design-dir thick_bar\data\d1_500_cases `
  --result-root thick_bar\result\d1_500_cases `
  --workers 5 `
  --job-cpus 2 `
  --resume `
  --smoke
```

检查：

```powershell
Get-ChildItem thick_bar\result\d1_500_cases\*_6x4x4\labels -ErrorAction SilentlyContinue | Measure-Object
```

通过标准：5 个 smoke case 都有 `labels` 目录。

## D. D1 500 正式批量运行

smoke 通过后，使用最佳组合跑全量：

```powershell
python thick_bar\scripts\run_manifest_parallel_queue.py `
  --manifest thick_bar\data\d1_500_cases\d1_500_manifest.csv `
  --design-dir thick_bar\data\d1_500_cases `
  --result-root thick_bar\result\d1_500_cases `
  --workers 16 `
  --job-cpus 2 `
  --resume
```

预计：按 Stage 0b 实测吞吐量 `80.91 cases/hour`，500 样本纯计算约 `6.2 h`，实际加失败和日志开销应预留 `8-10 h`。

## E. D1 运行后轻量打包

D1 跑完后，暂时不要打包 heavy files。先只回传：

```text
thick_bar\result\d1_500_cases\summary\manifest_parallel_queue_*.json
thick_bar\result\d1_500_cases\summary\manifest_parallel_queue_*.csv
```

以及所有 completed case 的：

```text
labels\*_centerline.csv
labels\*_twist.csv
labels\*_label_summary.json
anisotropic_mesh_run_summary.json
```

若还没有 D1 专用打包脚本，先不要手动全量复制 heavy 目录，等本地补脚本。

## 最终回复格式

请返回：

1. D0 全量标签 zip 是否生成，file_count，heavy_files。
2. D1 设计集是否 500 个。
3. D1 smoke test：attempted/completed/failed。
4. D1 full run：attempted/completed/failed，总 wall time。
5. 失败样本列表和 `.msg/.sta` 关键 signature。
6. 已回传的轻量文件路径。
