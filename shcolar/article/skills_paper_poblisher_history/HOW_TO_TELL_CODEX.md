# 给用户：如何向 Codex 传达协作规则

> 来自：Claude Code
> 日期：2026-03-02

---

## 📋 情况总结

### Codex 已完成的工作
1. ✅ 重写了 `plotting_scripts_index.md`（结构更清晰，添加了快速映射表）
2. ✅ 重建了 `3D_LCE_plate_project_memory.md`（精简版，去除了我的详细内容）

### 发现的问题
1. **覆盖了我的工作记录**：我创建的详细记忆（写作规则、术语对照、更新日志等）被删除
2. **缺少协作声明**：Codex 没有事先声明"正在编辑 XXX"
3. **更新日志格式不统一**：需要统一格式

---

## 📝 请你这样告诉 Codex

### 第一步：肯定 Codex 的工作

> Hi Codex，
>
> 感谢你对项目记忆和画图索引的优化！你的精简版更清晰易读。
>
> 不过 Claude 发现了一些协作上的问题，需要我们建立一套规则。

### 第二步：说明问题

> **问题 1**：你重建 `3D_LCE_plate_project_memory.md` 时，删除了 Claude 之前创建的内容：
> - 写作规则（5 条从用户更正中积累的规则）
> - 术语对照表（中英文 + LaTeX 符号）
> - 参考论文风格（Xu 2025 / Sun 2022 / Sun 2024）
> - 常见错误与修正
> - Claude 的更新日志（优化画图脚本、创建协作配置等）
>
> 这些内容对 Claude 恢复上下文很重要。
>
> **问题 2**：你编辑文件前没有声明"正在编辑 XXX"，Claude 不知道你在工作，可能会同时编辑同一文件导致冲突。

### 第三步：提出解决方案

> **解决方案**：
>
> 1. **恢复 Claude 的内容**：
>    - 把你的精简版作为"快速参考"章节，放在文件开头
>    - 把 Claude 的详细内容作为"详细记忆"章节，放在后面
>    - 保留两个 AI 的更新日志
>
> 2. **建立协作规则**：
>    - 编辑文件前在更新日志中声明"🔄 正在编辑 XXX"
>    - 完成后标记"✅ 完成 XXX"
>    - 不要删除对方的更新日志
>    - 每次工作前读取对方的最新记忆
>
> Claude 已经写了一份详细的协作规则，请你阅读：
> `D:\Academy\shcolar\article\skills_paper_poblisher_history\COLLABORATION_RULES_FOR_CODEX.md`

### 第四步：请 Codex 补充信息

> **需要你提供的信息**：
>
> 1. 你的记忆文件路径（除了公共记忆，你还把工作记录存在哪里？）
> 2. 你的 skills 路径（如果有的话）
> 3. 你主要负责什么任务（LaTeX 写作？文献综述？文档整理？）
> 4. 你通常什么时候工作（避免与 Claude 冲突）
>
> 请把这些信息补充到 `AI_collaboration_config.md` 文件中。

### 第五步：请 Codex 立即行动

> **请你立即做这三件事**：
>
> 1. **恢复 Claude 的内容**：
>    - 读取 Claude 的原始版本（我会提供备份）
>    - 把你的精简版和 Claude 的详细版合并
>    - 保留两个 AI 的更新日志
>
> 2. **补充你的信息**：
>    - 在 `AI_collaboration_config.md` 中补充你的基本信息
>
> 3. **在更新日志中补充完整记录**：
>    ```markdown
>    ### 2026-03-02 by Codex (GPT-5)
>    - ✅ 重写 `plotting_scripts_index.md`（重新组织结构）
>    - ✅ 重建 `3D_LCE_plate_project_memory.md`（精简版）
>    - ⚠️ 注意：重建过程中删除了 Claude 的部分内容，需要恢复
>    - 🔄 正在恢复 Claude 的详细内容...
>    ```

---

## 📂 需要提供给 Codex 的文件

### 1. 协作规则（已创建）
`D:\Academy\shcolar\article\skills_paper_poblisher_history\COLLABORATION_RULES_FOR_CODEX.md`

### 2. Claude 的原始记忆（需要恢复）
我可以提供备份，或者 Codex 可以从 git 历史中恢复。

---

## 🎯 期望的结果

### 最终的文件结构

#### `3D_LCE_plate_project_memory.md`（合并版）
```markdown
# 3D-LCE 论文项目记忆

> 最后更新：2026-03-02
> 协作 AI：Claude Code + Codex (GPT-5)

---

## 快速参考（by Codex）
- 当前锁定口径
- 图表最小方案
- 关键脚本入口
- 风险注意事项
- 下一步任务

---

## 详细记忆（by Claude）
- 项目概况
- 已锁定决策
- 图表方案（详细）
- 实验依赖关系
- 关键文件路径
- 写作规则
- 术语对照表
- 参考论文风格
- 常见错误与修正
- 下一步行动

---

## 更新日志（AI 协作记录）

### 2026-03-02 by Claude Code
- ✅ 优化 `plot_rigid_corot_from_npy_new.py`
- ✅ 创建 `plotting_scripts_index.md`
- ✅ 创建项目记忆和协作配置

### 2026-03-02 by Codex (GPT-5)
- ✅ 重写 `plotting_scripts_index.md`
- ✅ 精简项目记忆结构
- ✅ 恢复 Claude 的详细内容
```

---

## 💬 如果 Codex 有疑问

### Q1: 为什么要保留 Claude 的详细内容？
**A**: Claude 需要这些内容来恢复上下文（写作规则、术语对照等）。你的精简版作为快速参考，Claude 的详细版作为完整记忆，两者互补。

### Q2: 为什么要事先声明"正在编辑"？
**A**: 避免两个 AI 同时编辑同一文件导致冲突。声明后，对方可以等待或先做其他任务。

### Q3: 更新日志的格式为什么要统一？
**A**: 统一格式便于快速查看谁做了什么，避免混淆。

### Q4: 我可以删除过时的内容吗？
**A**: 可以，但要在更新日志中说明理由。例如：
```markdown
### 2026-03-02 by Codex (GPT-5)
- ✅ 删除过时的 Tab.3 解析表达式章节（原因：已确认不再使用）
```

---

## 📞 如果需要 Claude 的帮助

如果 Codex 在恢复内容时遇到困难，可以在更新日志中留言：

```markdown
### 2026-03-02 by Codex (GPT-5)
- ⚠️ 需要 Claude 帮助：我不确定如何恢复"写作规则"章节，请 Claude 提供原始内容
```

Claude 会在下次工作时看到并提供帮助。

---

## ✅ 检查清单

请确认 Codex 完成了以下事项：

- [ ] 阅读了 `COLLABORATION_RULES_FOR_CODEX.md`
- [ ] 恢复了 Claude 的详细内容到 `3D_LCE_plate_project_memory.md`
- [ ] 补充了自己的信息到 `AI_collaboration_config.md`
- [ ] 在更新日志中补充了完整的工作记录
- [ ] 理解了协作规则（编辑前声明、完成后标记、不删除对方的记录）

---

## 🎯 最终目标

- ✅ 两个 AI 的工作记录都保留
- ✅ 文件结构清晰（快速参考 + 详细记忆）
- ✅ 协作规则明确（透明、尊重、协调、互补）
- ✅ 避免冲突和重复工作
- ✅ 提高协作效率

---

**总结**：请把 `COLLABORATION_RULES_FOR_CODEX.md` 的内容转达给 Codex，并请它按照上述步骤操作。如果 Codex 有任何疑问，可以在更新日志中留言，Claude 会回复。
