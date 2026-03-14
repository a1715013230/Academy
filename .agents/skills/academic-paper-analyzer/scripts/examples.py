#!/usr/bin/env python3
"""
Usage Examples for Academic Paper Analyzer

This file demonstrates various ways to use the academic paper analyzer skill.
"""

from paper_analyzer import PaperAnalyzer
from batch_analyzer import BatchPaperAnalyzer
import json


# Example 1: Basic Single Paper Analysis
def example_basic_analysis():
    """Extract basic information from a single paper"""
    print("=" * 60)
    print("Example 1: Basic Single Paper Analysis")
    print("=" * 60)

    pdf_path = "sample_paper.pdf"

    try:
        analyzer = PaperAnalyzer(pdf_path)

        # Extract metadata
        print("\n1. Metadata:")
        metadata = analyzer.extract_metadata()
        print(f"   Title: {metadata.get('title')}")
        print(f"   Author: {metadata.get('author')}")
        print(f"   Pages: {metadata.get('pages')}")

        # Extract abstract
        print("\n2. Abstract:")
        abstract = analyzer.extract_abstract()
        if abstract.get('found'):
            print(f"   Length: {abstract.get('length')} words")
            print(f"   Preview: {abstract.get('abstract')[:200]}...")

        # Extract tables
        print("\n3. Tables:")
        tables = analyzer.extract_tables()
        print(f"   Found {len(tables)} tables")
        for table in tables:
            if 'error' not in table:
                print(f"   - Page {table['page']}: {table['rows']} rows, {table['columns']} columns")

        # Extract references
        print("\n4. References:")
        references = analyzer.extract_references()
        if references.get('found'):
            print(f"   Found {references.get('count')} references")
            print(f"   Format: {references.get('format')}")

    except FileNotFoundError:
        print(f"Error: File not found - {pdf_path}")
    except Exception as e:
        print(f"Error: {str(e)}")


# Example 2: Extract and Save Abstract
def example_extract_abstract():
    """Extract abstract and save to file"""
    print("\n" + "=" * 60)
    print("Example 2: Extract and Save Abstract")
    print("=" * 60)

    pdf_path = "sample_paper.pdf"

    try:
        analyzer = PaperAnalyzer(pdf_path)
        abstract_info = analyzer.extract_abstract()

        if abstract_info.get('found'):
            with open('abstract.txt', 'w', encoding='utf-8') as f:
                f.write(abstract_info.get('abstract', ''))
            print(f"Abstract saved to abstract.txt")
            print(f"Length: {abstract_info.get('length')} words")
        else:
            print("Abstract not found in paper")

    except Exception as e:
        print(f"Error: {str(e)}")


# Example 3: Extract Tables to CSV
def example_extract_tables():
    """Extract tables and save to CSV files"""
    print("\n" + "=" * 60)
    print("Example 3: Extract Tables to CSV")
    print("=" * 60)

    pdf_path = "sample_paper.pdf"

    try:
        analyzer = PaperAnalyzer(pdf_path)
        tables = analyzer.extract_tables()

        for i, table in enumerate(tables):
            if 'error' not in table:
                csv_filename = f"table_{table['page']}_{table['table_index']}.csv"
                with open(csv_filename, 'w', encoding='utf-8') as f:
                    f.write(table['csv'])
                print(f"Saved: {csv_filename}")

    except Exception as e:
        print(f"Error: {str(e)}")


# Example 4: Extract References
def example_extract_references():
    """Extract and analyze references"""
    print("\n" + "=" * 60)
    print("Example 4: Extract References")
    print("=" * 60)

    pdf_path = "sample_paper.pdf"

    try:
        analyzer = PaperAnalyzer(pdf_path)
        ref_info = analyzer.extract_references()

        if ref_info.get('found'):
            print(f"Total references: {ref_info.get('count')}")
            print(f"Citation format: {ref_info.get('format')}")

            print("\nFirst 5 references:")
            for i, ref in enumerate(ref_info.get('references', [])[:5]):
                print(f"\n{i+1}. {ref.get('full_text')[:100]}...")
                if ref.get('authors'):
                    print(f"   Authors: {', '.join(ref.get('authors', [])[:3])}")
                if ref.get('year'):
                    print(f"   Year: {ref.get('year')}")
                if ref.get('doi'):
                    print(f"   DOI: {ref.get('doi')}")
        else:
            print("References section not found")

    except Exception as e:
        print(f"Error: {str(e)}")


# Example 5: Generate Complete Report
def example_complete_report():
    """Generate and save complete analysis report"""
    print("\n" + "=" * 60)
    print("Example 5: Generate Complete Report")
    print("=" * 60)

    pdf_path = "sample_paper.pdf"

    try:
        analyzer = PaperAnalyzer(pdf_path)
        report = analyzer.generate_report(output_format='json')

        # Save to file
        with open('paper_analysis_report.json', 'w', encoding='utf-8') as f:
            f.write(report)

        print("Complete report saved to paper_analysis_report.json")

        # Print summary
        report_dict = json.loads(report)
        print(f"\nReport Summary:")
        print(f"- Metadata: {len(report_dict.get('metadata', {}))} fields")
        print(f"- Abstract: {'Found' if report_dict.get('abstract', {}).get('found') else 'Not found'}")
        print(f"- Tables: {len(report_dict.get('tables', []))}")
        print(f"- References: {report_dict.get('references', {}).get('count', 0)}")

    except Exception as e:
        print(f"Error: {str(e)}")


# Example 6: Batch Process Multiple Papers
def example_batch_processing():
    """Process multiple papers in a folder"""
    print("\n" + "=" * 60)
    print("Example 6: Batch Process Multiple Papers")
    print("=" * 60)

    folder_path = "./papers"

    try:
        batch = BatchPaperAnalyzer(folder_path)

        if not batch.pdf_files:
            print(f"No PDF files found in {folder_path}")
            return

        print(f"Found {len(batch.pdf_files)} PDF files")
        print("Starting analysis...\n")

        # Analyze all papers
        results = batch.analyze_all()

        # Generate summary
        summary = batch.generate_summary(results)
        batch.print_summary(summary)

        # Export results
        batch.export_to_json("batch_results_full.json", results)
        batch.export_to_csv("batch_results_summary.csv", results)

        try:
            batch.export_tables_to_excel("batch_results_tables.xlsx", results)
        except Exception as e:
            print(f"Excel export skipped: {str(e)}")

    except Exception as e:
        print(f"Error: {str(e)}")


# Example 7: Extract Key Sections
def example_key_sections():
    """Extract key sections from paper"""
    print("\n" + "=" * 60)
    print("Example 7: Extract Key Sections")
    print("=" * 60)

    pdf_path = "sample_paper.pdf"

    try:
        analyzer = PaperAnalyzer(pdf_path)
        sections = analyzer.extract_key_sections()

        print("Paper Structure:")
        for section_name, section_info in sections.items():
            if section_info.get('found'):
                print(f"\n{section_name.upper()}:")
                print(f"  Length: {section_info.get('length')} words")
                print(f"  Preview: {section_info.get('preview')[:150]}...")
            else:
                print(f"\n{section_name.upper()}: Not found")

    except Exception as e:
        print(f"Error: {str(e)}")


# Example 8: Compare Multiple Papers
def example_compare_papers():
    """Compare metadata across multiple papers"""
    print("\n" + "=" * 60)
    print("Example 8: Compare Multiple Papers")
    print("=" * 60)

    pdf_files = ["paper1.pdf", "paper2.pdf", "paper3.pdf"]

    print(f"{'Filename':<20} {'Title':<30} {'Pages':<8} {'References':<12}")
    print("-" * 70)

    for pdf_file in pdf_files:
        try:
            analyzer = PaperAnalyzer(pdf_file)
            metadata = analyzer.extract_metadata()
            references = analyzer.extract_references()

            title = metadata.get('title', 'N/A')[:28]
            pages = metadata.get('pages', 'N/A')
            ref_count = references.get('count', 0) if references.get('found') else 0

            print(f"{pdf_file:<20} {title:<30} {pages:<8} {ref_count:<12}")

        except FileNotFoundError:
            print(f"{pdf_file:<20} {'File not found':<30}")
        except Exception as e:
            print(f"{pdf_file:<20} {'Error':<30}")


# Example 9: Extract Text for Further Processing
def example_extract_text():
    """Extract full text for NLP processing"""
    print("\n" + "=" * 60)
    print("Example 9: Extract Full Text")
    print("=" * 60)

    pdf_path = "sample_paper.pdf"

    try:
        analyzer = PaperAnalyzer(pdf_path)

        # Extract all text
        full_text = analyzer.extract_text()
        print(f"Total characters: {len(full_text)}")
        print(f"Total words: {len(full_text.split())}")

        # Save to file
        with open('paper_full_text.txt', 'w', encoding='utf-8') as f:
            f.write(full_text)
        print("Full text saved to paper_full_text.txt")

        # Extract first 3 pages only
        first_pages = analyzer.extract_text(max_pages=3)
        print(f"\nFirst 3 pages: {len(first_pages.split())} words")

    except Exception as e:
        print(f"Error: {str(e)}")


# Example 10: Custom Analysis Workflow
def example_custom_workflow():
    """Custom workflow combining multiple operations"""
    print("\n" + "=" * 60)
    print("Example 10: Custom Analysis Workflow")
    print("=" * 60)

    pdf_path = "sample_paper.pdf"

    try:
        analyzer = PaperAnalyzer(pdf_path)

        # Step 1: Check if paper is relevant
        metadata = analyzer.extract_metadata()
        print(f"Paper: {metadata.get('title')}")

        # Step 2: Extract abstract for quick review
        abstract = analyzer.extract_abstract()
        if abstract.get('found'):
            print(f"Abstract length: {abstract.get('length')} words")

        # Step 3: Check for experimental data
        tables = analyzer.extract_tables()
        print(f"Experimental tables: {len(tables)}")

        # Step 4: Analyze references
        references = analyzer.extract_references()
        if references.get('found'):
            print(f"References: {references.get('count')} ({references.get('format')})")

        # Step 5: Extract key findings
        sections = analyzer.extract_key_sections()
        if sections.get('results', {}).get('found'):
            print("Results section found - contains key findings")

        print("\nAnalysis complete!")

    except Exception as e:
        print(f"Error: {str(e)}")


if __name__ == '__main__':
    # Run examples
    # Uncomment the examples you want to run

    # example_basic_analysis()
    # example_extract_abstract()
    # example_extract_tables()
    # example_extract_references()
    # example_complete_report()
    # example_batch_processing()
    # example_key_sections()
    # example_compare_papers()
    # example_extract_text()
    # example_custom_workflow()

    print("Academic Paper Analyzer - Usage Examples")
    print("=" * 60)
    print("\nUncomment the examples you want to run in the main section.")
    print("\nAvailable examples:")
    print("1. example_basic_analysis() - Extract basic information")
    print("2. example_extract_abstract() - Extract and save abstract")
    print("3. example_extract_tables() - Extract tables to CSV")
    print("4. example_extract_references() - Extract and analyze references")
    print("5. example_complete_report() - Generate complete report")
    print("6. example_batch_processing() - Process multiple papers")
    print("7. example_key_sections() - Extract key sections")
    print("8. example_compare_papers() - Compare multiple papers")
    print("9. example_extract_text() - Extract full text")
    print("10. example_custom_workflow() - Custom analysis workflow")
