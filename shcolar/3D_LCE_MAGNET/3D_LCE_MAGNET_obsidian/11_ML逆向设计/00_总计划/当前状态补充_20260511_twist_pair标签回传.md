# 当前状态补充：Stage 0b twist pair 标签回传

## 结论

Demo 2 `twist encoding` 已更新为 `Go`。

事实：Stage 0b summary 级别分析找到 20 个 tip-pose-based twist encoding 候选 pair。远端已回传 top pair 的逐截面 `centerline.csv` 和 `twist.csv`，本地已完成 centerline 相似性复核。

## 已完成

| 项目 | 结果 |
|---|---|
| 本地 top pair 复核 | 已运行，20 个候选 pair 中 17 个完成验证并通过 |
| 远端轻量打包脚本 | 已新增 `thick_bar/scripts/package_stage0b_pair_labels.py` |
| 本地 centerline 复核脚本 | 已新增 `thick_bar/scripts/verify_stage0b_twist_pairs_centerline.py` |
| 并行窗口回传 prompt | 已新增 `00_总计划/01_Prompts/02_并行运行窗口/给并行窗口的Stage0b_twist_pair标签回传Prompt.md` |

## 当前最优 pair

| 优先级 | Case A | Case B | centerline RMSE | max section diff | twist diff |
|---:|---|---|---:|---:|---:|
| 1 | `S0B-009` | `S0B-081` | `1.103 mm` | `1.808 mm` | `222.544 deg` |
| 2 | `S0B-008` | `S0B-081` | `1.103 mm` | `1.808 mm` | `222.544 deg` |
| 3 | `S0B-065` | `S0B-081` | `0.852 mm` | `1.371 mm` | `214.573 deg` |

## 已完成命令

远端已执行并回传：

```powershell
cd C:\Academy\shcolar\3D_LCE_MAGNET
python thick_bar\scripts\package_stage0b_pair_labels.py `
  --case-ids S0B-008,S0B-081,S0B-009,S0B-065,S0B-075,S0B-026,S0B-069,S0B-022,S0B-089,S0B-010,S0B-090,S0B-079 `
  --output thick_bar\result\remote_sync_small\stage0b_twist_pair_labels.zip
```

本地已执行：

```powershell
cd D:\Academy\shcolar\3D_LCE_MAGNET
Expand-Archive -LiteralPath thick_bar\result\remote_sync_small\stage0b_twist_pair_labels.zip -DestinationPath . -Force
python thick_bar\scripts\verify_stage0b_twist_pairs_centerline.py --top-n 20
```

## 判定规则

| 条件 | 判定 |
|---|---|
| 存在 pair 满足 centerline RMSE `<= 2.0 mm`、max section distance `<= 5.0 mm`、twist diff `>= 45 deg` | Demo 2 升级为 `Go` |
| 所有 pair centerline 差异过大 | Demo 2 降级为 “twist range controllability”，不再称为 `twist encoding` |
| 标签仍无法回传 | 保持 `Conditional Go`，不能进入论文 demo 定稿 |

当前判定：满足第一条，Demo 2 为 `Go`。
