"""Burmese Spelling Checker integration:
1. saturngod/myanmar_spelling_checker (KenLM + SymSpell syllable model)
2. myanmar-words (Word-level Burmese dictionary to eliminate false positives)
3. Burmese OCR Visual Confusion & Unicode Rules (e.g. ံ<->်, ိ<->ီ, ု<->ူ, stray virama)
4. Global Personal Dictionary (shared across all books)
"""

from __future__ import annotations

import json
import re
import unicodedata
import subprocess
import sys
import threading
import time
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
    r"(?:(?:\u1004\u103A\u1039)?[\u1000-\u1021\u1023-\u1027\u1029-\u102A\u103F\u104C-\u104F]"
    r"(?:\u1039[\u1000-\u1021])*"
    r"[\u103B-\u103E]*"
    r"[\u102B-\u1038]*"
    r"(?:[\u1000-\u1021][\u1037\u1038]*\u103A[\u1037\u1038]*)*)"
)

# Core Theravada Pali / Dhamma / Classical Burmese whitelist so valid terms are never falsely flagged
_DHAMMA_PALI_WORDS = {
    "သံဃာ", "ဝိပဿနာ", "ပညာ", "သမာဓိ", "သီလ", "နိဗ္ဗာန်", "မဂ္ဂင်", "ဗုဒ္ဓ", "ဓမ္မ", "သံဃ",
    "ပါဠိ", "အဋ္ဌကထာ", "ဋီကာ", "နိဿယ", "တရားတော်", "သင်္ချိုင်း", "ဟူ၏", "သတည်း", "၌", "၍",
    "၎င်း", "ဗျဉ်း", "သရ", "သန္ဓိ", "ဝိဘတ်", "ကာရိကာ", "ပုဒ်", "ဝါကျ", "အနက်", "သုတ္တန်",
    "ဝိနည်း", "အဘိဓမ္မာ", "ကမ္မဋ္ဌာန်း", "ဘာဝနာ", "သစ္စာ", "မေတ္တာ", "ကရုဏာ", "မုဒိတာ", "ဥပေက္ခာ",
    "အနိစ္စ", "ဒုက္ခ", "အနတ္တ", "ပဋိစ္စသမုပ္ပါဒ်", "သာသနာ", "ဘုရား", "ရဟန္တာ", "ပုဂ္ဂိုလ်", "တက္ကသိုလ်",
}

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
            revision="main",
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
        except Exception:
            _CORRECTOR = None

        # Always load SymSpell dictionary so user can toggle KenLM off or run SymSpell-only
        from symspellpy import SymSpell

        sym = SymSpell(max_dictionary_edit_distance=2, prefix_length=7)
        freq_file = _MODEL_DIR / "syllable_freq.txt"
        if freq_file.is_file():
            sym.load_dictionary(str(freq_file), term_index=0, count_index=1, separator=" ")
        _SYMSPELL = sym
        if _CORRECTOR is not None:
            _ENGINE_MODE = "kenlm+symspell+worddict" if _WORD_SET else "kenlm+symspell"
            return _ENGINE_MODE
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


DEFAULT_LOCAL_ENGINES = {
    "ocr_rules": True,
    "word_dict": True,
    "symspell": True,
    "kenlm": True,
}


def load_local_spell_config(cache_root: Path) -> dict:
    cfg_path = cache_root / "local_spell_config.json"
    out = dict(DEFAULT_LOCAL_ENGINES)
    if cfg_path.is_file():
        try:
            data = json.loads(cfg_path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                for k in DEFAULT_LOCAL_ENGINES:
                    if k in data:
                        out[k] = bool(data[k])
        except Exception:
            pass
    return out


_KENLM_INSTALL_LOCK = threading.Lock()
_KENLM_INSTALL_STATE: dict = {
    "status": "idle",  # idle | running | success | error
    "log": [],
    "message": "",
    "kenlm_available": False,
}


def get_kenlm_install_status() -> dict:
    with _KENLM_INSTALL_LOCK:
        return {
            "status": _KENLM_INSTALL_STATE["status"],
            "message": _KENLM_INSTALL_STATE["message"],
            "kenlm_available": _KENLM_INSTALL_STATE["kenlm_available"] or _ENGINE_MODE.startswith("kenlm+symspell"),
            "log": "\n".join(_KENLM_INSTALL_STATE["log"][-14:]),
        }


def start_kenlm_install(cache_root: Path) -> dict:
    with _KENLM_INSTALL_LOCK:
        if _KENLM_INSTALL_STATE["status"] == "running":
            return get_kenlm_install_status()
        _KENLM_INSTALL_STATE["status"] = "running"
        _KENLM_INSTALL_STATE["log"] = ["Starting KenLM installation..."]
        _KENLM_INSTALL_STATE["message"] = "Installing KenLM..."
        _KENLM_INSTALL_STATE["kenlm_available"] = False

    def _worker() -> None:
        global _CORRECTOR, _SYMSPELL, _ENGINE_MODE
        last_lines: List[str] = []
        installed = False
        for pkg in ("kenlm", "https://github.com/kpu/kenlm/archive/master.zip"):
            with _KENLM_INSTALL_LOCK:
                _KENLM_INSTALL_STATE["log"].append(f"> pip install --prefer-binary {pkg}")
            try:
                proc = subprocess.Popen(
                    [sys.executable, "-m", "pip", "install", "--prefer-binary", pkg],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                )
                assert proc.stdout is not None
                for raw_line in proc.stdout:
                    line = raw_line.rstrip()
                    if not line:
                        continue
                    last_lines.append(line)
                    with _KENLM_INSTALL_LOCK:
                        _KENLM_INSTALL_STATE["log"].append(line)
                        if len(_KENLM_INSTALL_STATE["log"]) > 60:
                            _KENLM_INSTALL_STATE["log"] = _KENLM_INSTALL_STATE["log"][-60:]
                rc = proc.wait(timeout=240)
                if rc == 0:
                    installed = True
                    break
                joined = "\n".join(last_lines[-20:])
                if "Microsoft Visual C++" in joined or "cl.exe" in joined:
                    break
            except Exception as exc:
                with _KENLM_INSTALL_LOCK:
                    _KENLM_INSTALL_STATE["log"].append(f"Error: {exc}")

        if installed:
            with _INIT_LOCK:
                _CORRECTOR = None
                _SYMSPELL = None
                _ENGINE_MODE = "uninitialized"
            mode = init_spell_checker(cache_root)
            ok = mode.startswith("kenlm+symspell")
            with _KENLM_INSTALL_LOCK:
                _KENLM_INSTALL_STATE["status"] = "success" if ok else "error"
                _KENLM_INSTALL_STATE["kenlm_available"] = ok
                _KENLM_INSTALL_STATE["message"] = (
                    "✓ KenLM install ပြီးပါပြီ (Available)!"
                    if ok
                    else "Package installed, but KenLM failed to import."
                )
        else:
            joined = "\n".join(last_lines[-20:])
            if "Microsoft Visual C++" in joined or "cl.exe" in joined:
                msg = "Windows တွင် MSVC C++ Build Tools မရှိသေး၍ KenLM build မလုပ်နိုင်ပါ (SymSpell ဖြင့် ပုံမှန်အတိုင်း စစ်နိုင်ပါသည်)။"
            else:
                msg = "KenLM install မအောင်မြင်ပါ — အောက်ပါ Log ကို ကြည့်ပါ။"
            with _KENLM_INSTALL_LOCK:
                _KENLM_INSTALL_STATE["status"] = "error"
                _KENLM_INSTALL_STATE["kenlm_available"] = False
                _KENLM_INSTALL_STATE["message"] = msg

    threading.Thread(target=_worker, daemon=True).start()
    return get_kenlm_install_status()


def save_local_spell_config(cache_root: Path, engines: dict) -> dict:
    cfg_path = cache_root / "local_spell_config.json"
    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    clean = dict(DEFAULT_LOCAL_ENGINES)
    if isinstance(engines, dict):
        for k in DEFAULT_LOCAL_ENGINES:
            if k in engines:
                clean[k] = bool(engines[k])
    cfg_path.write_text(json.dumps(clean, ensure_ascii=False, indent=2), encoding="utf-8")
    return clean


def _check_text_enhanced(
    text: str,
    token_cache: Optional[Dict[str, Optional[str]]] = None,
    engines: Optional[dict] = None,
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

        eng = engines or DEFAULT_LOCAL_ENGINES
        use_word_dict = eng.get("word_dict", True)
        use_ocr_rules = eng.get("ocr_rules", True)
        use_symspell = eng.get("symspell", True)

        # 1. Word-level dictionary check (myanmar-words + Dhamma/Pali core whitelist)
        if use_word_dict and (tok in _DHAMMA_PALI_WORDS or (_WORD_SET and tok in _WORD_SET)):
            if token_cache is not None:
                token_cache[tok] = None
            continue

        # 2. OCR structural sanity checks (duplicate marks / stray virama)
        if use_ocr_rules:
            cleaned = _DUP_MARK_RE.sub(r"\1", tok)
            cleaned = _STRAY_VIRAMA_RE.sub("", cleaned)
            if cleaned != tok and cleaned:
                if token_cache is not None:
                    token_cache[tok] = cleaned
                seen.add(tok)
                changes.append((tok, cleaned))
                continue



        # 3. Syllable-level check (OCR confusion rules first, then SymSpell)
        sylls = _split_myanmar_syllables(tok)
        if not sylls or "".join(sylls) != tok:
            # Never alter tokens if syllable split lost/altered any character (e.g. kinzi/classical forms)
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
            if use_ocr_rules:
                ocr_cand = _best_ocr_confusion_syllable(syl)
                if ocr_cand:
                    fixed_sylls[si] = ocr_cand
                    changed = True
                    continue
            if use_symspell:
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
    skip_pages: Optional[Set[int]] = None,
    engines: Optional[dict] = None,
) -> dict:
    """Scan current page or book pages and return reviewable Original -> Suggested changes."""
    mode = init_spell_checker(cache_root)
    eng = dict(load_local_spell_config(cache_root))
    if isinstance(engines, dict):
        for k in DEFAULT_LOCAL_ENGINES:
            if k in engines:
                eng[k] = bool(engines[k])
    results: List[dict] = []
    token_cache: Dict[str, Optional[str]] = {}
    ignored_words = set(book.get("ignored_spellings") or []) | load_global_dictionary(cache_root)
    ignored_spots = set(book.get("ignored_spell_spots") or [])
    pages = book.get("pages", [])
    if page_num is not None:
        target_pages = [p for p in pages if p.get("page_num") == page_num]
    else:
        skip_set = skip_pages or set()
        done_pages = [p for p in pages if p.get("status") == "done" and p.get("mode") != "skip" and p.get("page_num") not in skip_set]
        target_pages = done_pages[:max_pages] if max_pages else done_pages

    for p in target_pages:
        pnum = p.get("page_num", 0)
        for bi, b in enumerate(p.get("blocks") or []):
            if b.get("excluded"):
                continue
            txt = (b.get("text") or "").strip()
            if not txt:
                continue
            if eng.get("kenlm", True) and mode.startswith("kenlm+symspell") and _CORRECTOR is not None:
                try:
                    _, changes = _CORRECTOR.correct(txt, return_changes=True)
                except Exception:
                    changes = []
            else:
                changes = _check_text_enhanced(txt, token_cache=token_cache, engines=eng)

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

    if not eng.get("ocr_rules") and not eng.get("word_dict") and (eng.get("symspell") or eng.get("kenlm")):
        active_label = "saturngod/myanmar_spelling_checker"
    else:
        active_names = [k for k in ("ocr_rules", "word_dict", "symspell", "kenlm") if eng.get(k) and (k != "kenlm" or mode.startswith("kenlm+symspell"))]
        active_label = "+".join(active_names) if active_names else "none"
    return {"engine": active_label, "active_engines": eng, "suggestions": results, "scanned_pages": [p.get("page_num") for p in target_pages]}


# ---------------------------------------------------------------------------
# Gemini API Context-Aware Burmese & Pali OCR Proofreader
# ---------------------------------------------------------------------------

_DEFAULT_GEMINI_MODEL = "gemini-2.5-flash"


def _mask_gemini_key(key: str) -> str:
    k = (key or "").strip()
    if len(k) > 12:
        return k[:6] + "..." + k[-4:]
    return "***" if k else ""


def load_gemini_config(cache_root: Path) -> dict:
    cfg_path = cache_root / "gemini_config.json"
    if cfg_path.is_file():
        try:
            data = json.loads(cfg_path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                raw_keys = data.get("keys")
                keys = []
                if isinstance(raw_keys, list):
                    for idx, item in enumerate(raw_keys, 1):
                        if not isinstance(item, dict):
                            continue
                        ak = (item.get("api_key") or "").strip()
                        if not ak:
                            continue
                        keys.append({
                            "id": str(item.get("id") or f"k{idx}"),
                            "label": (item.get("label") or f"Key {idx}").strip(),
                            "api_key": ak,
                            "model": (item.get("model") or _DEFAULT_GEMINI_MODEL).strip() or _DEFAULT_GEMINI_MODEL,
                        })
                elif (data.get("api_key") or "").strip():
                    keys.append({
                        "id": "k1",
                        "label": "Key 1",
                        "api_key": (data.get("api_key") or "").strip(),
                        "model": (data.get("model") or _DEFAULT_GEMINI_MODEL).strip() or _DEFAULT_GEMINI_MODEL,
                    })
                active_id = str(data.get("active_id") or "")
                active = next((k for k in keys if k["id"] == active_id), keys[0] if keys else None)
                return {
                    "active_id": active["id"] if active else "",
                    "api_key": active["api_key"] if active else "",
                    "model": active["model"] if active else ((data.get("model") or _DEFAULT_GEMINI_MODEL).strip() or _DEFAULT_GEMINI_MODEL),
                    "keys": keys,
                }
        except Exception:
            pass
    return {"active_id": "", "api_key": "", "model": _DEFAULT_GEMINI_MODEL, "keys": []}


def _write_gemini_config(cache_root: Path, cfg: dict) -> dict:
    cfg_path = cache_root / "gemini_config.json"
    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    keys = cfg.get("keys") or []
    active_id = cfg.get("active_id") or (keys[0]["id"] if keys else "")
    active = next((k for k in keys if k["id"] == active_id), keys[0] if keys else None)
    payload = {
        "active_id": active["id"] if active else "",
        "api_key": active["api_key"] if active else "",
        "model": active["model"] if active else _DEFAULT_GEMINI_MODEL,
        "keys": keys,
    }
    cfg_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return payload


def save_gemini_config(
    cache_root: Path,
    api_key: str = "",
    model: str = _DEFAULT_GEMINI_MODEL,
    clear: bool = False,
    action: str = "",
    key_id: str = "",
    label: str = "",
) -> dict:
    import uuid
    cfg = load_gemini_config(cache_root)
    keys = list(cfg.get("keys") or [])
    clean_model = (model or _DEFAULT_GEMINI_MODEL).strip() or _DEFAULT_GEMINI_MODEL
    clean_key = (api_key or "").strip()
    clean_label = (label or "").strip()

    if clear:
        return _write_gemini_config(cache_root, {"active_id": "", "keys": []})

    if action == "select" and key_id:
        if any(k["id"] == key_id for k in keys):
            cfg["active_id"] = key_id
            return _write_gemini_config(cache_root, cfg)

    if action == "delete" and key_id:
        keys = [k for k in keys if k["id"] != key_id]
        if cfg.get("active_id") == key_id:
            cfg["active_id"] = keys[0]["id"] if keys else ""
        cfg["keys"] = keys
        return _write_gemini_config(cache_root, cfg)

    if action == "add" and clean_key:
        existing = next((k for k in keys if k["api_key"] == clean_key), None)
        if existing:
            existing["model"] = clean_model
            if clean_label:
                existing["label"] = clean_label
            cfg["active_id"] = existing["id"]
        else:
            new_id = f"k_{uuid.uuid4().hex[:6]}"
            keys.append({
                "id": new_id,
                "label": clean_label or f"Key {len(keys) + 1}",
                "api_key": clean_key,
                "model": clean_model,
            })
            cfg["active_id"] = new_id
        cfg["keys"] = keys
        return _write_gemini_config(cache_root, cfg)

    # Default update/save behavior
    active_id = key_id or cfg.get("active_id") or ""
    active = next((k for k in keys if k["id"] == active_id), None)
    if clean_key:
        if active and active["api_key"] == clean_key:
            active["model"] = clean_model
            if clean_label:
                active["label"] = clean_label
        else:
            existing = next((k for k in keys if k["api_key"] == clean_key), None)
            if existing:
                existing["model"] = clean_model
                if clean_label:
                    existing["label"] = clean_label
                cfg["active_id"] = existing["id"]
            else:
                new_id = f"k_{uuid.uuid4().hex[:6]}"
                keys.append({
                    "id": new_id,
                    "label": clean_label or f"Key {len(keys) + 1}",
                    "api_key": clean_key,
                    "model": clean_model,
                })
                cfg["active_id"] = new_id
    elif active:
        active["model"] = clean_model
        if clean_label:
            active["label"] = clean_label
    cfg["keys"] = keys
    return _write_gemini_config(cache_root, cfg)


def _call_gemini_json(api_key: str, model: str, prompt_text: str, timeout: float = 60.0) -> list:
    import time
    import urllib.error
    import urllib.request

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    payload = {
        "contents": [{"role": "user", "parts": [{"text": prompt_text}]}],
        "generationConfig": {
            "temperature": 0.1,
            "responseMimeType": "application/json",
        },
    }
    raw = json.dumps(payload).encode("utf-8")
    last_err = None
    for attempt in range(3):
        req = urllib.request.Request(
            url,
            data=raw,
            headers={"Content-Type": "application/json", "x-goog-api-key": api_key},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                body = json.loads(resp.read().decode("utf-8"))
            cands = body.get("candidates") or []
            if not cands:
                return []
            parts = (cands[0].get("content") or {}).get("parts") or []
            txt = "".join(p.get("text", "") for p in parts).strip()
            if not txt:
                return []
            parsed = json.loads(txt)
            return parsed if isinstance(parsed, list) else []
        except urllib.error.HTTPError as e:
            err_body = ""
            try:
                err_body = e.read().decode("utf-8", errors="replace")
            except Exception:
                pass
            last_err = RuntimeError(f"Gemini HTTP {e.code}: {err_body[:240]}")
            if e.code in (429, 503) and attempt < 2:
                time.sleep(2.5 * (attempt + 1))
                continue
            raise last_err
        except Exception as e:
            last_err = e
            if attempt < 2:
                time.sleep(1.5)
                continue
            raise last_err
    if last_err:
        raise last_err
    return []


def gemini_check_pages(
    book: dict,
    cache_root: Path,
    page_num: Optional[int] = None,
    batch_size: int = 5,
    max_pages: Optional[int] = 100,
    skip_pages: Optional[Set[int]] = None,
    on_batch_done=None,
) -> dict:
    """Use Gemini API to proofread Burmese + Pali/Nissaya OCR blocks in context."""
    cfg = load_gemini_config(cache_root)
    api_key = cfg.get("api_key", "")
    model = cfg.get("model") or _DEFAULT_GEMINI_MODEL
    if not api_key:
        raise RuntimeError("Gemini API Key မထည့်ရသေးပါ။ Top bar မှ '✨ Gemini API' တွင် Key ထည့်ပါ။")

    ignored_words = set(book.get("ignored_spellings") or []) | load_global_dictionary(cache_root)
    ignored_spots = set(book.get("ignored_spell_spots") or [])
    pages = book.get("pages", [])
    if page_num is not None:
        target_pages = [p for p in pages if p.get("page_num") == page_num]
    else:
        skip_set = skip_pages or set()
        done_pages = [p for p in pages if p.get("status") == "done" and p.get("mode") != "skip" and p.get("page_num") not in skip_set]
        target_pages = done_pages[:max_pages] if max_pages else done_pages

    # Build lookup of active blocks for strict validation
    block_lookup: Dict[Tuple[int, int], str] = {}
    batches: List[List[dict]] = []
    cur_batch: List[dict] = []
    for p in target_pages:
        pnum = p.get("page_num", 0)
        p_blocks = []
        for bi, b in enumerate(p.get("blocks") or []):
            if b.get("excluded"):
                continue
            txt = (b.get("text") or "").strip()
            if not txt:
                continue
            block_lookup[(pnum, bi)] = txt
            p_blocks.append({"block_idx": bi, "text": txt})
        if p_blocks:
            cur_batch.append({"page_num": pnum, "blocks": p_blocks})
            if len(cur_batch) >= batch_size:
                batches.append(cur_batch)
                cur_batch = []
    if cur_batch:
        batches.append(cur_batch)

    results: List[dict] = []
    seen_keys = set()
    sys_prompt = (
        "You are an expert Burmese and Theravada Pali/Nissaya proofreader checking OCR text from a scanned Buddhist book.\n"
        "Report ONLY genuine OCR typos, wrong characters/diacritics, broken Unicode, or clear context/grammar character errors.\n"
        "STRICT RULES:\n"
        "1. Do NOT modernize classical/literary Burmese spellings (e.g. ၍, ၌, ၎င်း, သတည်း, ဟူ၏, ဗျဉ်း, ညဉ့်တို့သည်).\n"
        "2. Do NOT alter valid Pali words, Pali compounds, or Pali endings.\n"
        "3. Every 'original' MUST be an EXACT substring of the given block's 'text'. Keep spans short (1-3 words).\n"
        "4. Return ONLY a JSON array of objects: "
        "[{\"page_num\": int, \"block_idx\": int, \"original\": str, \"suggested\": str, \"reason\": str}]. "
        "If there are no genuine errors, return [].\n\nDATA:\n"
    )

    fallback_models: Optional[List[str]] = None
    scanned_pages: List[int] = []
    partial_error: Optional[str] = None

    def _is_retryable_err(msg: str) -> bool:
        low = msg.lower()
        return any(k in msg for k in ("HTTP 404", "HTTP 429", "HTTP 503", "HTTP 502", "HTTP 504")) or any(
            k in low for k in ("unavailable", "high demand", "timed out", "timeout")
        )

    for batch in batches:
        batch_pnums = [int(b_pg["page_num"]) for b_pg in batch]
        prompt = sys_prompt + json.dumps(batch, ensure_ascii=False)
        items = None
        last_err: Optional[Exception] = None

        # Retry current model on transient 503/timeout
        for attempt, delay in enumerate((0, 2, 4)):
            if delay:
                time.sleep(delay)
            try:
                items = _call_gemini_json(api_key, model, prompt)
                last_err = None
                break
            except RuntimeError as err:
                last_err = err
                err_s = str(err)
                if "HTTP 503" in err_s or "UNAVAILABLE" in err_s or "timeout" in err_s.lower():
                    if attempt < 2:
                        continue
                break

        if items is None and last_err is not None:
            err_s = str(last_err)
            if not _is_retryable_err(err_s):
                if scanned_pages:
                    partial_error = err_s
                    break
                raise last_err
            if fallback_models is None:
                try:
                    live = list_gemini_models(cache_root, api_key=api_key)
                    fallback_models = [m["id"] for m in live.get("models") or [] if m.get("id") != model]
                except Exception:
                    fallback_models = []
            last_fb_err = last_err
            for cand_m in fallback_models:
                try:
                    items = _call_gemini_json(api_key, cand_m, prompt)
                    model = cand_m
                    save_gemini_config(cache_root, api_key, model)
                    break
                except RuntimeError as err2:
                    last_fb_err = err2
                    if _is_retryable_err(str(err2)):
                        continue
                    break
            # If still failing on 429/503 and user has another saved API key, rotate to it!
            if items is None:
                all_keys = [k for k in (cfg.get("keys") or []) if k.get("api_key") and k.get("api_key") != api_key]
                for alt in all_keys:
                    try:
                        alt_model = alt.get("model") or model
                        items = _call_gemini_json(alt["api_key"], alt_model, prompt)
                        api_key = alt["api_key"]
                        model = alt_model
                        save_gemini_config(cache_root, action="select", key_id=alt["id"])
                        break
                    except RuntimeError as err3:
                        last_fb_err = err3
                        continue
            if items is None:
                msg_fb = str(last_fb_err)
                if "HTTP 429" in msg_fb:
                    friendly = "Gemini API Quota ပြည့်နေပါသည် (HTTP 429)။ ၁ မိနစ်ခန့်စောင့်ပြီး ပြန်စမ်းပါ။"
                elif "HTTP 503" in msg_fb or "UNAVAILABLE" in msg_fb:
                    friendly = "Gemini Server အလုပ်များနေပါသည် (HTTP 503)။ ခေတ္တစောင့်ပြီး ပြန်စမ်းပါ။"
                else:
                    friendly = msg_fb
                if scanned_pages:
                    partial_error = friendly
                    break
                raise RuntimeError(friendly)

        batch_results: List[dict] = []
        for it in (items or []):
            if not isinstance(it, dict):
                continue
            try:
                pnum = int(it.get("page_num"))
                bidx = int(it.get("block_idx"))
            except Exception:
                continue
            orig = (it.get("original") or "").strip()
            sugg = (it.get("suggested") or "").strip()
            reason = (it.get("reason") or "").strip()
            norm_orig = re.sub(r"[\u200b-\u200d\ufeff\s]+", "", unicodedata.normalize("NFC", orig))
            norm_sugg = re.sub(r"[\u200b-\u200d\ufeff\s]+", "", unicodedata.normalize("NFC", sugg))
            if not orig or not sugg or orig == sugg or norm_orig == norm_sugg:
                continue
            blk_txt = block_lookup.get((pnum, bidx))
            if not blk_txt or orig not in blk_txt:
                continue
            if orig in ignored_words or f"{pnum}:{bidx}:{orig}" in ignored_spots:
                continue
            k = (pnum, bidx, orig)
            if k in seen_keys:
                continue
            seen_keys.add(k)
            idx = blk_txt.find(orig)
            lo = max(0, idx - 18) if idx >= 0 else 0
            hi = min(len(blk_txt), idx + len(orig) + 18) if idx >= 0 else min(len(blk_txt), 40)
            item_obj = {
                "page_num": pnum,
                "block_idx": bidx,
                "original": orig,
                "suggested": sugg,
                "context": blk_txt[lo:hi].replace("\n", " "),
                "is_pali": _is_likely_pali(orig),
                "reason": reason,
            }
            batch_results.append(item_obj)
            results.append(item_obj)

        scanned_pages.extend(batch_pnums)
        if on_batch_done is not None:
            try:
                on_batch_done(batch_pnums, batch_results, f"gemini:{model}")
            except Exception:
                pass

    out = {"engine": f"gemini:{model}", "suggestions": results, "scanned_pages": scanned_pages}
    if partial_error:
        out["partial_error"] = partial_error
    return out


def _score_gemini_model_for_proofreading(model_id: str) -> tuple:
    """Rank Gemini models for Burmese/Pali proofreading: newer stable Flash first, then Pro, then Flash-Lite."""
    low = model_id.lower()
    # Extract major.minor version if present (e.g. 2.5, 2.0, 1.5, 3.0)
    m = re.search(r"gemini-(\d+(?:\.\d+)?)", low)
    ver = float(m.group(1)) if m else 0.0
    is_exp = any(x in low for x in ("exp", "preview", "thinking", "audio", "image", "tts", "live", "robotics", "computer"))
    is_lite = "lite" in low or "8b" in low
    is_flash = "flash" in low and not is_lite
    is_pro = "pro" in low
    is_latest_alias = low.endswith("-latest")

    # Tier: stable flash (4) > flash-lite (3) > stable pro (2) > other gemini (1)
    if is_flash and not is_exp:
        tier = 4
    elif is_lite and not is_exp:
        tier = 3
    elif is_pro and not is_exp:
        tier = 2
    else:
        tier = 1
    return (0 if is_exp else 1, ver, tier, 0 if is_latest_alias else 1, model_id)


def list_gemini_models(cache_root: Path, api_key: str = "", key_id: str = "") -> dict:
    """Fetch available generateContent models from Gemini API and rank best for spellcheck."""
    import urllib.error
    import urllib.request

    key = (api_key or "").strip()
    if not key:
        cfg = load_gemini_config(cache_root)
        if key_id:
            match = next((k for k in (cfg.get("keys") or []) if k.get("id") == key_id), None)
            if match:
                key = match.get("api_key", "")
        if not key:
            key = cfg.get("api_key", "")
    if not key:
        raise RuntimeError("API Key ထည့်သွင်းပေးပါ။")

    url = "https://generativelanguage.googleapis.com/v1beta/models?pageSize=100"
    req = urllib.request.Request(url, headers={"x-goog-api-key": key}, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=15.0) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        err_body = ""
        try:
            err_body = e.read().decode("utf-8", errors="replace")
        except Exception:
            pass
        raise RuntimeError(f"API Key စစ်ဆေးမရပါ (HTTP {e.code}): {err_body[:180]}")

    models = []
    for m in data.get("models") or []:
        name = (m.get("name") or "").replace("models/", "")
        methods = m.get("supportedGenerationMethods") or []
        if "generateContent" not in methods:
            continue
        low = name.lower()
        if not low.startswith("gemini"):
            continue
        if any(bad in low for bad in ("embedding", "aqa", "imagen", "veo", "tts", "audio", "image-generation")):
            continue
        models.append({
            "id": name,
            "display_name": m.get("displayName") or name,
            "_score": _score_gemini_model_for_proofreading(name),
        })

    models.sort(key=lambda x: x["_score"], reverse=True)
    out = []
    for idx, m in enumerate(models):
        is_best = idx == 0
        low = m["id"].lower()
        if is_best:
            note = "★ Best for Burmese & Pali Spell Check (Fast & Accurate)"
        elif "pro" in low:
            note = "Deepest Reasoning (Slower / Higher Quota)"
        elif "lite" in low:
            note = "Ultra-Fast / Lightweight"
        else:
            note = m["display_name"]
        out.append({
            "id": m["id"],
            "display_name": m["display_name"],
            "recommended": is_best,
            "note": note,
        })

    best_id = out[0]["id"] if out else _DEFAULT_GEMINI_MODEL
    return {"models": out, "best_model": best_id}
