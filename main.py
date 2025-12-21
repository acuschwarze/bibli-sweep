import os, sys, time, warnings
import re, csv
import argparse, logging, requests
import bibtexparser
from typing import List, Tuple, Set, Optional, Dict
from difflib import SequenceMatcher


def line_set_from_file(filepath: str) -> Set[str]:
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


class Bibliography():
    
    def __init__(self, input_file : str = '', 
                 content : str = '', 
                 instant_load : bool = False, 
                 parse_entries : bool = True
                ) -> None:
        
        self.input_file = input_file
        self.content = content
        self.entries = []

        if instant_load:
            self.read_from_file(parse_entries=parse_entries)


    def read_from_file(self, 
                       input_file : str  = '', 
                       parse_entries : bool = True
                      ) -> None:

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
        db = bibtexparser.loads(self.content, parser)
        self.entries = [BibliographyEntry(e) for e in db.entries]

    
    def update_content(self):
        '''Update contents string from list of entries.'''

        # extract preamble if any
        preamble = self.content.split('@')[0]
        self.content = preamble

        for entry in self.entries:
            self.content = self.content + entry.write()

    
    def write(self, output_file, verbose=True):
        '''Write the output file'''

        # update content from entries list
        self.update_content()

        try:
            with open(output_file, 'w', encoding='utf-8') as f:
                f.write(self.content)
            if verbose:
                print(f'Saved bibliography to file {output_file}.')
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
            first_author = ''
            if 'author' in entry:
                first_author = entry.extract_first_author_lastname() 
            
            if not title:
                continue
                        
            # Search Crossref
            results = client.search_by_title_author(title, first_author)
            
            # Find exact match
            #match = title_value.find_exact_match(results, first_author) 
            match = entry.find_exact_match(results) 
            
            if match:
                # Create new entry from Crossref data
                print(f"ARXIV->PUBLISHED: Entry '{entry['ID']}'")
                print('UPDATED WITH')
                print(match['title'])
                print(match['container-title'])
                print([(author['given'], author['family']) for author in match['author']])

                entry.update_with_crossref(match)
                
                updated_count += 1
        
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
            
            # Search Crossref
            if authors:
                results = client.search_by_title_author(title, first_author=authors[0], year=year)
            else:
                results = client.search_by_title_author(title, year=year)
            #print('results', len(results), results[0])
            
            # Find exact match with stricter criteria for DOI addition
            matches = []
            for item in results:
                if 'title' not in item or not item['title']:
                    continue
                
                crossref_title = (item['title'][0] if isinstance(item['title'], list) else item['title'])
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
                if bool(authors and 'author' in item and item['author']):
                    # Compare number of authors
                    if abs(len(authors) - len(item['author'])) > 2:  # Allow some flexibility
                        continue
                
                if 'DOI' in item:
                    #print('doi added!')
                    matches.append(item)
            
            # Add DOI if exactly one match found
            if len(matches) == 1 and 'DOI' in matches[0]:
                doi = matches[0]['DOI']
                print("Add DOI to entry for "+entry['ID'])
                entry['doi'] = doi
                
        return updated_count
    

    def capitalize(self, fields=None, 
            report_file='unmatched_protected_names.txt',
            reference_file='phrases-reference.txt', ):
        """
        Process a BibTeX file to adjust formatting and capitalization.
        
        Args:
            reference_file: Path to reference phrases text file
            report_file: Path to output TSV report file
        """

        # set capitalizable fields if none given
        if fields is None:
            fields = {'title', 'booktitle', 'journal', 'publisher', 'address'}

        # Load reference phrases
        reference_phrases = line_set_from_file(reference_file)
                
        # Process entries and collect unmatched phrases
        unmatched_phrases = []
        processed_content = self.content
        offset = 0
        
        for entry in self.entries: 
            # Process capitalizable fields
            for field_name in fields:
                if field_name in entry.keys():
                    unmatched_phrases += entry.capitalize(field_name, reference_phrases) 
             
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


    def format_fields(self,
        always_braced = {'booktitle', 'journal', 'publisher', 'address'},
        never_braced = {'pages', 'volume', 'number'},
        book_types = {'book', 'inbook', 'incollection', 'booklet'}
        ):
        """
        Format fields with braces according to the (user-)specified rules for field types.
        """

        for entry in self.entries:
            # Process the entry
            entry.format_fields(always_braced=always_braced, 
                                never_braced=never_braced, 
                                book_types=book_types)
            

    def check_completeness(self) -> None:
        
        # Validate and clean each entry
        for entry in self.entries:
            entry.validate()


    def remove_unnecessary_fields(self) -> None:
        
        # Validate and clean each entry
        for entry in self.entries:
            entry.clean()


class BibliographyEntry(Dict[str,str]):

    requirements = {
        'article': {
            'necessary': {'author', 'journal', 'title', 'year'},
            'optional': {'archiveprefix', 'doi', 'eprint', 'month', 'number', 'pages', 'volume'},
            'unnecessary': {'abstract', 'arxiv', 'arxivid', 'address', 'copyright', 'issn', 
                            'langid',  'publisher', 'shorttitle', 'url', 'urldate'}
        },
        'book': {
            'necessary': {'address', 'author', 'publisher', 'title', 'year'},
            'optional': {'edition', 'isbn', 'issn'},
            'unnecessary': {'abstract', 'doi', 'langid', 'url', 'urldate', 'month', 'number', 'pages'}
        },
        'inbook': {
            'necessary': {'address', 'author', 'booktitle', 'editor', 'publisher', 'title', 'year'},
            'optional': {'isbn', 'issn', 'month', 'number', 'pages'},
            'unnecessary': {'abstract', 'doi', 'langid', 'url', 'urldate'}
        },
        'incollection': {
            'necessary': {'address', 'author', 'booktitle', 'editor', 'publisher', 'title', 'year'},
            'optional': {'doi', 'isbn', 'issn', 'month', 'number', 'pages'},
            'unnecessary': {'abstract', 'langid', 'url', 'urldate'}
        },
        'inproceedings': {
            'necessary': {'address', 'author', 'booktitle', 'publisher', 'title', 'year'},
            'optional': {'doi', 'editor', 'isbn', 'issn', 'month', 'number', 'pages'},
            'unnecessary': {'abstract', 'langid', 'url', 'urldate'}
        },
        'misc': {
            'necessary': {'title', 'url', 'urldate'},
            'optional': {'author', 'doi', 'editor', 'howpublished', 'month', 
                         'note', 'pages', 'publisher', 'year'},
            'unnecessary': {'abstract'}  
        }
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)


    def write(self) -> str:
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
        for key, value in sorted(self.items()):
            if key not in ['ID', 'ENTRYTYPE']:
                # Ensure value is wrapped in braces if not already
                if True: #not (str(value).startswith('{') and str(value).endswith('}')):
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
            if field=='journal':
                if isinstance(value, str) and 'arxiv' in value.lower():
                    print('Found preprint:', self.get('ID'), 'has', field, '=', value)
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


    def capitalize(self, field_name, reference_phrases: Set[str]) -> List:
        """
        Process a field value: apply title case and handle braced phrases.
        
        Args:
            field_value: The original field value
            reference_phrases: Set of reference phrases
            field_name: Name of the field being processed
            entry_key: Key of the bibliography entry
            unmatched_phrases: List to collect unmatched phrases
            
        Returns:
            Processed field value
        """
        # First convert string field value to FieldValue type
        processed_value = FieldValue(self[field_name])

        # Find and mask double-braced phrases
        double_braced_phrases = processed_value.find_double_braced_phrases()
        masked_string = processed_value.str
        for phrase_with_braces, start, end in reversed(double_braced_phrases):
            masked_string = masked_string[:start] + masked_string[end:]
        
        # Check for single braces around the value:
        has_single_braces = False
        if len(masked_string) >= 2:
            if masked_string[0] == '{' and masked_string[-1] == '}':
                has_single_braces = True
            
        # Remove single braces if present
        if has_single_braces:
            processed_value = FieldValue((processed_value.str)[1:-1])

        # Apply title case
        processed_value.title_case()
        
        # Find and process double-braced phrases
        double_braced_phrases = processed_value.find_double_braced_phrases()

        # TODO: remove double braces around phrases if it does not change capitalization
        for phrase_with_braces, start, end in reversed(double_braced_phrases):
            phrase_content = phrase_with_braces[2:-2]
            # create FieldValue instance with same string
            phrase_content_fv = FieldValue(phrase_content)
            # apply capitalization to new FieldValue
            phrase_content_fv.title_case()
            # compare phrase content before and after capitalization
            if phrase_content == phrase_content_fv.str:
                # remove braces
                processed_value.str = (processed_value.str[:start] + 
                    phrase_content + processed_value.str[end:])

        # Update list of double braced phrases
        double_braced_phrases = processed_value.find_double_braced_phrases()

        unmatched_phrases = []
        # Process phrases from end to beginning to maintain positions
        for phrase_with_braces, start, end in reversed(double_braced_phrases):
            # Extract the phrase content (without braces)
            phrase_content = phrase_with_braces[2:-2]
            
            # Normalize for comparison
            normalized = FieldValue(phrase_content).normalized_string()
            
            # Find matching reference phrase (case-insensitive)
            matched = False
            for ref_phrase in reference_phrases:
                if FieldValue(ref_phrase).normalized_string() == normalized:
                    # Replace with reference phrase (preserving braces)
                    new_phrase = '{{' + ref_phrase.rstrip() + '}}'
                    processed_value.str = (processed_value.str[:start] + 
                        new_phrase + processed_value.str[end:])
                    matched = True
                    break
            
            if not matched:
                # do not count words after colons, dashes, exclamation or 
                # question marks as 
                special_character_detected = False
                if start >= 2:
                    special_character_detected = any(
                        c in processed_value.str[start-2:start] for c in ':-!?')
                if special_character_detected:
                     continue

                # Add to unmatched phrases table
                unmatched_phrases.append({
                    'phrase': phrase_content,
                    'field_content': self[field_name],
                    'field_name': field_name,
                    'entry_key': self['ID']
                })
        
        # Restore single braces around field if previously detected
        if has_single_braces:
            self[field_name] = '{'+processed_value.str+'}'
        else:
            self[field_name] = processed_value.str

        return unmatched_phrases   
        

    def format_fields(self,
        always_braced = {'booktitle', 'journal', 'publisher', 'address'},
        never_braced = {'pages', 'volume', 'number'},
        book_types = {'book', 'inbook', 'incollection', 'booklet'}
        ):
            
        # Determine if this is a book-type entry
        is_book = self['ENTRYTYPE'] in book_types
        
        # Determine if this is an article-type entry
        is_article = self['ENTRYTYPE'] == 'article'

        for k in self.keys():
                    
            # Determine if this field should have braces
            should_have_braces = False
                    
            if k in always_braced:
                should_have_braces = True
            elif k in never_braced:
                should_have_braces = False
            elif k == 'title':
                if is_book:
                    should_have_braces = True
                elif is_article:
                    should_have_braces = False
                else:
                    continue
            else:
                continue
                    
            # Process the field value
            value = FieldValue(self[k])
            value.set_braces(should_have_braces)
            self[k] = value.str
    

    def validate(self) -> None:
        """
        Validate a single BibTeX entry.
        
        Args:
            entry: Dictionary representing a BibTeX entry
            
        Returns:
            Cleaned entry dictionary with unnecessary fields removed
        """
        entry_type = self.get('ENTRYTYPE', '').lower()
        entry_key = self.get('ID', 'unknown')
        
        # Abort if no requirements exist for entry type
        if entry_type not in BibliographyEntry.requirements.keys():
            warning_msg = f"Unknown entry type '{entry_type}' for entry '{entry_key}'"
            warnings.warn(warning_msg)
            return None
        
        # Get requirements for this entry type
        requirements = BibliographyEntry.requirements[entry_type]
        
        necessary = requirements['necessary']
        optional = requirements['optional']
        unnecessary = requirements['unnecessary']
        
        # Get all fields in the entry (excluding ENTRYTYPE and ID)
        entry_fields = set(k.lower() for k in self.keys() 
                          if k not in ['ENTRYTYPE', 'ID'])
        
        # Check for missing necessary fields
        missing = necessary - entry_fields
        if missing:
            print(f"Entry '{entry_key}' ({entry_type}) missing necessary fields: {', '.join(missing)}")
                
        anticipated = necessary.union(optional, unnecessary)
        unanticipated = entry_fields - anticipated

        if unanticipated:
            print(f"Entry '{entry_key}' ({entry_type}) has unanticipated fields: {', '.join(unanticipated)}")


    def clean(self) -> None:
        """
        Validate a single BibTeX entry.
        
        Args:
            entry: Dictionary representing a BibTeX entry
            
        Returns:
            Cleaned entry dictionary with unnecessary fields removed
        """
        entry_type = self.get('ENTRYTYPE', '').lower()
        entry_key = self.get('ID', 'unknown')
        
        # Get requirements for this entry type
        if entry_type not in BibliographyEntry.requirements.keys():
            warning_msg = f"Unknown entry type '{entry_type}' for entry '{entry_key}'"
            warnings.warn(warning_msg)
            return None
        
        requirements = BibliographyEntry.requirements[entry_type]
        unnecessary = requirements['unnecessary']
                
        # Process each field
        list_of_fields = list(self.keys())
        for field in list_of_fields:

            if field in ['ENTRYTYPE', 'ID']:
                continue
            
            field_lower = field.lower()
        
            if field_lower in unnecessary:
                # Remove unnecessary field
                warning_msg = f"Removing unnecessary field '{field}' from entry '{entry_key}' ({entry_type})"
                #print(warning_msg) #TODO toggle back in
                del self[field]


    def find_exact_match(self, crossref_results):
        """Find exact match from Crossref results"""

        matches = []
        
        for item in crossref_results:
            # Check if it's a journal article
            if item.get('type') != 'journal-article':
                continue
            
            # Check title match
            if 'title' not in item or not item['title']:
                continue
            
            crossref_title = (item['title'][0] 
                if isinstance(item['title'], list) else item['title'])
            
            if not FieldValue(self['title']).is_fuzzy_match(crossref_title, 0.85):  # Slightly lower threshold for title
                continue

            # Check first author if provided
            if bool(self['author'] and 'author' in item and item['author']):
                first_author = self.extract_first_author_lastname() 
                crossref_first = item['author'][0]
                crossref_lastname = crossref_first.get('family', '')

                if not FieldValue(first_author).is_fuzzy_match(crossref_lastname):
                    continue
            
            # Check year if provided
            if self['year']:
                pub_year = None
                if 'published-print' in item:
                    pub_year = str(item['published-print']['date-parts'][0][0])
                elif 'published-online' in item:
                    pub_year = str(item['published-online']['date-parts'][0][0])
                
                if pub_year and str(self['year']) != pub_year:
                    continue
            
            matches.append(item)

        # Return match only if exactly one found
        return matches[0] if len(matches) == 1 else None


class FieldValue():

    def __init__(self, str : str) -> None:
        self.str = str

    
    def get_string(self) -> str:
        return self.str


    def normalized_string(self, remove_braces=False) -> str:
        """Normalize string for comparison"""

        # Remove outer double braces if present
        value = (self.str).rstrip()
        if value.startswith('{') and value.endswith('}'):
            value = value[1:-1]

        # Remove special characters, convert to lowercase
        s = re.sub(r'[^\w\s]', '', value.rstrip().lower())
        s_normalized = ' '.join(s.split())

        return s_normalized


    def is_fuzzy_match(self, second_value, threshold=0.9):
        """Check if two strings are similar enough"""

        ratio = SequenceMatcher(None, self.normalized_string(), 
                                FieldValue(second_value).normalized_string()).ratio()

        return  ratio >= threshold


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
        
        if self.str == '':
            pass
        
        # Find and preserve all {{}} sections
        brace_pattern = r'\{\{[^}]*\}\}'
        brace_sections = []
        brace_placeholder = "<<<BRACE_SECTION_{}>>>"
        
        # Extract and replace {{}} sections with placeholders
        def extract_braces(match):
            brace_sections.append(match.group(0))
            return brace_placeholder.format(len(brace_sections) - 1)
        
        working_title = re.sub(brace_pattern, extract_braces, self.str)

        # Check for braces around the entire field
        is_braced_title = False
        if len(working_title) >= 2:
            if working_title[0] =='{' and working_title[1] =='}':
                is_braced_title = True
                working_title = working_title[1:-1]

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
                    segments.append(FieldValue.process_segment(
                        current_segment, minor_words, True))
                    current_segment = []
                    break
        
        # Process any remaining segment
        if current_segment:
            segments.append(FieldValue.process_segment(
                current_segment, minor_words, False))
        
        # Join all segments
        result = ' '.join(segments)

        # Restore braces around title
        if is_braced_title:
            result = '{' + result + '}'
        
        # Restore {{}} sections
        for i, brace_section in enumerate(brace_sections):
            result = result.replace(brace_placeholder.format(i), brace_section)
        
        self.str = result


    def find_double_braced_phrases(self) -> List[Tuple[str, int, int]]:
        """
        Find all double-braced phrases in text.
        
        Returns:
            List of (phrase_with_braces, start_pos, end_pos)
        """
        phrases = []
        pattern = r'\{\{([^}]*)\}\}'
        for match in re.finditer(pattern, self.str):
            phrases.append((match.group(0), match.start(), match.end()))
        return phrases

    
    def set_braces(self, should_have_braces: bool) -> None:
        """
        Process a field value to add or remove outer braces.
        
        Args:
            value: The field value to process
            should_have_braces: True if braces should be added, False if they should be removed
        
        Returns:
            The processed value
        """
        # Strip leading/trailing whitespace
        value = (self.str).strip()
        #print('value in set_braces', value)
        
        # Check if value already has outer braces
        has_outer_braces = (value.startswith('{') and value.endswith('}'))
        
        if should_have_braces and not has_outer_braces:
            # Add braces if they should be there but aren't
            self.str =  '{' + value + '}'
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
                self.str = inner_content


    @staticmethod
    def process_segment(words : str, minor_words, force_first_cap_next=False) -> str:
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
                result.append(FieldValue.capitalize_word(clean_word) + trailing_punct)
            # Last word is always capitalized
            elif i == len(words) - 1:
                result.append(FieldValue.capitalize_word(clean_word) + trailing_punct)
            # Check if it's a minor word
            elif clean_word.lower() in minor_words:
                result.append(clean_word.lower() + trailing_punct)
            # Capitalize major words
            else:
                result.append(FieldValue.capitalize_word(clean_word) + trailing_punct)
        
        return ' '.join(result)


    @staticmethod
    def capitalize_word(word: str) -> str:
        """
        Capitalize a word while preserving internal capitalization patterns.
        Handles hyphenated words and words with apostrophes.
        
        Args:
            word (str): The word to capitalize
            
        Returns:
            str: The capitalized wordself.__class__
        """
        # Handle hyphenated words
        if '-' in word and not word.startswith('-'):
            parts = word.split('-')
            return '-'.join(FieldValue.capitalize_word(part) 
                            if part else part for part in parts)
        
        # Handle words with apostrophes (like don't, it's)
        if "'" in word and len(word) > 1:
            # Only capitalize the first part
            parts = word.split("'")
            if parts[0]:  # Make sure there's something to capitalize
                parts[0] = parts[0].capitalize()
            return "'".join(parts)
        
        # Standard capitalization
        return word.capitalize()


# Crossref API functions
class CrossrefClient:

    """Client for interacting with Crossref API"""
    
    BASE_URL = "https://api.crossref.org/works"
    HEADERS = {'User-Agent': 'BibTeX-Updater/1.0 (mailto:your-email@example.com)'}
    
    def __init__(self, delay=1.0):
        """Initialize client with rate limiting delay"""
        self.delay = delay
        self.logger = logging.getLogger('bibtex_updater')
    
    def search_by_title_author(self, title, first_author=None, all_authors=None, year=None):
        """Search Crossref by title and optionally author(s) and year"""
        params = {
            'rows': 20  # Get more results for better matching
        }

        if hasattr(title, 'str'):
            # title is probably a FieldValue
            params['query.bibliographic'] = title.str
        else:
            # title is probably a string
            params['query.bibliographic'] = title
        
        if first_author:
            params['query.author'] = first_author
        
        try:
            time.sleep(self.delay)  # Rate limiting
            response = requests.get(self.BASE_URL, params=params, headers=self.HEADERS)
            response.raise_for_status()
            data = response.json()
            
            if data['message']['total-results'] == 0:
                return []
            
            results = []
            for item in data['message']['items']:
                # Filter by year if provided
                if year and 'published-print' in item:
                    pub_year = item['published-print']['date-parts'][0][0]
                    if str(pub_year) != str(year):
                        continue
                
                results.append(item)
            
            return results
            
        except Exception as e:
            self.logger.error(f"Crossref API error: {e}")
            return []
    
    def get_by_doi(self, doi):
        """Get metadata by DOI"""
        try:
            time.sleep(self.delay)
            url = f"{self.BASE_URL}/{doi}"
            response = requests.get(url, headers=self.HEADERS)
            response.raise_for_status()
            return response.json()['message']
        except Exception as e:
            self.logger.error(f"Error fetching DOI {doi}: {e}")
            return None
        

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
    parser.add_argument('--output_file', 
                        default='',
                        help='Output bibliography file')    
    parser.add_argument('-b', '--braces', 
                        action='store_true',
                        help='Fix braces around fields')
    parser.add_argument('-c', '--capitalize', 
                        action='store_true',
                        help='Capitalize title, publisher, and address fields')
    parser.add_argument('-d', '--dois', 
                        action='store_true',
                        help='Add missing DOIs if found on CrossRef')
    parser.add_argument('-r', '--report-unexpected-fields', 
                        action='store_true',
                        help='Check all entries for necessary fields; report unexpected fields')
    parser.add_argument('-s', '--sort', 
                        action='store_true',
                        help='Sort bibliography entries')
    parser.add_argument('-t', '--terse-entries', 
                        action='store_true',
                        help='Remove unnecessary fields from bibliography entries')
    parser.add_argument('-u', '--update-preprints', 
                        action='store_true',
                        help='Update preprints with journal articles if found on CrossRef')
    parser.add_argument('-v', '--versions', 
                        action='store_true',
                        help='Save intermediate versions of bibliography to file')
    parser.add_argument('--name-reference', 
                        default='phrases-reference.txt',
                        help='Path to file that includes a list of names or phrases with special capitalization')
    parser.add_argument('--output-path',
                        default='',
                        help='Path to directory in which output files should be saved')
    args = parser.parse_args()

    # get input file name with and without extension
    if args.input_file[-4:] == '.bib':
        input_file_without_ext = args.input_file[:-4]
    else:
        input_file_without_ext = args.input_file
    input_file_with_ext = input_file_without_ext + '.bib'

    # get output filename
    if args.output_file == '':
        output_filename = input_file_without_ext +'_processed.bib'
    else:
        output_filename = args.output_file
    
    #current_file = input_file_with_ext
    print(f"Processing BibTeX file: {args.input_file}")
    
    # read bibliography
    bibliography = Bibliography()
    bibliography.read_from_file(input_file=input_file_with_ext)

    client = None
    if args.update_preprints or args.dois:
        # set up crossref client
        print('-'*60+f"\nSetting up CrossRef client ...")
        client = CrossrefClient(delay=0.1)

    if args.update_preprints:
        # Update preprints with journal articles if found on CrossRef
        print('-'*60+f"\nCheck for published preprints on crossref and update ...")
        bibliography.update_preprints(client)
        if args.versions:
            fpath = os.path.join(args.output_path, 
                                 input_file_without_ext+'_arXiv-update.bib')
            bibliography.write(fpath, verbose=True)

    if args.sort:
        # sort bibliography
        print('-'*60+f"\nSort bibliography entries ...")
        bibliography.sort()
        if args.versions:
            fpath = os.path.join(args.output_path, 
                                 input_file_without_ext+'_sorted.bib')            
            bibliography.write(fpath, verbose=True)

    if args.dois:
        # update DOIs using crossRef API
        print('-'*60+f"\nAdd DOIs to entries using CrossRef data'...")
        bibliography.add_dois(client)
        if args.versions:
            fpath = os.path.join(args.output_path, 
                                 input_file_without_ext+'_dois.bib')                        
            bibliography.write(fpath, verbose=True)

    if args.capitalize:
        # Capitalize title, publisher, and address fields
        print('-'*60+f"\nCapitalize title fields ...")
        report_file = os.path.join(args.output_path, 
                                   input_file_without_ext + '_unmatched-names.txt')
        bibliography.capitalize(
            reference_file=args.name_reference,
            report_file=report_file)
        if args.versions:
            fpath = os.path.join(args.output_path, 
                                 input_file_without_ext+'_caps.bib')            
            bibliography.write(fpath, verbose=True)

    if args.braces:
        # Fix braces around fields
        print('-'*60+f"\nAdjust braces around fields ...")
        bibliography.format_fields()
        if args.versions:
            fpath = os.path.join(args.output_path, 
                                 input_file_without_ext+'_braces.bib')                    
            bibliography.write(fpath, verbose=True)

    if args.report_unexpected_fields:
        # Check for missing and unexpected fields in entries
        print('-'*60+f"\nValidate bibliography entries ...")
        bibliography.check_completeness()

    if args.terse_entries:
        # Check fields and remove unnecessary fields from entries
        print('-'*60+f"\nRemove unnecessary fields ...")
        bibliography.remove_unnecessary_fields()
        if args.versions:
            fpath = os.path.join(args.output_path, 
                                 input_file_without_ext+'_terse.bib')            
            bibliography.write(fpath, verbose=True)

    # Write final version of the bibliography
    fpath = os.path.join(args.output_path, output_filename) 
    bibliography.write(fpath, verbose=True)

    print("\nProcessing complete!")


if __name__ == "__main__":
    main()
