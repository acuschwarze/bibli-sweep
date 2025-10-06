#!/usr/bin/env python3
"""
BibTeX Formatter Script
Adjusts formatting and capitalization in BibTeX files according to specific rules.
"""

import re
import sys
from typing import List, Tuple

# Import the provided functions
from bibtex_parser import parse_bibtex_entries, extract_entry_key


def get_entry_type(entry_content: str) -> str:
    """Extract the entry type from a BibTeX entry."""
    match = re.match(r'@(\w+)\s*{', entry_content.strip(), re.IGNORECASE)
    if match:
        return match.group(1).lower()
    return ""


def process_field_value(value: str, should_have_braces: bool) -> str:
    """
    Process a field value to add or remove outer braces.
    
    Args:
        value: The field value to process
        should_have_braces: True if braces should be added, False if they should be removed
    
    Returns:
        The processed value
    """
    # Strip leading/trailing whitespace
    value = value.strip()
    
    # Check if value already has outer braces
    has_outer_braces = (value.startswith('{') and value.endswith('}'))
    
    if should_have_braces and not has_outer_braces:
        # Add braces if they should be there but aren't
        return '{' + value + '}'
    elif not should_have_braces and has_outer_braces:
        # Remove outer braces if they shouldn't be there but are
        # Make sure we're not removing braces from nested content
        inner_content = value[1:-1]
        # Check if removing these braces would break the structure
        # (e.g., if there are unmatched braces inside)
        brace_count = 0
        for char in inner_content:
            if char == '{':
                brace_count += 1
            elif char == '}':
                brace_count -= 1
        if brace_count == 0:  # Safe to remove outer braces
            return inner_content
    
    return value


def process_bibtex_entry(entry_type: str, entry_content: str) -> str:
    """
    Process a single BibTeX entry according to the formatting rules.
    
    Args:
        entry_type: The type of the entry (e.g., 'article', 'book')
        entry_content: The full content of the entry
    
    Returns:
        The processed entry content
    """
    # Fields that should always have outer braces
    always_braced = {'booktitle', 'journal', 'publisher', 'address'}
    
    # Fields that should never have outer braces
    never_braced = {'pages', 'volume', 'number'}
    
    # Determine if this is a book-type entry
    book_types = {'book', 'inbook', 'incollection', 'booklet'}
    is_book = entry_type in book_types
    
    # Determine if this is an article-type entry
    is_article = entry_type == 'article'
    
    # Process the entry line by line
    lines = entry_content.split('\n')
    processed_lines = []
    
    for line in lines:
        # Check if this line contains a field assignment
        field_match = re.match(r'(\s*)(\w+)\s*=\s*(.+?)(\s*,?\s*)$', line)
        
        if field_match:
            indent = field_match.group(1)
            field_name = field_match.group(2).lower()
            field_value = field_match.group(3)
            trailing = field_match.group(4)
            
            # Determine if this field should have braces
            should_have_braces = False
            
            if field_name in always_braced:
                should_have_braces = True
            elif field_name in never_braced:
                should_have_braces = False
            elif field_name == 'title':
                if is_book:
                    should_have_braces = True
                elif is_article:
                    should_have_braces = False
                else:
                    # For other entry types, leave title as is
                    processed_lines.append(line)
                    continue
            else:
                # For other fields, leave as is
                processed_lines.append(line)
                continue
            
            # Process the field value
            processed_value = process_field_value(field_value, should_have_braces)
            
            # Reconstruct the line
            processed_line = f"{indent}{field_name} = {processed_value}{trailing}"
            processed_lines.append(processed_line)
        else:
            # Not a field line, keep as is
            processed_lines.append(line)
    
    return '\n'.join(processed_lines)


def format_bibtex_file(input_file: str, output_file: str = None):
    """
    Format a BibTeX file according to the specified rules.
    
    Args:
        input_file: Path to the input BibTeX file
        output_file: Path to the output file (if None, overwrites input file)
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
    
    # Parse the BibTeX entries
    entries = parse_bibtex_entries(content)
    
    if not entries:
        print("No BibTeX entries found in the file.")
        return
    
    # Process each entry
    processed_content = content
    offset = 0
    
    for entry_type, entry_content, start_pos, end_pos in entries:
        # Process the entry
        processed_entry = process_bibtex_entry(entry_type, entry_content)
        
        # Replace in the content (accounting for offset from previous replacements)
        adjusted_start = start_pos + offset
        adjusted_end = end_pos + offset
        
        processed_content = (
            processed_content[:adjusted_start] + 
            processed_entry + 
            processed_content[adjusted_end:]
        )
        
        # Update offset for next replacement
        offset += len(processed_entry) - (end_pos - start_pos)
    
    # Write the output
    output_path = output_file if output_file else input_file
    try:
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(processed_content)
        print(f"Successfully formatted BibTeX file: {output_path}")
    except Exception as e:
        print(f"Error writing file: {e}")
        sys.exit(1)


def main():
    """Main function to run the script."""
    if len(sys.argv) < 2:
        print("Usage: python format_bibtex.py <input_file> [output_file]")
        print("  input_file: Path to the BibTeX file to format")
        print("  output_file: Optional output file path (if not provided, overwrites input)")
        sys.exit(1)
    
    input_file = sys.argv[1]
    output_file = sys.argv[2] if len(sys.argv) > 2 else None
    
    format_bibtex_file(input_file, output_file)


if __name__ == "__main__":
    main()