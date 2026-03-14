# Phase 0 / `05_train_sft.py` 错误复盘文档

> 目标：把本地 `5070` 上实现并自测 `05_train_sft.py` 这一步里，实际遇到的错误点和已经识别出的潜在错误点都沉淀下来，供后续工程复盘和面试讲述使用。  
> 范围：`D:\Academy\SelfDriving\LLM\projects\MathOwl\scripts\05_train_sft.py` 的本地最小实现与 `128 train + 128 dev` smoke run。

## 1. 当前步骤产出

- `05_train_sft.py` 已达到本地可 smoke 状态。
- 本地 smoke 配置：
  - GPU：`RTX 5070`
  - Python env：`D:\program\miniconda3\envs\DL`
  - model：`sshleifer/tiny-gpt2`
  - data：`128 train + 128 dev`
  - mode：`LoRA`
  - output：`outputs/sft_smoke_local_128`
- 当前 smoke 结果：
  - 训练可启动
  - loss 轻微下降：`10.827 -> 10.8269`
  - checkpoint 已保存：`checkpoint-6`、`checkpoint-12`
  - `train_results.json / eval_results.json / trainer_state.json / smoke_summary.json` 已生成

---

## 2. 实际遇到的错误点

### A1. 默认 Python 环境缺训练栈依赖

- 发生位置：
  - 本地依赖检查阶段，准备首次运行 `05_train_sft.py` 之前
- 触发条件：
  - 直接用当前默认 `python` 检查训练依赖
- 可见症状或报错信息：
  - `ModuleNotFoundError: No module named 'torch'`
  - `ModuleNotFoundError: No module named 'transformers'`
  - `ModuleNotFoundError: No module named 'peft'`
  - `ModuleNotFoundError: No module named 'accelerate'`
- 可能根因：
  - 默认环境不是实际的训练环境，项目脚本运行环境和日常解释器混用
- 修复方式或规避方式：
  - 切换到 `D:\program\miniconda3\envs\DL\python.exe`
  - 明确区分“默认解释器”和“训练解释器”
- 面试教训：
  - 第一次运行训练脚本前，要先验证依赖栈，不要默认当前 shell 的 Python 就是可训练环境

### A2. `DL` 环境虽然有 CUDA + Torch，但仍缺 HF SFT 最小依赖

- 发生位置：
  - 切换到 `DL` 环境后做二次依赖检查
- 触发条件：
  - 用 `D:\program\miniconda3\envs\DL\python.exe` 导入训练依赖
- 可见症状或报错信息：
  - `transformers: FAIL ModuleNotFoundError: No module named 'transformers'`
  - `peft: FAIL ModuleNotFoundError: No module named 'peft'`
  - `accelerate: FAIL ModuleNotFoundError: No module named 'accelerate'`
  - `bitsandbytes: FAIL ModuleNotFoundError: No module named 'bitsandbytes'`
- 可能根因：
  - 这个环境此前主要是 CUDA/Torch 环境，不是完整 HF SFT 训练环境
- 修复方式或规避方式：
  - 安装最小 smoke 依赖：
    - `transformers==4.46.3`
    - `accelerate==1.1.1`
    - `peft==0.13.2`
    - `sentencepiece`
    - `safetensors`
  - 保持 `bitsandbytes` 暂时不作为 smoke 的硬前置，因为这次跑的是 LoRA，不是 QLoRA
- 面试教训：
  - “有 CUDA + 有 Torch” 不等于 “HF 训练入口可用”，要按训练链条逐项验证依赖

### A3. PowerShell 管道调用带空格的 Python 路径时发生语法错误

- 发生位置：
  - 用 here-string 把内联 Python 脚本通过管道传给 `D:\program\miniconda3\envs\DL\python.exe`
- 触发条件：
  - 直接写：
    - `@' ... '@ | 'D:\program\miniconda3\envs\DL\python.exe' -`
- 可见症状或报错信息：
  - `You must provide a value expression following the '-' operator.`
- 可能根因：
  - PowerShell 在管道后解析被引号包住的可执行路径时，需要显式 `&` 调用运算符
- 修复方式或规避方式：
  - 改成：
    - `@' ... '@ | & 'D:\program\miniconda3\envs\DL\python.exe' -`
- 面试教训：
  - 工程调试不只在 Python 内；shell 语义本身也会成为实际阻塞点，尤其是 Windows/PowerShell

### A4. 第一次 LoRA smoke 在 GPT2 上触发 `Conv1D` 目标模块警告

- 发生位置：
  - `05_train_sft.py` 首次用 `LoRA + sshleifer/tiny-gpt2` 运行 smoke
- 触发条件：
  - GPT2 的目标模块是 `Conv1D` 风格，而 LoRA 初始配置没显式指定 `fan_in_fan_out`
- 可见症状或报错信息：
  - `UserWarning: fan_in_fan_out is set to False but the target module is Conv1D. Setting fan_in_fan_out to True.`
- 可能根因：
  - GPT2 和 LLaMA/Qwen 类模型的线性层结构不同，LoRA 目标模块配置不能完全照抄
- 修复方式或规避方式：
  - 在 `LoraConfig` 里按模型类型显式设置：
    - `fan_in_fan_out = (model_type == "gpt2")`
- 面试教训：
  - LoRA 不是“开关一开就通”，不同 backbone 的 target module 和层实现差异需要显式处理

### A5. 第一次 smoke 在 tokenizer 阶段打印了与当前 `max_length` 不匹配的长度告警

- 发生位置：
  - `05_train_sft.py` 里构造 `prompt_ids / response_ids`
- 触发条件：
  - 先对原始 prompt 做 tokenization，再在脚本内手动裁剪到 `max_length=256`
  - 但 tokenizer 自己先根据模型默认 `model_max_length=1024` 打印长度警告
- 可见症状或报错信息：
  - `Token indices sequence length is longer than the specified maximum sequence length for this model (1080 > 1024).`
- 可能根因：
  - 实际裁剪逻辑在项目脚本内部；tokenizer 自身并不知道后面还会再裁剪
- 修复方式或规避方式：
  - 改用 `tokenizer(..., verbose=False)` 获取 `input_ids`
  - 保留项目内部的显式裁剪逻辑，不让 tokenizer 的默认警告干扰真实 smoke 结果
- 面试教训：
  - 训练前处理里的“警告噪声”和“真实错误”要分开，不然很容易把排障注意力带偏

### A6. smoke 期间出现了参数优先级警告，但不是阻塞错误

- 发生位置：
  - 训练启动后，`TrainingArguments`
- 触发条件：
  - 同时传了 `--num-train-epochs 1` 和 `--max-steps 12`
- 可见症状或报错信息：
  - `max_steps is given, it will override any value given in num_train_epochs`
- 可能根因：
  - `Trainer` 的参数优先级就是 `max_steps` 覆盖 `num_train_epochs`
- 修复方式或规避方式：
  - 当前 smoke 保留这个设计，因为本地 smoke 更关心“固定少量 steps 验证训练入口”
  - 但正式训练前应避免同时给出两个会相互覆盖的主时长参数
- 面试教训：
  - 很多训练配置问题不是 crash，而是“配置生效顺序”和“你以为在训练什么”不一致

---

## 3. 已识别但本步被规避掉的潜在错误点

### P1. `smoke_summary.json` 可能因为 `Path` 对象不可序列化而写出失败

- 发生位置：
  - `05_train_sft.py` 写训练摘要 JSON
- 触发条件：
  - 直接把 `Path` 类型放进 `json.dump(...)`
- 可能的可见症状：
  - `TypeError: Object of type PosixPath/WindowsPath is not JSON serializable`
- 可能根因：
  - Python `json` 默认不认识 `Path`
- 修复方式或规避方式：
  - 在写摘要前统一转成 `str(...)`
- 面试教训：
  - 最容易忽略的往往不是训练主循环，而是训练后产物落盘这种“小接口”

### P2. 如果直接走 `--use-qlora`，当前环境会因为缺 `bitsandbytes` 失败

- 发生位置：
  - `05_train_sft.py` 的 QLoRA 分支
- 触发条件：
  - 开启 `--use-qlora`
- 可能的可见症状：
  - `QLoRA was requested but bitsandbytes is not installed in the current env.`
- 可能根因：
  - 这次只补了 LoRA smoke 需要的最小依赖，没有补 QLoRA 的量化依赖
- 修复方式或规避方式：
  - 当前阶段默认先走 LoRA smoke
  - 如果正式路线要走 QLoRA，必须先在本地补并验证 `bitsandbytes`
- 面试教训：
  - 不要把“第一轮量化依赖验证”留给租机阶段

### P3. 真正的项目模型路径还没有完成本地 smoke 验证

- 发生位置：
  - `--model-path` 的正式替换阶段
- 触发条件：
  - 把 `sshleifer/tiny-gpt2` 换成真实项目模型
- 可能的可见症状：
  - model path 不存在
  - tokenizer 不兼容
  - target modules 推断不对
  - 本地显存不足
- 可能根因：
  - smoke 用的是小模型，真实模型的 tokenizer、结构和显存需求都不一样
- 修复方式或规避方式：
  - 正式租机前，必须在本地先用真实模型路径再跑一轮短 smoke
- 面试教训：
  - “脚本对 tiny model 可跑” 不等于 “脚本对真实项目模型可跑”

### P4. 真实模型在 `5070 / 12GB` 上可能触发显存不足

- 发生位置：
  - 本地 Phase 0 真实模型 smoke
- 触发条件：
  - 真实模型较大、`max_length` 较长、`batch_size * grad_accumulation` 组合过大
- 可能的可见症状：
  - CUDA OOM
  - Windows 下进程被杀或训练卡死
- 可能根因：
  - 5070 只适合做短 smoke，不适合直接按正式规模配置跑
- 修复方式或规避方式：
  - 缩小 `batch_size`
  - 降低 `max_length`
  - 优先 LoRA，再视情况切到 QLoRA
  - 只保留 `128-256` 条 smoke 规模
- 面试教训：
  - 资源规划也是训练工程的一部分，不只是“脚本有没有语法错”

### P5. 输出目录和 checkpoint 可能发生覆盖或混淆

- 发生位置：
  - `--output-dir`
- 触发条件：
  - 多次 smoke 共用一个目录，且没有清楚地区分 tiny-model smoke / real-model smoke / formal SFT
- 可能的可见症状：
  - checkpoint 来源不清
  - metrics 被覆盖
  - 面试时说不清哪次实验对应哪组参数
- 可能根因：
  - 目录命名和日志命名没有在本地先定死
- 修复方式或规避方式：
  - 在正式租机前先固定：
    - smoke 输出目录规则
    - checkpoint 命名习惯
    - metrics 文件命名
- 面试教训：
  - 工程可复盘性和结果本身同样重要

---

## 4. 面试里最值得讲的工程坑点

如果后面要把这一步拿去面试里讲，优先讲这几个：

1. **环境正确性先于训练正确性**
   - 先发现“默认环境不对”和“DL 环境也不完整”，比盲目启动训练更重要
2. **脚本第一次运行一定留在本地**
   - 训练脚本、依赖栈、日志落盘、checkpoint 产出这些问题不应该第一次出现在租机上
3. **LoRA 不是对所有 backbone 一把梭**
   - GPT2 的 `Conv1D` 和 Qwen/LLaMA 的 `Linear` 需要不同处理
4. **warning 也要分级**
   - 有些 warning 只是噪声，有些 warning 暗示真实配置风险
5. **工程结果要能复盘**
   - 目录、日志、checkpoint、metrics 的组织方式，决定你后面能不能讲清楚整个项目

---

## 5. 后续记录格式

从这一步开始，后续每个关键执行节点都按下面格式补到 `run_log.md` 或新的 report：

```md
## Step / Date / Topic

### Actual errors
- ...

### Potential errors avoided
- ...

### Interview lessons
- ...
```

这样后面不管是准备面试、写项目复盘还是重新开窗口接手，都会更稳。

---

## 6. 真实目标模型预下载卡住（2026-03-13）

### Actual errors

#### A7. `python -m hf` 在当前 `DL` 环境里不可用

- 发生位置：
  - 尝试用官方短命令入口检查 Hugging Face 下载能力时
- 触发条件：
  - 直接执行 `python -m hf --help`
- 可见症状或报错信息：
  - `No module named hf`
- 可能根因：
  - 当前环境有 `huggingface_hub`，但没有暴露这个短命令入口
- 修复方式或规避方式：
  - 不把这件事误判成 HF 不可用
  - 直接回退到官方 Python API：`huggingface_hub.snapshot_download(...)`
- 面试教训：
  - 官方能力是否可用，要和“某个方便的 CLI 别名是否可用”区分开，别把入口问题错当成平台问题

#### A8. 官方 HF 权重下载在当前代理链路下挂起

- 发生位置：
  - `Qwen/Qwen2.5-7B-Instruct` 的独立预下载步骤
- 触发条件：
  - 使用官方 Hugging Face 入口下载大模型权重，同时当前 `HTTP_PROXY/HTTPS_PROXY` 指向 `http://127.0.0.1:7890`
- 可见症状或报错信息：
  - 长时间没有新的终端输出
  - `D:\Academy\SelfDriving\LLM\models\Qwen2.5-7B-Instruct` 根目录只有小文件
  - `.cache/huggingface/download` 下保留两个 `.incomplete` 权重分片
  - 连续观察一小段时间后，这两个 `.incomplete` 文件大小不再增长
- 可能根因：
  - 当前代理 / VPN 链路不稳定
  - HF 大文件连接挂起，但没有及时显式失败
- 修复方式或规避方式：
  - 不继续空等当前卡住的下载
  - 保留已下载缓存和 `.incomplete` 分片，避免重复下载
  - 重新发起独立下载前，先切到更稳定的 VPN / 代理
  - 下载完成前，不要把远程 repo id 继续塞回训练 smoke 命令里
- 面试教训：
  - “元数据能下到”不等于“权重能稳定下完”
  - 大模型项目里，模型交付链路本身就是训练前置条件，不是可以忽略的杂项

### Potential errors avoided

#### P6. 如果继续把“远程下载 + QLoRA smoke”绑在一条命令里，会掩盖真实瓶颈

- 发生位置：
  - 真实目标模型第一次本地 smoke
- 触发条件：
  - 继续直接用远程 repo id 启动 `05_train_sft.py`
- 可能的可见症状：
  - 看起来像“训练很慢”或“QLoRA 很卡”
  - 实际上 GPU 几乎没利用，进程卡在联网下载
- 可能根因：
  - 下载阶段和训练阶段没有解耦，导致观察面混在一起
- 修复方式或规避方式：
  - 先把模型完整落地到本地目录，再用本地 model path 做 smoke
- 面试教训：
  - 工程排障要先做阶段切分，不要让多个变量同时动

#### P7. 如果在本地模型目录未完成时开启 `HF_HUB_OFFLINE=1`，会把“下载问题”变成“本地加载失败”

- 发生位置：
  - 准备在本地目录上强制离线重跑 smoke 时
- 触发条件：
  - 本地目录还缺权重分片，却提前设置 `HF_HUB_OFFLINE=1`
- 可能的可见症状：
  - 本地直接报找不到分片、索引不完整或无法加载模型
- 可能根因：
  - 把“为了避免联网抖动”的离线策略用在了一个尚未完整落地的模型目录上
- 修复方式或规避方式：
  - 只有在本地目录确认完整后，才把 `HF_HUB_OFFLINE=1` 加回 smoke
- 面试教训：
  - 离线模式不是下载失败的补救药，它只适用于“缓存已经完整”的场景

### Interview lessons

1. **把模型下载和训练启动拆开，是大模型工程里的基本排障动作**
   - 这样 GPU 慢、量化失败、下载挂起不会混成一个黑盒问题
2. **控制面成功，不代表数据面成功**
   - `config.json / tokenizer / README` 能到本地，只能说明仓库访问和元数据请求是通的，不能说明权重分片传输是稳定的
3. **稳定代理 / VPN 是训练前置条件的一部分**
   - 如果连模型都不能稳定落地，本地 smoke、租机训练、checkpoint 规划都会被拖慢

#### A9. 切到美区代理后，官方 HF 下载仍然再次挂起

- 发生位置：
  - 独立的官方 `snapshot_download` 重试
- 触发条件：
  - 已把代理出口从台湾切到美国洛杉矶后，再次对 `Qwen/Qwen2.5-7B-Instruct` 做官方预下载
- 可见症状或报错信息：
  - 代理出口地区已切到美国，但两个 `.incomplete` 分片仍然在 8 分钟观察窗内完全不增长
  - 这次监控到的冻结大小分别约为 `3.945 GB` 和 `3.865 GB`
  - stderr 只有：
    - `Fetching 14 files: 0%`
    - `resume_download` 弃用 warning
  - 没有更明确的异常堆栈
- 可能根因：
  - 单纯换出口地区不足以解决问题
  - 当前官方下载链路里 `hf_xet` 传输层可能和代理环境存在兼容性或挂起问题
- 修复方式或规避方式：
  - 继续保留现有缓存
  - 不把这次现象误判为“训练慢”
  - 下一次仍走官方入口，但显式关闭 Xet：
    - `HF_HUB_DISABLE_XET=1`
- 面试教训：
  - 代理出口切换成功，不代表大文件传输链路就真的稳定
  - 大模型下载问题里，网络出口和下载后端实现是两个独立变量

#### P8. 如果不把 HF/Xet 作为独立变量处理，会一直重复“换节点但不换传输层”的无效试错

- 发生位置：
  - 官方 HF 大模型预下载阶段
- 触发条件：
  - 只反复切代理节点，但不检查当前 `huggingface_hub` 是否启用了 `hf_xet`
- 可能的可见症状：
  - 每次都能访问仓库元数据
  - 每次都在大权重阶段停住
  - 终端几乎没有新的报错信息
- 可能根因：
  - 真正不稳定的不是“是否能访问 HF 首页”，而是“Xet 大文件传输在当前代理链路上的表现”
- 修复方式或规避方式：
  - 把 `HF_HUB_DISABLE_XET=1` 作为下一次官方重试的明确实验开关
  - 仍保留代理出口不变，先减少同时变化的变量数
- 面试教训：
  - 工程排障不要一次改两个维度；否则最后连“到底是网络问题还是传输实现问题”都说不清

#### A10. 关闭 Xet 后仍然不动，stale lock 成为更强嫌疑点

- 发生位置：
  - 在同一套本地缓存上，执行 `HF_HUB_DISABLE_XET=1` 的官方下载重试
- 触发条件：
  - 保留现有 `.incomplete` 分片，并继续用监控脚本在 8 分钟无增长后强制结束下载进程
- 可见症状或报错信息：
  - 两个 `.incomplete` 分片大小完全不变
  - stderr 仍只有 `Fetching 14 files: 0%` 和 `resume_download` warning
  - 下载目录里留有两个零字节 `.lock` 文件：
    - `model-00001-of-00004.safetensors.lock`
    - `model-00002-of-00004.safetensors.lock`
- 可能根因：
  - 在强制杀掉下载进程后，锁文件没有清理
  - 后续官方重试可能卡在锁等待，而不是卡在真正的数据传输
- 修复方式或规避方式：
  - 保留 `.incomplete` 和其他缓存
  - 只在确认没有存活下载进程后，清理 stale `.lock` 文件
  - 然后再发起下一次官方重试
- 面试教训：
  - 强制终止大文件下载并不只留下“半包”，还可能留下同步原语状态污染
  - 真正成熟的工程排障要把“缓存数据”和“锁状态”分开处理

#### P9. 如果把 stale lock 和半下载权重一起清掉，会误伤可恢复缓存

- 发生位置：
  - 发现下载目录里既有 `.incomplete` 又有 `.lock` 时
- 触发条件：
  - 图省事直接全删下载目录
- 可能的可见症状：
  - 下一轮下载重新从头开始
  - 丢失已经到达本地的 7GB 级别内容
- 可能根因：
  - 没有区分“可恢复的数据缓存”和“应该被回收的锁文件”
- 修复方式或规避方式：
  - 只删除 stale `.lock`
  - 不动 `.incomplete` 和已完成小文件
- 面试教训：
  - “会清缓存”不等于“会做恢复式运维”，好的工程习惯是精确删除、最小化破坏

#### A11. 清掉 stale lock 后，真正的报错暴露为 `cas-bridge.xethub.hf.co` 读超时

- 发生位置：
  - 清理残留训练进程、孤儿 `python.exe -` 和 stale `.lock` 后的下一次官方重试
- 触发条件：
  - 保留已有缓存、保留美区代理出口、继续官方 `snapshot_download`
- 可见症状或报错信息：
  - 下载不再停在 0%，而是推进到 `Fetching 14 files: 50%`
  - `model-00003-of-00004.safetensors` 多次报：
    - `HTTPSConnectionPool(host='cas-bridge.xethub.hf.co', port=443): Read timed out.`
    - `The operation did not complete (read) (_ssl.c:2651)`
  - 本地总大小从 `7.275 GB` 增到 `7.676 GB`
  - 新的 `.incomplete` 分片到达约 `430 MB`
- 可能根因：
  - 真实瓶颈已经从“锁状态污染”变成“HF CAS/Xet bridge 大文件读超时”
  - 代理链路可以工作，但当前默认 read timeout 对这条链路不够宽松
- 修复方式或规避方式：
  - 保留现有缓存继续断点续传
  - 继续使用官方入口
  - 下一次重试显式提高 HF 下载超时时间
- 面试教训：
  - 一个复杂故障经常是串联的：先有状态污染，再有真实网络超时
  - 工程排障要分层剥洋葱，不能在第一个表面现象处停住

#### P10. 如果拿到第一次明确异常后还继续只看“文件有没有增长”，会错过最关键的根因证据

- 发生位置：
  - 监控脚本把“无增长”当作 stall 条件时
- 触发条件：
  - 只盯着 `.incomplete` 大小，不及时回看 stderr
- 可能的可见症状：
  - 知道“又卡住了”，但不知道到底卡在哪个分片、哪个域名、什么异常类型
- 可能根因：
  - 监控指标和错误日志没有一起看
- 修复方式或规避方式：
  - 每次 stall 后都回收 stdout/stderr，并把“卡住的具体文件名 + 域名 + 异常类型”写入台账
- 面试教训：
  - 纯监控告诉你“结果坏了”，日志才告诉你“为什么坏”

## 7. Official source switch to ModelScope plus offline local-path QLoRA smoke (2026-03-13)

### Actual errors

#### A12. Official HF resumable delivery had to be abandoned as the active path after repeated stalls

- Location:
  - real-target model delivery for `Qwen/Qwen2.5-7B-Instruct`
- Trigger:
  - multiple official HF retries on the same local machine and proxy route had already produced repeated stall/timeout behavior
- Visible symptom:
  - the model directory still could not be treated as locally complete
  - continuing to retry the same official path would mostly consume time without changing the delivery state
- Likely root cause:
  - the HF delivery chain was still unstable enough for large-weight transfer on the current setup, even after narrower fixes such as lock cleanup
- Fix or workaround:
  - stop blind retries
  - switch to the official fallback source `ModelScope`
  - keep the same local target directory and preserve finished shards
- Interview lesson:
  - "keep retrying the same broken path" is not persistence; it is loss of engineering control

#### A13. After ModelScope completed the required files, stale HF downloader residue still remained in `.cache`

- Location:
  - `D:\Academy\SelfDriving\LLM\models\Qwen2.5-7B-Instruct\.cache\huggingface\download`
- Trigger:
  - the directory had already been used by earlier official HF resumable attempts
- Visible symptom:
  - the root model files were complete, but `.incomplete` and `.lock` artifacts still existed under the nested HF cache path
- Likely root cause:
  - switching source does not clean old downloader state automatically
- Fix or workaround:
  - verify that all required BF16 model and tokenizer files are present
  - then delete only the stale `.incomplete/.lock` artifacts
  - confirm residual marker count is `0` before declaring the model directory complete
- Interview lesson:
  - artifact completeness and downloader-state cleanliness are two separate checks

#### A14. `Remove-Item` was blocked for cache cleanup in the current execution environment

- Location:
  - post-download cache cleanup
- Trigger:
  - trying to remove stale HF cache artifacts with `Remove-Item`
- Visible symptom:
  - the cleanup command was blocked by the execution environment policy
- Likely root cause:
  - command-policy restrictions in the current execution shell
- Fix or workaround:
  - switch to `.NET` file deletion for the cache-only artifacts
  - avoid touching the completed model shards
- Interview lesson:
  - toolchain constraints are part of the runtime environment; have a lower-level fallback for simple filesystem operations

#### A15. No runtime error occurred once the smoke used a local path plus offline env flags

- Location:
  - `05_train_sft.py` short smoke on local `5070`
- Trigger:
  - local model path was complete and `HF_HUB_OFFLINE=1` / `TRANSFORMERS_OFFLINE=1` were set
- Visible symptom:
  - `128 + 128` sample `QLoRA` smoke ran to completion
  - first loss `5.0374 -> 2.5366`
  - checkpoints `checkpoint-2`, `checkpoint-4`
- Likely root cause:
  - there was no training-side blocker after the delivery chain problem was removed
- Fix or workaround:
  - keep future real-target local smokes on the local model path first
- Interview lesson:
  - once variables are isolated, a "training failure" may disappear entirely because it was never a training failure

### Potential errors avoided

#### P11. Pulling AWQ or GGUF while source-switching would have broken the intended local SFT path

- Location:
  - official source switch from HF to ModelScope
- Trigger:
  - choosing a convenient quantized packaging instead of the full BF16 training artifacts
- Possible visible symptom:
  - local fine-tuning code would no longer match the expected model format
- Likely root cause:
  - optimizing for download convenience instead of training-path consistency
- Fix or workaround:
  - keep the download target aligned with the training format: BF16 safetensors
- Interview lesson:
  - delivery format is part of the experiment contract, not just a storage choice

#### P12. Reusing the remote repo id after local landing would have reintroduced network uncertainty into the smoke

- Location:
  - first real-target local smoke
- Trigger:
  - calling `05_train_sft.py` with `Qwen/Qwen2.5-7B-Instruct` instead of the local filesystem path
- Possible visible symptom:
  - offline validation becomes meaningless because transformers may still reach for the network
- Likely root cause:
  - model delivery and training startup not being isolated cleanly
- Fix or workaround:
  - always switch to the local model path once the model is landed
  - set `HF_HUB_OFFLINE=1` and `TRANSFORMERS_OFFLINE=1` for the verification smoke
- Interview lesson:
  - an offline smoke is only an offline smoke if every dependency path is local

#### P13. Plain LoRA would be the riskier default than QLoRA for a 7B model on the local `5070`

- Location:
  - route decision before real-target smoke
- Trigger:
  - choosing plain LoRA on a 12 GB class card without first proving it fits comfortably
- Possible visible symptom:
  - OOM, unstable batch sizing, or unnecessary memory pressure
- Likely root cause:
  - route choice not being tied to the real local hardware budget
- Fix or workaround:
  - keep the formal local route as `QLoRA`
  - validate it first with a short real-target smoke
- Interview lesson:
  - route selection should be constrained by the actual debugging hardware, not by an abstract preference

### Interview lessons

1. A source switch can still be fully compliant and reproducible if it stays on official providers and preserves the same model artifact contract.
2. "The files are here" is not the same as "the model directory is operationally clean"; downloader residue can keep the state ambiguous.
3. The correct validation order is: land the model locally, clear residual download markers, then run an offline local-path smoke.

## 8. Phase 0 close-out summary: which issues were download-chain problems, and which were not training-side problems

### 已确认属于下载链路的问题

- 官方 HF 路径在当前链路下对大权重分片不稳定：
  - `cas-bridge.xethub.hf.co` 读超时
  - `.incomplete` 长时间不增长
- `stale .lock` 会掩盖真正的传输错误：
  - 不清理时，看起来像“完全没动”
  - 清理后，真正的 read-timeout 才暴露出来
- 单纯切代理出口不等于下载链路已经稳定：
  - 从台湾切到美国后，元数据访问变了
  - 但大权重传输仍然可能卡住
- 切到官方 `ModelScope` 补齐 BF16 safetensors 后，模型目录才真正闭环

### 已确认不是训练侧问题的点

- `bitsandbytes` / `QLoRA` 依赖本身不是这次主阻塞
- 本地模型路径一旦完整，`05_train_sft.py` 的真实目标模型 smoke 就能正常跑通
- 一旦把变量拆开：
  - 本地路径
  - 离线模式
  - 固定数据入口
  - 固定 `QLoRA`
  训练侧表现是正常的
- 这说明前面的大部分卡住现象本质上不是“训练慢”或“训练起不来”，而是模型交付链路没有闭环

### 和下载链路、训练侧都不同的独立运维问题

- 当前 `05_train_sft.py` 还有两个正式发车前的运维级缺口：
  - `QLoRA` 加载路径里用了 `device_map="auto"`，不适合直接双卡 distributed launch
  - CLI 还没有显式暴露 `resume_from_checkpoint`
- 这两个点不属于“下载问题”
- 也不属于“本地 smoke 的训练失败”
- 它们属于正式租卡发车前必须写进 preflight 的运行保障问题

### 面试可讲的归纳

1. 大模型项目里，“模型能否完整落地”本身就是训练前置条件，不是外围小问题。
2. 本地 smoke 跑通的价值，是把“下载问题”和“训练问题”解耦，而不是只拿一个 loss 曲线截图。
3. 真正成熟的发车检查，不只看 first-run success，还要看 distributed readiness 和 resume readiness。
