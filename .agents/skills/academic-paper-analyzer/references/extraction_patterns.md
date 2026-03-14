# Academic Paper Extraction Patterns

## Common Section Markers

### Abstract Section
- Markers: "Abstract", "Summary", "Synopsis"
- Typically located: First 1-3 pages
- Ends before: "Introduction", "1. Introduction", "1 Introduction"

### Introduction Section
- Markers: "Introduction", "1. Introduction", "Background"
- Contains: Research motivation, problem statement, objectives
- Ends before: "Literature Review", "Related Work", "2. Methods"

### Methods/Methodology Section
- Markers: "Methods", "Methodology", "Experimental Setup", "2. Methods"
- Contains: Experimental design, procedures, materials
- Ends before: "Results", "Findings", "3. Results"

### Results Section
- Markers: "Results", "Findings", "Experimental Results", "3. Results"
- Contains: Data, measurements, observations
- Often includes: Tables, figures, graphs
- Ends before: "Discussion", "Analysis", "4. Discussion"

### Discussion Section
- Markers: "Discussion", "Analysis", "Interpretation"
- Contains: Interpretation of results, comparison with literature
- Ends before: "Conclusion", "Future Work", "5. Conclusion"

### Conclusion Section
- Markers: "Conclusion", "Conclusions", "Summary", "Future Work"
- Contains: Key findings, implications, recommendations
- Ends before: "References", "Bibliography"

### References Section
- Markers: "References", "Bibliography", "Works Cited", "Literature Cited"
- Typically at: End of document
- Format: Varies (APA, IEEE, Chicago, etc.)

## Table Detection Patterns

### Table Characteristics
- Structured rows and columns
- Headers typically in first row
- Consistent column alignment
- Often preceded by "Table X:" or "Table X."

### Common Table Types in Technical Papers
1. **Experimental Results** - Measurements, parameters, outcomes
2. **Comparison Tables** - Method comparison, literature review
3. **Parameter Tables** - Material properties, settings
4. **Performance Metrics** - Accuracy, efficiency, timing

## Citation Format Recognition

### APA Format
Pattern: `Author(s) (Year). Title. Journal, Volume(Issue), pages.`
Example: `Smith, J., & Jones, M. (2020). Research title. Journal Name, 15(3), 123-145.`

### IEEE Format
Pattern: `[#] Initial(s). Surname, "Title," Journal, vol. #, no. #, pp. #-#, Month Year.`
Example: `[1] J. Smith and M. Jones, "Research title," Journal Name, vol. 15, no. 3, pp. 123–145, Mar. 2020.`

### Chicago Format
Pattern: `Author(s). "Title." Journal Volume, no. Issue (Year): pages.`
Example: `Smith, John, and Mary Jones. "Research title." Journal Name 15, no. 3 (2020): 123-145.`

## Text Extraction Challenges

### Challenge: Multi-column Layout
- Solution: Use pdfplumber with layout preservation
- Alternative: Extract by coordinates if layout is consistent

### Challenge: Headers and Footers
- Solution: Filter out repeated text across pages
- Alternative: Extract from specific page regions

### Challenge: Figures and Captions
- Solution: Detect figure captions separately
- Alternative: Use OCR for figure text

### Challenge: Mathematical Equations
- Solution: Preserve as text or extract coordinates
- Alternative: Use specialized equation recognition

## Data Cleaning Patterns

### Common Issues
1. Extra whitespace and line breaks
2. Hyphenated words split across lines
3. Special characters and encoding issues
4. Page numbers and headers in extracted text

### Cleaning Workflow
```python
def clean_text(text):
    # Remove extra whitespace
    text = ' '.join(text.split())

    # Fix hyphenated words
    text = text.replace('- \n', '')

    # Remove common artifacts
    text = text.replace('\x00', '')

    return text.strip()
```

## Metadata Extraction Patterns

### PDF Metadata Fields
- Title: `/Title`
- Author: `/Author`
- Subject: `/Subject`
- Keywords: `/Keywords`
- Creator: `/Creator`
- Producer: `/Producer`
- Creation Date: `/CreationDate`
- Modification Date: `/ModDate`

### Fallback Extraction
If PDF metadata is incomplete:
1. Extract title from first page
2. Extract authors from first page or header
3. Search for publication date in text
4. Extract keywords from abstract or metadata

## Engineering Paper Specific Patterns

### Common Sections in Engineering Papers
1. Problem Statement
2. Literature Review
3. Theoretical Framework
4. Experimental Design
5. Results and Analysis
6. Conclusions and Recommendations

### Common Data Types
- Numerical measurements and calculations
- Material properties and specifications
- Performance metrics and benchmarks
- Simulation parameters and results
- Comparative analysis tables

### Common Figures
- Graphs and plots (performance, trends)
- Diagrams (system architecture, process flow)
- Photographs (experimental setup, results)
- Schematics (circuit, mechanical design)
