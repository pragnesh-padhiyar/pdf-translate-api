"""
PDF Builder — Generates multipage Gujarati PDFs with embedded font support.

This is the MERGE stage of the pipeline:
  translated chunks → group by page → HTML render → WeasyPrint → PDF

Font embedding strategy:
  1. Look for NotoSansGujarati in the configured fonts/ directory
  2. Auto-download from Google Fonts if missing
  3. Embed via CSS @font-face using file:// URI for WeasyPrint
  4. The variable-weight .ttf supports Regular + Bold in one file

Features:
  - Multipage A4 output with proper page breaks
  - Gujarati page headers ("પૃષ્ઠ 1")
  - Auto page numbering in footer ("1 / 42")
  - Paragraph-aware formatting
  - HTML entity escaping for security
  - Empty page placeholders
  - Document metadata (title, creation date)
  - Professional print-quality typography
"""

from __future__ import annotations

import html
import time
import urllib.request
from datetime import datetime
from pathlib import Path

from config import settings


# ---------------------------------------------------------------------------
# Font management
# ---------------------------------------------------------------------------

# Google Fonts CDN URL for NotoSansGujarati variable-weight TTF
_FONT_URL = (
    "https://github.com/google/fonts/raw/main/ofl/notosansgujarati/"
    "NotoSansGujarati%5Bwdth%2Cwght%5D.ttf"
)


def _ensure_font_available() -> Path:
    """
    Ensure the Gujarati font file exists. Download from Google Fonts if missing.

    Returns
    -------
    Path — absolute path to the font file.

    Raises
    ------
    RuntimeError — if font cannot be found or downloaded.
    """
    font_dir = settings.FONT_DIR
    font_file = font_dir / settings.GUJARATI_FONT_FILE

    if font_file.exists() and font_file.stat().st_size > 10_000:
        return font_file

    # Font missing — attempt download
    print(f"[PDF Builder] Font not found at {font_file}, downloading…")
    font_dir.mkdir(parents=True, exist_ok=True)

    try:
        urllib.request.urlretrieve(_FONT_URL, str(font_file))
        size = font_file.stat().st_size
        print(f"[PDF Builder] Downloaded NotoSansGujarati ({size / 1024:.0f} KB)")
        return font_file
    except Exception as exc:
        raise RuntimeError(
            f"Cannot find or download Gujarati font. "
            f"Place '{settings.GUJARATI_FONT_FILE}' in '{font_dir}'. Error: {exc}"
        ) from exc


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def build_translated_pdf(chunks: list[dict], output_path: str) -> None:
    """
    Build the final multipage Gujarati PDF from translated chunks.

    Parameters
    ----------
    chunks : list[dict]
        Each dict has ``page``, ``chunk_index``, and ``translated`` keys.
        Falls back to ``text`` if ``translated`` is missing.
    output_path : str
        Where to write the final PDF file.

    Raises
    ------
    RuntimeError
        If the Gujarati font is unavailable.
    """
    from weasyprint import HTML

    t0 = time.time()

    # Ensure font is available before rendering
    font_path = _ensure_font_available()
    print(f"[PDF Builder] Using font: {font_path}")

    # Step 1: Group chunks by page and merge text
    merged_pages = _merge_chunks_by_page(chunks)
    print(f"[PDF Builder] Building PDF with {len(merged_pages)} pages…")

    # Step 2: Build HTML document
    html_content = _build_html(merged_pages, font_path)

    # Step 3: Render HTML → PDF via WeasyPrint
    HTML(
        string=html_content,
        base_url=str(settings.BASE_DIR),  # resolve relative file:// paths
    ).write_pdf(output_path)

    elapsed = round(time.time() - t0, 2)
    out_path = Path(output_path)
    out_size = out_path.stat().st_size if out_path.exists() else 0
    print(f"[PDF Builder] ✅ Wrote {len(merged_pages)} pages → {out_path.name} ({_fmt(out_size)}) in {elapsed}s")


# ---------------------------------------------------------------------------
# Step 1: Merge chunks back into pages
# ---------------------------------------------------------------------------


def _merge_chunks_by_page(chunks: list[dict]) -> list[dict]:
    """
    Group translated chunks by page number and concatenate their text.

    Returns a sorted list of page dicts:
        [{"page": 1, "text": "merged gujarati text…"}, ...]
    """
    page_map: dict[int, list[str]] = {}

    for chunk in chunks:
        pg = chunk["page"]
        text = chunk.get("translated", chunk.get("text", ""))
        page_map.setdefault(pg, []).append(text)

    merged: list[dict] = []
    for pg_num in sorted(page_map.keys()):
        parts = page_map[pg_num]
        non_empty = [p for p in parts if p and p.strip()]
        joined = " ".join(non_empty) if non_empty else ""
        merged.append({"page": pg_num, "text": joined})

    return merged


# ---------------------------------------------------------------------------
# Step 2: Build HTML document
# ---------------------------------------------------------------------------


def _build_html(pages: list[dict], font_path: Path) -> str:
    """Render merged pages into a styled HTML document for WeasyPrint."""
    # WeasyPrint needs file:// URI with forward slashes
    font_uri = font_path.resolve().as_uri()  # file:///C:/path/to/font.ttf

    page_sections = []
    for page_data in pages:
        pg_num = page_data["page"]
        text = page_data["text"]

        if not text.strip():
            page_sections.append(
                f'<div class="page">'
                f'<div class="page-header">પૃષ્ઠ {pg_num}</div>'
                f'<div class="page-content empty">(આ પૃષ્ઠ ખાલી છે)</div>'
                f'</div>'
            )
            continue

        body_html = _text_to_html(text)
        page_sections.append(
            f'<div class="page">'
            f'<div class="page-header">પૃષ્ઠ {pg_num}</div>'
            f'<div class="page-content">{body_html}</div>'
            f'</div>'
        )

    pages_html = "\n".join(page_sections)
    total = len(pages)
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M")

    return f"""<!DOCTYPE html>
<html lang="gu" dir="ltr">
<head>
<meta charset="UTF-8">
<title>અનુવાદિત દસ્તાવેજ — English to Gujarati</title>
<meta name="generator" content="PDF Translator AI">
<meta name="created" content="{timestamp}">
<style>
  /* ---- Font embedding ---- */
  @font-face {{
    font-family: 'NotoGujarati';
    src: url('{font_uri}') format('truetype');
    font-weight: 100 900;
    font-style: normal;
    font-display: swap;
  }}

  /* ---- Page setup ---- */
  @page {{
    size: A4;
    margin: 22mm 20mm 28mm 20mm;

    @top-right {{
      content: "અનુવાદિત દસ્તાવેજ";
      font-family: 'NotoGujarati', sans-serif;
      font-size: 7pt;
      color: #ccc;
    }}

    @bottom-center {{
      content: counter(page) " / {total}";
      font-family: 'NotoGujarati', sans-serif;
      font-size: 8pt;
      color: #999;
    }}

    @bottom-right {{
      content: "{timestamp}";
      font-family: 'NotoGujarati', sans-serif;
      font-size: 7pt;
      color: #ccc;
    }}
  }}

  /* First page has no running header */
  @page :first {{
    @top-right {{
      content: none;
    }}
  }}

  /* ---- Reset ---- */
  * {{
    margin: 0;
    padding: 0;
    box-sizing: border-box;
  }}

  /* ---- Body ---- */
  body {{
    font-family: 'NotoGujarati', 'Noto Sans Gujarati', 'Shruti', sans-serif;
    font-size: 11pt;
    font-weight: 400;
    line-height: 1.85;
    color: #1a1a1a;
    text-rendering: optimizeLegibility;
    -webkit-font-smoothing: antialiased;
  }}

  /* ---- Page containers ---- */
  .page {{
    page-break-after: always;
  }}

  .page:last-child {{
    page-break-after: avoid;
  }}

  /* ---- Page header ---- */
  .page-header {{
    font-size: 8pt;
    font-weight: 600;
    color: #b0b0b0;
    border-bottom: 0.5pt solid #e0e0e0;
    margin-bottom: 1.4em;
    padding-bottom: 0.5em;
    text-align: right;
    letter-spacing: 0.02em;
  }}

  /* ---- Content ---- */
  .page-content {{
    text-align: justify;
    word-wrap: break-word;
    overflow-wrap: break-word;
    hyphens: auto;
    orphans: 3;
    widows: 3;
  }}

  .page-content p {{
    margin-bottom: 0.9em;
    text-indent: 0;
  }}

  .page-content p:first-child {{
    margin-top: 0;
  }}

  .page-content p:last-child {{
    margin-bottom: 0;
  }}

  /* ---- Empty page ---- */
  .page-content.empty {{
    text-align: center;
    color: #d0d0d0;
    font-style: italic;
    padding-top: 40%;
    font-size: 10pt;
  }}

  /* ---- Strong / emphasis ---- */
  strong, b {{
    font-weight: 700;
  }}

  em, i {{
    font-style: italic;
  }}
</style>
</head>
<body>
{pages_html}
</body>
</html>"""


# ---------------------------------------------------------------------------
# Text → HTML conversion
# ---------------------------------------------------------------------------


def _text_to_html(text: str) -> str:
    """
    Convert plain text to paragraph-formatted HTML.

    - Escapes HTML entities for safety
    - Double newlines → paragraph breaks (<p>)
    - Single newlines → line breaks (<br/>)
    - Strips leading/trailing whitespace per paragraph
    """
    safe = html.escape(text, quote=True)

    paragraphs = safe.split("\n\n")

    html_parts = []
    for para in paragraphs:
        para = para.strip()
        if not para:
            continue
        # Convert remaining single newlines to <br/>
        para = para.replace("\n", "<br/>")
        html_parts.append(f"<p>{para}</p>")

    return "\n".join(html_parts) if html_parts else "<p></p>"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _fmt(size: int) -> str:
    """Format bytes as human-readable."""
    if size < 1024:
        return f"{size} B"
    elif size < 1024 * 1024:
        return f"{size / 1024:.1f} KB"
    return f"{size / (1024 * 1024):.1f} MB"
