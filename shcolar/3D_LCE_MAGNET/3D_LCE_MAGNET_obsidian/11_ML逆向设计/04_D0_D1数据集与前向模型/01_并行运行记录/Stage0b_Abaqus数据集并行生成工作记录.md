# Stage0b Abaqus 数据集并行生成工作记录

## 记录范围

事实：本页记录 Stage 0b Abaqus 数据集生成相关工作，包括远程服务器连接、环境检查、并行容量压测、正式队列脚本、生产样本运行、review 样本运行和最终汇总。

事实：原始 Abaqus 输出、`.odb`、大体量 CSV、日志目录和缓存不放入 Obsidian；它们应保留在 `thick_bar/result/` 对应目录。

## 当前状态

事实：用户已明确实际 Abaqus 压测与批量运行将在远程服务器上执行，需先完成 Tailscale 与 SSH 连接。

事实：截至 2026-05-10，服务器 Tailscale IP、SSH 用户名、认证方式尚未提供，Codex 尚未完成远程连接测试。

需验证：远程服务器上的项目路径是否为 `D:\Academy\shcolar\3D_LCE_MAGNET`，Abaqus 路径是否为 `D:\program\ABAQUS2022\commands\abaqus.bat`。

## 远程连接配置要点

事实：Tailscale 用于建立 Tailnet 内网连接；SSH 用于远程执行命令和启动 Abaqus 压测。

推断：服务器可能是 Windows，因为项目路径和 Abaqus 路径均为 Windows 盘符格式。

需验证：服务器操作系统、OpenSSH Server 状态、防火墙规则、Tailscale 是否登录到同一个 Tailnet。

### 给远端 Codex 的配置说明

事实：Tailscale SSH 的服务端组件只支持 Linux 和部分 macOS CLI 设备；Windows 服务器应使用 OpenSSH Server + Tailscale 内网地址进行普通 SSH 连接。

远端 Codex 需要在 Abaqus 服务器上完成：

1. 确认操作系统、管理员权限、Tailscale 登录状态。
2. 若服务器是 Windows，安装并启动 OpenSSH Server。
3. 配置防火墙，只允许 `100.64.0.0/10` 的 Tailscale 地址访问 SSH 端口。
4. 配置 SSH 密钥或临时密码认证。
5. 输出 Tailscale IP、SSH 用户名、项目路径、Abaqus 路径和基础环境检查结果。

Windows PowerShell 管理员命令：

```powershell
Get-WindowsCapability -Online | Where-Object Name -like 'OpenSSH.Server*'
Add-WindowsCapability -Online -Name OpenSSH.Server~~~~0.0.1.0
Start-Service sshd
Set-Service -Name sshd -StartupType Automatic
Get-Service sshd

tailscale status
tailscale ip -4

New-NetFirewallRule `
  -Name "OpenSSH-Server-In-Tailscale" `
  -DisplayName "OpenSSH Server (Tailscale only)" `
  -Direction Inbound `
  -Action Allow `
  -Protocol TCP `
  -LocalPort 22 `
  -RemoteAddress 100.64.0.0/10
```

环境核验命令：

```powershell
where python
python --version
where abaqus
Test-Path D:\program\ABAQUS2022\commands\abaqus.bat
D:\program\ABAQUS2022\commands\abaqus.bat information=system
Get-CimInstance Win32_ComputerSystem | Select-Object NumberOfLogicalProcessors,TotalPhysicalMemory
Get-CimInstance Win32_Processor | Select-Object NumberOfCores,NumberOfLogicalProcessors,Name
```

## 待执行检查

```powershell
where python
python --version
where abaqus
D:\program\ABAQUS2022\commands\abaqus.bat information=system
```

需记录：Python 路径、Abaqus 路径、Abaqus 是否可启动、license checkout 是否正常、CPU 核心数、线程数、内存。

## 并行容量压测计划

事实：并行压测脚本为 `thick_bar/scripts/test_abaqus_parallel_capacity.py`。

事实：并行压测输出目录必须为 `thick_bar/result/parallel_capacity_test/`，不能污染正式 Stage 0b 输出目录。

```powershell
python thick_bar\scripts\test_abaqus_parallel_capacity.py --workers 1,2,4 --dry-run
python thick_bar\scripts\test_abaqus_parallel_capacity.py --workers 1,2 --timeout 14400
python thick_bar\scripts\test_abaqus_parallel_capacity.py --workers 4 --timeout 14400
python thick_bar\scripts\test_abaqus_parallel_capacity.py --workers 8 --timeout 14400
python thick_bar\scripts\test_abaqus_parallel_capacity.py --workers 16 --timeout 14400
```

停止规则：任一 workers 失败、吞吐量提升低于 10%、内存接近上限或 license checkout 失败时，停止继续增加并发数。

## 压测结果表

| 日期 | 机器 | workers | 测试 case 数 | 成功数 | 成功率 | 总耗时 | 吞吐量 | 失败原因 |
|---|---|---:|---:|---:|---:|---:|---:|---|
| 2026-05-10 | 待连接 | 待测 | 待测 | 待测 | 待测 | 待测 | 待测 | 待测 |

## 推荐 workers

| 场景 | 推荐 workers | 依据 |
|---|---:|---|
| Stage 0b 剩余生产样本 | 待测 | 需完成远程压测后填写 |
| Stage 0b `8×4×4` review 样本 | 待测 | review mesh 更重，预计比 production 少一档；需验证 |
| D1 500 样本 | 待测 | 需完成远程压测后填写 |
| D2 1500 样本 | 待测 | 需完成远程压测后填写 |

## 工作日志

- 2026-05-10：创建本数据集工作记录。事实：尚未连接远程服务器，尚未执行 Abaqus 压测。
- 2026-05-10：远端 Codex 完成非管理员 PowerShell 初检。事实：Tailscale 正常，IPv4 为 `100.99.233.6`，MagicDNS 为 `desktop-2cje969-1.taile23136.ts.net.`；当前 PowerShell 不是管理员，OpenSSH Server 未安装，22 端口未监听，防火墙规则未创建，SSH 公钥未放置。
- 2026-05-10：远端环境偏差。事实：`D:\Academy\shcolar\3D_LCE_MAGNET` 不存在；用户指定 Abaqus 2022 路径 `D:\program\ABAQUS2022\commands\abaqus.bat` 不存在；实际 `where abaqus` 返回 `C:\ABAQU2020\commands\abaqus.bat` 和 `C:\SIMULIA\Commands\abaqus.bat`。
- 2026-05-10：远端资源。事实：CPU 为 AMD Ryzen 9 7950X，16 核、32 线程，内存 127.1 GB；Python 路径包含 `C:\py\python\python.exe`，版本为 Python 3.7.9。
- 2026-05-10：需验证：本地 Codex 仍不能 SSH 登录，因为远端 OpenSSH Server 尚未安装/运行，且未完成公钥认证配置。
- 2026-05-10：本地 Codex 已通过 SSH key 登录远端。事实：`ssh -i C:\Users\Administrator\.ssh\id_ed25519_abaqus qifei@100.99.233.6 "hostname && whoami && cd"` 成功，返回 `DESKTOP-2CJE969`、`desktop-2cje969\qifei`、`C:\Users\qifei`。
- 2026-05-10：远端 SSH 服务状态。事实：`sshd` 为 `Running, Automatic`；Tailscale 专用防火墙规则 `OpenSSH-Server-In-Tailscale` 启用，`RemoteAddress=100.64.0.0/255.192.0.0`。事实：另有 MSI 自动创建规则 `OpenSSH SSH Server Preview (sshd)` 启用且 `RemoteAddress=Any`，需在确认不影响连接后收紧或禁用。
- 2026-05-10：远端路径检查。事实：`D:\Academy\shcolar\3D_LCE_MAGNET` 为 `False`；远端 `Get-PSDrive` 只返回 `C:`，未见可用 `D:`。推断：原计划 D 盘路径不能直接用于该远端服务器，需改为 C 盘项目路径或先挂载/创建 D 盘。
- 2026-05-10：远端 Abaqus 路径。事实：`C:\SIMULIA\Commands\abaqus.bat` 与 `C:\ABAQU2020\commands\abaqus.bat` 存在；`D:\program\ABAQUS2022\commands\abaqus.bat` 不存在。推断：后续压测应基于远端实际 Abaqus 2021/2020 路径配置，不能继续假设 Abaqus 2022。
- 2026-05-10：本地 SSH 配置。事实：已在 `C:\Users\Administrator\.ssh\config` 添加 `Host abaqus-server`，指向 `100.99.233.6`，用户 `qifei`，私钥 `C:\Users\Administrator\.ssh\id_ed25519_abaqus`。
- 2026-05-10：远端 Abaqus 轻量启动验证。事实：`C:\SIMULIA\Commands\abaqus.bat information=system` 成功，Abaqus 2021，返回 `EXITCODE=0`；`C:\ABAQU2020\commands\abaqus.bat information=system` 成功，Abaqus 2020，返回 `EXITCODE=0`。事实：系统信息显示 32 CPU、Physical Memory 130154 MB、C 盘总 476623 MB、可用 289361 MB。
- 2026-05-10：创建复现教程。事实：已新增 `远程Windows_Abaqus服务器_Tailscale_SSH配置复现教程.md`，记录软件下载清单、安装路径、Tailscale、OpenSSH Server、防火墙、公钥、本机 SSH config、VS Code Remote-SSH、项目路径和 Abaqus 路径偏差。
- 2026-05-10：按复现教程完成只读复测。事实：Tailscale ping、SSH alias、key 登录、sshd 服务、22 端口、公钥文件、安装路径、Python、Abaqus 2021/2020 轻量启动均通过。事实：项目路径仍不存在；`OpenSSH SSH Server Preview (sshd)` 规则仍为 `RemoteAddress=Any`。
- 2026-05-10：完成远端最小项目同步。事实：远端无 D 盘，正式运行路径改为 `C:\Academy\shcolar\3D_LCE_MAGNET`；本地同步了 `thick_bar\scripts`、`thick_bar\data\stage0b_demo_cases`、`thick_bar\config`、`FEM\bend_2material`。事实：`run_anisotropic_mesh_convergence.py` 使用环境变量 `ABAQUS_BAT` 指向 `C:\SIMULIA\Commands\abaqus.bat`。
- 2026-05-10：完成并行压测。事实：`workers=16, job_cpus=2` 成功率 100%，吞吐量 `80.907 cases/hour`，为本次最高吞吐组合；`workers=8, job_cpus=4` 成功率 100%，吞吐量 `62.648 cases/hour`，低于 `16×2`。事实：进程采样确认 `workers=16` 时同时存在 16 个 `standard`、16 个 `ABQcaeK`、16 个 `ABQLauncher` 进程。
- 2026-05-10：正式 Stage 0b production 完成。事实：使用 `workers=16, job_cpus=2`，100 个 production attempted，99 completed，1 failed，收敛率 `99%`。失败样本为 `S0B-056 lhs_26_passive`，低并发重跑仍失败。
- 2026-05-10：正式 Stage 0b review 完成。事实：使用 `workers=8, job_cpus=2`，30 个 review 标记样本中 28 个完成 comparison，2 个失败；失败样本为 `S0B-003` 和 `S0B-061` 的 `8×4×4` review，低并发重跑仍失败。
- 2026-05-10：失败分类。事实：`S0B-056`、`S0B-003 8×4×4`、`S0B-061 8×4×4` 日志均为 Abaqus/Standard 未完成，`.msg` 主要 signature 为 compatibility errors、negative eigenvalues、`TOO MANY ATTEMPTS MADE FOR THIS INCREMENT`；非 license、非内存、非 timeout。
- 2026-05-10：本地同步。事实：远端大型 `.odb/.cae` 未同步到 Obsidian；本地只同步小型可核查文件到 `thick_bar\result\parallel_capacity_test\remote_20260510\`、`thick_bar\result\stage0b_demo_cases\summary\remote_20260510\` 和 `thick_bar\result\stage0b_demo_cases\_parallel_logs\remote_20260510\`。

## 2026-05-10 数据集生成结论

事实：Stage 0b 当前可用于数据集的 production 完成样本数为 `99/100`。失败样本 `S0B-056` 应从 D0/D1 训练样本池排除，并保留为 solver 风险样本。

事实：Stage 0b review 完成 comparison 的样本数为 `28/30`。已完成 review 的统计为：voxel RMSE / voxel size mean `1.087854%`、max `8.458829%`；tip position error mean `0.039578 mm`、max `0.313234 mm`；tip tangent angle error mean `0.073976°`、max `0.493699°`；twist section RMSE mean `0.032993°`、max `0.249270°`。

推断：完成的 review 结果支持当前 `6×4×4` production 标签用于 D0/D1 初始数据集；强弯曲边界样本在 `8×4×4` 仍有求解风险，应作为后续采样和论文表述中的限制项。

估计：D1 500 样本按 `workers=16, job_cpus=2` 约需 6.2 小时纯计算时间；D2 1500 样本约需 18.5 小时纯计算时间。该估计不含失败重跑和人工检查。

需验证：D1/D2 正式前需要复测长时间运行稳定性和磁盘空间；还需确认是否保留远端 `OpenSSH SSH Server Preview (sshd)` 的 Any 规则或收紧为 Tailscale-only。
