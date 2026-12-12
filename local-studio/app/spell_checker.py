"""Burmese Spelling Checker integration:
1. saturngod/myanmar_spelling_checker (KenLM + SymSpell syllable model)
2. myanmar-words (Word-level Burmese dictionary to eliminate false positives)
3. Burmese OCR Visual Confusion & Unicode Rules (e.g. ံ<->်, ိ<->ီ, ု<->ူ, stray virama)
4. Global Personal Dictionary (shared across all books)
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import threading
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

_INIT_LOCK = threading.Lock()
_CORRECTOR = None
_SYMSPELL = None
_WORD_SET: Set[str] = set()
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
    r"(?:[\u1000-\u1021][\u1037\u1038]*\u103A[\u1037\u1038]*)*)"
)

# Common Burmese OCR visual confusions (character-level swaps)
_OCR_CONFUSION_PAIRS = [
    ("\u1036", "\u103A"),  # ံ (anusvara) <-> ် (asat), e.g. နောံ -> နော်
    ("\u103A", "\u1036"),
    ("\u102D", "\u102E"),  # ိ <-> ီ
    ("\u102E", "\u102D"),
    ("\u102F", "\u1030"),  # ု <-> ူ
    ("\u1030", "\u102F"),
    ("\u1037", "\u1038"),  # ့ <-> း
    ("\u1038", "\u1037"),

]

# Obvious duplicated Myanmar vowel/tone marks from OCR
_DUP_MARK_RE = re.compile(r"([\u102B-\u1030\u1032\u1036-\u103A])\1+")
# Stray virama not followed by a Myanmar consonant
_STRAY_VIRAMA_RE = re.compile(r"\u1039(?![\u1000-\u1021])")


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


def load_global_dictionary(cache_root: Path) -> Set[str]:
    path = cache_root / "global_dictionary.json"
    if not path.is_file():
        return set()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, list):
            return {str(w).strip() for w in data if str(w).strip()}
    except Exception:
        pass
    return set()


def add_to_global_dictionary(cache_root: Path, word: str) -> List[str]:
    w = (word or "").strip()
    path = cache_root / "global_dictionary.json"
    words = sorted(load_global_dictionary(cache_root))
    if w and w not in words:
        words.append(w)
        words.sort()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(words, ensure_ascii=False, indent=2), encoding="utf-8")
    return words


def _load_word_dictionary() -> Set[str]:
    """Load word-level Burmese dictionary from myanmar-words (if installed/installable)."""
    words: Set[str] = set()
    try:
        import myanmar_words  # type: ignore
    except ImportError:
        try:
            subprocess.run(
                [sys.executable, "-m", "pip", "install", "-q", "myanmar-words"],
                check=True,
                timeout=60,
            )
            import myanmar_words  # type: ignore
        except Exception:
            return words
    try:
        all_w = myanmar_words.get("all")
        if isinstance(all_w, dict):
            for v in all_w.values():
                if isinstance(v, (list, set, tuple)):
                    for w in v:
                        ws = str(w).strip()
                        if ws:
                            words.add(ws)
        elif isinstance(all_w, (list, set, tuple)):
            for w in all_w:
                ws = str(w).strip()
                if ws:
                    words.add(ws)
    except Exception:
        pass
    return words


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
    """Lazy-initialize KenLM/SymSpell + Word Dictionary."""
    global _CORRECTOR, _SYMSPELL, _WORD_SET, _ENGINE_MODE, _MODEL_DIR
    with _INIT_LOCK:
        if _CORRECTOR is not None or _SYMSPELL is not None:
            return _ENGINE_MODE

        repo_str, repo_dir = _ensure_deps_and_model(cache_root)
        _MODEL_DIR = repo_dir / "final_small"
        _WORD_SET = _load_word_dictionary()

        # Try full KenLM + SymSpell Corrector first
        try:
            import kenlm  # noqa: F401
            if repo_str not in sys.path:
                sys.path.insert(0, repo_str)
            from corrector import Corrector  # type: ignore

            _CORRECTOR = Corrector(str(_MODEL_DIR))
            _ENGINE_MODE = "kenlm+symspell+worddict" if _WORD_SET else "kenlm+symspell"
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
        _ENGINE_MODE = "symspell+worddict+ocr" if _WORD_SET else "symspell+ocr"
        return _ENGINE_MODE


def _best_ocr_confusion_syllable(syl: str) -> Optional[str]:
    """Check if swapping an OCR-confused character yields a high-frequency valid syllable."""
    from symspellpy import Verbosity

    if not _SYMSPELL:
        return None
    best_term: Optional[str] = None
    best_count = 0
    for src, dst in _OCR_CONFUSION_PAIRS:
        if src not in syl:
            continue
        cand = syl.replace(src, dst, 1)
        if cand == syl:
            continue
        hits = _SYMSPELL.lookup(cand, Verbosity.TOP, max_edit_distance=0)
        if hits and hits[0].count >= 300 and hits[0].count > best_count:
            best_term = hits[0].term
            best_count = hits[0].count
    return best_term


def _check_text_enhanced(
    text: str,
    token_cache: Optional[Dict[str, Optional[str]]] = None,
) -> List[Tuple[str, str]]:
    """Syllable-aware SymSpell + Word-Level Dictionary + Burmese OCR Visual Confusion Rules."""
    from symspellpy import Verbosity

    if not _SYMSPELL or not text.strip():
        return []
    changes: List[Tuple[str, str]] = []
    tokens = re.findall(r"[\u1000-\u103F\u104C-\u109F]+", text)
    seen: Set[str] = set()
    for tok in tokens:
        if len(tok) < 2 or tok in seen:
            continue
        if token_cache is not None and tok in token_cache:
            cached = token_cache[tok]
            if cached:
                seen.add(tok)
                changes.append((tok, cached))
            continue

        # 1. Word-level dictionary check (myanmar-words)
        if _WORD_SET and tok in _WORD_SET:
            if token_cache is not None:
                token_cache[tok] = None
            continue

        # 2. OCR structural sanity checks (duplicate marks / stray virama)
        cleaned = _DUP_MARK_RE.sub(r"\1", tok)
        cleaned = _STRAY_VIRAMA_RE.sub("", cleaned)
        if cleaned != tok and cleaned:
            if token_cache is not None:
                token_cache[tok] = cleaned
            seen.add(tok)
            changes.append((tok, cleaned))
            continue

        if _is_likely_pali(tok):
            if token_cache is not None:
                token_cache[tok] = None
            continue

        # 3. Syllable-level check (OCR confusion rules first, then SymSpell)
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
            syl_variants = {syl}
            if "\u1037\u103A" in syl:
                syl_variants.add(syl.replace("\u1037\u103A", "\u103A\u1037"))
            if "\u103A\u1037" in syl:
                syl_variants.add(syl.replace("\u103A\u1037", "\u1037\u103A"))
            if "\u1009" in syl and "\u103A" in syl:
                for v in list(syl_variants):
                    syl_variants.add(v.replace("\u1009", "\u1025"))
            if any(_SYMSPELL.lookup(v, Verbosity.TOP, max_edit_distance=0) for v in syl_variants):
                continue
            ocr_cand = _best_ocr_confusion_syllable(syl)
            if ocr_cand:
                fixed_sylls[si] = ocr_cand
                changed = True
                continue
            sug = _SYMSPELL.lookup(syl, Verbosity.TOP, max_edit_distance=1)
            if sug and sug[0].term != syl and sug[0].count >= 300:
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
    ignored_words = set(book.get("ignored_spellings") or []) | load_global_dictionary(cache_root)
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
            if mode.startswith("kenlm+symspell") and _CORRECTOR is not None:
                try:
                    _, changes = _CORRECTOR.correct(txt, return_changes=True)
                except Exception:
                    changes = []
            else:
                changes = _check_text_enhanced(txt, token_cache=token_cache)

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
