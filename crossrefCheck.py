#!/usr/bin/env python3
"""
BibTeX Updater using Crossref API
Updates preprints to published versions and adds missing DOIs
"""

import re
import sys
import time
import json
import logging
import argparse
from datetime import datetime
from typing import Dict, List, Optional, Tuple
from difflib import SequenceMatcher

import requests
import bibtexparser
from bibtexparser.bwriter import BibTexWriter
from bibtexparser.bibdatabase import BibDatabase

# Configure logging
def setup_logging(log_prefix="bibtex_update"):
    """Setup logging configuration"""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    
    # Create formatters
    formatter = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')
    
    # Setup main logger
    logger = logging.getLogger('bibtex_updater')
    logger.setLevel(logging.INFO)
    
    # File handler for general log
    fh = logging.FileHandler(f'{log_prefix}_{timestamp}.log')
    fh.setFormatter(formatter)
    logger.addHandler(fh)
    
    # Console handler
    ch = logging.StreamHandler()
    ch.setFormatter(formatter)
    logger.addHandler(ch)
    
    # Setup changes logger (for recording specific changes)
    changes_logger = logging.getLogger('changes')
    changes_logger.setLevel(logging.INFO)
    
    # File handler for changes log
    changes_fh = logging.FileHandler(f'{log_prefix}_changes_{timestamp}.log')
    changes_fh.setFormatter(formatter)
    changes_logger.addHandler(changes_fh)
    
    return logger, changes_logger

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
            'query.bibliographic': title,
            'rows': 20  # Get more results for better matching
        }
        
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

# BibTeX processing functions
def extract_authors_from_bibtex(author_string):
    """Extract author list from BibTeX author field"""
    # Handle both 'and' and ',' separators
    authors = re.split(r'\s+and\s+', author_string)
    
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

def extract_first_author_lastname(author_string):
    """Extract first author's last name from BibTeX author field"""
    authors = extract_authors_from_bibtex(author_string)
    if not authors:
        return None
    
    first_author = authors[0]
    # Try to extract last name (assumes "First Last" or "Last, First" format)
    if ',' in first_author:
        return first_author.split(',')[0].strip()
    else:
        # Assume last word is last name
        return first_author.split()[-1] if first_author.split() else None

def normalize_string(s):
    """Normalize string for comparison"""
    if not s:
        return ""
    # Remove special characters, convert to lowercase
    s = re.sub(r'[^\w\s]', '', s.lower())
    return ' '.join(s.split())

def fuzzy_match(str1, str2, threshold=0.9):
    """Check if two strings are similar enough"""
    return SequenceMatcher(None, normalize_string(str1), normalize_string(str2)).ratio() >= threshold

def crossref_to_bibtex(crossref_item, entry_key):
    """Convert Crossref JSON to BibTeX entry"""
    entry = {'ID': entry_key, 'ENTRYTYPE': 'article'}
    
    # Title
    if 'title' in crossref_item and crossref_item['title']:
        entry['title'] = crossref_item['title'][0]
    
    # Authors
    if 'author' in crossref_item:
        authors = []
        for author in crossref_item['author']:
            if 'given' in author and 'family' in author:
                authors.append(f"{author['family']}, {author['given']}")
            elif 'family' in author:
                authors.append(author['family'])
        if authors:
            entry['author'] = ' and '.join(authors)
    
    # Journal
    if 'container-title' in crossref_item and crossref_item['container-title']:
        entry['journal'] = crossref_item['container-title'][0]
    
    # Volume, Issue, Pages
    if 'volume' in crossref_item:
        entry['volume'] = str(crossref_item['volume'])
    if 'issue' in crossref_item:
        entry['number'] = str(crossref_item['issue'])
    if 'page' in crossref_item:
        entry['pages'] = crossref_item['page']
    
    # Year
    if 'published-print' in crossref_item:
        entry['year'] = str(crossref_item['published-print']['date-parts'][0][0])
    elif 'published-online' in crossref_item:
        entry['year'] = str(crossref_item['published-online']['date-parts'][0][0])
    
    # DOI
    if 'DOI' in crossref_item:
        entry['doi'] = crossref_item['DOI']
    
    # Publisher
    if 'publisher' in crossref_item:
        entry['publisher'] = crossref_item['publisher']
    
    # URL
    if 'URL' in crossref_item:
        entry['url'] = crossref_item['URL']
    
    return entry

def is_arxiv_entry(entry):
    """Check if entry is an arXiv preprint"""
    # Check all fields for 'arxiv' (case insensitive)
    for field, value in entry.items():
        if isinstance(value, str) and 'arxiv' in value.lower():
            return True
    return False

def find_exact_match(crossref_results, title, first_author=None, all_authors=None, year=None):
    """Find exact match from Crossref results"""
    matches = []
    
    for item in crossref_results:
        # Check if it's a journal article
        if item.get('type') != 'journal-article':
            continue
        
        # Check title match
        if 'title' not in item or not item['title']:
            continue
        
        crossref_title = item['title'][0] if isinstance(item['title'], list) else item['title']
        if not fuzzy_match(title, crossref_title, 0.85):  # Slightly lower threshold for title
            continue
        
        # Check first author if provided
        if first_author and 'author' in item and item['author']:
            crossref_first = item['author'][0]
            crossref_lastname = crossref_first.get('family', '')
            if not fuzzy_match(first_author, crossref_lastname):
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

def update_arxiv_to_published(db, client, changes_logger):
    """Update arXiv entries to published versions"""
    updated_count = 0
    
    for entry in db.entries:
        if not is_arxiv_entry(entry):
            continue
        
        # Extract information for search
        title = entry.get('title', '').replace('{', '').replace('}', '')
        first_author = None
        if 'author' in entry:
            first_author = extract_first_author_lastname(entry['author'])
        
        if not title:
            continue
        
        logger.info(f"Checking arXiv entry: {entry.get('ID', 'unknown')}")
        
        # Search Crossref
        results = client.search_by_title_author(title, first_author)
        
        # Find exact match
        match = find_exact_match(results, title, first_author)
        
        if match:
            # Create new entry from Crossref data
            new_entry = crossref_to_bibtex(match, entry['ID'])
            
            # Log the change
            changes_logger.info(f"ARXIV->PUBLISHED: Entry '{entry['ID']}'")
            changes_logger.info(f"  Old title: {entry.get('title', 'N/A')}")
            changes_logger.info(f"  New title: {new_entry.get('title', 'N/A')}")
            changes_logger.info(f"  Journal: {new_entry.get('journal', 'N/A')}")
            changes_logger.info(f"  DOI: {new_entry.get('doi', 'N/A')}")
            
            # Update the entry
            old_entry = entry.copy()
            entry.clear()
            entry.update(new_entry)
            
            updated_count += 1
            logger.info(f"Updated arXiv entry '{entry['ID']}' to published version")
    
    return updated_count

def add_missing_dois(db, client, changes_logger):
    """Add missing DOIs to entries"""
    updated_count = 0
    
    for entry in db.entries:
        # Skip if DOI already exists or if it's not an article
        if 'doi' in entry or entry.get('ENTRYTYPE') not in ['article', 'inproceedings']:
            continue
        
        # Extract information for search
        title = entry.get('title', '').replace('{', '').replace('}', '')
        authors = extract_authors_from_bibtex(entry.get('author', ''))
        year = entry.get('year', '')
        
        if not title:
            continue
        
        logger.info(f"Checking for DOI: {entry.get('ID', 'unknown')}")
        
        # Search Crossref
        results = client.search_by_title_author(title, year=year)
        
        # Find exact match with stricter criteria for DOI addition
        matches = []
        for item in results:
            if 'title' not in item or not item['title']:
                continue
            
            crossref_title = item['title'][0] if isinstance(item['title'], list) else item['title']
            if not fuzzy_match(title, crossref_title, 0.95):  # Higher threshold for DOI matching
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
            changes_logger.info(f"DOI_ADDED: Entry '{entry['ID']}'")
            changes_logger.info(f"  Title: {title}")
            changes_logger.info(f"  Added DOI: {doi}")
            
            updated_count += 1
            logger.info(f"Added DOI to entry '{entry['ID']}': {doi}")
    
    return updated_count

def main():
    parser = argparse.ArgumentParser(description='Update BibTeX file using Crossref API')
    parser.add_argument('input_file', help='Input BibTeX file')
    parser.add_argument('-o', '--output', help='Output BibTeX file (default: input_file_updated.bib)')
    parser.add_argument('-d', '--delay', type=float, default=1.0, 
                       help='Delay between API calls in seconds (default: 1.0)')
    parser.add_argument('--log-prefix', default='bibtex_update', 
                       help='Prefix for log files (default: bibtex_update)')
    
    args = parser.parse_args()
    
    # Setup logging
    global logger
    logger, changes_logger = setup_logging(args.log_prefix)
    
    # Determine output file
    if args.output:
        output_file = args.output
    else:
        output_file = args.input_file.replace('.bib', '_updated.bib')
    
    logger.info(f"Starting BibTeX update process")
    logger.info(f"Input file: {args.input_file}")
    logger.info(f"Output file: {output_file}")
    
    try:
        # Load BibTeX file
        with open(args.input_file, 'r', encoding='utf-8') as bibtex_file:
            parser = bibtexparser.bparser.BibTexParser(common_strings=True)
            db = bibtexparser.load(bibtex_file, parser)
        
        logger.info(f"Loaded {len(db.entries)} entries from BibTeX file")
        
        # Initialize Crossref client
        client = CrossrefClient(delay=args.delay)
        
        # Update arXiv entries to published versions
        logger.info("=" * 50)
        logger.info("Phase 1: Converting arXiv preprints to published articles")
        arxiv_updated = update_arxiv_to_published(db, client, changes_logger)
        logger.info(f"Updated {arxiv_updated} arXiv entries to published versions")
        
        # Add missing DOIs
        logger.info("=" * 50)
        logger.info("Phase 2: Adding missing DOIs")
        doi_updated = add_missing_dois(db, client, changes_logger)
        logger.info(f"Added DOIs to {doi_updated} entries")
        
        # Write updated BibTeX file
        writer = BibTexWriter()
        with open(output_file, 'w', encoding='utf-8') as bibtex_file:
            bibtex_file.write(writer.write(db))
        
        logger.info("=" * 50)
        logger.info(f"Update complete!")
        logger.info(f"Total changes: {arxiv_updated + doi_updated}")
        logger.info(f"Updated file written to: {output_file}")
        logger.info(f"Check log files for details of all changes")
        
    except Exception as e:
        logger.error(f"Fatal error: {e}", exc_info=True)
        sys.exit(1)

if __name__ == "__main__":
    main()