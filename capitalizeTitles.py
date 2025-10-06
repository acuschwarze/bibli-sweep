import re

def title_case(title):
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
    
    if not title:
        return title
    
    # Find and preserve all {{}} sections
    brace_pattern = r'\{\{[^}]*\}\}'
    brace_sections = []
    brace_placeholder = "<<<BRACE_SECTION_{}>>>"
    
    # Extract and replace {{}} sections with placeholders
    def extract_braces(match):
        brace_sections.append(match.group(0))
        return brace_placeholder.format(len(brace_sections) - 1)
    
    working_title = re.sub(brace_pattern, extract_braces, title)
    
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
    
    return result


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


# Example usage and test cases
if __name__ == "__main__":
    test_titles = [
        "the great gatsby",
        "war and peace: a russian novel",
        "the art of war. the prince",
        "alice's adventures --- the complete collection",
        "modern physics -- quantum mechanics and relativity",
        "latex formatting \\textemdash the complete guide",
        "writing with style \\textendash{} tips and tricks",
        "Alice and {{bob love fruit}} and vegetables {{greatly}}",
        "the {{API}} guide: using {{getUserName()}} in production",
        "introduction. {{keep this lowercase}} and Continue",
        "the history of {{HTML}} and the web",
        "title with {{multiple}} different {{sections preserved}} here",
        "combined: both {{preserved text}} and regular --- new section begins",
    ]
    
    print("Enhanced Title Capitalization Examples:")
    print("-" * 60)
    
    for title in test_titles:
        capitalized = title_case(title)
        print(f"Original:    {title}")
        print(f"Capitalized: {capitalized}")
        print()
    
    # Interactive mode
    print("\n" + "="*60)
    print("Interactive Mode - Enter titles to capitalize")
    print("Features:")
    print("  - Capitalizes first word after . : --- -- and LaTeX dashes")
    print("  - Preserves text within {{double braces}}")
    print("Type 'quit' to exit")
    print("="*60 + "\n")
    
    while True:
        user_input = input("Enter a title: ")
        if user_input.lower() == 'quit':
            break
        print(f"Capitalized: {title_case(user_input)}\n")