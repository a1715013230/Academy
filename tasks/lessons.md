# Lessons

## 2026-03-14

### 八股重排规则

- 不要把“岗位常见理论题”和“当前项目已验证经历”混成一层。
- 八股必须显式打标签：
  - `通用主卡`
  - `已验证项目卡`
  - `理论 / 计划卡`
- 第一遍默认配比：
  - `70%-80%` 通用主卡
  - `20%-30%` 已验证项目卡
- `RL / retrieval / agent / distributed / serving efficiency` 在没有真实落地结果前，只能当理论 / 计划卡，不得包装成“我做过”。
- 做计划或写讲义时，优先先问一句：
  - 这是高频通用题，还是当前已有证据的项目题？
- 高优先级通用基础不能漏掉：
  - `tokenization / pretraining objective / architecture variants / decoding / loss / hallucination / prompt engineering`

## 2026-03-15

### 讲义窗口收口规则

- 讲义 / 自测回合结束时，不能只在聊天里说“今天到这里”。
- 讲义窗口每次结束前，必须同步更新自己的本地记忆：
  - `progress.md`
  - `session_log.md`
  - `three_pass_progress.md`
- `progress.md` 必须写清楚：
  - 当前 Day
  - 当前第几遍
  - 本轮主题
  - 本轮是否收口
  - 当前主要薄弱点
  - 单一下一步
- `session_log.md` 必须写清楚：
  - 今天具体学了什么
  - 纠正了什么
  - 哪些点已经够当前这一遍
  - 哪些点还不够
  - 必须明确写“没有更新主记忆”
- `three_pass_progress.md` 必须写清楚：
  - 每个涉及知识点当前属于 `未开始 / 第一遍已过 / 第一遍未过 / 第二遍中 / 第三遍压缩中` 的哪一种
  - 它具体过到了什么程度，或者卡在什么点
- 以后如果讲义窗口结束时没有主动写这三份进展，视为收口不完整。
