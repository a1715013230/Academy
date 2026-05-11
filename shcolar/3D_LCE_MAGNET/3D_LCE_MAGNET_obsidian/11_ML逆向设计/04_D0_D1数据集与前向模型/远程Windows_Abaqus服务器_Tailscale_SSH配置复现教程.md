# 远程 Windows Abaqus 服务器 Tailscale + SSH 配置复现教程

## 0. 用途

事实：本文记录本次将本机 Codex/VS Code 通过 Tailscale + SSH 连接远程 Windows Abaqus 服务器的配置过程。

事实：本文适用于 Windows 远端作为 Abaqus 计算机、本机作为控制端的场景。

需验证：换机器或重装后，Tailscale IP、Windows 用户名、SSH key 路径、Abaqus 路径、项目路径都可能变化，必须重新核验。

## 1. 本次已验证的机器信息

### 本机控制端

事实：

```text
hostname: PC-202601161546
whoami: pc-202601161546\administrator
Tailscale IPv4: 100.119.135.1
SSH 私钥: C:\Users\Administrator\.ssh\id_ed25519_abaqus
SSH 公钥: C:\Users\Administrator\.ssh\id_ed25519_abaqus.pub
```

本次写入远端的公钥：

```text
ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIBXR6fUCaGfUA8YSPWx57SxoymYFFPLvQJ3sr2LLiK0c codex-abaqus-remote-2026-05-10
```

### 远程 Abaqus 计算端

事实：

```text
hostname: DESKTOP-2CJE969
whoami: desktop-2cje969\qifei
Tailscale IPv4: 100.99.233.6
OS: Windows 10 Pro for Workstations, Build 19044
CPU: AMD Ryzen 9 7950X, 16 cores, 32 threads
Memory: 127.1 GB
```

事实：本机已成功执行：

```powershell
ssh abaqus-server "hostname && whoami && cd"
```

返回：

```text
DESKTOP-2CJE969
desktop-2cje969\qifei
C:\Users\qifei
```

## 2. 本次下载的软件

远程 Windows 电脑下载目录：

```text
C:\Users\qifei\Downloads\OpenSSH-Win64-v10.0.0.0.msi
C:\Users\qifei\Downloads\uuyc_4.23.0.exe
C:\Users\qifei\Downloads\FlClash-0.8.92-windows-amd64-setup.exe
C:\Users\qifei\Downloads\tailscale-setup-1.96.3.exe
C:\Users\qifei\Downloads\VSCodeUserSetup-x64-1.119.0.exe
```

事实：本次远程 SSH 配置实际必需的是：

```text
C:\Users\qifei\Downloads\tailscale-setup-1.96.3.exe
C:\Users\qifei\Downloads\OpenSSH-Win64-v10.0.0.0.msi
C:\Users\qifei\Downloads\VSCodeUserSetup-x64-1.119.0.exe
```

事实：`uuyc_4.23.0.exe` 和 `FlClash-0.8.92-windows-amd64-setup.exe` 是网络/代理辅助工具，不是 SSH 必需组件。

## 3. 实际安装路径

事实：

```text
Tailscale:
C:\Program Files\Tailscale\tailscale.exe

OpenSSH Server:
C:\Program Files\OpenSSH\sshd.exe

VS Code:
C:\Users\qifei\AppData\Local\Programs\Microsoft VS Code\Code.exe
C:\Users\qifei\AppData\Local\Programs\Microsoft VS Code\bin\code.cmd
```

事实：远端 Abaqus 实际路径：

```text
C:\SIMULIA\Commands\abaqus.bat        # Abaqus 2021
C:\ABAQU2020\commands\abaqus.bat      # Abaqus 2020
```

事实：原计划路径在本次远端不存在：

```text
D:\program\ABAQUS2022\commands\abaqus.bat
D:\Academy\shcolar\3D_LCE_MAGNET
```

## 4. 配置 Tailscale

远程 Windows 安装：

```powershell
C:\Users\qifei\Downloads\tailscale-setup-1.96.3.exe
```

安装后登录同一个 Tailnet，然后检查：

```powershell
tailscale status
tailscale ip -4
tailscale netcheck
```

本次远端结果：

```text
Tailscale IPv4: 100.99.233.6
hostname: DESKTOP-2CJE969
MagicDNS: desktop-2cje969-1.taile23136.ts.net.
```

本机连通性测试：

```powershell
tailscale ping 100.99.233.6
```

本次结果：

```text
pong from desktop-2cje969-1 (100.99.233.6)
```

## 5. 安装 OpenSSH Server

Windows 官方可选功能命令：

```powershell
Add-WindowsCapability -Online -Name OpenSSH.Server~~~~0.0.1.0
```

事实：本次该机器执行官方可选功能安装时报“拒绝访问”，因此改用 Win32-OpenSSH MSI。

管理员 PowerShell 执行：

```powershell
cd C:\Users\qifei\Downloads
msiexec.exe /i .\OpenSSH-Win64-v10.0.0.0.msi ADDLOCAL=Server /qn /norestart
```

说明：`/qn` 是静默安装，执行时没有弹窗属于正常现象。

安装后检查：

```powershell
Get-Service sshd
sc.exe qc sshd
netstat -ano | findstr ":22"
```

本次事实结果：

```text
sshd: Running
StartupType: Automatic
Binary path: C:\Program Files\OpenSSH\sshd.exe
22 port: LISTENING
```

## 6. 配置防火墙

管理员 PowerShell 执行：

```powershell
New-NetFirewallRule `
  -Name "OpenSSH-Server-In-Tailscale" `
  -DisplayName "OpenSSH Server (Tailscale only)" `
  -Direction Inbound `
  -Action Allow `
  -Protocol TCP `
  -LocalPort 22 `
  -RemoteAddress 100.64.0.0/10
```

检查：

```powershell
Get-NetFirewallRule -Name "OpenSSH-Server-In-Tailscale"
Get-NetFirewallAddressFilter -AssociatedNetFirewallRule (Get-NetFirewallRule -Name "OpenSSH-Server-In-Tailscale")
```

本次事实结果：

```text
RemoteAddress = 100.64.0.0/255.192.0.0
```

事实：MSI 还自动创建了规则：

```text
OpenSSH SSH Server Preview (sshd)
RemoteAddress = Any
```

判断：`RemoteAddress=Any` 的规则会扩大 22 端口暴露面。确认 Tailscale key 登录稳定后，应收紧或禁用该自动规则，只保留 Tailscale 网段规则。

## 7. 写入 SSH 公钥

事实：本次远端登录用户 `qifei` 为管理员用户，Windows OpenSSH 管理员 key 文件使用：

```text
C:\ProgramData\ssh\administrators_authorized_keys
```

管理员 PowerShell 执行：

```powershell
$pub = 'ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIBXR6fUCaGfUA8YSPWx57SxoymYFFPLvQJ3sr2LLiK0c codex-abaqus-remote-2026-05-10'
$keyFile = 'C:\ProgramData\ssh\administrators_authorized_keys'

New-Item -ItemType File -Path $keyFile -Force | Out-Null
$existing = Get-Content -Path $keyFile -ErrorAction SilentlyContinue
if ($existing -notcontains $pub) {
    Add-Content -Path $keyFile -Value $pub
}

icacls $keyFile /inheritance:r
icacls $keyFile /grant "Administrators:F" /grant "SYSTEM:F"

Restart-Service sshd
```

普通非管理员用户应使用：

```text
C:\Users\<用户名>\.ssh\authorized_keys
```

本次未使用普通用户 key 文件。

## 8. 本机 SSH 配置

本机 SSH 配置文件：

```text
C:\Users\Administrator\.ssh\config
```

本次新增：

```sshconfig
Host abaqus-server
    HostName 100.99.233.6
    User qifei
    IdentityFile C:/Users/Administrator/.ssh/id_ed25519_abaqus
    IdentitiesOnly yes
    ServerAliveInterval 30
```

测试：

```powershell
tailscale ping 100.99.233.6
ssh abaqus-server hostname
ssh abaqus-server whoami
```

本次事实结果：

```text
ssh abaqus-server hostname -> DESKTOP-2CJE969
ssh abaqus-server whoami   -> desktop-2cje969\qifei
```

错误判断：

```text
Permission denied (publickey,password,keyboard-interactive)
```

通常表示本机没有对应私钥、`IdentityFile` 路径错误、远端公钥未写入正确文件，或 `administrators_authorized_keys` 权限不符合 Windows OpenSSH 要求。

## 9. VS Code Remote-SSH

远程 Windows 安装 VS Code：

```powershell
C:\Users\qifei\Downloads\VSCodeUserSetup-x64-1.119.0.exe
```

本机 VS Code 需要安装扩展：

```text
Remote - SSH
```

连接：

```text
Ctrl+Shift+P
Remote-SSH: Connect to Host...
abaqus-server
```

判断：VS Code Remote-SSH 使用的就是本机 `C:\Users\Administrator\.ssh\config` 中的 `Host abaqus-server`。

## 10. 项目路径与 Abaqus 注意事项

事实：远端当前未找到项目目标路径：

```powershell
Test-Path D:\Academy\shcolar\3D_LCE_MAGNET
# False
```

事实：远端 `Get-PSDrive -PSProvider FileSystem` 当前只返回 C 盘，未返回 D 盘。

推断：后续应将项目路径统一为 C 盘，例如：

```text
C:\Academy\shcolar\3D_LCE_MAGNET
```

或先明确远端是否需要挂载/创建 D 盘。不能在脚本中混用 C 盘和 D 盘路径。

后续若 clone 整个仓库，需注意远端路径可能变为：

```text
C:\Academy\shcolar\Academy\3D_LCE_MAGNET
```

因此压测前必须重新确认：

```powershell
Test-Path C:\Academy\shcolar\3D_LCE_MAGNET
Test-Path C:\Academy\shcolar\Academy\3D_LCE_MAGNET
```

事实：远端 Abaqus 不应继续假设 Abaqus 2022 D 盘路径。当前优先使用：

```text
C:\SIMULIA\Commands\abaqus.bat
```

本次只执行了：

```powershell
C:\SIMULIA\Commands\abaqus.bat information=system
C:\ABAQU2020\commands\abaqus.bat information=system
```

事实：两者均成功返回 `EXITCODE=0`。没有运行并行压测，没有运行 Stage 0b。

## 11. 后续复现检查清单

远端管理员 PowerShell：

```powershell
tailscale status
tailscale ip -4
Get-Service sshd
netstat -ano | findstr ":22"
Get-NetFirewallRule | Where-Object DisplayName -like "*OpenSSH*"
Get-Content C:\ProgramData\ssh\administrators_authorized_keys
where python
python --version
where abaqus
```

本机 PowerShell：

```powershell
tailscale status
tailscale ping 100.99.233.6
ssh abaqus-server hostname
ssh abaqus-server whoami
ssh abaqus-server "where python && python --version && where abaqus"
```

进入 Abaqus 压测前，必须确认：

```text
1. 项目目录存在。
2. Abaqus bat 路径使用远端实际路径。
3. 压测输出写入 `thick_bar/result/parallel_capacity_test/`。
4. 不污染 Stage 0b 正式输出目录。
```

## 12. 2026-05-10 复测结果

事实：本机按本文步骤完成只读复测，未重装软件、未改服务、未改防火墙、未运行 Abaqus 并行压测。

事实：本机 Tailscale 和 SSH 别名正常：

```text
tailscale ping 100.99.233.6 -> pong, 约 30 ms
ssh -G abaqus-server:
  hostname 100.99.233.6
  user qifei
  identityfile C:/Users/Administrator/.ssh/id_ed25519_abaqus
  identitiesonly yes
```

事实：SSH key 登录成功：

```text
ssh abaqus-server "hostname && whoami && cd"
DESKTOP-2CJE969
desktop-2cje969\qifei
C:\Users\qifei
```

事实：远端 OpenSSH Server 正常：

```text
sshd: Running
StartupType: Automatic
Binary path: C:\Program Files\OpenSSH\sshd.exe
0.0.0.0:22 LISTENING
[::]:22 LISTENING
100.99.233.6:22 <-> 100.119.135.1 established
```

事实：远端公钥文件正常：

```text
C:\ProgramData\ssh\administrators_authorized_keys exists
contains codex-abaqus-remote-2026-05-10 public key: True
permissions: SYSTEM:F, Administrators:F
```

事实：远端软件路径存在：

```text
C:\Program Files\Tailscale\tailscale.exe -> True
C:\Program Files\OpenSSH\sshd.exe -> True
C:\Users\qifei\AppData\Local\Programs\Microsoft VS Code\Code.exe -> True
C:\Users\qifei\AppData\Local\Programs\Microsoft VS Code\bin\code.cmd -> True
C:\Users\qifei\Downloads\OpenSSH-Win64-v10.0.0.0.msi -> True
C:\Users\qifei\Downloads\tailscale-setup-1.96.3.exe -> True
C:\Users\qifei\Downloads\VSCodeUserSetup-x64-1.119.0.exe -> True
```

事实：远端 Python / Abaqus 检查正常：

```text
Python 3.7.9
where abaqus:
  C:\ABAQU2020\commands\abaqus.bat
  C:\SIMULIA\Commands\abaqus.bat
C:\SIMULIA\Commands\abaqus.bat information=system -> EXITCODE=0
C:\ABAQU2020\commands\abaqus.bat information=system -> EXITCODE=0
```

事实：远端项目仍未同步：

```text
D:\Academy\shcolar\3D_LCE_MAGNET -> False
C:\Academy\shcolar\3D_LCE_MAGNET -> False
C:\Academy\shcolar\Academy\3D_LCE_MAGNET -> False
```

事实：远端磁盘当前只验证到 C 盘：

```text
C: FreeGB=282.58, UsedGB=182.87
```

需处理：仍存在 MSI 自动创建的 OpenSSH 防火墙规则：

```text
OpenSSH SSH Server Preview (sshd), Enabled=True, RemoteAddress=Any
```

判断：连接链路可用；安全收紧和项目同步是下一步。
