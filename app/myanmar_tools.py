"""Myanmar Unicode normalization, Smart Check quality filter, and Auto Running-Head detector."""

from __future__ import annotations

from collections import Counter
import re
from typing import Dict, List, Tuple

# Illegal XML control characters
_XML_BAD_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

# Standalone page number patterns (Myanmar & Arabic numerals, optional brackets/dashes/label)
_PAGE_NUM_RE = re.compile(
    r"^\s*(?:စာမျက်နှာ\s*)?[\(\[\-–—။\.\s]*[၀-၉0-9]{1,4}[\)\]\-–—။\.\s]*$"
)

# Foreign garbage scripts that should rarely appear in Burmese/Pali Dhamma books
_GARBAGE_SCRIPT_RE = re.compile(
    r"[\u4e00-\u9fff\u3040-\u30ff\uac00-\ud7af\u0400-\u04ff\u0600-\u06ff]"
)


def normalize_myanmar_unicode(text: str) -> str:
    """Normalize common Myanmar Unicode coding-order inconsistencies (canonical order)."""
    if not text:
        return ""
    s = _XML_BAD_RE.sub("", text)
    # Remove duplicated zero-width spaces
    s = re.sub(r"\u200b{2,}", "\u200b", s)

    # 1. Reorder pre-base vowel ေ (\u1031) placed before medials ျ/ြ/ွ/ှ (\u103b-\u103e)
    s = re.sub(r"\u1031([\u103b\u103c\u103d\u103e]+)", lambda m: m.group(1) + "\u1031", s)

    # 2. Canonical medial ordering: ျ(\u103b) < ြ(\u103c) < ွ(\u103d) < ှ(\u103e)
    def _sort_medials(m: re.Match) -> str:
        chars = list(m.group(0))
        chars.sort()
        # Deduplicate identical adjacent medials
        out = []
        for ch in chars:
            if not out or out[-1] != ch:
                out.append(ch)
        return "".join(out)

    s = re.sub(r"[\u103b\u103c\u103d\u103e]{2,}", _sort_medials, s)

    # 3. Canonical vowel ordering: ိ(\u102d) before ု(\u102f) / ူ(\u1030)
    s = s.replace("\u102f\u102d", "\u102d\u102f")
    s = s.replace("\u1030\u102d", "\u102d\u1030")

    # 4. Canonical anusvara / dot-below / visarga ordering: ံ(\u1036) -> ့(\u1037) -> း(\u1038)
    s = s.replace("\u1037\u1036", "\u1036\u1037")
    s = s.replace("\u1038\u1037", "\u1037\u1038")
    s = s.replace("\u1038\u1036", "\u1036\u1038")
    # ့ (\u1037) before ု/ူ/ာ/ါ/ိ/ီ -> put ့ after vowels
    s = re.sub(r"\u1037([\u102b\u102c\u102d\u102e\u102f\u1030])", lambda m: m.group(1) + "\u1037", s)

    # 5. Tall aa + asat vs normal ordering cleanup: ်(\u103a) should follow ာ(\u102c)/ါ(\u102b) if reversed
    s = s.replace("\u103a\u102b", "\u102b\u103a")
    s = s.replace("\u103a\u102c", "\u102c\u103a")

    return s


def _has_repetition_loop(text: str) -> bool:
    """Detect VLM hallucination loops: 60+ char repeats, sentence repeats (incl. Myanmar ။ without space), and tail loops."""
    if not text or len(text) < 60:
        return False
    # 1. Repeated 12..80-char substrings occurring 4+ times back-to-back
    if re.search(r"(.{12,80}?)\1{3,}", text, flags=re.DOTALL):
        return True
    # 2. Long repeated substrings (60+ chars) occurring 2+ times back-to-back
    if len(text) >= 120 and re.search(r"(.{60,}?)\1+", text, flags=re.DOTALL):
        return True
    # 3. Repeated sentences split on Myanmar/CJK/Latin punctuation (even without trailing space)
    sentences = [s.strip() for s in re.split(r"[။၊.!?\n]+", text) if len(s.strip()) >= 15]
    if sentences:
        if Counter(sentences).most_common(1)[0][1] >= 3:
            return True
    # 4. Same non-empty line repeating 5+ times on a single page
    lines = [ln.strip() for ln in text.splitlines() if len(ln.strip()) >= 8]
    if lines and Counter(lines).most_common(1)[0][1] >= 5:
        return True
    return False


def check_page_quality(page: dict, median_chars: int = 200) -> Tuple[bool, List[str]]:
    """Evaluate an OCR'd page and return (needs_check, reasons)."""
    if page.get("mode") in ("skip", "picture"):
        return False, []
    status = page.get("status", "not_read")
    if status == "error":
        return True, ["OCR error"]
    if status != "done":
        return False, []

    reasons: List[str] = []
    blocks = page.get("blocks") or []
    active = [b for b in blocks if not b.get("excluded")]
    full_text = "\n".join((b.get("text") or "").strip() for b in active if (b.get("text") or "").strip())

    if not blocks:
        reasons.append("Empty OCR")
    elif median_chars >= 120 and len(full_text) < 12 and page.get("page_num", 1) > 3:
        reasons.append("Very short text")

    if _has_repetition_loop(full_text):
        reasons.append("Repetition loop detected")

    garbage_hits = _GARBAGE_SCRIPT_RE.findall(full_text)
    if len(garbage_hits) >= 4:
        reasons.append(f"Unexpected foreign script ({len(garbage_hits)} chars)")

    return bool(reasons), reasons


def scan_book_quality(book: dict) -> dict:
    """Re-run Smart Check Filter across all done pages in a book."""
    lengths = []
    for p in book.get("pages", []):
        if p.get("status") == "done" and p.get("mode") == "ocr":
            txt = " ".join((b.get("text") or "").strip() for b in p.get("blocks", []) if not b.get("excluded"))
            if len(txt) >= 20:
                lengths.append(len(txt))
    lengths.sort()
    median_chars = lengths[len(lengths) // 2] if lengths else 200

    flagged = 0
    for p in book.get("pages", []):
        needs, reasons = check_page_quality(p, median_chars=median_chars)
        p["needs_check"] = needs
        p["check_reasons"] = reasons
        if needs:
            flagged += 1
    return {"flagged": flagged, "median_chars": median_chars}


def is_page_number_block(text: str, bbox: List[int] | None = None) -> bool:
    """Return True if block text looks like a standalone page number in top/bottom band."""
    t = (text or "").strip()
    if not t or len(t) > 20:
        return False
    if not _PAGE_NUM_RE.match(t):
        return False
    if bbox and len(bbox) >= 4:
        y0, y1 = bbox[1], bbox[3]
        if y0 > 180 and y1 < 820:
            return False
    return True


def detect_running_heads(book: dict, min_pages: int = 3) -> List[dict]:
    """Detect repeating top/bottom running headers, footers, and standalone page numbers."""
    existing_excl = {p.strip().lower() for p in book.get("left_out_patterns", []) if p.strip()}
    text_pages: Dict[str, set] = {}
    text_sample: Dict[str, str] = {}
    text_pos: Dict[str, Counter] = {}
    page_num_pages: set = set()

    for p in book.get("pages", []):
        if p.get("status") != "done" or p.get("mode") == "skip":
            continue
        pnum = p.get("page_num", 0)
        for b in p.get("blocks", []):
            txt = (b.get("text") or "").strip()
            if not txt or len(txt) > 90:
                continue
            bbox = b.get("bbox") or [0, 0, 1000, 1000]
            y0, y1 = bbox[1], bbox[3]
            kind = b.get("kind", "")
            in_top = y0 < 160 or kind == "Page Header"
            in_bot = y1 > 840 or kind == "Page Footer"
            if not (in_top or in_bot):
                continue

            if is_page_number_block(txt, bbox):
                page_num_pages.add(pnum)
                continue

            norm = re.sub(r"\s+", " ", txt).strip().lower()
            text_pages.setdefault(norm, set()).add(pnum)
            text_sample.setdefault(norm, txt)
            text_pos.setdefault(norm, Counter())["Header" if in_top else "Footer"] += 1

    results: List[dict] = []
    if len(page_num_pages) >= min_pages:
        results.append(
            {
                "pattern": "__PAGE_NUMBERS__",
                "label": "Standalone Page Numbers (စာမျက်နှာနံပါတ်များ — e.g. (၉), ၁၂, ၄၅)",
                "count": len(page_num_pages),
                "position": "Header/Footer",
                "is_page_num": True,
                "already_excluded": False,
            }
        )

    for norm, pset in sorted(text_pages.items(), key=lambda kv: -len(kv[1])):
        if len(pset) < min_pages:
            continue
        pos = text_pos[norm].most_common(1)[0][0]
        results.append(
            {
                "pattern": text_sample[norm],
                "label": text_sample[norm],
                "count": len(pset),
                "position": pos,
                "is_page_num": False,
                "already_excluded": norm in existing_excl,
            }
        )
    return results

HEADING_KINDS = ("Chapter", "Heading", "Section")


def heading_pattern_signature(text: str) -> str:
    """Normalize numbers and whitespace so 'အခန်း ( ၃ )' and 'အခန်း ( ၁၂ )' share a signature."""
    t = re.sub(r"\s+", " ", (text or "")).strip()
    if not t:
        return ""
    # Replace Myanmar/Arabic digits with #
    sig = re.sub(r"[0-9၀-၉]+", "#", t)
    # If there is a separator like —, -, : after a short numbered prefix (e.g. 'အခန်း ( # ) — Title'),
    # keep the prefix pattern if prefix itself contains #
    m = re.match(r"^([^—\-:]{2,30}?#[^—\-:]{0,10})\s*[—\-:]", sig)
    if m:
        return m.group(1).strip()
    return sig


def get_book_contents(book: dict) -> List[dict]:
    """Return all active heading blocks across the book with pattern similarity counts."""
    entries: List[dict] = []
    sig_counts: Counter = Counter()
    for p in book.get("pages", []):
        if p.get("mode") == "skip":
            continue
        pnum = p.get("page_num", 0)
        for idx, b in enumerate(p.get("blocks") or []):
            if b.get("excluded"):
                continue
            kind = b.get("kind", "Paragraph")
            if kind not in HEADING_KINDS:
                continue
            txt = re.sub(r"\s+", " ", (b.get("text") or "")).strip()
            if not txt:
                continue
            sig = heading_pattern_signature(txt)
            sig_counts[sig] += 1
            entries.append({
                "page_num": pnum,
                "block_idx": idx,
                "kind": kind,
                "text": txt,
                "signature": sig,
            })
    for e in entries:
        e["similar_count"] = sig_counts[e["signature"]]
    return entries

_NUMERIC_ONLY_RE = re.compile(r"^[0-9၀-၉\s\-\(\)\[\]\.။,]+$")


def clean_false_headings(book: dict) -> int:
    """Convert numeric-only, very long (>110 chars), or punctuation-only headings back to Paragraph."""
    changed = 0
    for p in book.get("pages", []):
        for b in p.get("blocks") or []:
            if b.get("excluded"):
                continue
            if b.get("kind") in HEADING_KINDS:
                txt = re.sub(r"\s+", " ", (b.get("text") or "")).strip()
                if not txt or _NUMERIC_ONLY_RE.match(txt) or len(txt) > 110:
                    b["kind"] = "Paragraph"
                    changed += 1
    return changed


def auto_classify_headings_by_bbox(book: dict) -> dict:
    """Classify Chapter (h1) vs Heading (h2) vs Section (h3) using bbox height and alignment, and clean false headings."""
    cleaned = clean_false_headings(book)
    heights = []
    candidates = []
    for p in book.get("pages", []):
        if p.get("mode") == "skip":
            continue
        for b in p.get("blocks") or []:
            if b.get("excluded") or b.get("kind") not in HEADING_KINDS:
                continue
            bbox = b.get("bbox") or [0, 0, 1000, 1000]
            h = max(1, (bbox[3] - bbox[1]) if len(bbox) >= 4 else 30)
            txt = re.sub(r"\s+", " ", (b.get("text") or "")).strip()
            lines = max(1, len((b.get("text") or "").splitlines()))
            line_h = h / lines
            heights.append(line_h)
            candidates.append((b, line_h, txt))

    if not candidates:
        return {"cleaned": cleaned, "chapters": 0, "headings": 0, "sections": 0}

    sorted_h = sorted(heights)
    p75 = sorted_h[int(len(sorted_h) * 0.72)] if len(sorted_h) >= 4 else sorted_h[-1]
    p35 = sorted_h[int(len(sorted_h) * 0.35)] if len(sorted_h) >= 4 else sorted_h[0]

    ch_cnt = h_cnt = sec_cnt = 0
    for b, lh, txt in candidates:
        is_chapter_word = any(k in txt for k in ("အခန်း", "ပိုင်း", "ကဏ္ဍ", "နိဒါန်း", "မာတိကာ", "နိဂုံး"))
        if (lh >= p75 and b.get("align") == "center") or (is_chapter_word and lh >= p35):
            b["kind"] = "Chapter"
            ch_cnt += 1
        elif lh <= p35 and len(sorted_h) >= 4 and p75 > p35 * 1.15:
            b["kind"] = "Section"
            sec_cnt += 1
        else:
            b["kind"] = "Heading"
            h_cnt += 1

    return {"cleaned": cleaned, "chapters": ch_cnt, "headings": h_cnt, "sections": sec_cnt}


def global_find_replace(book: dict, find_text: str, replace_text: str, preview_only: bool = False) -> dict:
    """Find (and optionally replace) text across all active blocks in a book."""
    if not find_text:
        return {"matches": 0, "pages": 0, "samples": [], "replaced": 0}
    matches = 0
    pages_hit = set()
    samples = []
    replaced_blocks = 0
    for p in book.get("pages", []):
        pnum = p.get("page_num", 0)
        page_changed = False
        for b in p.get("blocks") or []:
            if b.get("excluded"):
                continue
            txt = b.get("text") or ""
            cnt = txt.count(find_text)
            if cnt > 0:
                matches += cnt
                pages_hit.add(pnum)
                if len(samples) < 8:
                    idx = txt.find(find_text)
                    lo = max(0, idx - 22)
                    hi = min(len(txt), idx + len(find_text) + 22)
                    samples.append({"page_num": pnum, "snippet": txt[lo:hi].replace("\n", " ")})
                if not preview_only:
                    b["text"] = txt.replace(find_text, replace_text)
                    if b.get("html") and "<table" not in b["html"].lower():
                        b["html"] = b["html"].replace(find_text, replace_text)
                    replaced_blocks += 1
                    page_changed = True
        if page_changed and not preview_only:
            p["edited"] = True
    return {
        "matches": matches,
        "pages": len(pages_hit),
        "samples": samples,
        "replaced": replaced_blocks,
    }
