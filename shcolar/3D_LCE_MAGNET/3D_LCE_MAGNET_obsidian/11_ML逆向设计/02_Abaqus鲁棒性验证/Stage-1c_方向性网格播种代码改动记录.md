# Stage -1c 方向性网格播种代码改动记录

## 改动结论

为测试 Xu-style anisotropic mesh，已在 Abaqus 原始 runner 中加入可选方向播种参数 `x_seed/y_seed/z_seed`。默认行为不变；只有 runtime `mesh_params` 中出现这些字段时才启用方向性边播种。

## 改动文件

`D:\Academy\shcolar\3D_LCE_MAGNET\FEM\bend_2material\LCE_3D_Plate_Simulation_3point_middle_contact_2020.py`

## 备份文件

`D:\Academy\shcolar\3D_LCE_MAGNET\thick_bar\result\stage_minus1_abaqus\stage_minus1c_mesh_convergence\LCE_3D_Plate_Simulation_3point_middle_contact_2020_before_directional_seed_20260508.py`

## 物理/数值理由

当前厚条输出是 centerline/twist，误差对长度方向曲率累积敏感。Xu 代码中长度方向网格比设计 voxel 细很多，因此需要测试 `6×3×3`、`8×3×3` 这类 x 方向加密网格，而不是只测试均匀 `4×4×4`。

## 兼容性约束

- 旧配置只含 `global_seed/thickness_seed/z_divisions_per_voxel` 时，仍走旧逻辑。
- 新配置含 `x_seed/y_seed/z_seed` 时，先全局 seed，再按边方向覆盖 X/Y/Z seed。
- 由于旧逻辑仍会执行 Z-direction seeding，新实验必须令 `thickness_seed == z_seed`。

## 需验证

1. `.inp` 中节点数和单元数是否接近目标分辨率。
2. `3×3×3` 旧配置是否不退化。
3. `6×3×3` 和 `8×3×3` 是否能稳定收敛。
