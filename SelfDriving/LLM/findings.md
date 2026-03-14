# 本轮重写发现

## 已确认

- 当前仓库路径仍叫 `MathOwl`，但主项目已经不再是“数学 RLVR”，而是 `QuantOwl`。
- `SupportOwl` 不再是客服工单叙事，而是版本化 Python 库迁移排障。
- 总计划、Week 1、Day 1 晚上入口都已经切到新架构。
- 长期记忆文件已经从旧的 MathOwl/SupportOwl 叙事收口到 `QuantOwl + SupportOwl v2`。

## 本轮修复

- `projects/MathOwl/scripts/01_download_data.py` 已切到 `gsm8k + tabmwp + wikitablequestions + tablebench`。
- `projects/MathOwl/data/raw/download_manifest.json` 已重置为冻结后的待刷新状态。
- `projects/SupportOwl/data/README.md`、`evals/README.md`、`tools/README.md` 已切到版本化排障场景。
- `Plan/master/two-window-collaboration.md` 已同步正式项目命名。

## 冻结后的统一叙事

- 主项目：`verifiable tool-use policy`
- 副项目：`grounded recovery under executable verification`
- 统一 failure taxonomy：
  - `reasoning failure`
  - `tool selection failure`
  - `tool execution failure`
  - `grounding failure`

## 本轮不做

- 不新增复杂代码实现
- 不引入 SQL / 多模态 / test-time compute
- 不修改副窗口 skill

## 2026-03-13 findings: SpreadSheetQA preview chain
- Raw `spreadsheetqa` sample shape: `table` is list-of-lists, `pre_text` and `post_text` are lists, and `qa` includes `question`, `answer`, optional `program`, and optional `steps`.
- The first runnable preview keeps those raw fields and adds derived `prompt` / `response` fields under the frozen QuantOwl protocol.
- The builder normalizes raw tables into `{header, rows}` so preview rows stay inspectable.
- On the first 256 training rows: 256/256 protocol-valid, 247 rows map to `calculator_from_steps`, and 9 remain `protocol_only`.
- Current limitation: table-centric annotations do not yet map cleanly into the frozen `table_ops` API because many SpreadSheetQA programs are row-wise or multi-step table operations.
