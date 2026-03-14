# 项目重写任务计划

## 目标

把 `MathOwl + SupportOwl + 相关总计划` 重写成冻结后的可执行版本，统一成：

- 主项目：`QuantOwl: Strategic Tool Use for Quantitative and Table Reasoning`
- 副项目：`SupportOwl v2: Versioned Migration Troubleshooting Agent with Executable Verification`

## 阶段

### Phase 1：主项目核心文档
- [x] 重写 `projects/MathOwl/plan.md`
- [x] 重写 `projects/MathOwl/plan_v4.md`
- [x] 重写 `projects/MathOwl/execution_plan_2weeks.md`
- [x] 重写 `projects/MathOwl/experiment_record_template.md`
- [x] 重写 `projects/MathOwl/reports/dataset_inventory.md`

### Phase 2：副项目核心文档
- [x] 重写 `projects/SupportOwl/plan.md`
- [x] 重写 `projects/SupportOwl/README.md`
- [x] 重写 `projects/SupportOwl/interview_quick.md`
- [x] 重写 `projects/SupportOwl/interview_deep.md`
- [x] 重写 `projects/SupportOwl/execution_plan_2weeks.md`
- [x] 同步 `projects/SupportOwl/verifier/README.md`

### Phase 3：总计划与当前执行入口
- [x] 更新 `Plan/master/转码冲刺计划.md`
- [x] 更新 `Plan/weekly/转码冲刺计划_Week1执行清单.md`
- [x] 更新 `Plan/days/Day1/Day1_晚上_MathOwl启动实验.md`
- [x] 更新 `Plan/days/Day2/Day2_2026-03-13.md`
- [x] 更新 `projects/two_projects_2week_push_plan.md`
- [x] 更新 `目录说明.md`

### Phase 4：长期记忆与日志
- [x] 更新学习记忆文件
- [x] 更新 `projects/MathOwl/logs/run_log.md`

### Phase 5：一致性检查与执行规格
- [x] 清理旧数据下载脚本叙事
- [x] 重置旧 manifest
- [x] 更新协作文档与副项目说明文件
- [x] 补齐 QuantOwl / SupportOwl v2 的执行规格文档
- [x] 做最后一轮全局一致性检查

## 固定原则

- 不引入 SQL 主线
- 不引入多模态主线
- 不引入新的通用 agent 叙事
- 主项目聚焦 `verifiable tool-use policy`
- 副项目聚焦 `grounded troubleshooting`

## 2026-03-13 - SpreadSheetQA to SFT Preview
- [x] Download `spreadsheetqa` to the default raw directory.
- [x] Implement a minimal runnable `projects/MathOwl/scripts/02_build_sft_data.py`.
- [x] Generate `projects/MathOwl/data/processed/sft/sft_data_preview.jsonl`.
- [x] Sync `projects/MathOwl/logs/run_log.md`.
- [!] `planning-with-files` session-catchup path from the skill docs was missing under `.codex`; used direct file inspection fallback.
- Remaining: audit preview trace quality and decide the full-build schema before `SFT`.
