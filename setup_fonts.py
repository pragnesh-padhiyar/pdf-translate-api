"""
Font setup script — Downloads NotoSansGujarati for the PDF builder.

Usage:
  python setup_fonts.py

The font is downloaded from Google Fonts and saved to the fonts/ directory.
This is automatically called by the PDF builder if the font is missing,
but you can run this script manually to pre-download.
"""

import sys
import os
import urllib.request
from pathlib import Path

FONT_DIR = Path(__file__).resolve().parent / "fonts"
FONT_FILE = "NotoSansGujarati-Regular.ttf"
FONT_URL = (
    "https://github.com/google/fonts/raw/main/ofl/notosansgujarati/"
    "NotoSansGujarati%5Bwdth%2Cwght%5D.ttf"
)


def main():
    font_path = FONT_DIR / FONT_FILE

    if font_path.exists() and font_path.stat().st_size > 10_000:
        size = font_path.stat().st_size
        print(f"✅ Font already exists: {font_path} ({size / 1024:.0f} KB)")
        return

    print(f"Downloading NotoSansGujarati to {font_path}…")
    FONT_DIR.mkdir(parents=True, exist_ok=True)

    try:
        urllib.request.urlretrieve(FONT_URL, str(font_path))
        size = font_path.stat().st_size
        print(f"✅ Downloaded successfully ({size / 1024:.0f} KB)")
    except Exception as exc:
        print(f"❌ Download failed: {exc}", file=sys.stderr)
        print(f"   Please manually download the font and place it at:", file=sys.stderr)
        print(f"   {font_path}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
