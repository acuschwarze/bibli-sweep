# BibTeX Bibliography Processor

A Python tool for cleaning, standardizing, and enhancing BibTeX bibliography files (`.bib`) for LaTeX documents. Automates common bibliography maintenance tasks including capitalization fixes, DOI lookup, preprint-to-publication updates, and field validation.

## Main Functionality

The script processes BibTeX files to:
- **Standardize capitalization** using English title case rules while preserving special phrases
- **Add/remove braces** around field values based on entry type conventions
- **Fetch missing DOIs** and update arXiv preprints with published versions via CrossRef API
- **Validate entries** against configurable field requirements
- **Remove clutter** by stripping unnecessary fields
- **Sort entries** alphabetically by type and citation key

---

## Repository Structure

```
├── main.py                  # Main processing script
├── phrases-reference.txt    # Special phrases to preserve during capitalization
├── entry-requirements.json  # Field requirements per entry type
├── input_files/             # Place input .bib files here
└── output_files/            # Processed files are saved here
```

### File Descriptions

| File | Description |
|------|-------------|
| `main.py` | Core Python script containing all processing logic. Parses BibTeX files, applies transformations, and interfaces with the CrossRef API. |
| `phrases-reference.txt` | One phrase per line. These phrases retain their exact capitalization during title case conversion (e.g., acronyms like `PageRank`, gene names like `p19INK4d`, database names like `BioGRID`). |
| `entry-requirements.json` | JSON configuration defining which fields are `necessary`, `optional`, or `unnecessary` for each BibTeX entry type (`article`, `book`, `inproceedings`, etc.). |
| `input_files/` | Directory for placing `.bib` files to be processed. |
| `output_files/` | Directory where processed output files are saved. |

---

## Installation

### Requirements

- Python 3.7+
- Required packages:

```bash
pip install bibtexparser requests
```

---

## Usage

### Basic Syntax

```bash
python main.py <input_file> [options]
```

### Quick Test Command

```bash
python main.py input_files/test --output-path output_files -bcdrstuv > output_files/out.txt
```

This runs all processing options on `test.bib` (or `test`), saves outputs to `output_files/`, saves intermediate versions, and logs output to `out.txt`.

### Command-Line Options

| Flag | Long Option | Description |
|------|-------------|-------------|
| `-b` | `--braces` | Add or remove braces around field values based on entry type conventions |
| `-c` | `--capitalize` | Apply English title case to title, booktitle, journal, publisher, and address fields |
| `-d` | `--dois` | Search CrossRef for missing DOIs and add them to matching entries |
| `-r` | `--report-unexpected-fields` | Validate entries against `entry-requirements.json`; report missing and unexpected fields |
| `-s` | `--sort` | Sort bibliography entries by entry type, then by citation key |
| `-t` | `--terse-entries` | Remove fields marked as `unnecessary` in `entry-requirements.json` |
| `-u` | `--update-preprints` | Find published versions of arXiv preprints via CrossRef and update entries |
| `-v` | `--versions` | Save intermediate `.bib` files after each processing step |

### Additional Arguments

| Argument | Default | Description |
|----------|---------|-------------|
| `--output_file` | `<input>_processed.bib` | Specify output filename |
| `--output-path` | Current directory | Directory for output files |
| `--name-reference` | `phrases-reference.txt` | Path to custom phrases file |

### Examples

**Process with all options:**
```bash
python main.py references.bib -bcdrstuv --output-path output_files
```

**Capitalize and sort only:**
```bash
python main.py mybib.bib -cs --output_file mybib_clean.bib
```

**Add DOIs and update preprints (requires internet):**
```bash
python main.py draft.bib -du --output-path output_files
```

---

## Comprehensive Feature Guide

### 1. Capitalization (`-c`)

Applies English title case rules to specified fields while preserving:

- **Double-braced phrases**: Text in `{{...}}` is never modified
- **Reference phrases**: Matches from `phrases-reference.txt` retain their exact casing
- **Acronyms**: Fully uppercase words (e.g., `DNA`, `RNA`) are preserved
- **Segment capitalization**: First word after `.`, `:`, `---`, or `--` is capitalized

**Title case rules applied:**
- First and last words always capitalized
- Articles (`a`, `an`, `the`), conjunctions (`and`, `but`, `or`), and short prepositions (`in`, `of`, `to`, etc.) are lowercase unless first/last
- All other words are capitalized

**Output:** Creates `<input>_unmatched-names.txt` listing double-braced phrases not found in the reference file.

### 2. Braces Formatting (`-b`)

Standardizes brace usage around field values:

| Field Type | Behavior |
|------------|----------|
| `booktitle`, `journal`, `publisher`, `address` | Always wrapped in `{...}` |
| `pages`, `volume`, `number` | Braces removed |
| `title` (book types) | Wrapped in `{...}` |
| `title` (articles) | Braces removed |

Book types include: `book`, `inbook`, `incollection`, `booklet`

### 3. DOI Lookup (`-d`)

Searches CrossRef for entries missing DOIs:
- Matches by title (95% similarity threshold) and year
- Adds DOI only when exactly one confident match is found
- Applies to `article` and `inproceedings` entry types

### 4. Preprint Updates (`-u`)

Detects arXiv preprints (entries with `arxiv` in the journal field) and:
- Searches CrossRef for a published journal version
- Replaces the entire entry with CrossRef metadata if found
- Preserves the original citation key

### 5. Entry Validation (`-r`)

Checks each entry against `entry-requirements.json`:
- Reports **missing** necessary fields
- Reports **unanticipated** fields not in necessary/optional/unnecessary lists

### 6. Field Removal (`-t`)

Removes fields listed as `unnecessary` in `entry-requirements.json`. Common removed fields:
- `abstract`, `url`, `urldate`, `langid`, `issn` (for articles)
- Entry-type-specific unnecessary fields per the JSON config

### 7. Sorting (`-s`)

Sorts entries by:
1. Entry type (alphabetically)
2. Citation key (alphabetically within each type)

### 8. Intermediate Versions (`-v`)

When enabled, saves the bibliography after each processing step:
- `<input>_arXiv-update.bib` — after preprint updates
- `<input>_sorted.bib` — after sorting
- `<input>_dois.bib` — after DOI additions
- `<input>_caps.bib` — after capitalization
- `<input>_braces.bib` — after brace formatting
- `<input>_terse.bib` — after field removal

---

## Customization

### Modifying `phrases-reference.txt`

Add one phrase per line to preserve specific capitalization:

```
microRNAs
PageRank
BioGRID
CRISPR-Cas9
iPhone
macOS
```

**Tips:**
- Include acronyms, proper nouns, gene/protein names, software names
- Matching is case-insensitive; the reference phrase's casing is used in output
- LaTeX commands are supported (e.g., `{\emph{Escherichia coli`)

### Modifying `entry-requirements.json`

The JSON structure defines field requirements per entry type:

```json
{
  "article": {
    "necessary": ["author", "journal", "title", "year"],
    "optional": ["doi", "volume", "number", "pages", "month"],
    "unnecessary": ["abstract", "url", "urldate", "issn"]
  }
}
```

| Category | Description |
|----------|-------------|
| `necessary` | Fields required for a complete entry; missing ones are reported with `-r` |
| `optional` | Accepted fields; not reported or removed |
| `unnecessary` | Fields removed when using `-t` |

**Supported entry types:** `article`, `book`, `inbook`, `incollection`, `inproceedings`, `misc`

To add a new entry type or modify requirements, edit the JSON following the same structure.

---

## Output Files

| File | Generated By | Description |
|------|--------------|-------------|
| `<input>_processed.bib` | Always | Final processed bibliography |
| `<input>_unmatched-names.txt` | `-c` | TSV of double-braced phrases not in reference file |
| `<input>_*.bib` | `-v` | Intermediate versions after each step |
| `out.txt` | Redirect (`>`) | Console output log |

---

## Notes

- **CrossRef API**: The `-d` and `-u` options require internet access. The script includes rate limiting (0.1s delay) to respect API guidelines.
- **Encoding**: All files are read/written as UTF-8.
- **Processing order**: When multiple options are used, they execute in this order: preprint updates → sort → DOIs → capitalize → braces → validate → terse.

---

## License

MIT
