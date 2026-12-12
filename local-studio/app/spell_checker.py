"""Burmese Spelling Checker integration powered by saturngod/myanmar_spelling_checker (KenLM + SymSpell)."""

from __future__ import annotations

import re
import subprocess
import sys
import threading
from pathlib import Path
from typing import Dict, List, Optional, Tuple

_INIT_LOCK = threading.Lock()
_CORRECTOR = None
_SYMSPELL = None
_ENGINE_MODE = "uninitialized"  # "kenlm+symspell" | "symspell_only"
_MODEL_DIR: Optional[Path] = None

# Detect Pali stacked consonants (\u1039), Pali retroflex/special letters, or classic Pali endings
_PALI_STACK_RE = re.compile(r"[\u1000-\u1021]\u1039[\u1000-\u1021]")
_PALI_CHARS_RE = re.compile(r"[ဋဌဍဎဏ]")
_PALI_ENDING_RE = re.compile(r"(သ္မိံ|ဿ|န္တိ|တော|ဧတံ|ဟောတိ|နာမ|နမော|ဗုဒ္ဓ|ဓမ္မ|သံဃ)$")

# Standard Myanmar syllable regex (handles medials, vowels, stacked consonants, and asat/killer)
_MY_SYLLABLE_RE = re.compile(
    r"(?:[\u1000-\u1021\u1023-\u1027\u1029-\u102A\u103F\u104E]"
    r"(?:\u1039[\u1000-\u1021])?"
    r"[\u103B-\u103E]*"
    r"[\u102B-\u1038]*"
    r"(?:[\u1000-\u1021]\u103A[\u1037\u1038]?)*)"
)


def _split_myanmar_syllables(word: str) -> List[str]:
    return [m.group(0) for m in _MY_SYLLABLE_RE.finditer(word) if m.group(0)]


def _is_likely_pali(word: str) -> bool:
    if not word:
        return False
    if _PALI_STACK_RE.search(word):
        return True
    if _PALI_CHARS_RE.search(word):
        return True
    if _PALI_ENDING_RE.search(word):
        return True
    return False


def _ensure_deps_and_model(cache_root: Path) -> Tuple[str, Path]:
    """Ensure huggingface_hub + symspellpy + final_small model files exist."""
    model_root = cache_root / "spellcheck_model"
    model_root.mkdir(parents=True, exist_ok=True)

    for pkg in ("huggingface_hub", "symspellpy"):
        try:
            __import__(pkg)
        except ImportError:
            subprocess.run(
                [sys.executable, "-m", "pip", "install", "-q", pkg],
                check=True,
            )

    from huggingface_hub import snapshot_download

    repo_dir = Path(
        snapshot_download(
            "saturngod/myanmar_spelling_checker",
            local_dir=str(model_root),
            allow_patterns=["*.py", "final_small/*"],
        )
    )
    return str(repo_dir), repo_dir


def init_spell_checker(cache_root: Path) -> str:
    """Lazy-initialize saturngod/myanmar_spelling_checker (KenLM+SymSpell if kenlm available, else SymSpell)."""
    global _CORRECTOR, _SYMSPELL, _ENGINE_MODE, _MODEL_DIR
    with _INIT_LOCK:
        if _CORRECTOR is not None or _SYMSPELL is not None:
            return _ENGINE_MODE

        repo_str, repo_dir = _ensure_deps_and_model(cache_root)
        _MODEL_DIR = repo_dir / "final_small"

        # Try full KenLM + SymSpell Corrector first
        try:
            import kenlm  # noqa: F401
            if repo_str not in sys.path:
                sys.path.insert(0, repo_str)
            from corrector import Corrector  # type: ignore

            _CORRECTOR = Corrector(str(_MODEL_DIR))
            _ENGINE_MODE = "kenlm+symspell"
            return _ENGINE_MODE
        except Exception:
            pass

        # Fallback: SymSpell-only using final_small/syllable_freq.txt (pure wheel, works on Windows without MSVC)
        from symspellpy import SymSpell

        sym = SymSpell(max_dictionary_edit_distance=2, prefix_length=7)
        freq_file = _MODEL_DIR / "syllable_freq.txt"
        if freq_file.is_file():
            sym.load_dictionary(str(freq_file), term_index=0, count_index=1, separator=" ")
        _SYMSPELL = sym
        _ENGINE_MODE = "symspell_only"
        return _ENGINE_MODE


def _check_text_symspell_only(text: str, token_cache: Optional[Dict[str, Optional[str]]] = None) -> List[Tuple[str, str]]:
    """Syllable-aware SymSpell check when KenLM C++ extension is unavailable.

    Splits Myanmar tokens into syllables first so valid multi-syllable words
    (e.g. 'အလွန်', 'နမော', 'ကရ') are never falsely flagged against syllable_freq.txt.
    """
    from symspellpy import Verbosity

    if not _SYMSPELL or not text.strip():
        return []
    changes: List[Tuple[str, str]] = []
    tokens = re.findall(r"[\u1000-\u103F\u104C-\u109F]+", text)
    seen = set()
    for tok in tokens:
        if len(tok) < 2 or tok in seen:
            continue
        if token_cache is not None and tok in token_cache:
            cached = token_cache[tok]
            if cached:
                seen.add(tok)
                changes.append((tok, cached))
            continue
        if _is_likely_pali(tok):
            if token_cache is not None:
                token_cache[tok] = None
            continue
        sylls = _split_myanmar_syllables(tok)
        if not sylls:
            if token_cache is not None:
                token_cache[tok] = None
            continue
        fixed_sylls = list(sylls)
        changed = False
        for si, syl in enumerate(sylls):
            if len(syl) < 2:
                continue
            exact = _SYMSPELL.lookup(syl, Verbosity.TOP, max_edit_distance=0)
            if exact:
                continue
            sug = _SYMSPELL.lookup(syl, Verbosity.TOP, max_edit_distance=1)
            if sug and sug[0].term != syl and sug[0].count >= 200:
                fixed_sylls[si] = sug[0].term
                changed = True
        candidate = "".join(fixed_sylls) if changed else None
        if candidate and candidate != tok:
            if token_cache is not None:
                token_cache[tok] = candidate
            seen.add(tok)
            changes.append((tok, candidate))
        else:
            if token_cache is not None:
                token_cache[tok] = None
    return changes


def scan_book_spelling(
    book: dict,
    cache_root: Path,
    page_num: Optional[int] = None,
    max_pages: Optional[int] = None,
) -> dict:
    """Scan current page or book pages and return reviewable Original -> Suggested changes."""
    mode = init_spell_checker(cache_root)
    results: List[dict] = []
    token_cache: Dict[str, Optional[str]] = {}
    ignored_words = set(book.get("ignored_spellings") or [])
    ignored_spots = set(book.get("ignored_spell_spots") or [])
    pages = book.get("pages", [])
    if page_num is not None:
        target_pages = [p for p in pages if p.get("page_num") == page_num]
    else:
        done_pages = [p for p in pages if p.get("status") == "done" and p.get("mode") != "skip"]
        target_pages = done_pages[:max_pages] if max_pages else done_pages

    for p in target_pages:
        pnum = p.get("page_num", 0)
        for bi, b in enumerate(p.get("blocks") or []):
            if b.get("excluded"):
                continue
            txt = (b.get("text") or "").strip()
            if not txt:
                continue
            if mode == "kenlm+symspell" and _CORRECTOR is not None:
                try:
                    _, changes = _CORRECTOR.correct(txt, return_changes=True)
                except Exception:
                    changes = []
            else:
                changes = _check_text_symspell_only(txt, token_cache=token_cache)

            for wrong, right in changes:
                if not wrong or not right or wrong == right:
                    continue
                if wrong in ignored_words or f"{pnum}:{bi}:{wrong}" in ignored_spots:
                    continue
                is_pali = _is_likely_pali(wrong)
                idx = txt.find(wrong)
                lo = max(0, idx - 18) if idx >= 0 else 0
                hi = min(len(txt), idx + len(wrong) + 18) if idx >= 0 else min(len(txt), 40)
                results.append(
                    {
                        "page_num": pnum,
                        "block_idx": bi,
                        "original": wrong,
                        "suggested": right,
                        "context": txt[lo:hi].replace("\n", " "),
                        "is_pali": is_pali,
                    }
                )

    return {"engine": mode, "suggestions": results}
