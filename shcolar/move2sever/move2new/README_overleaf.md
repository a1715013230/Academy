# Overleaf 全新电脑完整安装与迁移（含全量 TeX Live）

适用场景：新电脑从零开始搭建本地 Overleaf，并迁移旧电脑的数据库/项目文件，且要求全量 TeX Live（scheme-full）。

## 0. 目标
- 在新电脑完成：WSL2 + Docker Desktop + Overleaf-Toolkit
- 可选：迁移旧电脑的数据（MongoDB + 项目文件）
- 永久安装全量 TeX Live（scheme-full）

## 1. Windows 侧准备（建议不要占用 C 盘）
1) 安装 WSL2（管理员 PowerShell）：
```powershell
wsl --install -d Ubuntu
```
安装完后打开 Ubuntu，设置用户名与密码。

2) 安装 Docker Desktop（Windows 安装包）
- 打开 Docker Desktop → Settings → Resources → Advanced
- **Disk image location** 改到 F 盘（例如 `F:\DockerDesktop\wsl`）
- Apply & Restart
- 打开 Docker Desktop → Settings → Resources → WSL Integration，启用 Ubuntu

> 这样 Docker 镜像/容器的大文件都放在 F 盘，不会挤满 C 盘。

## 2. WSL 侧安装 Overleaf（在 Ubuntu 里执行）
```bash
sudo apt-get update
sudo apt-get install -y git

mkdir -p ~/my_overleaf
cd ~/my_overleaf
git clone https://github.com/overleaf/overleaf-toolkit.git
cd overleaf-toolkit

# 启动
bin/up -d
```
首次访问：`http://127.0.0.1:8080/launchpad` 创建管理员账号。
日常访问：`http://127.0.0.1:8080`

## 3. 旧电脑备份（如需迁移数据）
在旧电脑 WSL 里执行：
```bash
cd ~/my_overleaf/overleaf-toolkit
bin/up -d

BK=~/overleaf_backup_$(date +%F_%H%M%S)
mkdir -p "$BK"

# 备份 MongoDB（账号/项目元数据）
docker exec mongo sh -lc 'mongodump --db sharelatex --archive=/tmp/sharelatex.archive.gz --gzip'
docker cp mongo:/tmp/sharelatex.archive.gz "$BK/"

# 备份项目文件存储（tex/bib/图片等）
docker exec sharelatex bash -lc 'ROOT=/var/lib/overleaf; [ -d "$ROOT" ] || ROOT=/var/lib/sharelatex; tar -C "$ROOT" -czf /tmp/overleaf_filestore.tgz .'
docker cp sharelatex:/tmp/overleaf_filestore.tgz "$BK/"

# 可选：备份配置
cp -a config/overleaf.rc "$BK/" 2>/dev/null || true
cp -a config/texlive-packages.txt "$BK/" 2>/dev/null || true

echo "Backup done: $BK"
```
把 `$BK` 整个目录拷到新电脑。

## 4. 新电脑恢复数据
把备份目录拷到新电脑后，在新电脑 WSL 里执行：
```bash
cd ~/my_overleaf/overleaf-toolkit
bin/up -d

BK=~/overleaf_backup_YYYY-MM-DD_HHMMSS

# 恢复 MongoDB
docker cp "$BK/sharelatex.archive.gz" mongo:/tmp/sharelatex.archive.gz
docker exec mongo sh -lc 'mongorestore --drop --gzip --archive=/tmp/sharelatex.archive.gz'

# 恢复项目文件存储
docker stop sharelatex
docker cp "$BK/overleaf_filestore.tgz" sharelatex:/tmp/overleaf_filestore.tgz
docker exec sharelatex bash -lc 'ROOT=/var/lib/overleaf; [ -d "$ROOT" ] || ROOT=/var/lib/sharelatex; rm -rf "$ROOT"/*; tar -C "$ROOT" -xzf /tmp/overleaf_filestore.tgz'

# 重启
docker restart mongo
docker restart sharelatex
```
验证：
```bash
docker exec mongo mongosh sharelatex --quiet --eval 'print(db.users.countDocuments()); print(db.projects.countDocuments())'
```

## 5. 安装全量 TeX Live（scheme-full，永久）
### 推荐方式：自定义镜像（永久保留）
如果你有之前的 `persist_texlive_packages.sh`，直接运行：
```bash
TEXLIVE_SCHEME_FULL=1 FORCE_REBUILD=1 bash /path/to/persist_texlive_packages.sh
```
脚本会：
- 构建 `sharelatex-custom:<version>`
- 安装 `scheme-full`
- 修改 `config/overleaf.rc` 使用自定义镜像
- 重启服务并验证

### 手动方式（没有脚本时）
1) 确认当前 Overleaf 镜像版本（示例为 6.0.1）
2) 在任意目录创建 Dockerfile：
```dockerfile
FROM sharelatex/sharelatex:6.0.1
RUN tlmgr option docfiles 0 && tlmgr option srcfiles 0 && tlmgr option autobackup 0 \
 && tlmgr update --self \
 && tlmgr install scheme-full \
 && tlmgr path add
```
3) 构建镜像：
```bash
docker build -t sharelatex-custom:6.0.1 .
```
4) 修改 `config/overleaf.rc`（WSL 里）：
```bash
OVERLEAF_IMAGE_NAME=sharelatex-custom:6.0.1
```
5) 重启：
```bash
cd ~/my_overleaf/overleaf-toolkit
bin/stop
bin/up -d
```

## 6. 验证 TeX Live
```bash
docker exec -it sharelatex bash -lc "kpsewhich ctexart.cls"
docker exec -it sharelatex bash -lc "kpsewhich titlesec.sty"
```
能找到即表示安装成功。

## 7. 恢复完成后的验证步骤与常见问题
### 验证步骤
1) 访问 `http://127.0.0.1:8080` 能打开首页
2) 登录后检查项目列表是否齐全
3) 统计数据库数量：
```bash
docker exec mongo mongosh sharelatex --quiet --eval 'print(db.users.countDocuments()); print(db.projects.countDocuments())'
```
4) 打开一个项目编译，确保不报缺包

### 常见问题
- 页面打不开但容器都在跑：优先用 `http://127.0.0.1:8080`，不要用 `localhost`
- 数据没了/库空：确认 Mongo 数据目录在 WSL Linux FS（不要放 `/mnt/c` `/mnt/f`）
- 编译缺包：确认是否使用了自定义镜像（`OVERLEAF_IMAGE_NAME=sharelatex-custom:6.0.1`）
- `mongosh` 报错：Mongo 8+ 只提供 `mongosh`，没有 `mongo` 命令

## 8. 重要注意事项
- **MongoDB 数据不要放到 `/mnt/c` `/mnt/f`**：WiredTiger 容易报错。建议留在 WSL 的 Linux 文件系统或 Docker volume。
- 如果浏览器 `localhost` 访问失败，请用：`http://127.0.0.1:8080`
- 部分期刊模板 `.sty/.cls` 不在 TeX Live 中，需要手动上传到项目目录。

---

如果你需要我把上面的流程改成“一键脚本”，告诉我：
- 新电脑的备份目录路径
- 你要用的盘符（例如 F 盘）
- 是否需要额外安装特定宏包
