---
name: tushare-complete
description: Tushare Pro 完整数据接口技能。用于获取 A股/港股/美股/基金/期货/债券/宏观数据，支持股票行情、财务报表、资金流向、两融与宏观指标查询，适合量化研究和财务分析。
allowed-tools:
  - Bash(python:*)
  - Read
---

# Tushare-Complete

本 skill 基于 Tushare Pro，提供完整市场数据查询能力（A 股、港股、美股、基金、期货、债券、宏观经济等）。

## 快速开始

### 1. Token 配置

优先使用环境变量 `TUSHARE_TOKEN`：

```bash
# Windows
setx TUSHARE_TOKEN "your_token_here"

# Linux/Mac
export TUSHARE_TOKEN="your_token_here"
```

或代码中显式传入：

```python
import tushare as ts
pro = ts.pro_api("your_token_here")
```

### 2. 验证依赖

检查 Python 环境：
```bash
python -c "import tushare, pandas; print('OK')"
```

如报错，安装依赖：
```bash
pip install tushare pandas
```

## 常见用法

### 股票列表

```python
import tushare as ts
pro = ts.pro_api()

df = pro.stock_basic(exchange='', list_status='L',
                     fields='ts_code,symbol,name,area,industry,list_date')
print(df.head())
```

### 日线行情

```python
df = pro.daily(ts_code='000001.SZ',
               start_date='20240101',
               end_date='20241231')
print(df.head())
```

### 财务数据示例

```python
df_balance = pro.balancesheet(ts_code='600000.SH',
                              start_date='20240101',
                              end_date='20241231')
print(df_balance[['ts_code', 'end_date', 'cip', 'total_assets']].head())

df_cashflow = pro.cashflow(ts_code='600000.SH',
                           start_date='20240101',
                           end_date='20241231')
print(df_cashflow[['ts_code', 'end_date', 'c_pay_acq_const_fiolta']].head())
```

## 结构与文档

- 主入口：`scripts/api_client.py`
- 快速手册：`QUICK_REFERENCE.md`
- 接口索引：`reference/README.md`
- 接口明细：`reference/接口文档/*.md`

> 说明：当前下载包内包含 220+ 个接口文档文件；可继续增量扩展。

## 适用场景

- 量化投资研究
- 财务分析与行业研究
- 宏观经济跟踪
- 资金流向与两融分析

## 参考链接

- Tushare 官方文档：https://tushare.pro/document/2
- API 测试工具：https://tushare.pro/document/1
