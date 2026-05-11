# P0 前置补验证 findings

## 发现记录

| 时间 | 类型 | 内容 | 证据路径 |
|---|---|---|---|
| 2026-05-08 22:52:33 | 事实 | P0-1：case02 6×5×5 失败原因是 Abaqus/Standard 非线性收敛失败。.sta 停在 step time 0.845，提示分析未完成；.msg 显示 TOO MANY ATTEMPTS、21 cutbacks、205 negative eigenvalue warnings、volumetric compatibility errors。不是资源/脚本缺失导致。 | 	hick_bar/result/stage_minus1_abaqus/stage_minus1c_left_clamped_mesh/case02_bend_top0_bot90_6x5x5/stage_m1c_case02_6x5x5.msg |
| 2026-05-08 23:34:49 | 事实 | P0-2：case02 10×4×4 C3D8H + left_clamped 成功完成，50869 nodes、43200 elements、Abaqus 1622.232 s。与 anchor 对比：8×4×4→10×4×4 voxel RMSE 0.034903 mm / 1.745%；6×4×4→10×4×4 voxel RMSE 0.091495 mm / 4.575%。未达到 <1% anchor 标准。 | 	hick_bar/result/stage_minus1_abaqus/stage_minus1c_left_clamped_mesh/comparisons/case02_left_clamped_6x4x4_8x4x4_10x4x4_anchor.json |
| 2026-05-08 23:44:40 | 事实 | P0-3：case02 6×4×4 C3D8I + left_clamped 未完成，停在 step time 0.465；.msg 报告 excessive distortion at 318 integration points、10 cutbacks、52 negative eigenvalue warnings。当前 C3D8I 不适合作为该强弯曲热驱动 case 的生产元素。 | 	hick_bar/result/stage_minus1_abaqus/stage_minus1c_left_clamped_mesh/case02_bend_top0_bot90_6x4x4_C3D8I/stage_m1c_case02_6x4x4_C3D8I.msg |
| 2026-05-09 00:09:06 | 事实 | P0-4：边界敏感性完成。left_face_rigid_coupled 与 left_clamped 几乎一致：voxel RMSE 4.43e-11 mm、tip tangent 差 0°；left_clamped_center_core 与 left_clamped 差异极大：voxel RMSE 4.081 mm / 204%，tip error 5.492 mm、tip tangent 差 8.111°。当前研究若定义为端面夹持，left_clamped 合理；局部固支是不同物理问题。 | 	hick_bar/result/stage_minus1_abaqus/stage_minus1c_left_clamped_mesh/comparisons/case02_boundary_sensitivity_6x4x4.json |
| 2026-05-09 | 事实 | P0-5：`label_schema_v1.md` 已冻结，明确 centerline、tip tangent、Bishop frame、material frame、pure twist、异常值和脚本 SHA256 版本绑定。 | 3D_LCE_MAGNET_obsidian/11_ML逆向设计/01_数据规范/label_schema_v1.md |
| 2026-05-09 | 事实 | P0-6：case02/03/04 标签结构审计完成。所有已完成 case 的 final frame 均有 30 sections、30 valid twist、tangent norm 约为 1。case04 twist label 在 6×4×4 与 8×4×4 下分别为 223.931° 与 223.916°，说明 twist 提取口径稳定。case02/03 的 centerline x 非单调来自强弯曲回折，需按 ix 序列解释，不应作为标签错误。 | thick_bar/result/stage_minus1_abaqus/stage_minus1c_left_clamped_mesh/comparisons/stage0a_p0_label_audit.json |
