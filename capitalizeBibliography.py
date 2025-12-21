#!/usr/bin/env python3
"""
BibTeX formatting and capitalization adjustment script.
Processes BibTeX files to standardize capitalization and track unmatched phrases.
"""

import re
import sys
import csv
import argparse
from pathlib import Path
from typing import List, Tuple, Dict, Set

# Import the provided functions from local modules
from bibtex_parser import parse_bibtex_entries, extract_entry_key
from title_formatter import title_case


def load_reference_phrases(filepath: str) -> Set[str]:
    """
    Load reference phrases from a text file (one phrase per line).
    
    Args:
        filepath: Path to the reference phrases file
        
    Returns:
        Set of reference phrases with normalized whitespace
    """
    phrases = set()
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            for line in f:
                phrase = line.strip()
                if phrase:  # Skip empty lines
                    phrases.add(phrase)
    except FileNotFoundError:
        print(f"Warning: Reference file '{filepath}' not found. Using empty reference set.")
    return phrases


def find_braced_phrases(text: str) -> List[Tuple[str, int, int]]:
    """
    Find all double-braced phrases in text.
    
    Returns:
        List of (phrase_with_braces, start_pos, end_pos)
    """
    phrases = []
    pattern = r'\{\{([^}]*)\}\}'
    for match in re.finditer(pattern, text):
        phrases.append((match.group(0), match.start(), match.end()))
    return phrases


def normalize_for_comparison(phrase: str) -> str:
    """
    Normalize a phrase for comparison by removing braces and trailing spaces,
    and converting to lowercase.
    """
    # Remove outer double braces if present
    if phrase.startswith('{{') and phrase.endswith('}}'):
        phrase = phrase[2:-2]
    # Remove trailing spaces and convert to lowercase
    return phrase.rstrip().lower()


def process_field_value(field_value: str, reference_phrases: Set[str], 
                        field_name: str, entry_key: str,
                        unmatched_phrases: List[Dict]) -> str:
    """
    Process a field value: apply title case and handle braced phrases.
    
    Args:
        field_value: The original field value (as a string)
        reference_phrases: Set of reference phrases
        field_name: Name of the field being processed
        entry_key: Key of the bibliography entry
        unmatched_phrases: List to collect unmatched phrases
        
    Returns:
        Processed field value
    """
    # First apply title_case to the entire field
    processed_value = title_case(field_value)

    # Find and process double-braced phrases
    braced_phrases = find_braced_phrases(processed_value)
    
    # Process phrases from end to beginning to maintain positions
    for phrase_with_braces, start, end in reversed(braced_phrases):
        # Extract the phrase content (without braces)
        phrase_content = phrase_with_braces[2:-2]
        
        # Normalize for comparison
        normalized = normalize_for_comparison(phrase_content)
        
        # Find matching reference phrase (case-insensitive)
        matched = False
        for ref_phrase in reference_phrases:
            if normalize_for_comparison(ref_phrase) == normalized:
                # Replace with reference phrase (preserving braces)
                new_phrase = '{{' + ref_phrase.rstrip() + '}}'
                processed_value = processed_value[:start] + new_phrase + processed_value[end:]
                matched = True
                break
        
        if not matched:
            # Add to unmatched phrases table
            unmatched_phrases.append({
                'phrase': phrase_content,
                'field_content': field_value,
                'field_name': field_name,
                'entry_key': entry_key
            })
    
    return processed_value


def parse_bibtex_fields(entry_content: str) -> Dict[str, str]:
    """
    Parse individual fields from a BibTeX entry.
    
    Returns:
        Dictionary mapping field names to their values
    """
    fields = {}
    
    # Pattern to match field = {value} or field = "value"
    pattern = r'(\w+)\s*=\s*(?:\{([^{}]*(?:\{[^{}]*\}[^{}]*)*)\}|"([^"]*)")'
    
    for match in re.finditer(pattern, entry_content):
        field_name = match.group(1).lower()
        field_value = match.group(2) if match.group(2) is not None else match.group(3)
        fields[field_name] = field_value
    
    return fields


def reconstruct_entry(entry_type: str, entry_key: str, fields: Dict[str, str]) -> str:
    """
    Reconstruct a BibTeX entry from its components.
    """
    lines = [f"@{entry_type}{{{entry_key},"]
    
    for field_name, field_value in fields.items():
        # Use braces for field values
        lines.append(f"  {field_name} = {{{field_value}}},")
    
    # Remove trailing comma from last field
    if lines[-1].endswith(','):
        lines[-1] = lines[-1][:-1]
    
    lines.append("}")
    return "\n".join(lines)


def process_bibtex_file(input_file: str, output_file: str, 
                        reference_file: str, report_file: str):
    """
    Process a BibTeX file to adjust formatting and capitalization.
    
    Args:
        input_file: Path to input BibTeX file
        output_file: Path to output BibTeX file
        reference_file: Path to reference phrases text file
        report_file: Path to output TSV report file
    """
    # Load reference phrases
    reference_phrases = load_reference_phrases(reference_file)
    print(f"Loaded {len(reference_phrases)} reference phrases")
    
    # Read input file
    with open(input_file, 'r', encoding='utf-8') as f:
        content = f.read()
    
    # Parse BibTeX entries
    entries = parse_bibtex_entries(content)
    print(f"Found {len(entries)} BibTeX entries")
    
    # Define capitalizable fields
    capitalizable_fields = {'title', 'booktitle', 'journal', 'publisher', 'address'}
    
    # Process entries and collect unmatched phrases
    unmatched_phrases = []
    processed_content = content
    offset = 0
    
    for entry_type, entry_content, start_pos, end_pos in entries:
        # Extract entry key
        entry_key = extract_entry_key(entry_content)
        
        # Parse fields
        fields = parse_bibtex_fields(entry_content)
        
        # Process capitalizable fields
        modified = False
        for field_name in capitalizable_fields:
            if field_name in fields:
                original_value = fields[field_name]
                processed_value = process_field_value(
                    original_value, reference_phrases, 
                    field_name, entry_key, unmatched_phrases
                )
                if processed_value != original_value:
                    fields[field_name] = processed_value
                    modified = True
        
        # If modified, reconstruct and replace the entry
        if modified:
            new_entry = reconstruct_entry(entry_type, entry_key, fields)
            # Calculate adjusted positions based on offset
            adj_start = start_pos + offset
            adj_end = end_pos + offset
            
            # Replace in content
            processed_content = (processed_content[:adj_start] + 
                                new_entry + 
                                processed_content[adj_end:])
            
            # Update offset for next entries
            offset += len(new_entry) - (end_pos - start_pos)
    
    # Write processed content
    with open(output_file, 'w', encoding='utf-8') as f:
        f.write(processed_content)
    print(f"Wrote processed BibTeX to {output_file}")
    
    # Write unmatched phrases report
    if unmatched_phrases:
        with open(report_file, 'w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, 
                                   fieldnames=['phrase', 'field_content', 
                                             'field_name', 'entry_key'],
                                   delimiter='\t')
            writer.writeheader()
            writer.writerows(unmatched_phrases)
        print(f"Found {len(unmatched_phrases)} unmatched phrases. Report saved to {report_file}")
    else:
        print("No unmatched phrases found")
        # Create empty report file
        with open(report_file, 'w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, 
                                   fieldnames=['phrase', 'field_content', 
                                             'field_name', 'entry_key'],
                                   delimiter='\t')
            writer.writeheader()


def main():
    """Main entry point for the script."""
    parser = argparse.ArgumentParser(
        description='Adjust formatting and capitalization in a BibTeX file'
    )
    parser.add_argument('input_file', help='Input BibTeX file')
    parser.add_argument('output_file', help='Output BibTeX file')
    parser.add_argument('reference_file', help='Reference phrases text file')
    parser.add_argument('-r', '--report', default='unmatched_phrases.tsv',
                       help='Output TSV report file (default: unmatched_phrases.tsv)')
    
    args = parser.parse_args()
    
    # Validate input files exist
    if not Path(args.input_file).exists():
        print(f"Error: Input file '{args.input_file}' not found")
        sys.exit(1)
    
    # Process the BibTeX file
    try:
        process_bibtex_file(args.input_file, args.output_file, 
                          args.reference_file, args.report)
    except Exception as e:
        print(f"Error processing file: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()