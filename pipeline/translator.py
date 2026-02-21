"""
Translator Module — English → Gujarati via IndicTrans2.

Uses the official AI4Bharat IndicTrans2 distilled 200M model with
IndicTransToolkit for proper pre/post processing.

Architecture:
  - Thread-safe singleton via _TranslationEngine class
  - Lazy loading on first translation call (fast server start)
  - CPU-optimized with torch inference mode
  - Proper IndicProcessor pipeline for accurate translations
  - Batch processing for throughput

Reference:
  https://huggingface.co/ai4bharat/indictrans2-en-indic-dist-200M
"""

from __future__ import annotations

import gc
import threading
from typing import Callable, Optional

from config import settings


# ---------------------------------------------------------------------------
# Singleton Translation Engine
# ---------------------------------------------------------------------------


class _TranslationEngine:
    """
    Thread-safe singleton that manages the IndicTrans2 model lifecycle.

    The model is loaded once on first use and kept in memory for all
    subsequent calls.  All public methods are thread-safe.

    CPU Optimizations applied:
      - torch.set_num_threads for parallel CPU cores
      - torch.inference_mode for zero-overhead inference
      - float32 dtype (float16 is GPU-only for this model)
      - use_cache=True for autoregressive generation speed
      - Explicit garbage collection after load to free temp memory
    """

    _instance: Optional[_TranslationEngine] = None
    _lock = threading.Lock()

    def __new__(cls) -> _TranslationEngine:
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    inst = super().__new__(cls)
                    inst._model = None
                    inst._tokenizer = None
                    inst._processor = None
                    inst._loaded = False
                    inst._load_lock = threading.Lock()
                    cls._instance = inst
        return cls._instance

    # ------------------------------------------------------------------
    # Model loading
    # ------------------------------------------------------------------

    def _load(self) -> None:
        """Download (if needed) and initialize the IndicTrans2 model."""
        if self._loaded:
            return

        with self._load_lock:
            # Double-check inside lock
            if self._loaded:
                return

            import torch
            from transformers import AutoModelForSeq2SeqLM, AutoTokenizer
            from IndicTransToolkit.processor import IndicProcessor

            model_name = settings.MODEL_NAME
            cache_dir = str(settings.MODEL_DIR)

            print(f"[Translator] Loading IndicTrans2 model: {model_name}")
            print(f"[Translator] Cache directory: {cache_dir}")

            # ---- CPU optimizations ----
            torch.set_num_threads(max(1, settings.TORCH_NUM_THREADS))
            torch.set_grad_enabled(False)

            # ---- Tokenizer ----
            print("[Translator] Loading tokenizer…")
            self._tokenizer = AutoTokenizer.from_pretrained(
                model_name,
                cache_dir=cache_dir,
                trust_remote_code=True,
            )

            # ---- Model ----
            print("[Translator] Loading model weights… (this may take a minute)")
            self._model = AutoModelForSeq2SeqLM.from_pretrained(
                model_name,
                cache_dir=cache_dir,
                trust_remote_code=True,
                torch_dtype=torch.float32,      # CPU: must use float32
                low_cpu_mem_usage=True,          # Load weights shard-by-shard
            )
            self._model.to("cpu")
            self._model.eval()

            # ---- IndicProcessor (handles lang tags + entity normalization) ----
            self._processor = IndicProcessor(inference=True)

            self._loaded = True

            # Free temporary memory from model loading
            gc.collect()

            param_count = sum(p.numel() for p in self._model.parameters())
            print(f"[Translator] Model loaded — {param_count / 1e6:.1f}M parameters")
            print(f"[Translator] Direction: {settings.SRC_LANG} → {settings.TGT_LANG}")
            print("[Translator] Ready for translation requests.")

    # ------------------------------------------------------------------
    # Translation
    # ------------------------------------------------------------------

    def translate_batch(self, texts: list[str]) -> list[str]:
        """
        Translate a list of English strings to Gujarati.

        Full pipeline:
          1. IndicProcessor.preprocess_batch  (entity tags + normalization)
          2. Tokenize with AutoTokenizer
          3. Model.generate with beam search
          4. Decode tokens
          5. IndicProcessor.postprocess_batch (entity replacement)

        Parameters
        ----------
        texts : list[str]
            English source strings.

        Returns
        -------
        list[str] — Gujarati translations, same order and length.
        """
        import torch

        self._load()

        if not texts:
            return []

        # Track which indices are empty so we can skip them
        non_empty_indices = []
        non_empty_texts = []
        for i, t in enumerate(texts):
            if t and t.strip():
                non_empty_indices.append(i)
                non_empty_texts.append(t)

        # If everything is empty, return empties
        if not non_empty_texts:
            return [""] * len(texts)

        src_lang = settings.SRC_LANG
        tgt_lang = settings.TGT_LANG

        try:
            # Step 1: Preprocess with IndicProcessor
            preprocessed = self._processor.preprocess_batch(
                non_empty_texts,
                src_lang=src_lang,
                tgt_lang=tgt_lang,
            )

            # Step 2: Tokenize
            inputs = self._tokenizer(
                preprocessed,
                truncation=True,
                padding="longest",
                return_tensors="pt",
                return_attention_mask=True,
            ).to("cpu")

            # Step 3: Generate with beam search (inside inference_mode for CPU perf)
            with torch.inference_mode():
                generated_tokens = self._model.generate(
                    **inputs,
                    use_cache=True,
                    min_length=0,
                    max_length=settings.MAX_SEQ_LENGTH,
                    num_beams=5,
                    num_return_sequences=1,
                )

            # Step 4: Decode tokens to text
            decoded = self._tokenizer.batch_decode(
                generated_tokens,
                skip_special_tokens=True,
                clean_up_tokenization_spaces=True,
            )

            # Step 5: Postprocess with IndicProcessor
            translations = self._processor.postprocess_batch(
                decoded,
                lang=tgt_lang,
            )

        except Exception as exc:
            print(f"[Translator] Batch translation error: {exc}")
            # Fallback: return original texts
            translations = list(non_empty_texts)

        # Reassemble results, placing empties back
        results = [""] * len(texts)
        for idx, trans in zip(non_empty_indices, translations):
            results[idx] = trans

        return results

    # ------------------------------------------------------------------
    # Diagnostics
    # ------------------------------------------------------------------

    @property
    def loaded(self) -> bool:
        return self._loaded

    @property
    def info(self) -> dict:
        return {
            "model_name": settings.MODEL_NAME,
            "src_lang": settings.SRC_LANG,
            "tgt_lang": settings.TGT_LANG,
            "loaded": self._loaded,
        }


# ---------------------------------------------------------------------------
# Module-level singleton
# ---------------------------------------------------------------------------

_engine = _TranslationEngine()


# ---------------------------------------------------------------------------
# Public API  (stable interface used by routes and pipeline)
# ---------------------------------------------------------------------------


def is_model_loaded() -> bool:
    """Return True if the translation model is loaded and ready."""
    return _engine.loaded


def get_model_info() -> dict:
    """Return model configuration metadata for diagnostics."""
    return _engine.info


def translate_text(text: str) -> str:
    """
    Translate a single English string to Gujarati.

    Parameters
    ----------
    text : str
        English source text.

    Returns
    -------
    str — Gujarati translated text.
    """
    if not text or not text.strip():
        return ""

    results = _engine.translate_batch([text])
    return results[0] if results else text


def translate_chunks(
    chunks: list[dict],
    progress_callback: Optional[Callable[[float], None]] = None,
) -> list[dict]:
    """
    Translate a list of chunk dicts, adding a ``translated`` key
    with the Gujarati text to each chunk.

    Processes in batches of MAX_BATCH_SIZE for memory efficiency.

    Parameters
    ----------
    chunks : list[dict]
        Each dict must have a ``text`` key with the English source.
    progress_callback : callable, optional
        Called with a float 0.0 → 1.0 indicating progress.

    Returns
    -------
    list[dict] — same dicts with ``translated`` added.
    """
    total = len(chunks)
    if total == 0:
        return chunks

    batch_size = settings.MAX_BATCH_SIZE

    for start in range(0, total, batch_size):
        batch = chunks[start : start + batch_size]
        texts = [c["text"] for c in batch]

        translations = _engine.translate_batch(texts)

        for chunk, trans in zip(batch, translations):
            chunk["translated"] = trans

        if progress_callback:
            done = min(start + batch_size, total)
            progress_callback(done / total)

    return chunks
