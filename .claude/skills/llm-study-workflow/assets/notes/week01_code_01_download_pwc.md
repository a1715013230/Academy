# Week 1 编码笔记：01_download_pwc.py

> 完成日期：2026-02-09

## 这个脚本做什么

从 Papers with Code 的公开 API 下载所有 evaluation-tables 数据，保存为 JSON 文件。这是构建 ground truth 的第一步——获取原始数据。

## 关键设计决策

### 1. 为什么只下载不处理？

**决策**：这个脚本只负责下载原始数据，不做任何清洗、提取、转换。

**原因**：关注点分离（Separation of Concerns）。如果下载和清洗混在一起：
- API 格式变了要改下载逻辑，但清洗逻辑不用改——混在一起就得两个都碰
- 下载失败想重跑，但清洗逻辑可能已经跑了一半，状态不一致
- 代码难以测试和维护

**面试怎么讲**：我的数据工程分三个独立脚本：下载、清洗、构建。任何一步出问题可以单独重跑，不影响其他步骤。这是工程上的最佳实践。

### 2. 为什么用 while url 而不是 for 循环？

**决策**：用 `while url:` 而不是 `for page in range(N):`

**原因**：
- 我们不知道总共有多少页（API 没有提供总页数）
- `while url:` 会在 `next` 为 `None` 时自动停止，不需要手动判断
- 更符合"分页 API"的语义

### 3. 为什么必须加 time.sleep(0.5)？

**决策**：每次请求后延时 0.5 秒

**原因**：
- 如果每秒发几十个请求，服务器会认为你在 DDoS 攻击，直接封 IP
- 0.5 秒 = 每秒 2 个请求，是一个礼貌且安全的速率
- 这是爬虫的基本礼仪

**不加会怎样**：可能跑到一半被封 IP，前面下载的数据白费。

### 4. 为什么用 extend 而不是 append？

**决策**：`all_results.extend(data["results"])`

**原因**：
- `extend` 把列表里的元素逐个加进去：`[1,2] + [3,4] = [1,2,3,4]`
- `append` 把整个列表作为一个元素加进去：`[1,2] + [3,4] = [1,2,[3,4]]`
- 我们要的是"把每一页的结果合并成一个大列表"

### 5. 为什么用 with open？

**决策**：`with open(...) as f:` 而不是 `f = open(...); ...; f.close()`

**原因**：
- `with` 是上下文管理器，即使中间出错，文件也会自动关闭
- 手动 `close()` 容易忘记，导致文件损坏或资源泄漏
- 这是 Python 的惯用写法

## 遇到的坑和解决方法

### 坑 1：中文括号导致 f-string 不生效

**错误代码**：
```python
print(f"请求失败：（resp.status_code）")
```

**现象**：输出 `请求失败：（resp.status_code）` 而不是 `请求失败：404`

**原因**：f-string 只识别花括号 `{}`，中文括号 `（）` 会原样输出

**解决**：改成 `print(f"请求失败：{resp.status_code}")`

### 坑 2：save_data 没有参数

**错误代码**：
```python
def save_data():
    json.dump(, f, ...)  # 第一个参数是空的
```

**原因**：函数定义时忘记加参数，调用时也没传参数

**解决**：
```python
def save_data(data):
    json.dump(data, f, ...)

# 调用时
data = download_all_evals()
save_data(data)
```

### 坑 3：函数没有 return

**错误代码**：
```python
def download_all_evals():
    all_results = []
    ...
    # 忘记 return
```

**现象**：`data = download_all_evals()` 得到的是 `None`

**解决**：函数最后加 `return all_results`

### 坑 4：PWC API 已迁移（2026-02-13 发现）

**现象**：运行脚本报 `JSONDecodeError: Expecting value: line 1 column 1 (char 0)`

**排查过程**：
1. 第一反应：`resp.json()` 解析失败，说明响应不是 JSON
2. 加了 `try-except` 打印 `resp.text[:200]`，发现返回的是 `<!doctype html>` -- HTML 页面
3. 用 WebFetch 测试 API URL，发现 302 重定向到 `huggingface.co/papers/trending`
4. 结论：PWC API 已经迁移/关闭，需要改用 HuggingFace datasets 库

**中间踩的坑**：
- 第一次加 `try-except` 时，`except` 块里没加 `break`，导致程序继续执行到 `all_results.extend(data["results"])`，报 `UnboundLocalError: local variable 'data' referenced before assignment`
- 原因：`try` 里 `resp.json()` 失败了，`data` 没被赋值，但 `except` 没 `break`，循环继续，后面引用了未定义的 `data`

**教训**：
- API 会迁移、会下线，这是真实工作中常见的坑
- debug 三步法：看错误信息 → 打印中间结果 → 定位根因
- `try-except` 里如果要终止流程，必须加 `break` 或 `return`

**解决方案**：改用 `from datasets import load_dataset` 从 HuggingFace 下载数据

**最终修复**：
1. 数据集 ID：`pwc-archive/evaluation-tables`（PWC 关站前的官方存档，2025-07-28 快照）
2. `load_dataset(..., split="train")` 返回的是 `Dataset` 不是 `DatasetDict`，不能用 `.keys()`
3. `ds.to_list()` 对嵌套结构极慢会卡住，改用 `ds.to_json()` 直接导出
4. 数据集含 2254 条记录，字段：task, categories, description, subtasks, synonyms, source_link, datasets

## 关键代码片段讲解

### 分页下载的核心逻辑

```python
url = API_URL  # 第一次是真实 URL
while url:     # url 不是 None 就继续
    resp = requests.get(url)
    data = resp.json()
    all_results.extend(data["results"])
    url = data["next"]  # 最后一页时 next 是 None，循环停止
```

**为什么这样写**：Python 里 `None` 在布尔上下文中是 `False`，所以 `while url` 会在 `url = None` 时自动停止。

### 错误处理

```python
if resp.status_code != 200:
    print(f"请求失败：{resp.status_code}")
    break
```

**为什么这样写**：网络请求可能失败（服务器挂了、网络断了）。检查状态码，不是 200 就停止，避免后续代码崩溃。

### JSON 保存

```python
json.dump(data, f, ensure_ascii=False, indent=2)
```

**参数解释**：
- `ensure_ascii=False`：中文不转成 `\uXXXX`，直接保存中文
- `indent=2`：格式化输出，每层缩进 2 个空格，方便人类阅读

## 面试怎么讲这个模块（30 秒）

"我的数据工程第一步是从 Papers with Code API 下载原始数据。用 while 循环处理分页，每次请求后延时 0.5 秒避免被封 IP。下载和清洗分离，任何一步出问题可以单独重跑。遇到的坑是 f-string 用了中文括号导致变量不替换，还有函数忘记 return。最终下载了约 X 万条评测记录，保存为 JSON 供后续处理。"

## 验收标准

- [x] 运行 `python scripts/01_download_pwc.py` 不报错
- [ ] 输出包含 "已保存 N 条记录到 ..."（N > 0）-- 受阻：PWC API 已迁移
- [ ] 文件 `data/raw/pwc_eval.json` 存在且可被 `json.load()` 正常读取 -- 受阻
- [x] 代码遵循"下载和清洗分离"原则

> 状态：受阻。PWC API 302 重定向到 HuggingFace，需改用 datasets 库重新实现。

## 下一步

完成 `02_build_ground_truth.py`，从原始数据中提取、清洗、构建 ground truth。
