import sys, warnings
import re, csv
import argparse
from typing import List, Tuple, Set, Optional, Dict
import bibtexparser
from bibtex_parser import parse_bibtex_entries, extract_entry_key
from bibtexparser.bwriter import BibTexWriter
from bibtexparser.bibdatabase import BibDatabase
import logging
from difflib import SequenceMatcher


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


def format_bibtex_entry(entry_type: str, entry_content: str) -> str:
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


def format_bibliography(input_file: str, output_file: str):
    """
    Format a BibTeX file according to the specified rules.
    
    Args:
        input_file: Path to the input BibTeX file
        output_file: Path to the output file (if None, overwrites input file)
    """
    
    content = read_bibliography(input_file)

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
        processed_entry = format_bibtex_entry(entry_type, entry_content)
        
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

    write_bibliography(output_file, processed_content)


class Bibliography(str):
    
    def __init__(self, input_file : str = '', content : str = '', 
                instant_load : bool = True, parse_entries : bool = True
                ) -> None:
        
        self.input_file = input_file
        self.content = content
        self.entries = []

        if instant_load:
            self.read_from_file(parse_entries=parse_entries)


    def read_from_file(self, input_file : str  = '', parse_entries : bool = True) -> None:

        # update input file if given
        if not input_file == '':
            self.input_file = input_file

        # Read the input file
        try:
            with open(self.input_file, 'r', encoding='utf-8') as f:
                self.content = f.read()
        except FileNotFoundError:
            print(f"Error: File '{self.input_file}' not found.")
            sys.exit(1)
        except Exception as e:
            print(f"Error reading file: {e}")
            sys.exit(1)

        if parse_entries:
            self.parse_entries()


    def parse_entries(self) -> None:

        parser = bibtexparser.bparser.BibTexParser(common_strings=True)
        db = bibtexparser.load(self.content, parser)
        self.entries = [BibliographyEntry(e) for e in db.entries]

    
    def update_content(self):
        '''Update contents string from list of entries.'''

        # extract preamble if any
        preamble = self.content.split('@')[0]
        self.content = preamble

        for entry in self.entries:
            self.content = self.content + entry.write()

    
    def write(self, output_file):
        '''Write the output file'''

        # update content from entries list
        self.update_content()

        try:
            with open(output_file, 'w', encoding='utf-8') as f:
                f.write(self.content)
        except Exception as e:
            print(f"Error writing output file: {e}")
            sys.exit(1)


    def update_preprints(self, client) -> int:

        updated_count = 0

        for entry in self.entries:
            if not entry.is_arxiv_entry():
                continue
            
            # Extract information for search
            title = entry.get('title', '').replace('{', '').replace('}', '')
            first_author = None
            if 'author' in entry:
                first_author = entry.extract_first_author_lastname() #entry['author'])
            
            if not title:
                continue
            
            #logger.info(f"Checking arXiv entry: {entry.get('ID', 'unknown')}")
            
            # Search Crossref
            results = client.search_by_title_author(title, first_author)
            
            # Find exact match
            match = title.find_exact_match(results, first_author) 
            
            if match:
                # Create new entry from Crossref data
                new_entry = entry.update_with_crossref(match)
                #crossref_to_bibtex(match, entry['ID']) ###
                #entry.clear()
                #entry.update(new_entry)
                
                # Log the change
                #changes_logger.info(f"ARXIV->PUBLISHED: Entry '{entry['ID']}'")
                #changes_logger.info(f"  Old title: {entry.get('title', 'N/A')}")
                #changes_logger.info(f"  New title: {new_entry.get('title', 'N/A')}")
                #changes_logger.info(f"  Journal: {new_entry.get('journal', 'N/A')}")
                #changes_logger.info(f"  DOI: {new_entry.get('doi', 'N/A')}")
                
                # Update the entry
                #old_entry = entry.copy()
                
                updated_count += 1
                #logger.info(f"Updated arXiv entry '{entry['ID']}' to published version")
        
        return updated_count
    

    def sort(self):
        """
        Sort the bibliography file.
        """
        
        # Sort entries: first by type, then by key within each type
        entries = sorted(self.entries, key=lambda x: (x['ENTRYTYPE'], x['ID']))
        
        # Store sorted entries in bibliography
        self.entries = entries


    def add_dois(self, client):
        """Add missing DOIs to entries"""
        updated_count = 0
        
        for entry in self.entries:
            # Skip if DOI already exists or if it's not an article
            if 'doi' in entry or entry.get('ENTRYTYPE') not in ['article', 'inproceedings']:
                continue
            
            # Extract information for search
            title = FieldValue(entry.get('title', '').replace('{', '').replace('}', ''))
            authors = entry.extract_authors_from_bibtex()
            year = entry.get('year', '')
            
            if not title:
                continue
            
            #logger.info(f"Checking for DOI: {entry.get('ID', 'unknown')}")
            
            # Search Crossref
            results = client.search_by_title_author(title, year=year)
            
            # Find exact match with stricter criteria for DOI addition
            matches = []
            for item in results:
                if 'title' not in item or not item['title']:
                    continue
                
                crossref_title = FieldValue(item['title'][0] if isinstance(item['title'], list) else item['title'])
                if not title.is_fuzzy_match(crossref_title, 0.95):  # Higher threshold for DOI matching
                    continue
                
                # Check year
                if year:
                    pub_year = None
                    if 'published-print' in item:
                        pub_year = str(item['published-print']['date-parts'][0][0])
                    elif 'published-online' in item:
                        pub_year = str(item['published-online']['date-parts'][0][0])
                    
                    if pub_year and str(year) != pub_year:
                        continue
                
                # Check authors if available
                if authors and 'author' in item and item['author']:
                    # Compare number of authors
                    if abs(len(authors) - len(item['author'])) > 2:  # Allow some flexibility
                        continue
                
                if 'DOI' in item:
                    matches.append(item)
            
            # Add DOI if exactly one match found
            if len(matches) == 1 and 'DOI' in matches[0]:
                doi = matches[0]['DOI']
                entry['doi'] = doi
                
                # Log the change
                #changes_logger.info(f"DOI_ADDED: Entry '{entry['ID']}'")
                #changes_logger.info(f"  Title: {title}")
                #changes_logger.info(f"  Added DOI: {doi}")
                
                #updated_count += 1
                #logger.info(f"Added DOI to entry '{entry['ID']}': {doi}")
        
        return updated_count
    




class BibliographyEntry(Dict):

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)


    def write(self):
        """
        Convert a dictionary to a BibTeX bibliography entry string.
        
        Parameters:
        entry_dict (dict): Dictionary containing BibTeX entry data.
                        Must include 'ID' and 'ENTRYTYPE' keys.
        
        Returns:
        str: Formatted BibTeX entry string
        
        Example:
        >>> entry = {
        ...     'ID': 'smith2020',
        ...     'ENTRYTYPE': 'article',
        ...     'author': 'Smith, John',
        ...     'title': 'A Great Paper',
        ...     'year': '2020'
        ... }
        >>> print(dict_to_bibtex(entry))
        @article{smith2020,
            author = {Smith, John},
            title = {A Great Paper},
            year = {2020}
        }
        """

        # Check for required keys
        if 'ID' not in self.keys():
            raise ValueError("Dictionary must contain 'ID' key")
        if 'ENTRYTYPE' not in self.keys():
            raise ValueError("Dictionary must contain 'ENTRYTYPE' key")
        
        # Extract the special keys
        entry_id = self.get('ID')
        entry_type = self.get('ENTRYTYPE')
        
        # Start building the BibTeX string
        bibtex_lines = [f"@{entry_type}{{{entry_id},"]
        
        # Add all other fields (excluding ID and ENTRYTYPE)
        fields = []
        for key, value in self.items():
            if key not in ['ID', 'ENTRYTYPE']:
                # Ensure value is wrapped in braces if not already
                if not (str(value).startswith('{') and str(value).endswith('}')):
                    value = f"{{{value}}}"
                fields.append(f"    {key} = {value}")
        
        # Join fields with commas and newlines
        if fields:
            bibtex_lines.append(',\n'.join(fields))
        
        # Close the entry
        bibtex_lines.append("}\n\n")
        
        # Join all lines with newlines
        return '\n'.join(bibtex_lines)


    def is_arxiv_entry(self) -> bool:
        """Check if entry is an arXiv preprint"""

        # Check all fields for 'arxiv' (case insensitive)
        for field, value in self.items():
            if isinstance(value, str) and 'arxiv' in value.lower():
                return True
        return False


    def extract_first_author_lastname(self) -> str:
        """Extract first author's last name from BibTeX author field"""

        authors = self.extract_authors_from_bibtex()
        if not authors:
            return ''
        
        first_author = authors[0]
        # Try to extract last name (assumes "First Last" or "Last, First" format)
        if ',' in first_author:
            return first_author.split(',')[0].strip()
        else:
            # Assume last word is last name
            return first_author.split()[-1] if first_author.split() else ''
    

    def extract_authors_from_bibtex(self) -> List:
        """Extract author list from BibTeX author field"""

        # Handle both 'and' and ',' separators
        authors = re.split(r'\s+and\s+', str(self.get("author")))

        # Clean up authors
        clean_authors = []
        for author in authors:
            author = author.strip()
            if author:
                # Handle "Last, First" format
                if ',' in author:
                    parts = author.split(',')
                    author = f"{parts[1].strip()} {parts[0].strip()}"
                clean_authors.append(author)
        
        return clean_authors
    

    def update_with_crossref(self, crossref_item):
        """Update bibtex entry with Crossref JSON"""
 
        # clear entry, but keep only entry id 
        for key in list(self.keys()):
            if key not in ['ID']:
                del self[key]

        # set entry type to article
        self['ENTRYTYPE'] = 'article'
        
        # Title
        if 'title' in crossref_item and crossref_item['title']:
            self['title'] = crossref_item['title'][0]
        
        # Authors
        if 'author' in crossref_item:
            authors = []
            for author in crossref_item['author']:
                if 'given' in author and 'family' in author:
                    authors.append(f"{author['family']}, {author['given']}")
                elif 'family' in author:
                    authors.append(author['family'])
            if authors:
                self['author'] = ' and '.join(authors)
        
        # Journal
        if 'container-title' in crossref_item and crossref_item['container-title']:
            self['journal'] = crossref_item['container-title'][0]
        
        # Volume, Issue, Pages
        if 'volume' in crossref_item:
            self['volume'] = str(crossref_item['volume'])
        if 'issue' in crossref_item:
            self['number'] = str(crossref_item['issue'])
        if 'page' in crossref_item:
            self['pages'] = crossref_item['page']
        
        # Year
        if 'published-print' in crossref_item:
            self['year'] = str(crossref_item['published-print']['date-parts'][0][0])
        elif 'published-online' in crossref_item:
            self['year'] = str(crossref_item['published-online']['date-parts'][0][0])
        
        # DOI
        if 'DOI' in crossref_item:
            self['doi'] = crossref_item['DOI']
        
        # Publisher
        if 'publisher' in crossref_item:
            self['publisher'] = crossref_item['publisher']
        
        # URL
        if 'URL' in crossref_item:
            self['url'] = crossref_item['URL']

        
class FieldValue():

    def __init__(self, str : str = '') -> None:
        self.str = ''

    
    def get_string(self) -> str:
        return self.str


    def normalized_string(self):
        """Normalize string for comparison"""

        # Remove special characters, convert to lowercase
        s = re.sub(r'[^\w\s]', '', (self.get_string()).lower())

        return ' '.join(s.split())


    def is_fuzzy_match(self, second_value, threshold=0.9):
        """Check if two strings are similar enough"""

        ratio = SequenceMatcher(None, self.normalized_string(), 
                                FieldValue(second_value).normalized_string()).ratio()

        return  ratio >= threshold


    def find_exact_match(self, crossref_results, first_author=None, all_authors=None, year=None):
        """Find exact match from Crossref results"""

        matches = []
        
        for item in crossref_results:
            # Check if it's a journal article
            if item.get('type') != 'journal-article':
                continue
            
            # Check title match
            if 'title' not in item or not item['title']:
                continue
            
            crossref_title = FieldValue(item['title'][0] 
                if isinstance(item['title'], list) else item['title'])
            
            if not self.is_fuzzy_match(crossref_title, 0.85):  # Slightly lower threshold for title
                continue
            
            # Check first author if provided
            if first_author and 'author' in item and item['author']:
                crossref_first = item['author'][0]
                crossref_lastname = FieldValue(crossref_first.get('family', ''))
                if not self.is_fuzzy_match(crossref_lastname):
                    continue
            
            # Check year if provided
            if year:
                pub_year = None
                if 'published-print' in item:
                    pub_year = str(item['published-print']['date-parts'][0][0])
                elif 'published-online' in item:
                    pub_year = str(item['published-online']['date-parts'][0][0])
                
                if pub_year and str(year) != pub_year:
                    continue
            
            matches.append(item)

        # Return match only if exactly one found
        return matches[0] if len(matches) == 1 else None


    def title_case(self):
        """
        Convert a string to proper English title capitalization.
        
        Rules:
        - First and last words are always capitalized
        - Major words (nouns, pronouns, verbs, adjectives, adverbs) are capitalized
        - Minor words (articles, prepositions, conjunctions) are lowercase unless first/last
        - First word after period, colon, em-dash, or en-dash is capitalized
        - Text within double braces {{}} is preserved without changes
        
        Args:
            title (str): The string to convert to title case
            
        Returns:
            str: The string with proper title capitalization
        """
        
        # Define minor words that should be lowercase (unless first/last)
        minor_words = {
            # Articles
            'a', 'an', 'the',
            
            # Coordinating conjunctions
            'and', 'but', 'for', 'nor', 'or', 'so', 'yet',
            
            # Common prepositions (under 5 letters)
            'as', 'at', 'by', 'for', 'from', 'in', 'into', 'like', 
            'of', 'off', 'on', 'onto', 'over', 'to', 'up', 'upon', 'with',
            
            # Other common minor words
            'vs', 'vs.', 'v', 'v.'
        }
        
        if str(self) == '':
            pass
        
        # Find and preserve all {{}} sections
        brace_pattern = r'\{\{[^}]*\}\}'
        brace_sections = []
        brace_placeholder = "<<<BRACE_SECTION_{}>>>"
        
        # Extract and replace {{}} sections with placeholders
        def extract_braces(match):
            brace_sections.append(match.group(0))
            return brace_placeholder.format(len(brace_sections) - 1)
        
        working_title = re.sub(brace_pattern, extract_braces, str(self))
        
        # Define punctuation that triggers capitalization of next word
        # Including LaTeX em-dash and en-dash
        segment_markers = [
            '.', ':', '---', '--',
            '\\textemdash', '\\textemdash{}',
            '\\textendash', '\\textendash{}'
        ]
        
        # Split by these markers while preserving them
        segments = []
        current_segment = []
        words = working_title.split()
        
        for word in words:
            current_segment.append(word)
            
            # Check if this word ends with or is a segment marker
            for marker in segment_markers:
                if word.endswith(marker) or word == marker:
                    # Process current segment
                    segments.append(process_segment(current_segment, minor_words, True))
                    current_segment = []
                    break
        
        # Process any remaining segment
        if current_segment:
            segments.append(process_segment(current_segment, minor_words, False))
        
        # Join all segments
        result = ' '.join(segments)
        
        # Restore {{}} sections
        for i, brace_section in enumerate(brace_sections):
            result = result.replace(brace_placeholder.format(i), brace_section)
        
        self.str = result


    def process_segment(words, minor_words, force_first_cap_next=False):
        """
        Process a segment of words according to title case rules.
        
        Args:
            words (list): List of words to process
            minor_words (set): Set of minor words
            force_first_cap_next (bool): Whether the next segment should have its first word capitalized
            
        Returns:
            str: The processed segment as a string
        """
        if not words:
            return ''
        
        result = []
        for i, word in enumerate(words):
            # Skip placeholders
            if word.startswith("<<<BRACE_SECTION_"):
                result.append(word)
                continue
                
            # Check if word ends with punctuation
            trailing_punct = ''
            clean_word = word
            
            # Extract trailing punctuation (including LaTeX commands)
            for marker in ['.', ':', '---', '--', '\\textemdash', '\\textemdash{}', '\\textendash', '\\textendash{}']:
                if word.endswith(marker):
                    trailing_punct = marker
                    clean_word = word[:-len(marker)]
                    break
            
            # If no clean word left (word was just punctuation), keep as is
            if not clean_word:
                result.append(word)
                continue
            
            # Preserve words that are entirely uppercase (might be acronyms)
            if clean_word.isupper() and len(clean_word) > 1:
                result.append(word)
            # First word is always capitalized
            elif i == 0:
                result.append(capitalize_word(clean_word) + trailing_punct)
            # Last word is always capitalized
            elif i == len(words) - 1:
                result.append(capitalize_word(clean_word) + trailing_punct)
            # Check if it's a minor word
            elif clean_word.lower() in minor_words:
                result.append(clean_word.lower() + trailing_punct)
            # Capitalize major words
            else:
                result.append(capitalize_word(clean_word) + trailing_punct)
        
        return ' '.join(result)


    def capitalize_word(word):
        """
        Capitalize a word while preserving internal capitalization patterns.
        Handles hyphenated words and words with apostrophes.
        
        Args:
            word (str): The word to capitalize
            
        Returns:
            str: The capitalized word
        """
        # Handle hyphenated words
        if '-' in word and not word.startswith('-'):
            parts = word.split('-')
            return '-'.join(capitalize_word(part) if part else part for part in parts)
        
        # Handle words with apostrophes (like don't, it's)
        if "'" in word and len(word) > 1:
            # Only capitalize the first part
            parts = word.split("'")
            if parts[0]:  # Make sure there's something to capitalize
                parts[0] = parts[0].capitalize()
            return "'".join(parts)
        
        # Standard capitalization
        return word.capitalize()


def main():
    """
    Main entry point for the script.
    """
    parser = argparse.ArgumentParser(
        description='Process LaTeX bibliography files to fix title formatting.',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=''''''
    )
    
    parser.add_argument('input_file', 
                        help='Input bibliography file (.bib file)')
    parser.add_argument('output_file', 
                        help='Output bibliography file')    
    parser.add_argument('-a', '--add-dois', 
                        action='store_true',
                        help='Add missing DOIs if found on CrossRef')
    parser.add_argument('-b', '--braces', 
                        action='store_true',
                        help='Fix braces around fields')
    parser.add_argument('-c', '--capitalize', 
                        action='store_true',
                        help='Capitalize title, publisher, and address fields')
    parser.add_argument('-f', '--field-check', 
                        action='store_true',
                        help='Check all entries for necessary fields; report unexpected fields')
    parser.add_argument('-p', '--update-preprints', 
                        action='store_true',
                        help='Update preprints with journal articles if found on CrossRef')
    parser.add_argument('-r', '--remove-unnecessary-fields', 
                        action='store_true',
                        help='Remove unnecessary fields from entries')
    parser.add_argument('-s', '--sort', 
                        action='store_true',
                        help='Sort bibliography entries')
    parser.add_argument('-v', '--versions', 
                        action='store_true',
                        help='Save intermediate versions of bibliography to file')
    
    args = parser.parse_args()

    # get input file name with and without extension
    if args.input_file[-4:] == '.bib':
        input_file_without_ext = args.input_file[:-4]
    else:
        input_file_without_ext = args.input_file
    input_file_with_ext = input_file_without_ext + '.bib'
    
    #current_file = input_file_with_ext
    print(f"🔧 Processing BibTeX file: {args.input_file}")
    
    # read bibliography
    bibliography = Bibliography()
    bibliography.read_from_file(input_file_with_ext)

    if args.update_preprints or args.add_dois:
        # set up crossref client
        client = [] # TODO

    if args.update_preprints:
        # Update preprints with journal articles if found on CrossRef
        bibliography.update_preprints(client)
        if args.versions:
            bibliography.write(input_file_without_ext+'_arXiv-update.bib')

    if args.sort:
        # sort bibliography
        bibliography.sort()
        if args.versions:
            bibliography.write(input_file_without_ext+'_sorted.bib')

    if args.add_dois:
        # update DOIs using crossRef API
        bibliography.add_dois(client)
        if args.versions:
            bibliography.write(input_file_without_ext+'_dois.bib')

    if args.capitalize:
        # Capitalize title, publisher, and address fields
        bibliography.capitalize_titles()
        if args.versions:
            bibliography.write(input_file_without_ext+'_caps.bib')

    if args.braces:
        # Fix braces around fields
        bibliography.format_fields()
        if args.versions:
            bibliography.write(input_file_without_ext+'_braces.bib')

    if args.field_check:
        # Check for missing and unexpected fields in entries
        bibliography.check_completeness()

    if args.remove_unnecessary_fields:
        # Check fields and remove unnecessary fields from entries
        bibliography.remove_unnecessary_fields()
        if args.versions:
            bibliography.write(input_file_without_ext+'_fields.bib')

    # Write final version of the bibliography
    bibliography.write(args.output_file)

    print("\n✅ Processing complete!")


if __name__ == "__main__":
    main()
