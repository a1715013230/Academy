# Executable Verifier

SupportOwl v2 的 verifier 只负责最小闭环验证，不负责复现复杂真实环境。

## 允许的验证类型

- 最小片段执行
- import / API surface check
- expected exception disappearance
- unit assertion pass

## 不允许的验证类型

- Docker 化复杂环境复现
- integration test 主线
- 长链依赖求解
- 大型项目部署

## 设计原则

- verifier 的作用是回答“修复是否真的成立”
- verifier 不应把项目扩成完整 DevOps / CI 系统
