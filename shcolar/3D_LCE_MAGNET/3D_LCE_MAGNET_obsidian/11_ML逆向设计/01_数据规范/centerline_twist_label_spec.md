# Centerline 与 Twist 标签定义规格

## 1. 结论

ML 数据集不直接使用 Abaqus 节点位移作为主标签。主标签应从 voxel-center 或截面节点中提取为：

```text
centerline + tip tangent + material frame + Bishop frame + twist
```

其中 twist 必须定义为 material frame 相对 Bishop frame 绕 centerline tangent 的旋转角，而不是直接使用自由端左右点连线的投影角。旧 `analyze_pilot_cases.py` 的 twist 只能作为快速诊断指标，不能作为最终 ML label。

## 2. 坐标与索引

| 项目 | 定义 |
|---|---|
| 设计数组 | `design[ix, iy, iz]` |
| 几何 | 30×3×3 voxel |
| voxel size | 2 mm |
| 截面编号 | `ix = 0..29` |
| 截面 voxel | 同一 `ix` 下所有非 void voxel |
| 温度快照 | Abaqus frame 对应的 30, 40, 50, 60, 70, 80°C 或现有 time point |

## 3. Centerline

每个截面 `ix` 的中线点定义为该截面所有有效 voxel center 的平均位置：

```text
r_i = mean(x_final, y_final, z_final) over non-void voxels at ix
```

对于包含 void 的截面：

| 情况 | 规则 |
|---|---|
| 截面至少 1 个非 void voxel | 只对非 void voxel 求平均 |
| 截面全 void | 该设计视为无效，不能进入训练集 |

## 4. Tangent

内部点：

```text
t_i = normalize(r_{i+1} - r_{i-1})
```

端点：

```text
t_0 = normalize(r_1 - r_0)
t_{N-1} = normalize(r_{N-1} - r_{N-2})
```

## 5. Material frame

Material frame 表示截面真实旋转。第一版用 Kabsch algorithm 从初始截面点集拟合到变形后截面点集。

输入点集：

```text
P_i = 初始截面 voxel center 坐标，先减去初始截面中心
Q_i = 变形后截面 voxel center 坐标，先减去变形后截面中心
```

求旋转矩阵：

```text
R_material_i = argmin_R || R P_i - Q_i ||
```

约束：

| 情况 | 规则 |
|---|---|
| 有效点数 ≥3 且不共线 | 使用 Kabsch |
| 有效点数不足或退化 | 标记 frame invalid，该设计或该截面不用于 twist 训练 |

## 6. Bishop frame

Bishop frame 是沿 centerline 平行输运（parallel transport）的几何参考框架，用于剔除 centerline 弯曲带来的自然旋转。

初始截面：

```text
e1_0 = t_0
e2_0 = 初始全局 y 方向投影到 t_0 的法平面后归一化
e3_0 = e1_0 × e2_0
```

后续截面：

```text
用最小旋转将 t_{i-1} 对齐到 t_i，并将上一截面的 normal/binormal 平行输运到当前截面。
```

## 7. Twist

定义：

```text
twist_i = signed angle around t_i from Bishop normal to material-frame normal
```

输出：

| 标签 | shape | 说明 |
|---|---|---|
| `centerline` | `(T, 30, 3)` | 物理单位 mm 或归一化坐标 |
| `tip_tangent` | `(T, 3)` | 从 centerline 派生 |
| `twist` | `(T, 30)` | 弧度，保存前需 unwrap |
| `twist_sin_cos` | `(T, 30, 2)` | 训练推荐形式 |

## 8. unwrap 规则

同一温度下沿长度方向 unwrap：

```text
twist_unwrapped = unwrap(twist_raw over ix)
```

不同温度之间不强制 unwrap；训练使用 `sin(theta), cos(theta)` 可避免跨周期不连续。

## 9. 需要验证的单元测试

| 测试 | 通过标准 |
|---|---|
| 刚体平移 | centerline 平移，twist 不变 |
| 刚体绕 x 轴旋转 | twist 等于输入旋转角 |
| 纯 centerline 弯曲，无截面自转 | material frame 与 Bishop frame 差异接近 0 |
| 全 LCE 0° 均匀收缩 | twist 接近 0 |
| `pilot_case04_twist_45_135` | twist 明显大于数值噪声 |

## 10. 当前状态

| 项目 | 状态 |
|---|---|
| voxel-center CSV | 已可提取 |
| centerline | 可用现有 CSV 计算 |
| material frame | 待实现 |
| Bishop frame | 待实现 |
| final twist label | 待实现 |

