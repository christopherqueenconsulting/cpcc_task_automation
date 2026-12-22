# PDF Text Extraction

## Overview

This module provides robust PDF text extraction to ensure clean text is extracted from student PDF submissions and sent to OpenAI API without binary data.

## Problem Solved

Previously, PDF files were read using basic text encoding (UTF-8, Latin-1, UTF-16), which often resulted in:
- Binary PDF structure being read as text
- Control characters and PDF metadata mixed with content
- Malformed text sent to OpenAI API
- Extraction failures and poor feedback quality

## Solution

The `pdf_utils.py` module provides specialized PDF extraction using:
1. **pymupdf4llm** - Primary method: markdown with headings, bold, code blocks and tables. Merged table cells are filled in on every row, so a rubric's points stay on the right item. It can drop the text of ruled code boxes, so each page is compared with its raw text; a page that loses 3 or more words is converted again with `ignore_graphics=True` (a table on that page becomes plain lines), and if it still loses words the page's raw text is used.
2. **PyMuPDF (fitz)** - Plain text fallback if pymupdf4llm raises or returns nothing
3. **PyPDF** - Last fallback
4. **Binary data detection** - Validates extracted text is clean
5. **Graceful error handling** - Returns error messages instead of crashing

## Usage

### Basic Usage

```python
from cqc_cpcc.utilities.pdf_utils import extract_text_from_pdf

# Extract text from a PDF file
text = extract_text_from_pdf("path/to/student_submission.pdf")
print(text)
```

### Specify Extraction Method

```python
# Use specific extraction method
text = extract_text_from_pdf("path/to/file.pdf", method="pymupdf4llm")  # or "pymupdf", "pypdf"

# Auto (default) - tries pymupdf4llm, then pymupdf, then pypdf
text = extract_text_from_pdf("path/to/file.pdf", method="auto")
```

### Check if File is PDF

```python
from cqc_cpcc.utilities.pdf_utils import is_pdf_file

if is_pdf_file("path/to/file.pdf"):
    text = extract_text_from_pdf("path/to/file.pdf")
```

### Integration with `read_file()`

The PDF extraction is automatically used when `read_file()` encounters a PDF:

```python
from cqc_cpcc.utilities.utils import read_file

# Automatically uses PDF extraction for .pdf files
content = read_file("student_submission.pdf")
```

## Features

### Multi-Page Support
Extracts text from all pages with page separators:

```
Page 1 content here...
--- Page 2 ---
Page 2 content here...
--- Page 3 ---
Page 3 content here...
```

### Binary Data Detection
Validates extracted text to ensure no binary data is present:
- Checks for PDF structure markers (`%PDF`, `endobj`, etc.)
- Detects high concentration of control characters
- Normal whitespace (`\n`, `\r`, `\t`) is allowed

### Error Handling
Returns helpful error messages instead of crashing:

```
[PDF FILE: submission.pdf]
File size: 2.5 MB

Error: Failed to extract text from PDF file.
Last error: Unsupported PDF version
Please manually review this PDF file for grading.
```

## Testing

### Unit Tests
Run the comprehensive unit test suite:

```bash
pytest tests/unit/test_pdf_utils.py -v
```

**Test Coverage:**
- PDF text extraction with multiple methods
- Multi-page PDF handling
- Binary data detection
- Empty/corrupted PDF handling
- File type detection
- Error handling and logging
- Markdown tables with merged cells (synthetic ruled PDF built in the test)
- The per-page word-loss guard: one pass, re-conversion with `ignore_graphics=True`, raw-text fallback, and the real library's `ignore_graphics` signature

### Manual Testing
Run the standalone test script:

```bash
python scripts/test_pdf_extraction.py
```

This creates sample PDFs and validates extraction quality.

## Dependencies

Added to `pyproject.toml`:
- `pypdf = ">=6,<8"` - Pure Python PDF library
- `pymupdf = "^1"` - Fast PDF processing library
- `pymupdf4llm = "^0.3.4"` - PDF to markdown (AGPL-3.0 or Artifex commercial, same vendor and licence as pymupdf; adds `tabulate`, MIT). Kept on 0.3.x on purpose: pymupdf4llm 1.28.x requires `pymupdf-layout` (also AGPL-3.0 or Artifex commercial; a 42.9 MB wheel that pulls in onnxruntime, numpy and networkx; PyPI metadata, checked 2026-12-22), and in a trial on one real exam PDF the layout-based output collapsed merged table cells.

Install with:
```bash
poetry install
```

## Implementation Details

### Extraction Priority
1. **pymupdf4llm** - Tried first, with the per-page word-loss guard (markdown, tables)
2. **PyMuPDF (fitz)** - Plain text if pymupdf4llm raises or returns nothing
3. **PyPDF** - Last fallback
4. **Error Message** - If all methods fail

### Rollback
The change has no stored data and no migration. To undo it:
1. `git revert <merge commit of PR 597>`; this restores `pyproject.toml` and `poetry.lock`.
2. `poetry install` (removes pymupdf4llm and tabulate).

To skip pymupdf4llm without a revert, call `extract_text_from_pdf(path, method="pymupdf")`. `read_file()` in `utils.py` calls it with the default method, so that needs a one-line change there.

### Binary Data Detection Criteria
Text is flagged as binary if:
- More than 5% of characters are control characters (excluding whitespace)
- Contains PDF structure markers (`%PDF`, `endobj`, `stream`, `/Type`, `/Font`)

### Logging
All extraction attempts are logged:
- `INFO`: Successful extraction with character count
- `WARNING`: Method failed, trying next method
- `WARNING`: `pymupdf4llm dropped N words on PDF page P; re-converting without graphics analysis` (first pass lost 3 or more words)
- `WARNING`: `pymupdf4llm still dropped N words on PDF page P; using the page's raw text` (second pass also lost words; tables on that page are not formatted)
- `ERROR`: All methods failed

The guard warnings carry only the page number and a word count, never page text.

## Examples

### Example 1: Simple Text PDF
```python
# student_essay.pdf contains plain text
text = extract_text_from_pdf("student_essay.pdf")
# Result: Clean text with proper formatting
```

### Example 2: Programming Assignment PDF
```python
# code_submission.pdf contains code
text = extract_text_from_pdf("code_submission.pdf")
# Result: Code with syntax preserved
```

### Example 3: Multi-Page Report
```python
# final_project.pdf has 5 pages
text = extract_text_from_pdf("final_project.pdf")
# Result: All pages with "--- Page N ---" separators
```

## Troubleshooting

### Issue: "No text extracted"
**Cause:** PDF may be image-based (scanned document)
**Solution:** OCR is not currently supported. These PDFs will return an error message.

### Issue: "Binary data detected"
**Cause:** PDF has embedded fonts or complex formatting
**Solution:** The auto method will try all three extractors (pymupdf4llm, pymupdf, pypdf). If all fail, manual review is needed.

### Issue: "Failed to extract text"
**Cause:** Corrupted or unsupported PDF format
**Solution:** The error message will be sent to OpenAI, indicating manual review is needed.

## Future Enhancements

Potential improvements:
1. OCR support for image-based PDFs
2. Image extraction and description
3. PDF metadata extraction (author, creation date)
4. Performance optimization for large PDFs (there is no page or time cap; pymupdf4llm costs more per page than plain text, and the guard can convert a page twice)

## Related Files

- `src/cqc_cpcc/utilities/pdf_utils.py` - PDF extraction utilities
- `src/cqc_cpcc/utilities/utils.py` - Integration with `read_file()`
- `tests/unit/test_pdf_utils.py` - Unit tests
- `scripts/test_pdf_extraction.py` - Manual test script
