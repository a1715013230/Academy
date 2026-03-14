# QuantOwl Dataset Inventory

> 目标：明确主项目的数据边界，避免再滑回“数学 RLVR 主线”或扩成通用 code/agent 项目。

| 数据集 | 角色 | 使用方式 | 是否进入训练 | 备注 |
|---|---|---|---|---|
| `GSM8K` | active text-only baseline | 仅用于无工具推理基线与 sanity check | 否，或仅少量冷启动 | 当前激活，不承担主训练职责 |
| `SpreadSheetQA` | active 主训练候选 | 当前主线的表格 + 算术训练入口 | 是（当前 active candidate） | 非多模态、可直接获取 `train/dev/test`、更贴合 `calculator + table_ops` |
| `TabMWP` | pending 原主训练候选 | 当前不进入主线下载与训练 | 否（pending） | 当前可达源是 image-first，与冻结的非多模态主线冲突 |
| `WikiTableQuestions` | active 外部泛化评测 | schema / table distribution generalization | 否 | 只评测，不反哺训练 |
| `TableBench` | active 复杂 OOD eval | 更复杂表格 reasoning hold-out | 否 | 只评测，不追 leaderboard |

---

## 当前工程结论

1. `SpreadSheetQA` 作为当前 active main-training candidate。
2. `TabMWP` 暂不作为当前主训练集，保留为 pending。
3. `GSM8K / WTQ / TableBench` 的角色继续保留，但不据此提前启动 `SFT`。

---

## 数据使用原则

1. `GSM8K` 只负责说明：无工具时模型能做到什么。
2. `SpreadSheetQA` 是当前可执行阶段的主训练候选。
3. `TabMWP` 目前只保留为 pending 候选，不进入当前训练边界。
4. `WTQ / TableBench` 只负责说明泛化，不承担训练主线。
5. 不新增 SQL 数据集。
6. 不新增 DS-1000 / 通用代码生成 benchmark。

---

## 当前冻结版本的数据层次

### Layer 1：无工具 baseline

- `GSM8K`

### Layer 2：active 主训练候选

- `SpreadSheetQA`
  - 当前状态：`active`
  - 当前结论：作为当前训练数据冻结方案

### Layer 2.5：pending 旧主训练候选

- `TabMWP`
  - 当前状态：`pending`
  - 当前结论：不直接进入训练

### Layer 3：OOD / generalization eval

- `WikiTableQuestions`
- `TableBench`

---

## 当前不做

- SQL
- 多模态表格图像任务
- 数据分析代码生成主线
- benchmark 叠加
