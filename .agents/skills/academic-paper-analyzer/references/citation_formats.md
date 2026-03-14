# Citation Format Specifications

## APA Format (7th Edition)

### Basic Structure
`Author(s) (Year). Title of work. Publisher/Journal.`

### Journal Article
`Author, A. A., & Author, B. B. (Year). Title of article. Title of Journal, Volume(Issue), page range. https://doi.org/xxxxx`

Example:
`Smith, J., & Jones, M. (2020). Advanced thermal analysis in composite materials. Journal of Engineering Materials, 45(3), 234-256. https://doi.org/10.1234/jem.2020.45.3`

### Conference Paper
`Author, A. A. (Year). Title of paper. In Proceedings of Conference Name (pp. page range). Publisher.`

Example:
`Chen, L. (2021). Finite element modeling of heat transfer. In Proceedings of the International Conference on Computational Methods (pp. 123-135). IEEE.`

### Book
`Author, A. A. (Year). Title of book. Publisher.`

### Edited Book Chapter
`Author, A. A. (Year). Title of chapter. In B. B. Editor (Ed.), Title of book (pp. page range). Publisher.`

## IEEE Format

### Basic Structure
`[#] Initial(s). Surname, "Title," Publication, vol. #, no. #, pp. #–#, Month Year, doi: xxxxx.`

### Journal Article
`[1] J. Smith and M. Jones, "Advanced thermal analysis in composite materials," Journal of Engineering Materials, vol. 45, no. 3, pp. 234–256, Mar. 2020, doi: 10.1234/jem.2020.45.3.`

### Conference Paper
`[2] L. Chen, "Finite element modeling of heat transfer," in Proceedings of the International Conference on Computational Methods, 2021, pp. 123–135, doi: 10.1234/iccm.2021.`

### Book
`[3] A. Author, Title of Book. Publisher, Year.`

### Website
`[4] Author, "Title of webpage," Website Name, Accessed: Month Day, Year. [Online]. Available: URL`

## Chicago Format (Notes and Bibliography)

### Journal Article
`Author First Name Last Name, "Title of Article," Title of Journal Volume, no. Issue (Year): page numbers.`

Example:
`John Smith and Mary Jones, "Advanced Thermal Analysis in Composite Materials," Journal of Engineering Materials 45, no. 3 (2020): 234-256.`

### Book
`Author First Name Last Name, Title of Book (Publisher, Year).`

### Edited Book Chapter
`Author First Name Last Name, "Title of Chapter," in Title of Book, ed. Editor First Name Last Name (Publisher, Year), page numbers.`

## Harvard Format

### Journal Article
`Author(s) surname, initials. (Year) 'Title of article', Title of Journal, Volume(Issue), pp. page range. doi: xxxxx`

Example:
`Smith, J. and Jones, M. (2020) 'Advanced thermal analysis in composite materials', Journal of Engineering Materials, 45(3), pp. 234-256. doi: 10.1234/jem.2020.45.3`

### Book
`Author(s) surname, initials. (Year) Title of book. Edition (if not first). Place of publication: Publisher.`

### Conference Paper
`Author(s) surname, initials. (Year) 'Title of paper', in Title of Conference Proceedings. Place of publication: Publisher, pp. page range.`

## Citation Parsing Patterns

### Author Extraction
- Pattern: `Surname, Initial(s).` or `Initial(s). Surname`
- Multiple authors separated by: `and`, `&`, `,`
- Corporate authors: Enclosed in brackets or all caps

### Year Extraction
- Pattern: `(YYYY)` or `YYYY` or `Month Year`
- Range: `YYYY-YYYY` or `YYYY–YYYY`

### Title Extraction
- Enclosed in: Quotes `"..."` or italics
- Ends with: Period, comma, or journal name

### Journal/Publication Extraction
- Italicized or in caps
- Followed by: Volume number, issue number, or page range

### DOI Extraction
- Pattern: `doi: 10.xxxx/xxxxx` or `https://doi.org/10.xxxx/xxxxx`
- Standardized format: `10.` followed by registrant code and suffix

## Common Citation Abbreviations

### Months
- Jan., Feb., Mar., Apr., May, June, July, Aug., Sept., Oct., Nov., Dec.

### Journal Title Abbreviations
- IEEE Trans. = IEEE Transactions
- Proc. = Proceedings
- J. = Journal
- Int'l = International
- Conf. = Conference

### Publisher Abbreviations
- Univ. = University
- Press = University Press
- Inc. = Incorporated
- Ltd. = Limited

## Citation Validation

### Valid Citation Indicators
- Contains author name(s)
- Contains publication year
- Contains title or publication name
- Follows recognized format pattern

### Invalid/Incomplete Citations
- Missing author or year
- Incomplete title
- Malformed DOI
- Inconsistent formatting

## Format Detection Algorithm

```python
def detect_citation_format(citation_text):
    """Detect citation format from text"""

    # IEEE: Starts with [number]
    if citation_text.strip().startswith('[') and ']' in citation_text[:5]:
        return 'IEEE'

    # APA: Author (Year) pattern
    if '(' in citation_text and ')' in citation_text:
        if any(year in citation_text for year in range(1900, 2100)):
            return 'APA'

    # Chicago: Author, "Title" pattern
    if '"' in citation_text or "'" in citation_text:
        return 'Chicago'

    # Harvard: Similar to APA
    if '(' in citation_text and ')' in citation_text:
        return 'Harvard'

    return 'Unknown'
```

## Engineering Paper Citation Patterns

### Common Engineering Journals
- IEEE Transactions on...
- Journal of Engineering Mechanics
- Computational Materials Science
- Finite Elements in Analysis and Design
- International Journal of Heat and Mass Transfer

### Common Engineering Conferences
- ASME International Conference
- IEEE International Conference
- ICME (International Conference on Mechanical Engineering)
- ICCM (International Conference on Computational Methods)

### Common Engineering Publishers
- IEEE
- ASME
- Elsevier
- Springer
- Wiley
