# label_schema_v1：厚条 centerline / tip tangent / twist 标签冻结版

## 状态

本文件从 2026-05-09 起作为 Stage 0a 的标签定义冻结版。后续 Stage 0a、D0、D1 数据只要使用本协议，必须在 metadata 中写入：

`label_schema_version = label_schema_v1`

本协议绑定当前 voxel-center CSV 后处理方式，不直接从 ODB 节点场提取标签。后续若改为 ODB 原生节点/截面提取，必须升级为 `label_schema_v2`，不能覆盖 v1。

## 适用范围

| 项目 | 定义 |
|---|---|
| 几何 | `30×3×3` voxel thick bar |
| 坐标系 | Abaqus 全局坐标系 |
| 长度单位 | mm |
| 角度单位 | rad 存储，报告可转为 degree |
| 温度单位 | °C |
| 长度索引 | `ix = 0..29`，沿厚条长度方向 |
| 截面索引 | 同一 `ix` 下所有非 void voxel center 共同定义一个截面 |
| 输入源 | `*_voxel_centers.csv` |

## 版本绑定

| 文件 | SHA256 |
|---|---|
| `thick_bar/scripts/extract_centerline_twist_labels.py` | `A2857C7725C603648ECAFE41522FE6780AF636658C89C947C0283A4B6DBD26A8` |
| `thick_bar/scripts/run_anisotropic_mesh_convergence.py` | `7FDFB6E131E1DA6B00D54811910B98DC4AF8431D7EE8326D2EC531AC4A69C9D8` |
| `thick_bar/scripts/run_stage0a_batch.py` | `8A9423E2E4E064C2E17A0C43D45726B837A540616C84DE56AA7D72E5EA970268` |
| `FEM/bend_2material/benchmark_from_original.py` | `19CC8C221466B3865CF5571B6D1808B1DE32BC2220B56DF669CC5522F7FC1DE8` |
| `FEM/bend_2material/LCE_3D_Plate_Simulation_3point_middle_contact_2020.py` | `DAB7F7ECA329160B640290D35613DF7202DFA987AF015EC02651A709C0C5E454` |

## 输入 CSV 字段要求

`*_voxel_centers.csv` 必须包含以下字段：

| 字段 | 含义 |
|---|---|
| `frame_id` | Abaqus 输出帧编号 |
| `temperature` | 当前帧温度 |
| `ix, iy, iz` | voxel 索引 |
| `material_type` | 材料编号 |
| `x0, y0, z0` | voxel center 初始坐标 |
| `x_final, y_final, z_final` | 当前帧 voxel center 变形后坐标 |

## 输出文件

标签提取脚本为每个 case 输出三个文件：

| 文件 | 用途 |
|---|---|
| `<case>_centerline.csv` | centerline 和 tangent |
| `<case>_twist.csv` | raw twist、unwrapped twist、sin/cos 和 valid 标记 |
| `<case>_label_summary.json` | 每个 frame 的 section 数、有效 twist 数和 twist range |

## centerline 定义

对每个 `frame_id` 和每个 `ix`：

`centerline[ix] = mean([x_final, y_final, z_final] for all voxel centers with this ix)`

说明：

- 当前 v1 使用 voxel center 平均值，不做质量加权。
- void voxel 不应出现在 voxel-center CSV 中；若出现，需要在数据生成脚本中确认是否应剔除。
- 该定义是参考构型截面在当前构型中的平均映射，适合 Stage 0a 做姿态可控性判断。

## tangent 定义

对每个 `ix`：

| 位置 | 差分公式 |
|---|---|
| `ix=0` | `centerline[1] - centerline[0]` |
| `ix=29` | `centerline[29] - centerline[28]` |
| 中间截面 | `centerline[ix+1] - centerline[ix-1]` |

每个 tangent 输出前做单位化。输出字段：

`tx, ty, tz`

## Bishop frame 定义

Bishop frame 是由 centerline tangent 通过平行移动构造的几何 frame，输出时不单独保存矩阵，但参与 twist 计算。

构造规则：

1. 第一个截面的 tangent 记为 `t0`。
2. 初始 normal 从全局 `y` 方向投影到垂直于 `t0` 的平面。
3. 若全局 `y` 与 `t0` 近似平行，则改用全局 `z`。
4. 后续截面使用最小旋转把上一截面 tangent 映射到当前 tangent，并同步旋转 normal 和 binormal。

## material frame 定义

对每个截面 `ix`：

1. 取该截面所有 voxel center 的初始点云 `p0` 和当前点云 `p1`。
2. 分别减去各自均值。
3. 使用 Kabsch rotation 拟合从 `p0` 到 `p1` 的截面旋转矩阵。
4. 若截面点数少于 3 或点云退化，则该截面 twist 标记为 invalid。

## pure twist 定义

v1 的 twist 是 material frame 相对 Bishop frame 绕 centerline tangent 的有符号角，不直接把 material frame 的总旋转当作 twist。

计算方式：

1. 取 Bishop frame 的 normal。
2. 取 material frame 的 normal。
3. 两个 normal 都投影到垂直于 tangent 的平面。
4. 用 `atan2(dot(tangent, cross(bishop_normal, material_normal)), dot(bishop_normal, material_normal))` 得到 raw twist。
5. 沿 `ix` 对 raw twist 做 unwrap，得到 `twist_unwrapped_rad`。

输出字段：

| 字段 | 含义 |
|---|---|
| `twist_raw_rad` | 未 unwrap 的截面相对 twist |
| `twist_unwrapped_rad` | 沿长度方向 unwrap 后的 twist |
| `twist_sin` | `sin(twist_unwrapped_rad)` |
| `twist_cos` | `cos(twist_unwrapped_rad)` |
| `valid` | 1 表示该截面 twist 有效 |

## tip 标签

tip 相关量不重复存储，全部由 centerline 派生：

| 标签 | 派生方式 |
|---|---|
| `tip_position` | `centerline[ix=29]` |
| `tip_tangent` | `tangent[ix=29]` |
| `tip_angle` | `acos(dot(tip_tangent, [1,0,0]))`，报告时转 degree |

## Stage 0a 噪声与复核规则

Stage 0a 中的 twist variation 不能只用绝对 5° 判断，必须同时参考网格标签噪声：

`twist_signal >= max(5 deg, 3 × twist_label_noise)`

其中 `twist_label_noise` 优先由 `6×4×4` 与 `8×4×4` 或 anchor 网格的同 case label 差异估计。

## 异常值处理

| 情况 | 处理 |
|---|---|
| Abaqus 未完成目标温度 | 记录失败，不进入主训练标签 |
| label CSV 缺少 frame | 标记为 `label_missing` |
| 有效 section 数不是 30 | 标记为 `section_count_error` |
| tangent norm 偏离 1 | 标记为 `tangent_invalid` |
| twist valid 数低于 section 数 | 标记为 `twist_partial_invalid` |
| angle unwrap 跳变异常 | 保留 raw 与 unwrapped，阶段总结中单独列出 |

## 已知限制

| 限制 | 影响 |
|---|---|
| v1 从 voxel center CSV 提取，不直接使用 ODB 节点场 | 标签精度受 voxel-center 提取精度限制 |
| centerline 是截面 voxel center 均值 | 对严重截面翘曲和局部 void 敏感 |
| material frame 用 Kabsch 拟合截面点云 | void-rich 截面可能退化 |
| Bishop frame 初始 normal 依赖全局方向 | 对接近全局 y 平行的初始 tangent 需留意 |

## 当前结论

`label_schema_v1` 可以用于 Stage 0a 前置审计和 30 个 demo 的第一版标签提取。它足以支持 centerline、tip tangent 和 material-frame-relative-to-Bishop-frame twist 的可控性判断，但不应被表述为最终论文级标签协议。最终论文数据集生成前，需要用 D0 阶段结果复核是否升级到 `label_schema_v2`。
