> [!warning] 当前文件状态：历史记录，存在编码损坏或已被新版计划取代
> 
> 本文件不作为当前执行依据。当前清晰版计划见 项目总路线图.md、当前状态与下一步.md 和 阶段决策门与验收标准.md。
# Stage -1 规格：Abaqus 厚条模型鲁棒性验证

## 1. 结论

Stage -1 的目的不是开始大规模生成数据，而是先证明厚条 Abaqus 模型、网格、单元、边界条件、收敛设置和标签提取流程可信。材料参数可以从板模型继承，但本构模型（constitutive model）和建模设置必须重新验证。Stage -1 与 Stage 0a 合并使用同一批 demo：前 5-10 个用于建模验证，通过后再补 20-25 个用于姿态可控性判断。

## 2. 输入

| 类别 | 内容 |
|---|---|
| 几何 | 30×3×3 voxel 厚条，voxel size = 2 mm，总尺寸 60×6×6 mm |
| 材料 | 沿用板模型的 LCE 与 passive 参数作为初始基准 |
| 温度 | 25→80°C，ΔT=55°C |
| 单元 | 优先 C3D8H，抽样对比 C3D8I / C3D8R |
| void | 第一版删除单元，不用 soft material 替代 |
| 边界 | 固定端全约束，其他端自由 |
| 输出 | centerline、material frame、Bishop frame、twist、tip position、tip tangent、收敛日志 |

## 3. Stage -1a：板模型 smoke test

| 动作 | 目的 | 通过标准 |
|---|---|---|
| 重跑 1-2 个已验证板 case | 确认 Abaqus 环境、参数文件、脚本没有退化 | 关键位移或形状指标与历史结果一致，误差不超过历史容差 |
| 检查材料参数来源 | 确认厚条初始参数继承依据 | 参数、单位、坐标系、温度范围记录完整 |

说明：这里不重新做完整板 benchmark。只有在板模型不是自己亲手验证过，或历史记录缺失时，才需要完整复现。

## 4. Stage -1b：canonical 厚条 demo

先跑 5-10 个 canonical demo，用于验证厚条建模设置。

| Case | 作用 |
|---|---|
| 全 LCE 0° | 验证轴向收缩与基本弯曲方向 |
| 全 LCE 90° | 验证横向 director 行为 |
| 全 LCE 45° | 最敏感 off-axis case，必须包含 |
| 上下分层 0°/90° | 验证 bending 能力 |
| 45°/135° 手性分布 | 验证 twist 倾向 |
| passive-rich | 验证近不可压缩材料与 C3D8H 稳定性 |
| void-rich | 验证删除单元后的连通性和收敛 |
| 极端 checkerboard | 主动触发失稳或收敛问题 |

通过标准：

| 指标 | 标准 |
|---|---|
| 收敛率 | ≥90% |
| 全 LCE 45° | 必须稳定收敛；失败时优先调整本构或增量步 |
| 位移量级 | 与材料热应变量级一致，无明显非物理跳变 |
| 输出提取 | centerline、material frame、Bishop frame、twist 可稳定提取 |
| 日志 | 每个 case 保存 job 时间、增量步、迭代信息、失败原因 |

## 5. Stage -1c：网格与单元收敛

用 3-5 个代表性 case 做网格和单元收敛，不对所有 demo 都做。

| 对比项 | 目的 | 通过标准 |
|---|---|---|
| 1×1×1 vs 2×2×2 | 判断粗网格是否可用 | 只作为参考，不作为最终生产标准 |
| 2×2×2 vs 3×3×3 | 决定生产网格 | centerline、tip pose、twist 差异 <3-5% |
| C3D8H vs C3D8I/R | 判断混合单元必要性 | C3D8H 稳定且结果合理则优先 C3D8H |

生产建议：默认目标是 2×2×2 sub-elements per voxel。3×3×3 只作为收敛参考，不作为 3000+ case 的默认数据生成设置。

## 6. 本构模型检查

材料参数继承不等于本构模型继承。板模型若使用 linear orthotropic elasticity + thermal strain，厚条仍需重新确认它在 ΔT=55°C、大弯曲、NLGEOM=ON 下是否足够。

需验证项：

| 项目 | 判断 |
|---|---|
| LCE Poisson ratio | 当前 LCE 是否近不可压缩需确认；无确切信息时不得假设 |
| passive nu=0.495 | 近不可压缩，C3D8H 基本是必选 |
| linear vs hyperelastic | 若 canonical demo 出现非物理应变或大偏差，需评估 Ogden / Mooney-Rivlin + thermal expansion |
| 增量步 | 10-20 increment 是初始值；极端 case 不收敛时使用更细增量、STATIC STABILIZE，必要时考虑 Riks |

## 7. Twist 定义

Stage -1 必须冻结 twist label 定义。

| Frame | 含义 |
|---|---|
| Bishop frame | 几何参考框架，由 centerline 的 parallel transport 得到 |
| Material frame | 截面真实旋转框架，由截面角点或材料点拟合得到 |
| twist | material frame 相对 Bishop frame 绕 tangent 的旋转角 |

数据集中保存 twist 标量，训练时可转为 sin/cos 表示。twist unwrap 规则必须在 Stage -1b 的提取脚本中固定。

## 8. Stage -1 与 Stage 0a 合并流程

| 阶段 | 内容 | 时间估计 |
|---|---|---|
| Stage -1a | 板模型 smoke test | 0.5-1 天 |
| Stage -1b | 5-10 个 canonical 厚条 demo | 1-2 周 |
| Stage -1c | 3-5 个 case 的网格/单元收敛 | 3-7 天 |
| Stage 0a | 补 20-25 个 demo，形成 30 个姿态可控性样本 | 1-2 周 |

现实预算：Stage -1 到 Stage 0a 完成约 3-4 周。Abaqus 大变形热驱动问题存在收敛调试成本，不应压缩到 1 周。

## 9. Go / No-Go 标准

| 结果 | 决策 |
|---|---|
| Stage -1a 不通过 | 修复环境、参数路径或脚本，不进入厚条 |
| Stage -1b 收敛率 <90% | 调整本构、增量步、稳定化或网格，不进入 Stage 0a |
| 2×2×2 与 3×3×3 差异 <3-5% | 生产数据使用 2×2×2 |
| tip angle range ≥20° 且 twist variation ≥5° | 进入 pose-aware 逆向设计主线 |
| tip 可控但 twist <5° | 降级为 centerline + tip orientation 主线 |
| tip 也不可控 | 停止厚条方案，重新考虑几何或回到板结构 |

## 10. 输出文件

| 文件 | 位置 |
|---|---|
| Stage -1 运行日志 | `11_ML逆向设计/02_Abaqus鲁棒性验证/` |
| canonical demo 结果 | `11_ML逆向设计/03_Stage0可控性验证/` |
| 网格收敛表 | `11_ML逆向设计/02_Abaqus鲁棒性验证/网格收敛/` |
| 标签提取定义 | `11_ML逆向设计/01_数据规范/centerline_twist_label_spec.md` |

## 11. 下一步

先冻结 Stage -1a/b/c 的脚本输入、输出、通过标准，再开始跑 Abaqus。不要边跑边改标签定义或网格标准。

