# doc-to-ai-text

Convert PDF, EPUB, MOBI, and scanned image files into clean, token-efficient plain text for AI consumption. Automatically detects scanned pages and runs OCR so you never get empty output from image-based documents.

## Why

When you feed a raw document to an LLM, you're wasting tokens on:
- HTML tags from EPUBs (`<div>`, `<span>`, `<p>`, etc.)
- Repeated blank lines and trailing spaces
- Hyphenated line-breaks from PDFs (`impor-\ntant`)
- Garbage control characters from encoding artifacts

This tool strips all of that before the text ever reaches your model, typically reducing token usage by **20–40%** compared to naively extracted text.

## Supported Formats

| Format | Extension | OCR Support |
|--------|-----------|-------------|
| PDF | `.pdf` | ✅ Auto-detects scanned pages |
| EPUB | `.epub` | — |
| MOBI / Kindle | `.mobi`, `.azw`, `.azw3` | — |
| Images | `.png`, `.jpg`, `.jpeg`, `.tiff`, `.bmp`, `.gif`, `.webp` | ✅ |

## Installation

**Python dependencies:**
```bash
pip install pymupdf ebooklib beautifulsoup4 pytesseract pillow
```

**System dependencies (for OCR):**
```bash
# macOS
brew install tesseract poppler

# Ubuntu / Debian
sudo apt install tesseract-ocr poppler-utils

# Windows
# Tesseract: https://github.com/UB-Mannheim/tesseract/wiki
# Poppler:   https://github.com/oschwartz10612/poppler-windows
```

> OCR dependencies are only required if you're processing scanned PDFs or images. Text-based PDFs and EPUBs work without them.

## Usage

```bash
# Text-based PDF
python doc_to_ai_text.py book.pdf

# Scanned PDF — auto-detects which pages need OCR
python doc_to_ai_text.py scan.pdf

# Force OCR on every page (fully scanned documents)
python doc_to_ai_text.py scan.pdf --ocr always

# Skip OCR entirely (fastest, text-only docs)
python doc_to_ai_text.py scan.pdf --ocr never

# Direct image OCR
python doc_to_ai_text.py photo.png

# EPUB or MOBI
python doc_to_ai_text.py book.epub
python doc_to_ai_text.py book.mobi

# Custom output path
python doc_to_ai_text.py scan.pdf --output cleaned.txt

# Print to stdout (pipe into other tools)
python doc_to_ai_text.py scan.pdf --print

# Non-English OCR
python doc_to_ai_text.py doc.pdf --lang fra
python doc_to_ai_text.py doc.pdf --lang eng+fra
```

By default, output is saved as a `.txt` file in the same directory as the input.

## Options

| Flag | Default | Description |
|------|---------|-------------|
| `--output`, `-o` | same name as input | Output `.txt` file path |
| `--print` | off | Print to stdout instead of saving |
| `--ocr` | `auto` | OCR mode: `auto`, `always`, or `never` |
| `--lang` | `eng` | Tesseract language code (e.g. `fra`, `deu`, `eng+fra`) |

## How It Works

1. **Extract** — pulls raw text using format-appropriate libraries (PyMuPDF for PDF, ebooklib for EPUB, etc.)
2. **Detect scanned pages** — any PDF page with fewer than 50 extractable characters is flagged as scanned
3. **OCR** — scanned pages are rendered at 300 DPI and processed with Tesseract
4. **Clean** — collapses blank lines, merges hyphenated breaks, strips control characters and duplicate spaces
5. **Save** — writes UTF-8 plain text and reports character count with a token estimate

OCR'd pages are marked with `*` in the output (e.g. `[Page 5*]`) so you know which pages were image-based.

## Example Output Stats

```
Reading scan.pdf ...
OCR applied to 12 page(s)  (* marks OCR pages)
Cleaning text ...
Saved  → scan.txt
Stats  → 84,320 chars  (~21,080 tokens)
```

## Language Codes

A few common Tesseract language codes:

| Language | Code |
|----------|------|
| English | `eng` |
| French | `fra` |
| German | `deu` |
| Spanish | `spa` |
| Chinese (Simplified) | `chi_sim` |
| Japanese | `jpn` |
| Arabic | `ara` |

Full list: [tesseract-ocr/tessdata](https://github.com/tesseract-ocr/tessdata)

## License

MIT
