# 给并行窗口的 Prompt：Stage 0b twist pair 轻量标签回传

## 你的角色

你只负责从远端 Abaqus 结果目录中回传 Stage 0b top twist pair 的轻量标签文件。不要重新跑 Abaqus，不要打包 `.odb/.cae/.inp`，不要做 ML 训练。

## 背景

本地已经完成 Stage 0b summary 级别分析，发现若干 `twist encoding` 候选 pair，例如：

| Case A | Case B | tip distance | tangent diff | twist diff |
|---|---|---:|---:|---:|
| `S0B-008` | `S0B-081` | `1.808 mm` | `1.673 deg` | `222.544 deg` |
| `S0B-009` | `S0B-081` | `1.808 mm` | `1.673 deg` | `222.544 deg` |
| `S0B-065` | `S0B-081` | `1.371 mm` | `3.530 deg` | `214.573 deg` |

但这些 pair 目前只通过 tip position、tip tangent 和 twist range 初筛。要判断 Demo 2 `twist encoding` 是否真正成立，必须回传逐截面 `centerline.csv` 和 `twist.csv`，计算完整 centerline 相似性。

## 固定路径

远端项目根目录：

```powershell
cd C:\Academy\shcolar\3D_LCE_MAGNET
```

需要使用的脚本：

```text
thick_bar\scripts\package_stage0b_pair_labels.py
```

输出 zip：

```text
thick_bar\result\remote_sync_small\stage0b_twist_pair_labels.zip
```

## 第 1 步：确认脚本存在

运行：

```powershell
Test-Path thick_bar\scripts\package_stage0b_pair_labels.py
```

必须返回 `True`。

## 第 2 步：打包 top pair 标签

运行：

```powershell
python thick_bar\scripts\package_stage0b_pair_labels.py `
  --case-ids S0B-008,S0B-081,S0B-009,S0B-065,S0B-075,S0B-026,S0B-069,S0B-022,S0B-089,S0B-010,S0B-090,S0B-079 `
  --output thick_bar\result\remote_sync_small\stage0b_twist_pair_labels.zip
```

要求：

- 每个 case 的 `status` 应为 `ok`。
- 每个 case 至少包含 3 个标签文件：`*_centerline.csv`、`*_twist.csv`、`*_label_summary.json`。
- zip 中不得包含 `.odb`、`.cae`、`.inp`、`.sim`。

## 第 3 步：检查 zip 内容

运行：

```powershell
python - <<'PY'
import zipfile
from pathlib import Path
p = Path(r"thick_bar\result\remote_sync_small\stage0b_twist_pair_labels.zip")
with zipfile.ZipFile(p) as z:
    names = z.namelist()
print("file_count", len(names))
print("heavy_files", [n for n in names if n.lower().endswith((".odb", ".cae", ".inp", ".sim"))])
print("\n".join(names[:30]))
PY
```

通过标准：

```text
heavy_files []
```

## 第 4 步：回传资料

把这个文件传回本地：

```text
thick_bar\result\remote_sync_small\stage0b_twist_pair_labels.zip
```

同时回传命令行输出，尤其是每个 case 的 `status` 和 `files` 数量。

## 本地验证命令

本地收到 zip 后，在本地项目根目录运行：

```powershell
cd D:\Academy\shcolar\3D_LCE_MAGNET
Expand-Archive -LiteralPath thick_bar\result\remote_sync_small\stage0b_twist_pair_labels.zip -DestinationPath . -Force
python thick_bar\scripts\verify_stage0b_twist_pairs_centerline.py --top-n 20
```

验证输出：

```text
thick_bar\result\stage0b_demo_cases\analysis\twist_pair_centerline_verification.csv
thick_bar\result\stage0b_demo_cases\analysis\twist_pair_centerline_verification_summary.md
```

## 最终回复格式

请只返回：

1. 是否成功生成 zip。
2. 每个 case 的打包状态和文件数。
3. zip 路径。
4. 是否含 heavy files。
5. 已传回哪些文件。
