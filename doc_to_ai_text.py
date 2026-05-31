"""
doc_to_ai_text.py
Converts PDF, EPUB, MOBI, and scanned image files into clean, token-efficient
plain text for AI consumption. Automatically falls back to OCR for scanned pages.

── Dependencies ──────────────────────────────────────────────────────────────
Core (always needed):
    pip install pymupdf ebooklib beautifulsoup4

OCR support (needed for scanned PDFs / images):
    pip install pytesseract pdf2image pillow
    # Also install system packages:
    # macOS:   brew install tesseract poppler
    # Ubuntu:  sudo apt install tesseract-ocr poppler-utils
    # Windows: install Tesseract from https://github.com/UB-Mannheim/tesseract/wiki
    #          install Poppler from https://github.com/oschwartz10612/poppler-windows

MOBI support:
    pip install mobi

── Usage ─────────────────────────────────────────────────────────────────────
    python doc_to_ai_text.py scan.pdf               # auto-detects scanned pages
    python doc_to_ai_text.py photo.png              # direct image OCR
    python doc_to_ai_text.py book.epub
    python doc_to_ai_text.py book.mobi
    python doc_to_ai_text.py scan.pdf --ocr always  # force OCR on every page
    python doc_to_ai_text.py scan.pdf --ocr never   # never use OCR
    python doc_to_ai_text.py scan.pdf --lang fra     # OCR language (default: eng)
    python doc_to_ai_text.py scan.pdf --output out.txt
    python doc_to_ai_text.py scan.pdf --print
"""

import re
import sys
import argparse
from pathlib import Path


# ── Text cleaning ─────────────────────────────────────────────────────────────

def clean_text(text: str) -> str:
    """
    Normalise whitespace and strip noise to minimise token count while
    preserving enough structure for an LLM to navigate the document.
    """
    # Remove control characters except newlines/tabs
    text = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]', '', text)

    # Merge PDF hyphenated line-breaks  (e.g. "impor-\ntant" → "important")
    text = re.sub(r'-\n(\w)', r'\1', text)

    # Strip trailing whitespace per line
    lines = [line.rstrip() for line in text.splitlines()]

    # Collapse 3+ consecutive blank lines into 2
    cleaned_lines: list[str] = []
    blank_count = 0
    for line in lines:
        if line == '':
            blank_count += 1
            if blank_count <= 2:
                cleaned_lines.append(line)
        else:
            blank_count = 0
            cleaned_lines.append(line)

    text = '\n'.join(cleaned_lines).strip()

    # Collapse multiple spaces within a line
    text = re.sub(r'[ \t]{2,}', ' ', text)

    return text


# ── OCR helper ────────────────────────────────────────────────────────────────

def _ocr_image(image, lang: str = 'eng') -> str:
    """Run Tesseract OCR on a PIL Image and return cleaned text."""
    try:
        import pytesseract
    except ImportError:
        sys.exit(
            "OCR required but pytesseract not installed.\n"
            "  pip install pytesseract pillow\n"
            "  macOS: brew install tesseract\n"
            "  Ubuntu: sudo apt install tesseract-ocr"
        )
    config = '--oem 3 --psm 6'   # LSTM engine, assume uniform block of text
    return pytesseract.image_to_string(image, lang=lang, config=config)


def _is_scanned_page(page_text: str, page) -> bool:
    """
    Heuristic: if a PDF page has very little extractable text relative to
    its area, it's likely a scanned image.
    """
    text_len = len(page_text.strip())
    # If fewer than 50 characters on a page, assume scanned
    return text_len < 50


# ── Extractors ────────────────────────────────────────────────────────────────

def extract_pdf(path: Path, ocr_mode: str = 'auto', lang: str = 'eng') -> str:
    """
    ocr_mode:
      'auto'  – use OCR only on pages with too little extractable text
      'always'– OCR every page (best for fully scanned documents)
      'never' – never use OCR (fastest, text-only PDFs)
    """
    try:
        import fitz  # PyMuPDF
    except ImportError:
        sys.exit("Missing dependency: pip install pymupdf")

    doc = fitz.open(str(path))
    parts: list[str] = []
    ocr_pages = 0

    for i, page in enumerate(doc, 1):
        page_text = page.get_text("text")
        use_ocr = (
            ocr_mode == 'always'
            or (ocr_mode == 'auto' and _is_scanned_page(page_text, page))
        )

        if use_ocr and ocr_mode != 'never':
            ocr_pages += 1
            page_text = _ocr_pdf_page(page, lang)

        if page_text.strip():
            parts.append(f"[Page {i}{'*' if use_ocr and ocr_mode != 'never' else ''}]\n{page_text}")

    if ocr_pages:
        print(f"OCR applied to {ocr_pages} page(s)  (* marks OCR pages)", file=sys.stderr)

    return '\n\n'.join(parts)


def _ocr_pdf_page(page, lang: str) -> str:
    """Render a fitz page to image then OCR it."""
    try:
        from PIL import Image
        import io
    except ImportError:
        sys.exit("Missing dependency: pip install pillow")

    # Render at 300 DPI for good OCR accuracy
    mat = __import__('fitz').Matrix(300 / 72, 300 / 72)
    pix = page.get_pixmap(matrix=mat, colorspace=__import__('fitz').csRGB)
    img_bytes = pix.tobytes("png")

    from PIL import Image
    import io
    image = Image.open(io.BytesIO(img_bytes))
    return _ocr_image(image, lang)


def extract_image(path: Path, lang: str = 'eng') -> str:
    """OCR a standalone image file (PNG, JPG, TIFF, BMP, etc.)."""
    try:
        from PIL import Image
    except ImportError:
        sys.exit("Missing dependency: pip install pillow")

    image = Image.open(str(path))

    # Convert to RGB if needed (e.g. TIFF with alpha channel)
    if image.mode not in ('RGB', 'L'):
        image = image.convert('RGB')

    return _ocr_image(image, lang)


def extract_epub(path: Path, **_) -> str:
    try:
        import ebooklib
        from ebooklib import epub
        from bs4 import BeautifulSoup
    except ImportError:
        sys.exit("Missing dependency: pip install ebooklib beautifulsoup4")

    book = epub.read_epub(str(path))
    parts: list[str] = []

    for item in book.get_items_of_type(ebooklib.ITEM_DOCUMENT):
        soup = BeautifulSoup(item.get_content(), 'html.parser')
        for tag in soup(['script', 'style', 'meta', 'link']):
            tag.decompose()
        for tag in soup.find_all(['h1', 'h2', 'h3', 'h4', 'h5', 'h6']):
            level = int(tag.name[1])
            tag.replace_with(f"\n\n{'#' * level} {tag.get_text(strip=True)}\n\n")
        text = soup.get_text(separator='\n')
        if text.strip():
            parts.append(text)

    return '\n\n'.join(parts)


def extract_mobi(path: Path, **_) -> str:
    # Strategy 1: mobi library
    try:
        import mobi
        from bs4 import BeautifulSoup

        tempdir, filepath = mobi.extract(str(path))
        html = Path(filepath).read_text(errors='replace')
        soup = BeautifulSoup(html, 'html.parser')
        for tag in soup(['script', 'style']):
            tag.decompose()
        return soup.get_text(separator='\n')

    except ImportError:
        pass

    # Strategy 2: raw binary HTML extraction
    try:
        from bs4 import BeautifulSoup
    except ImportError:
        sys.exit("Missing dependency: pip install beautifulsoup4")

    raw = path.read_bytes()
    start = raw.lower().find(b'<html')
    if start == -1:
        start = raw.lower().find(b'<body')
    if start == -1:
        start = 0

    html = raw[start:].decode('utf-8', errors='replace')
    soup = BeautifulSoup(html, 'html.parser')
    for tag in soup(['script', 'style']):
        tag.decompose()
    return soup.get_text(separator='\n')


# ── Dispatch table ────────────────────────────────────────────────────────────

IMAGE_EXTS = {'.png', '.jpg', '.jpeg', '.tiff', '.tif', '.bmp', '.gif', '.webp'}

EXTRACTORS = {
    '.pdf':  extract_pdf,
    '.epub': extract_epub,
    '.mobi': extract_mobi,
    '.azw':  extract_mobi,
    '.azw3': extract_mobi,
    **{ext: extract_image for ext in IMAGE_EXTS},
}


# ── Entry point ───────────────────────────────────────────────────────────────

def convert(
    input_path: str,
    output_path: str | None = None,
    print_output: bool = False,
    ocr_mode: str = 'auto',
    lang: str = 'eng',
) -> str:
    path = Path(input_path)
    if not path.exists():
        sys.exit(f"File not found: {path}")

    suffix = path.suffix.lower()
    extractor = EXTRACTORS.get(suffix)
    if extractor is None:
        sys.exit(f"Unsupported format '{suffix}'.\nSupported: {', '.join(sorted(EXTRACTORS))}")

    print(f"Reading {path.name} ...", file=sys.stderr)
    raw = extractor(path, ocr_mode=ocr_mode, lang=lang)

    print("Cleaning text ...", file=sys.stderr)
    text = clean_text(raw)

    if print_output:
        print(text)
    else:
        out = Path(output_path) if output_path else path.with_suffix('.txt')
        out.write_text(text, encoding='utf-8')
        chars = len(text)
        approx_tokens = chars // 4   # rough estimate for English (~4 chars/token)
        print(f"Saved  → {out}", file=sys.stderr)
        print(f"Stats  → {chars:,} chars  (~{approx_tokens:,} tokens)", file=sys.stderr)

    return text


def main():
    parser = argparse.ArgumentParser(
        description='Convert PDF / EPUB / MOBI / image to clean AI-ready plain text.',
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument('input', help='Path to the input document or image')
    parser.add_argument('--output', '-o', help='Output .txt path (default: same name as input)')
    parser.add_argument('--print', dest='print_output', action='store_true',
                        help='Print to stdout instead of saving')
    parser.add_argument(
        '--ocr', dest='ocr_mode', choices=['auto', 'always', 'never'], default='auto',
        help=(
            'OCR strategy for PDFs: '
            '"auto" (default) uses OCR only on pages with too little text; '
            '"always" forces OCR on every page; '
            '"never" disables OCR entirely.'
        ),
    )
    parser.add_argument(
        '--lang', default='eng',
        help='Tesseract language code(s) for OCR, e.g. "eng", "fra", "eng+fra" (default: eng)',
    )
    args = parser.parse_args()

    convert(
        args.input,
        output_path=args.output,
        print_output=args.print_output,
        ocr_mode=args.ocr_mode,
        lang=args.lang,
    )


if __name__ == '__main__':
    main()