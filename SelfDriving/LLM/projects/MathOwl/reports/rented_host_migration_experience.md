# Rented Host Migration Experience

## Goal

在不启动正式 `SFT` 的前提下，把“租机主机环境迁移 + 训练资产到位 + 发车前 preflight”这件事先拆干净，确保主机一到就能执行，而不是再回头补基础设施。

## Current situation

- 正式路线已经冻结：
  - `Qwen2.5-7B-Instruct`
  - `QLoRA`
  - `2xA100 80GB` 主机上的 `单卡 A100` 首发
- 但当前远程主机还没租到。
- 所以这一步真正能做的，不是“伪装成已经完成远端 preflight”，而是把 host-independent 的迁移材料先准备好。

## Tried or considered migration approaches

### 方案 1：继续在本机搜索远端登录入口

- 结果：
  - 没找到与本项目对应的可用租机主机入口
  - `.ssh` 里只有 `github.com` 的 `known_hosts`
- 判断：
  - 这条路在“主机还没租”的前提下已经没有继续搜的价值
- 结论：
  - 这是低收益路径，不再继续

### 方案 2：等主机到了再想迁移

- 表面上看最省事
- 实际风险：
  - 一旦主机到位，付费时钟已经开始
  - 那时再补环境、路径、资产清单，会把廉价的本地思考工作挪到昂贵的远端时段
- 结论：
  - 这是伪省事，不采用

### 方案 3：远端重新联网下载模型

- 表面上看：
  - 省掉本地复制
- 实际问题：
  - 本地已经走过一次完整下载链路排障
  - 还专门处理过 HF stalled、ModelScope 补齐、残留 `.incomplete/.lock`
  - 再到远端重下，相当于重新把不确定性带回租机阶段
- 结论：
  - 这是伪 blocker，不采用

### 方案 4：把本地整个 conda 环境直接迁到租机主机

- 表面上看：
  - 最接近“把本地可运行状态原样搬过去”
- 实际问题：
  - 本地当前是 Windows 环境
  - 租机主机大概率是 Linux
  - 直接迁整个 conda env 并不是稳方案
- 结论：
  - 这不是优雅迁移路径
  - 采用“版本冻结 + 远端重建环境”更稳

## Real blocker vs pseudo blocker

### 真 blocker

- 远端主机当前还没租到
- 所以今天不能做真的 host-side preflight

### 伪 blocker

- “没有远端主机就什么都不能做”
  - 错
  - 迁移清单、资产清单、命令模板、经验复盘都可以先完成
- “远端肯定要重新下模型”
  - 错
  - 已验证本地资产优先复制
- “必须把整个本地环境原样打包过去”
  - 错
  - 只需要冻结 Python 版本、关键包版本和训练资产

## Final adopted migration strategy

### 核心原则

1. 环境在远端重建，但版本由本地已验证状态冻结。
2. 训练资产优先复制本地已验证版本，不优先重新联网下载。
3. 正式命令继续保持：
   - `单卡 A100`
   - 非 distributed `QLoRA`
4. 恢复命令保留：
   - `--resume-from-checkpoint`
5. 主机未到位前，先把一切 host-independent 材料准备完。

### 当前已经冻结的迁移包

- 本地环境版本快照
- 模型目录与数据资产清单
- 关键模型/数据/脚本的 SHA256 manifest
- 迁移体量估算
- 远端路径映射模板
- `scp` 复制模板
- 远端 preflight 命令模板
- 首发命令模板
- resume 命令模板

## Reusable steps once the rented host exists

1. 分配主机并拿到 SSH 登录入口。
2. 在远端创建工作根目录。
3. 重建 Python / conda 环境。
4. 安装与本地冻结版本一致的关键 Python 包。
5. 用复制方式把本地模型和 `train/dev/test` 数据送到远端。
6. 按本地 SHA256 manifest 校验远端拷贝完整性。
7. 检查远端：
   - CUDA 可见性
   - 包导入
   - 磁盘空间
   - 输出目录可写
   - 首发输出目录为空
8. 对齐首发命令与 resume 命令。
9. 只有 preflight 全部通过后，才允许正式启动 `SFT`。

## Engineering lessons for interview recap

1. **主机还没租到** 是真的 blocker，但它只阻塞 host-side 验证，不阻塞本地准备工作。
2. **不要把已验证资产重新变回不确定资产**。
   - 模型和数据已经在本地闭环，就应该优先复制，而不是远端重下。
3. **环境迁移不等于环境克隆**。
   - 尤其是 Windows 到 Linux，最稳的是“版本冻结 + 远端重建”。
4. **付费节点只做必须依赖付费节点的事情**。
   - schema、日志、命令口径、恢复策略都应该先在本地收口。
5. **preflight 不是一句话，是一套资产包**。
   - 没有 host 的时候先把资产包做完，host 一到就能直接执行。
6. **复制完成不等于迁移完成**。
   - 真正稳的迁移要把“文件到了”提升为“文件内容经 checksum 验证无误”。

## Current conclusion

- 今天还不能声称“租机主机 preflight 已完成”。
- 但可以明确声称：
  - 本地迁移准备已经完成到可执行程度
  - 一旦主机到位，下一步不需要再回头讨论下载、模型路径、数据路径、命令口径和恢复策略

## Single blocker

- 当前唯一 blocker：
  - 远端 `2xA100 80GB` 主机尚未分配
