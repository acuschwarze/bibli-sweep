import re
import sys
import csv
import argparse
from typing import List, Tuple, Set, Optional, Dict

def parse_bibtex_entries(content: str) -> List[Tuple[str, str, int, int]]:
    """
    Parse BibTeX entries from content.
    Returns list of (entry_type, entry_content, start_pos, end_pos)
    """
    entries = []
    # Pattern to match BibTeX entries
    pattern = r'@(\w+)\s*\{[^@]*?\n\}'
    
    for match in re.finditer(pattern, content, re.DOTALL):
        entry_type = match.group(1).lower()
        entry_content = match.group(0)
        start_pos = match.start()
        end_pos = match.end()
        entries.append((entry_type, entry_content, start_pos, end_pos))
    
    return entries


def extract_entry_key(entry: str) -> str:
    """
    Extract the entry key (citation key) from a BibTeX entry.
    """
    # Pattern to match the entry key
    pattern = r'@\w+\s*\{([^,]+),'
    match = re.search(pattern, entry)
    if match:
        return match.group(1).strip()
    return "unknown"


def sort_bibliography(input_file: str, output_file: str, csv_file: str, simplify: bool = False):
    """
    Main function to sort the bibliography file.
    """
    # Read the input file
    try:
        with open(input_file, 'r', encoding='utf-8') as f:
            content = f.read()
    except FileNotFoundError:
        print(f"Error: File '{input_file}' not found.")
        sys.exit(1)
    except Exception as e:
        print(f"Error reading file: {e}")
        sys.exit(1)
    
    # Parse entries
    entries = parse_bibtex_entries(content)
    
    # Convert entries to dictionaries
    entries_as_dicts = []
    for entry_type, entry_content, entry_start, entry_end in entries:

        entry_key = extract_entry_key(entry_content)
        
        entries_as_dicts.append({
            'type': entry_type,
            'key': entry_key,
            'content': entry_content
        })
    
    # Sort entries: first by type, then by key within each type
    sorted_entries = sorted(entries_as_dicts, key=lambda x: (x['type'], x['key']))
    
    # Construct output content
    output_content = '\n'.join(entry['content'] for entry in sorted_entries)
    
    # Write the output file
    try:
        with open(output_file, 'w', encoding='utf-8') as f:
            f.write(output_content)
        print(f"✓ Sorted bibliography saved to: {output_file}")
        print(f"   Entries sorted by type and key")
    except Exception as e:
        print(f"Error writing output file: {e}")
        sys.exit(1)