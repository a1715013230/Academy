#!/usr/bin/env python3
"""
Batch Paper Analyzer

Process multiple academic papers and generate comparative analysis.
"""

import os
import json
import csv
from pathlib import Path
from typing import List, Dict
from paper_analyzer import PaperAnalyzer


class BatchPaperAnalyzer:
    """Batch processing for multiple papers"""

    def __init__(self, folder_path: str):
        """Initialize with folder containing PDF files"""
        self.folder_path = folder_path
        self.pdf_files = self._find_pdf_files()

    def _find_pdf_files(self) -> List[str]:
        """Find all PDF files in folder"""
        pdf_files = []
        for file in os.listdir(self.folder_path):
            if file.lower().endswith('.pdf'):
                pdf_files.append(os.path.join(self.folder_path, file))
        return sorted(pdf_files)

    def analyze_all(self) -> List[Dict]:
        """Analyze all papers in folder"""
        results = []

        for pdf_file in self.pdf_files:
            print(f"Processing: {os.path.basename(pdf_file)}")
            try:
                analyzer = PaperAnalyzer(pdf_file)
                report = analyzer.generate_report(output_format='dict')
                report['filename'] = os.path.basename(pdf_file)
                results.append(report)
            except Exception as e:
                results.append({
                    'filename': os.path.basename(pdf_file),
                    'error': str(e)
                })

        return results

    def export_to_json(self, output_file: str, results: List[Dict]):
        """Export results to JSON"""
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(results, f, indent=2, ensure_ascii=False)
        print(f"JSON report saved to: {output_file}")

    def export_to_csv(self, output_file: str, results: List[Dict]):
        """Export metadata summary to CSV"""
        with open(output_file, 'w', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)

            # Write header
            writer.writerow([
                'Filename',
                'Title',
                'Authors',
                'Pages',
                'Abstract Found',
                'Tables Count',
                'References Count',
                'Citation Format'
            ])

            # Write data
            for result in results:
                if 'error' not in result:
                    metadata = result.get('metadata', {})
                    abstract = result.get('abstract', {})
                    tables = result.get('tables', [])
                    references = result.get('references', {})

                    writer.writerow([
                        result.get('filename', 'N/A'),
                        metadata.get('title', 'N/A'),
                        metadata.get('author', 'N/A'),
                        metadata.get('pages', 'N/A'),
                        abstract.get('found', False),
                        len([t for t in tables if 'error' not in t]),
                        references.get('count', 0),
                        references.get('format', 'Unknown')
                    ])

        print(f"CSV report saved to: {output_file}")

    def export_tables_to_excel(self, output_file: str, results: List[Dict]):
        """Export all extracted tables to Excel"""
        try:
            import openpyxl
            from openpyxl.utils.dataframe import dataframe_to_rows
            import pandas as pd
        except ImportError:
            print("openpyxl and pandas required for Excel export")
            return

        with pd.ExcelWriter(output_file, engine='openpyxl') as writer:
            sheet_num = 1

            for result in results:
                if 'error' not in result:
                    tables = result.get('tables', [])
                    for table_info in tables:
                        if 'error' not in table_info:
                            try:
                                df = pd.DataFrame(table_info['data'])
                                sheet_name = f"Table_{sheet_num}"
                                df.to_excel(writer, sheet_name=sheet_name, index=False)
                                sheet_num += 1
                            except Exception as e:
                                print(f"Failed to export table: {str(e)}")

        print(f"Excel report saved to: {output_file}")

    def generate_summary(self, results: List[Dict]) -> Dict:
        """Generate summary statistics"""
        summary = {
            'total_papers': len(self.pdf_files),
            'successfully_processed': 0,
            'failed': 0,
            'total_pages': 0,
            'total_tables': 0,
            'total_references': 0,
            'papers_with_abstract': 0,
            'citation_formats': {}
        }

        for result in results:
            if 'error' not in result:
                summary['successfully_processed'] += 1
                metadata = result.get('metadata', {})
                summary['total_pages'] += metadata.get('pages', 0)

                abstract = result.get('abstract', {})
                if abstract.get('found'):
                    summary['papers_with_abstract'] += 1

                tables = result.get('tables', [])
                summary['total_tables'] += len([t for t in tables if 'error' not in t])

                references = result.get('references', {})
                summary['total_references'] += references.get('count', 0)

                fmt = references.get('format', 'Unknown')
                summary['citation_formats'][fmt] = summary['citation_formats'].get(fmt, 0) + 1
            else:
                summary['failed'] += 1

        return summary

    def print_summary(self, summary: Dict):
        """Print summary to console"""
        print("\n" + "="*50)
        print("BATCH ANALYSIS SUMMARY")
        print("="*50)
        print(f"Total papers: {summary['total_papers']}")
        print(f"Successfully processed: {summary['successfully_processed']}")
        print(f"Failed: {summary['failed']}")
        print(f"Total pages: {summary['total_pages']}")
        print(f"Total tables extracted: {summary['total_tables']}")
        print(f"Total references: {summary['total_references']}")
        print(f"Papers with abstract: {summary['papers_with_abstract']}")
        print(f"Citation formats: {summary['citation_formats']}")
        print("="*50 + "\n")


def main():
    """Example usage"""
    import sys

    if len(sys.argv) < 2:
        print("Usage: python batch_analyzer.py <folder_path> [output_prefix]")
        sys.exit(1)

    folder_path = sys.argv[1]
    output_prefix = sys.argv[2] if len(sys.argv) > 2 else "batch_analysis"

    if not os.path.isdir(folder_path):
        print(f"Error: Folder not found: {folder_path}")
        sys.exit(1)

    try:
        batch_analyzer = BatchPaperAnalyzer(folder_path)

        if not batch_analyzer.pdf_files:
            print(f"No PDF files found in: {folder_path}")
            sys.exit(1)

        print(f"Found {len(batch_analyzer.pdf_files)} PDF files")
        print("Starting analysis...\n")

        results = batch_analyzer.analyze_all()

        # Generate summary
        summary = batch_analyzer.generate_summary(results)
        batch_analyzer.print_summary(summary)

        # Export results
        batch_analyzer.export_to_json(f"{output_prefix}_full.json", results)
        batch_analyzer.export_to_csv(f"{output_prefix}_summary.csv", results)

        try:
            batch_analyzer.export_tables_to_excel(f"{output_prefix}_tables.xlsx", results)
        except Exception as e:
            print(f"Excel export skipped: {str(e)}")

        print("Analysis complete!")

    except Exception as e:
        print(f"Error: {str(e)}", file=sys.stderr)
        sys.exit(1)


if __name__ == '__main__':
    main()
