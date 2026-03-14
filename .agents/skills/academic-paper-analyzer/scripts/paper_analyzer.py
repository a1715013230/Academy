#!/usr/bin/env python3
"""
Academic Paper Analyzer

Comprehensive toolkit for extracting and analyzing academic research papers.
Supports metadata extraction, abstract analysis, table extraction, and reference parsing.
"""

import os
import re
import json
from pathlib import Path
from typing import Dict, List, Optional, Tuple
import pdfplumber
from pypdf import PdfReader
import pandas as pd


class PaperAnalyzer:
    """Main class for analyzing academic papers"""

    def __init__(self, pdf_path: str):
        """Initialize analyzer with PDF file path"""
        self.pdf_path = pdf_path
        if not os.path.exists(pdf_path):
            raise FileNotFoundError(f"PDF file not found: {pdf_path}")

    def extract_metadata(self) -> Dict:
        """Extract metadata from PDF"""
        try:
            reader = PdfReader(self.pdf_path)
            metadata = reader.metadata

            result = {
                'title': metadata.get('/Title', 'N/A') if metadata else 'N/A',
                'author': metadata.get('/Author', 'N/A') if metadata else 'N/A',
                'subject': metadata.get('/Subject', 'N/A') if metadata else 'N/A',
                'keywords': metadata.get('/Keywords', 'N/A') if metadata else 'N/A',
                'creator': metadata.get('/Creator', 'N/A') if metadata else 'N/A',
                'producer': metadata.get('/Producer', 'N/A') if metadata else 'N/A',
                'creation_date': metadata.get('/CreationDate', 'N/A') if metadata else 'N/A',
                'modification_date': metadata.get('/ModDate', 'N/A') if metadata else 'N/A',
                'pages': len(reader.pages)
            }
            return result
        except Exception as e:
            return {'error': str(e)}

    def extract_text(self, max_pages: Optional[int] = None) -> str:
        """Extract all text from PDF"""
        text = ""
        try:
            with pdfplumber.open(self.pdf_path) as pdf:
                pages_to_process = pdf.pages[:max_pages] if max_pages else pdf.pages
                for page in pages_to_process:
                    text += page.extract_text() or ""
                    text += "\n"
        except Exception as e:
            return f"Error extracting text: {str(e)}"
        return text

    def extract_abstract(self) -> Dict:
        """Extract and analyze abstract from paper"""
        try:
            # Extract text from first few pages
            text = self.extract_text(max_pages=3)

            # Find abstract section
            abstract_match = re.search(
                r'(?:abstract|summary|synopsis)\s*:?\s*\n(.*?)(?:\n(?:introduction|1\.|keywords|index terms))',
                text,
                re.IGNORECASE | re.DOTALL
            )

            if abstract_match:
                abstract_text = abstract_match.group(1).strip()
                # Clean up text
                abstract_text = self._clean_text(abstract_text)

                return {
                    'found': True,
                    'abstract': abstract_text,
                    'length': len(abstract_text.split()),
                    'sentences': len(re.split(r'[.!?]+', abstract_text))
                }
            else:
                return {
                    'found': False,
                    'message': 'Abstract section not found'
                }
        except Exception as e:
            return {'error': str(e)}

    def extract_tables(self) -> List[Dict]:
        """Extract all tables from PDF"""
        tables_data = []
        try:
            with pdfplumber.open(self.pdf_path) as pdf:
                for page_num, page in enumerate(pdf.pages, 1):
                    tables = page.extract_tables()
                    for table_idx, table in enumerate(tables):
                        if table and len(table) > 0:
                            # Convert to DataFrame
                            try:
                                if len(table) > 1:
                                    df = pd.DataFrame(table[1:], columns=table[0])
                                else:
                                    df = pd.DataFrame(table)

                                tables_data.append({
                                    'page': page_num,
                                    'table_index': table_idx,
                                    'rows': len(df),
                                    'columns': len(df.columns),
                                    'data': df.to_dict('records'),
                                    'csv': df.to_csv(index=False)
                                })
                            except Exception as e:
                                tables_data.append({
                                    'page': page_num,
                                    'table_index': table_idx,
                                    'error': f'Failed to parse table: {str(e)}'
                                })
        except Exception as e:
            return [{'error': str(e)}]

        return tables_data

    def extract_references(self) -> Dict:
        """Extract references/bibliography section"""
        try:
            text = self.extract_text()

            # Find references section
            ref_match = re.search(
                r'(?:references|bibliography|works cited|literature cited)\s*\n(.*?)(?:\Z|appendix)',
                text,
                re.IGNORECASE | re.DOTALL
            )

            if ref_match:
                ref_text = ref_match.group(1).strip()
                references = self._parse_references(ref_text)

                return {
                    'found': True,
                    'count': len(references),
                    'references': references,
                    'format': self._detect_citation_format(ref_text)
                }
            else:
                return {
                    'found': False,
                    'message': 'References section not found'
                }
        except Exception as e:
            return {'error': str(e)}

    def extract_key_sections(self) -> Dict:
        """Extract key sections from paper"""
        text = self.extract_text()
        sections = {}

        section_patterns = {
            'introduction': r'(?:introduction|1\.|background)\s*\n(.*?)(?:\n(?:literature|related|methods|2\.))',
            'methods': r'(?:methods?|methodology|experimental setup|2\.)\s*\n(.*?)(?:\n(?:results|findings|3\.))',
            'results': r'(?:results?|findings|3\.)\s*\n(.*?)(?:\n(?:discussion|analysis|4\.))',
            'discussion': r'(?:discussion|analysis|4\.)\s*\n(.*?)(?:\n(?:conclusion|5\.))',
            'conclusion': r'(?:conclusion|conclusions?|summary|5\.)\s*\n(.*?)(?:\n(?:references|acknowledgments))',
        }

        for section_name, pattern in section_patterns.items():
            match = re.search(pattern, text, re.IGNORECASE | re.DOTALL)
            if match:
                section_text = self._clean_text(match.group(1))
                sections[section_name] = {
                    'found': True,
                    'length': len(section_text.split()),
                    'preview': section_text[:500] + '...' if len(section_text) > 500 else section_text
                }
            else:
                sections[section_name] = {'found': False}

        return sections

    def generate_report(self, output_format: str = 'json') -> str:
        """Generate comprehensive analysis report"""
        report = {
            'filename': os.path.basename(self.pdf_path),
            'metadata': self.extract_metadata(),
            'abstract': self.extract_abstract(),
            'tables': self.extract_tables(),
            'references': self.extract_references(),
            'key_sections': self.extract_key_sections()
        }

        if output_format == 'json':
            return json.dumps(report, indent=2, ensure_ascii=False)
        elif output_format == 'dict':
            return report
        else:
            raise ValueError(f"Unsupported format: {output_format}")

    # Helper methods

    @staticmethod
    def _clean_text(text: str) -> str:
        """Clean extracted text"""
        # Remove extra whitespace
        text = ' '.join(text.split())
        # Remove common artifacts
        text = text.replace('\x00', '')
        # Fix hyphenated words
        text = re.sub(r'-\s+', '', text)
        return text.strip()

    @staticmethod
    def _parse_references(ref_text: str) -> List[Dict]:
        """Parse individual references from reference section"""
        references = []

        # Split by common reference delimiters
        ref_lines = re.split(r'\n(?=\[|\d+\.|[A-Z])', ref_text)

        for ref in ref_lines:
            ref = ref.strip()
            if ref:
                # Extract basic information
                ref_dict = {
                    'full_text': ref,
                    'authors': PaperAnalyzer._extract_authors(ref),
                    'year': PaperAnalyzer._extract_year(ref),
                    'title': PaperAnalyzer._extract_title(ref),
                    'doi': PaperAnalyzer._extract_doi(ref)
                }
                references.append(ref_dict)

        return references

    @staticmethod
    def _extract_authors(ref_text: str) -> List[str]:
        """Extract author names from reference"""
        # Pattern for author names
        author_pattern = r'([A-Z][a-z]+(?:\s+[A-Z][a-z]+)*(?:\s+[A-Z]\.)?)'
        matches = re.findall(author_pattern, ref_text[:200])  # Check first 200 chars
        return matches[:5] if matches else []  # Return up to 5 authors

    @staticmethod
    def _extract_year(ref_text: str) -> Optional[str]:
        """Extract publication year from reference"""
        year_match = re.search(r'\(?(19|20)\d{2}\)?', ref_text)
        return year_match.group(0) if year_match else None

    @staticmethod
    def _extract_title(ref_text: str) -> Optional[str]:
        """Extract title from reference"""
        # Try to find quoted title
        title_match = re.search(r'"([^"]+)"', ref_text)
        if title_match:
            return title_match.group(1)
        # Try to find title in italics or after author
        title_match = re.search(r'[.]\s+([A-Z][^.]+[.])(?:\s+[A-Z])', ref_text)
        if title_match:
            return title_match.group(1)
        return None

    @staticmethod
    def _extract_doi(ref_text: str) -> Optional[str]:
        """Extract DOI from reference"""
        doi_match = re.search(r'(?:doi|DOI)[\s:]*(?:https?://doi\.org/)?(\d+\.\d+/[^\s]+)', ref_text)
        return doi_match.group(1) if doi_match else None

    @staticmethod
    def _detect_citation_format(ref_text: str) -> str:
        """Detect citation format from reference text"""
        # IEEE: Starts with [number]
        if re.search(r'^\s*\[\d+\]', ref_text, re.MULTILINE):
            return 'IEEE'

        # APA: Author (Year) pattern
        if re.search(r'[A-Z][a-z]+,?\s+[A-Z]\.?\s*\(\d{4}\)', ref_text):
            return 'APA'

        # Chicago: Author, "Title" pattern
        if re.search(r'"[^"]+"', ref_text):
            return 'Chicago'

        return 'Unknown'


def main():
    """Example usage"""
    import sys

    if len(sys.argv) < 2:
        print("Usage: python paper_analyzer.py <pdf_file> [output_file]")
        sys.exit(1)

    pdf_file = sys.argv[1]
    output_file = sys.argv[2] if len(sys.argv) > 2 else None

    try:
        analyzer = PaperAnalyzer(pdf_file)
        report = analyzer.generate_report(output_format='json')

        if output_file:
            with open(output_file, 'w', encoding='utf-8') as f:
                f.write(report)
            print(f"Report saved to: {output_file}")
        else:
            print(report)

    except Exception as e:
        print(f"Error: {str(e)}", file=sys.stderr)
        sys.exit(1)


if __name__ == '__main__':
    main()
