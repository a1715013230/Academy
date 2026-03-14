# Academic Paper Analyzer Skill

专门用于学术论文分析的综合工具包，支持元数据提取、摘要分析、表格数据提取和参考文献解析。

## 功能特性

### 核心功能
- **元数据提取** - 提取论文标题、作者、发表日期、关键词等
- **摘要提取与分析** - 自动定位和提取论文摘要
- **表格和数据提取** - 识别并提取论文中的表格数据
- **参考文献解析** - 提取并解析参考文献列表
- **关键章节提取** - 自动识别和提取论文的主要章节

### 支持的功能
- 单篇论文分析
- 批量处理多篇论文
- 多种输出格式（JSON、CSV、Excel）
- 工程/技术领域优化
- 引用格式识别（APA、IEEE、Chicago、Harvard）

## 安装

### 依赖项
```bash
pip install pdfplumber pypdf pandas reportlab openpyxl
```

### 可选依赖（用于OCR扫描PDF）
```bash
pip install pytesseract pdf2image
```

## 使用方法

### 单篇论文分析

```python
from paper_analyzer import PaperAnalyzer

# 初始化分析器
analyzer = PaperAnalyzer("research_paper.pdf")

# 提取元数据
metadata = analyzer.extract_metadata()
print(metadata)

# 提取摘要
abstract = analyzer.extract_abstract()
print(abstract)

# 提取表格
tables = analyzer.extract_tables()
for table in tables:
    print(f"Page {table['page']}: {table['rows']} rows, {table['columns']} columns")

# 提取参考文献
references = analyzer.extract_references()
print(f"Found {references['count']} references")

# 提取关键章节
sections = analyzer.extract_key_sections()
for section, info in sections.items():
    if info['found']:
        print(f"{section}: {info['length']} words")

# 生成完整报告
report = analyzer.generate_report(output_format='json')
```

### 命令行使用

```bash
# 分析单篇论文
python scripts/paper_analyzer.py input.pdf output.json

# 批量分析论文
python scripts/batch_analyzer.py ./papers_folder batch_results
```

### 批量处理多篇论文

```python
from batch_analyzer import BatchPaperAnalyzer

# 初始化批量分析器
batch = BatchPaperAnalyzer("./papers_folder")

# 分析所有论文
results = batch.analyze_all()

# 生成摘要
summary = batch.generate_summary(results)
batch.print_summary(summary)

# 导出结果
batch.export_to_json("results_full.json", results)
batch.export_to_csv("results_summary.csv", results)
batch.export_tables_to_excel("results_tables.xlsx", results)
```

## 输出格式

### JSON输出示例
```json
{
  "filename": "paper.pdf",
  "metadata": {
    "title": "Advanced Thermal Analysis in Composite Materials",
    "author": "John Smith, Mary Jones",
    "pages": 15,
    "keywords": "thermal analysis, composites, FEM"
  },
  "abstract": {
    "found": true,
    "abstract": "This paper presents...",
    "length": 150,
    "sentences": 5
  },
  "tables": [
    {
      "page": 3,
      "table_index": 0,
      "rows": 10,
      "columns": 5,
      "data": [...]
    }
  ],
  "references": {
    "found": true,
    "count": 25,
    "format": "IEEE",
    "references": [...]
  }
}
```

### CSV输出示例
```
Filename,Title,Authors,Pages,Abstract Found,Tables Count,References Count,Citation Format
paper1.pdf,Title 1,Author 1,15,True,3,25,IEEE
paper2.pdf,Title 2,Author 2,20,True,5,30,APA
```

## 参考文档

- `references/extraction_patterns.md` - 论文提取模式和常见章节标记
- `references/citation_formats.md` - 引用格式规范和解析模式

## 脚本说明

### paper_analyzer.py
主要分析脚本，包含PaperAnalyzer类和所有核心功能。

**主要方法：**
- `extract_metadata()` - 提取PDF元数据
- `extract_text()` - 提取所有文本
- `extract_abstract()` - 提取摘要
- `extract_tables()` - 提取表格
- `extract_references()` - 提取参考文献
- `extract_key_sections()` - 提取关键章节
- `generate_report()` - 生成完整报告

### batch_analyzer.py
批量处理脚本，用于同时处理多篇论文。

**主要方法：**
- `analyze_all()` - 分析文件夹中的所有论文
- `export_to_json()` - 导出为JSON格式
- `export_to_csv()` - 导出为CSV格式
- `export_tables_to_excel()` - 导出表格为Excel
- `generate_summary()` - 生成统计摘要

## 工程论文优化

该skill针对工程和技术领域论文进行了优化，包括：

- 识别常见的工程论文章节结构
- 支持技术术语和符号提取
- 优化表格和数据提取
- 识别常见的工程期刊和会议
- 支持技术引用格式（IEEE、ASME等）

## 限制和注意事项

1. **扫描PDF** - 扫描的PDF需要OCR处理，速度较慢
2. **复杂布局** - 复杂的多列布局可能需要手动验证
3. **引用解析** - 引用解析的准确性取决于格式一致性
4. **元数据** - 某些PDF可能缺少完整的元数据
5. **编码** - 使用UTF-8编码处理文本

## 常见问题

### Q: 如何处理扫描的PDF？
A: 安装pytesseract和pdf2image，脚本会自动检测并使用OCR。

### Q: 如何提高表格提取的准确性？
A: 使用pdfplumber的高级选项，或手动验证复杂表格。

### Q: 支持哪些引用格式？
A: 支持APA、IEEE、Chicago和Harvard格式的识别和解析。

### Q: 如何批量处理大量论文？
A: 使用batch_analyzer.py脚本，支持并行处理优化。

## 许可证

MIT License - 详见LICENSE.txt

## 贡献

欢迎提交问题和改进建议。

## 更新日志

### v1.0.0 (2025-01-20)
- 初始版本发布
- 支持元数据、摘要、表格、参考文献提取
- 批量处理功能
- 多格式输出支持
