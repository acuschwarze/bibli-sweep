#!/usr/bin/env python3
"""
BibTeX Validator and Cleaner
Checks bibliography entries for completeness and consistency,
removes unnecessary fields, and reports missing necessary fields.
"""

import sys
import warnings
from typing import Dict, List, Set, Tuple
import bibtexparser
from bibtexparser.bwriter import BibTexWriter
from bibtexparser.bibdatabase import BibDatabase


class BibtexValidator:
    """Validates and cleans BibTeX entries according to predefined rules."""
    
    def __init__(self):
        # Define field requirements for each entry type
        self.entry_requirements = {
            'article': {
                'necessary': {'author', 'year', 'title', 'journal', 'volume'},
                'optional': {'pages', 'number', 'month', 'doi'},
                'unnecessary': {'issn', 'langid', 'abstract', 'urldate', 'publisher', 'address'}
            },
            'book': {
                'necessary': {'author', 'year', 'title', 'publisher', 'address'},
                'optional': {'pages', 'number', 'month', 'doi', 'url'},
                'unnecessary': {'issn', 'langid', 'abstract', 'urldate'}
            },
            'inbook': {
                'necessary': {'author', 'year', 'title', 'editor', 'booktitle', 'publisher', 'address'},
                'optional': {'pages', 'number', 'month', 'doi', 'url'},
                'unnecessary': {'issn', 'langid', 'abstract', 'urldate'}
            },
            'incollection': {
                'necessary': {'author', 'year', 'title', 'editor', 'booktitle', 'publisher', 'address'},
                'optional': {'pages', 'number', 'month', 'doi', 'url'},
                'unnecessary': {'issn', 'langid', 'abstract', 'urldate'}
            },
            'inproceedings': {
                'necessary': {'author', 'year', 'title', 'editor', 'booktitle', 'publisher', 'address'},
                'optional': {'pages', 'number', 'month', 'doi', 'url'},
                'unnecessary': {'issn', 'langid', 'abstract', 'urldate'}
            },
            'misc': {
                'necessary': {'title', 'url', 'urldate'},
                'optional': {'author', 'note', 'year', 'month', 'doi', 'publisher', 'editor', 'pages'},
                'unnecessary': set()  # No specifically unnecessary fields defined for misc
            }
        }
        
        self.missing_fields_entries = []
        self.warnings_list = []
        
    def validate_entry(self, entry: Dict) -> Dict:
        """
        Validate a single BibTeX entry.
        
        Args:
            entry: Dictionary representing a BibTeX entry
            
        Returns:
            Cleaned entry dictionary with unnecessary fields removed
        """
        entry_type = entry.get('ENTRYTYPE', '').lower()
        entry_key = entry.get('ID', 'unknown')
        
        # Get requirements for this entry type
        requirements = self.entry_requirements.get(entry_type)
        
        if requirements is None:
            warning_msg = f"Unknown entry type '{entry_type}' for entry '{entry_key}'"
            warnings.warn(warning_msg)
            self.warnings_list.append(warning_msg)
            return entry
        
        necessary = requirements['necessary']
        optional = requirements['optional']
        unnecessary = requirements['unnecessary']
        
        # Get all fields in the entry (excluding ENTRYTYPE and ID)
        entry_fields = set(k.lower() for k in entry.keys() 
                          if k not in ['ENTRYTYPE', 'ID'])
        
        # Check for missing necessary fields
        missing = necessary - entry_fields
        if missing:
            self.missing_fields_entries.append({
                'key': entry_key,
                'type': entry_type,
                'missing_fields': list(missing)
            })
            print(f"Entry '{entry_key}' ({entry_type}) missing necessary fields: {', '.join(missing)}")
        
        # Create cleaned entry
        cleaned_entry = {'ENTRYTYPE': entry['ENTRYTYPE'], 'ID': entry['ID']}
        
        # Process each field
        for field, value in entry.items():
            if field in ['ENTRYTYPE', 'ID']:
                continue
                
            field_lower = field.lower()
            
            if field_lower in unnecessary:
                # Remove unnecessary field
                warning_msg = f"Removing unnecessary field '{field}' from entry '{entry_key}' ({entry_type})"
                print(warning_msg)
                continue
            elif field_lower in necessary or field_lower in optional:
                # Keep necessary and optional fields
                cleaned_entry[field] = value
            else:
                # Unknown field - raise warning
                warning_msg = f"Unknown field '{field}' in entry '{entry_key}' ({entry_type}) - not in necessary, optional, or unnecessary lists"
                warnings.warn(warning_msg)
                self.warnings_list.append(warning_msg)
                # Keep the field in the cleaned entry (conservative approach)
                cleaned_entry[field] = value
        
        return cleaned_entry
    
    def validate_file(self, input_file: str, output_file: str = None) -> List[Dict]:
        """
        Validate and clean a BibTeX file.
        
        Args:
            input_file: Path to input BibTeX file
            output_file: Optional path to output cleaned BibTeX file
            
        Returns:
            List of entries with missing necessary fields
        """
        # Reset tracking lists
        self.missing_fields_entries = []
        self.warnings_list = []
        
        # Parse the BibTeX file
        try:
            with open(input_file, 'r', encoding='utf-8') as bibtex_file:
                bib_database = bibtexparser.load(bibtex_file)
        except FileNotFoundError:
            print(f"Error: File '{input_file}' not found")
            sys.exit(1)
        except Exception as e:
            print(f"Error parsing BibTeX file: {e}")
            sys.exit(1)
        
        print(f"\nValidating {len(bib_database.entries)} entries from '{input_file}'...")
        print("=" * 60)
        
        # Validate and clean each entry
        cleaned_entries = []
        for entry in bib_database.entries:
            cleaned_entry = self.validate_entry(entry)
            cleaned_entries.append(cleaned_entry)
        
        # Create cleaned database
        cleaned_db = BibDatabase()
        cleaned_db.entries = cleaned_entries
        
        # Write cleaned file if output path provided
        if output_file:
            writer = BibTexWriter()
            writer.indent = '  '
            writer.order_entries_by = None
            
            with open(output_file, 'w', encoding='utf-8') as bibtex_file:
                bibtex_file.write(writer.write(cleaned_db))
            print(f"\nCleaned bibliography written to '{output_file}'")
        
        # Print summary
        print("\n" + "=" * 60)
        print("VALIDATION SUMMARY")
        print("=" * 60)
        
        if self.missing_fields_entries:
            print(f"\n{len(self.missing_fields_entries)} entries with missing necessary fields:")
            for entry_info in self.missing_fields_entries:
                print(f"  - {entry_info['key']} ({entry_info['type']}): missing {', '.join(entry_info['missing_fields'])}")
        else:
            print("\nAll entries have necessary fields ✓")
        
        if self.warnings_list:
            print(f"\n{len(self.warnings_list)} warnings generated during validation")
        else:
            print("\nNo warnings generated ✓")
        
        print("\n" + "=" * 60)
        
        return self.missing_fields_entries


def main():
    """Main function for command-line usage."""
    if len(sys.argv) < 2:
        print("Usage: python bibtex_validator.py <input.bib> [output.bib]")
        print("\nArguments:")
        print("  input.bib   - Path to input BibTeX file")
        print("  output.bib  - Optional: Path to output cleaned BibTeX file")
        print("\nIf output file is not specified, validation will be performed without writing a cleaned file.")
        sys.exit(1)
    
    input_file = sys.argv[1]
    output_file = sys.argv[2] if len(sys.argv) > 2 else None
    
    validator = BibtexValidator()
    missing_entries = validator.validate_file(input_file, output_file)
    
    # Return exit code based on validation results
    if missing_entries:
        sys.exit(1)  # Exit with error if there are missing fields
    else:
        sys.exit(0)  # Exit successfully if all entries are valid


if __name__ == "__main__":
    main()