---
name: academic-paper-analyzer
description: Comprehensive academic paper analysis toolkit for extracting metadata, abstracts, tables, data, and references from PDF research papers. Optimized for engineering and technical papers. This skill should be used when Codex needs to analyze, extract information from, or process academic research papers in PDF format.
---

# Academic Paper Analyzer

## Overview

This skill provides specialized workflows for analyzing academic research papers, particularly in engineering and technical domains. It enables extraction of key information including metadata, abstracts, tables, experimental data, and reference lists from PDF documents.

## When to Use This Skill

Use this skill when:
- Analyzing academic research papers in PDF format
- Extracting structured information from papers (metadata, abstracts, tables)
- Processing multiple papers for comparative analysis
- Identifying key findings, methods, and references from technical papers
- Converting paper content into structured formats (tables, summaries, data exports)

## Core Capabilities

### 1. Extract Paper Metadata

Extract bibliographic information from papers:
- Title, authors, publication date
- Journal/conference name and volume/issue
- DOI and other identifiers
- Keywords and subject classifications

**Python Implementation:**
```python
import pdfplumber
from pypdf import PdfReader

def extract_metadata(pdf_path):
    """Extract metadata from PDF"""
    reader = PdfReader(pdf_path)
    metadata = reader.metadata

    result = {
        'title': metadata.get('/Title', 'N/A'),
        'author': metadata.get('/Author', 'N/A'),
        'subject': metadata.get('/Subject', 'N/A'),
        'creator': metadata.get('/Creator', 'N/A'),
        'creation_date': metadata.get('/CreationDate', 'N/A'),
    }
    return result
```

### 2. Extract and Analyze Abstracts

Automatically identify and extract paper abstracts:
- Locate abstract section in document
- Extract full abstract text
- Provide structured summary of research objectives, methods, and conclusions

**Workflow:**
1. Extract text from first 2-3 pages
2. Search for "Abstract" or "Summary" section
3. Extract text until "Introduction" or "1. Introduction"
4. Clean and format extracted text

### 3. Extract Tables and Data

Identify and extract tabular data from papers:
- Detect tables in document
- Convert to structured formats (CSV, JSON, Excel)
- Preserve table headers and data relationships
- Extract experimental results and measurements

**Python Implementation:**
```python
import pdfplumber
import pandas as pd

def extract_tables(pdf_path):
    """Extract all tables from PDF"""
    tables_data = []

    with pdfplumber.open(pdf_path) as pdf:
        for page_num, page in enumerate(pdf.pages, 1):
            tables = page.extract_tables()
            for table_idx, table in enumerate(tables):
                if table:
                    df = pd.DataFrame(table[1:], columns=table[0])
                    tables_data.append({
                        'page': page_num,
                        'table_index': table_idx,
                        'data': df
                    })

    return tables_data
```

### 4. Extract References

Identify and extract the reference/bibliography section:
- Locate references section
- Parse individual citations
- Extract author names, publication year, titles
- Identify citation format (APA, IEEE, etc.)

**Workflow:**
1. Search for "References", "Bibliography", or "Works Cited"
2. Extract text from that section to end of document
3. Parse individual citations
4. Structure as list of references with metadata

### 5. Extract Key Sections

Identify and extract important paper sections:
- Introduction and research objectives
- Methodology and experimental setup
- Results and findings
- Conclusions and future work

## Usage Examples

### Extract Complete Paper Analysis

```python
from academic_paper_analyzer import PaperAnalyzer

analyzer = PaperAnalyzer("research_paper.pdf")

# Get all information
analysis = {
    'metadata': analyzer.extract_metadata(),
    'abstract': analyzer.extract_abstract(),
    'tables': analyzer.extract_tables(),
    'references': analyzer.extract_references(),
    'key_sections': analyzer.extract_key_sections()
}
```

### Batch Process Multiple Papers

```python
import os
from academic_paper_analyzer import PaperAnalyzer

pdf_folder = "./papers"
results = []

for pdf_file in os.listdir(pdf_folder):
    if pdf_file.endswith('.pdf'):
        analyzer = PaperAnalyzer(os.path.join(pdf_folder, pdf_file))
        results.append({
            'filename': pdf_file,
            'metadata': analyzer.extract_metadata(),
            'abstract': analyzer.extract_abstract()
        })
```

### Export to Structured Format

```python
import json

analyzer = PaperAnalyzer("paper.pdf")

# Export as JSON
export_data = {
    'metadata': analyzer.extract_metadata(),
    'abstract': analyzer.extract_abstract(),
    'tables': [t['data'].to_dict() for t in analyzer.extract_tables()],
    'references': analyzer.extract_references()
}

with open('paper_analysis.json', 'w') as f:
    json.dump(export_data, f, indent=2)
```

## Technical Details

### Required Libraries

- **pdfplumber** - Text and table extraction with layout preservation
- **pypdf** - PDF metadata and basic operations
- **pandas** - Data manipulation and export
- **reportlab** - PDF generation (optional, for creating reports)

### Installation

```bash
pip install pdfplumber pypdf pandas reportlab
```

### Supported PDF Types

- Text-based PDFs (searchable)
- Scanned PDFs with OCR (requires pytesseract and pdf2image)
- Password-protected PDFs (requires password)

### Limitations

- Scanned PDFs require OCR processing (slower)
- Complex table layouts may need manual verification
- Reference parsing depends on citation format consistency
- Some metadata may not be available in all PDFs

## Best Practices

1. **Validate Extracted Data** - Always verify extracted information, especially from complex layouts
2. **Handle Encoding Issues** - Use UTF-8 encoding for text extraction
3. **Preserve Context** - Keep track of page numbers and section locations
4. **Error Handling** - Implement fallbacks for missing sections or malformed data
5. **Performance** - For batch processing, consider parallel processing for large document sets

## References

For detailed implementation examples and advanced techniques, see:
- `references/extraction_patterns.md` - Common extraction patterns for academic papers
- `references/citation_formats.md` - Citation format specifications
- `scripts/paper_analyzer.py` - Complete implementation script

## Next Steps

- Use the provided scripts to analyze your papers
- Export results to your preferred format (JSON, CSV, Excel)
- Integrate with your research workflow or database
