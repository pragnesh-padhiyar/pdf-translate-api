"""
Semantic Chunker — Token-aware text segmentation for machine translation.

Design philosophy:
  Machine translation models (IndicTrans2) produce the best output when given
  complete semantic units — full sentences, or small groups of semantically
  related sentences.  Blindly splitting on character count can cut a sentence
  mid-clause, which degrades translation quality.

Strategy (multi-level hierarchy):
  1. PARAGRAPH split   — respect double-newline boundaries
  2. SENTENCE split    — robust regex covering edge cases (Mr., Dr., etc.)
  3. CLAUSE split      — semicolons, colons, long conjunctions
  4. HARD split        — character-level break for truly enormous sentences

Token budget:
  IndicTrans2 tokenizer produces ≈ 1 token per 3-5 English chars.
  We use a conservative char-to-token ratio to guarantee every chunk
  fits within MAX_SEQ_LENGTH tokens, with a safety margin.

Output contract (consumed by translator.py and pdf_builder.py):
  [
    {
      "page": int,           # source page number
      "chunk_index": int,    # 0-based chunk index within this page
      "text": str,           # English text for this chunk
    },
    ...
  ]
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from config import settings


# ---------------------------------------------------------------------------
# Constants — Token budget estimation
# ---------------------------------------------------------------------------

# Conservative chars-per-token ratio for English.
# IndicTrans2 uses SentencePiece; English averages 3.5-4.5 chars/token.
# Using 3.5 (conservative) means we slightly underfit, leaving room for
# special tokens and language tags added by IndicProcessor.
_CHARS_PER_TOKEN = 3.5

# Reserve tokens for BOS, EOS, and language-tag tokens.
_RESERVED_TOKENS = 10

# Calculated max characters per chunk based on the token budget.
def _max_chunk_chars() -> int:
    """Compute the safe character limit from the model's token limit."""
    usable_tokens = settings.MAX_SEQ_LENGTH - _RESERVED_TOKENS
    char_limit = int(usable_tokens * _CHARS_PER_TOKEN)
    # Also respect the explicit MAX_CHUNK_CHARS config
    return min(char_limit, settings.MAX_CHUNK_CHARS)


# ---------------------------------------------------------------------------
# Sentence splitting — handles abbreviations, decimals, etc.
# ---------------------------------------------------------------------------

# Common abbreviations that should NOT trigger a sentence split
_ABBREVIATIONS = {
    "mr", "mrs", "ms", "dr", "prof", "sr", "jr", "vs", "etc",
    "inc", "ltd", "co", "corp", "dept", "univ", "govt",
    "approx", "est", "vol", "no", "fig", "ref", "sec",
    "jan", "feb", "mar", "apr", "jun", "jul", "aug",
    "sep", "oct", "nov", "dec",
    "st", "nd", "rd", "th",
    "a.m", "p.m", "e.g", "i.e",
}

# Split on sentence-ending punctuation followed by whitespace + uppercase
# Uses a two-pass approach for robustness
_SENTENCE_END = re.compile(
    r'(?<=[.!?])'       # after sentence-ending punctuation
    r'(?<![A-Z]\.)'      # but NOT after single capital + period (abbreviation)
    r'\s+'               # whitespace gap
    r'(?=[A-Z"\'\(\[])'  # next char is uppercase, quote, or bracket
)

# Fallback: split after any sentence-ending punctuation + whitespace
_SENTENCE_END_SIMPLE = re.compile(r'(?<=[.!?])\s+')

# Clause-level split points (semicolons, colons, long dashes)
_CLAUSE_SPLIT = re.compile(r'(?<=[;:])\s+|(?<=—)\s+|(?<=\s–\s)')

# For hard-splitting very long text: prefer splitting at word boundaries
_WORD_BOUNDARY = re.compile(r'\s+')


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def chunk_pages(pages: list[dict]) -> list[dict]:
    """
    Segment extracted page texts into translation-ready chunks.

    Each chunk is sized to fit within the model's token limit while
    preserving semantic boundaries (paragraphs > sentences > clauses).

    Parameters
    ----------
    pages : list[dict]
        Page dicts from the extractor, each with ``page`` and ``text`` keys.

    Returns
    -------
    list[dict]
        Flat list of chunk dicts with ``page``, ``chunk_index``, ``text``.
    """
    max_chars = _max_chunk_chars()
    all_chunks: list[dict] = []

    for page_data in pages:
        page_num = page_data["page"]
        text = page_data["text"]

        if not text or not text.strip():
            # Preserve empty pages in output (pdf_builder expects them)
            all_chunks.append({"page": page_num, "chunk_index": 0, "text": ""})
            continue

        page_chunks = _chunk_text(text, max_chars)

        for ci, chunk_text in enumerate(page_chunks):
            all_chunks.append({
                "page": page_num,
                "chunk_index": ci,
                "text": chunk_text,
            })

    return all_chunks


def get_chunk_stats(chunks: list[dict]) -> dict:
    """Compute summary statistics for a set of chunks."""
    total = len(chunks)
    non_empty = [c for c in chunks if c["text"].strip()]
    char_counts = [len(c["text"]) for c in non_empty]

    return {
        "total_chunks": total,
        "non_empty_chunks": len(non_empty),
        "empty_chunks": total - len(non_empty),
        "avg_chars_per_chunk": round(sum(char_counts) / len(char_counts), 1) if char_counts else 0,
        "max_chars_in_chunk": max(char_counts) if char_counts else 0,
        "min_chars_in_chunk": min(char_counts) if char_counts else 0,
        "estimated_token_budget": _max_chunk_chars(),
    }


# ---------------------------------------------------------------------------
# Core chunking engine
# ---------------------------------------------------------------------------


def _chunk_text(text: str, max_chars: int) -> list[str]:
    """
    Hierarchical semantic chunking:
      1. Split text into paragraphs
      2. Split each paragraph into sentences
      3. Greedily merge sentences into chunks that fit the token budget
      4. Hard-split any oversized sentences at clause/word boundaries
    """
    paragraphs = _split_paragraphs(text)
    chunks: list[str] = []
    current = ""

    for para in paragraphs:
        para = para.strip()
        if not para:
            continue

        # If the paragraph fits, try to merge with current
        if len(para) <= max_chars:
            candidate = f"{current}\n\n{para}".strip() if current else para

            if len(candidate) <= max_chars:
                current = candidate
            else:
                # Current chunk is full — flush it
                if current:
                    chunks.append(current)
                current = para
        else:
            # Paragraph is too big — flush current, then split paragraph
            if current:
                chunks.append(current)
                current = ""

            para_chunks = _split_paragraph_into_chunks(para, max_chars)
            # Add all but the last; the last becomes current (may merge forward)
            for pc in para_chunks[:-1]:
                chunks.append(pc)
            if para_chunks:
                current = para_chunks[-1]

    if current:
        chunks.append(current)

    return chunks if chunks else [""]


# ---------------------------------------------------------------------------
# Level 1: Paragraph splitting
# ---------------------------------------------------------------------------


def _split_paragraphs(text: str) -> list[str]:
    """Split text on double-newline boundaries (paragraph breaks)."""
    parts = re.split(r'\n\s*\n', text)
    return [p.strip() for p in parts if p.strip()]


# ---------------------------------------------------------------------------
# Level 2: Sentence splitting
# ---------------------------------------------------------------------------


def _split_sentences(text: str) -> list[str]:
    """
    Split text into sentences with abbreviation awareness.

    Uses the smart regex first; falls back to simple split if
    the smart regex produces no splits (e.g. no uppercase after period).
    """
    # Try smart split first
    parts = _SENTENCE_END.split(text)
    parts = [p.strip() for p in parts if p.strip()]

    # If smart split didn't produce any splits, try simple
    if len(parts) <= 1 and len(text) > 50:
        parts = _SENTENCE_END_SIMPLE.split(text)
        parts = [p.strip() for p in parts if p.strip()]

    # Filter out abbreviation-only "sentences" and re-merge them
    merged = _remerge_abbreviation_fragments(parts)

    return merged if merged else [text]


def _remerge_abbreviation_fragments(parts: list[str]) -> list[str]:
    """
    If a split produced a tiny fragment that's just an abbreviation,
    merge it back with the next part.
    """
    if len(parts) <= 1:
        return parts

    merged: list[str] = []
    carry = ""

    for part in parts:
        if carry:
            part = f"{carry} {part}"
            carry = ""

        # Check if this part ends with a known abbreviation
        lower = part.lower().rstrip(".")
        last_word = lower.split()[-1] if lower.split() else ""

        if last_word in _ABBREVIATIONS and len(part) < 15:
            carry = part
        else:
            merged.append(part)

    if carry:
        if merged:
            merged[-1] = f"{merged[-1]} {carry}"
        else:
            merged.append(carry)

    return merged


# ---------------------------------------------------------------------------
# Level 3: Paragraph → Chunks (sentence merging)
# ---------------------------------------------------------------------------


def _split_paragraph_into_chunks(paragraph: str, max_chars: int) -> list[str]:
    """
    Split a single paragraph into chunks ≤ max_chars by:
      1. Splitting into sentences
      2. Greedily merging sentences
      3. Hard-splitting oversized sentences
    """
    sentences = _split_sentences(paragraph)
    chunks: list[str] = []
    current = ""

    for sentence in sentences:
        sentence = sentence.strip()
        if not sentence:
            continue

        # Check if this single sentence exceeds the limit
        if len(sentence) > max_chars:
            # Flush current
            if current:
                chunks.append(current)
                current = ""
            # Split the long sentence at clause/word level
            sub_chunks = _split_long_sentence(sentence, max_chars)
            chunks.extend(sub_chunks)
            continue

        # Try to merge with current
        candidate = f"{current} {sentence}".strip() if current else sentence

        if len(candidate) <= max_chars:
            current = candidate
        else:
            chunks.append(current)
            current = sentence

    if current:
        chunks.append(current)

    return chunks


# ---------------------------------------------------------------------------
# Level 4: Clause & hard splitting for oversized sentences
# ---------------------------------------------------------------------------


def _split_long_sentence(sentence: str, max_chars: int) -> list[str]:
    """
    Break a sentence that exceeds max_chars:
      1. Try splitting at clause boundaries (;  :  —)
      2. Fall back to word-boundary splitting
    """
    # Try clause split first
    clause_parts = _CLAUSE_SPLIT.split(sentence)
    clause_parts = [p.strip() for p in clause_parts if p.strip()]

    if len(clause_parts) > 1:
        # Merge clauses greedily
        merged = _greedy_merge(clause_parts, max_chars)
        if all(len(c) <= max_chars for c in merged):
            return merged

    # Fall back to hard split at word boundaries
    return _hard_split(sentence, max_chars)


def _hard_split(text: str, max_chars: int) -> list[str]:
    """
    Split text at word boundaries to fit within max_chars.
    Last resort — only used for extremely long unbreakable text.
    """
    words = text.split()
    chunks: list[str] = []
    current_words: list[str] = []
    current_len = 0

    for word in words:
        word_len = len(word)

        # Single word exceeds limit — split the word itself (extremely rare)
        if word_len > max_chars:
            if current_words:
                chunks.append(" ".join(current_words))
                current_words = []
                current_len = 0
            # Character-level split for enormous tokens
            for i in range(0, word_len, max_chars):
                chunks.append(word[i : i + max_chars])
            continue

        # Would adding this word exceed the limit?
        new_len = current_len + (1 if current_words else 0) + word_len
        if new_len > max_chars:
            chunks.append(" ".join(current_words))
            current_words = [word]
            current_len = word_len
        else:
            current_words.append(word)
            current_len = new_len

    if current_words:
        chunks.append(" ".join(current_words))

    return chunks


# ---------------------------------------------------------------------------
# Utility: Greedy merge
# ---------------------------------------------------------------------------


def _greedy_merge(parts: list[str], max_chars: int) -> list[str]:
    """Greedily merge consecutive parts until the limit is reached."""
    chunks: list[str] = []
    current = ""

    for part in parts:
        candidate = f"{current} {part}".strip() if current else part

        if len(candidate) <= max_chars:
            current = candidate
        else:
            if current:
                chunks.append(current)
            current = part

    if current:
        chunks.append(current)

    return chunks
