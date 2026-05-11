# Inverse Design 阶段计划

## 阶段目标

基于训练好的 forward surrogate，对目标 centerline、tip pose 和 twist 进行材料分布逆向设计，并用 Abaqus 对候选设计进行复核排序。

## 前置条件

D1 或 D2/D3 forward model 达到可用精度，且 surrogate 的验证误差和 OOD 表现已记录。

## 推荐流程

1. 定义目标库：U-shape、S-shape、指定 tip angle、指定 twist、混合目标。
2. 使用 surrogate 快速评估候选设计。
3. 采用 GA、MAP-Elites 或 Bayesian optimization 进行搜索。
4. 每个目标保留 top candidates。
5. 用 Abaqus 对 top candidates 做 re-ranking。
6. 将 Abaqus 复核失败样本加入下一轮 active learning。

## 搜索策略

| 方法 | 作用 |
|---|---|
| GA | 第一版稳健搜索 baseline |
| MAP-Elites | 构建 tip angle/twist 可达设计地图 |
| Bayesian optimization | 在低维 latent space 中提高搜索效率 |
| local mutation | 对 top designs 做局部细化 |

## 验收标准

| 指标 | 标准 |
|---|---|
| surrogate top candidates | Abaqus 复核后仍有可用设计 |
| tip position error | 按目标尺度定义，D1 后再冻结 |
| tip orientation error | 按 Stage 0a 可控范围定义 |
| twist error | 仅在 Stage 0a 证明 twist 可控后作为主指标 |
| re-ranking | 每个目标至少复核 top 5-10 个 Abaqus case |

## 输出

| 文件 | 内容 |
|---|---|
| inverse design 结果表 | 目标、候选、surrogate 预测、Abaqus 复核 |
| 失败分析 | surrogate 排序错误、不可达目标、Abaqus 不收敛 |
| 论文图 | 目标形状、预测形状、Abaqus 复核形状、设计材料分布 |
