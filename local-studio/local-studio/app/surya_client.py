"""Client for local llama-server.exe running pndaza/surya-ocr-burmese-8bit-GGUF."""

from __future__ import annotations

import base64
from dataclasses import asdict, dataclass
import html as html_lib
import io
import json
import re
from typing import List
import urllib.error
import urllib.request
from bs4 import BeautifulSoup
from PIL import Image

SURYA_PROMPT = (
    "OCR this image to HTML. Each block is a div with data-label and data-bbox "
    "(x0 y0 x1 y1, normalized 0-1000)."
)


@dataclass
class OCRBlock:
    index: int
    label: str
    kind: str  # Heading, Paragraph, Table, Page Header, Page Footer, Footnote
    bbox: List[int]  # [x0, y0, x1, y1] in 0..1000
    html: str
    text: str
    excluded: bool = False
    align: str = "left"  # left | center

    def to_dict(self) -> dict:
        return asdict(self)


def label_to_kind(label: str, inner_html: str = "") -> str:
    if "<table" in (inner_html or "").lower():
        return "Table"
    low = (label or "").strip().lower()
    if any(k in low for k in ("header", "title", "section")):
        if "page" in low:
            return "Page Header"
        return "Heading"
    if "footer" in low or "page-number" in low or "pagenumber" in low:
        return "Page Footer"
    if "table" in low:
        return "Table"
    if "footnote" in low:
        return "Footnote"
    return "Paragraph"


def detect_alignment(bbox: List[int], kind: str) -> str:
    if len(bbox) >= 4:
        x0, _, x1, _ = bbox[:4]
        width = x1 - x0
        center = (x0 + x1) / 2.0
        if width < 620 and abs(center - 500.0) < 95.0:
            return "center"
    return "center" if kind == "Heading" else "left"


def format_burmese_toc_html(text: str) -> str | None:
    """Convert flat Burmese Table-of-Contents text (e.g. စဉ် အကြောင်းအရာ စာမျက်နှာ ၅၅။ ... ၄၇၃) into a 3-column HTML table."""
    flat = re.sub(r"\s+", " ", text).strip()
    if not flat:
        return None
    # Match rows like: "၅၅။ သဒ္ဓါဆွမ်းအနုမောဒနာ ၄၇၃" or "1. Title 12"
    row_re = re.compile(
        r"([၀-၉0-9]+[။\.\)])\s*(.+?)\s+([၀-၉0-9]{1,4})(?=\s+[၀-၉0-9]+[။\.\)]|\s*$)"
    )
    matches = list(row_re.finditer(flat))
    if len(matches) < 2:
        return None

    prefix = flat[: matches[0].start()].strip()
    header_cols = None
    if "စဉ်" in prefix and "စာမျက်နှာ" in prefix:
        mid = prefix.replace("စဉ်", "").replace("စာမျက်နှာ", "").strip() or "အကြောင်းအရာ"
        header_cols = ("စဉ်", mid, "စာမျက်နှာ")

    rows_html = ["<table class=\"toc-table\">"]
    if header_cols:
        rows_html.append(
            f"<thead><tr><th style=\"width:56px;\">{html_lib.escape(header_cols[0])}</th>"
            f"<th>{html_lib.escape(header_cols[1])}</th>"
            f"<th style=\"width:84px;text-align:right;\">{html_lib.escape(header_cols[2])}</th></tr></thead>"
        )
    rows_html.append("<tbody>")
    for m in matches:
        num = html_lib.escape(m.group(1).strip())
        title = html_lib.escape(m.group(2).strip())
        page = html_lib.escape(m.group(3).strip())
        rows_html.append(
            f"<tr><td style=\"white-space:nowrap;vertical-align:top;\">{num}</td>"
            f"<td>{title}</td>"
            f"<td style=\"text-align:right;white-space:nowrap;vertical-align:top;\">{page}</td></tr>"
        )
    rows_html.append("</tbody></table>")
    return "".join(rows_html)


def _extract_clean_text(div) -> str:
    tbl = div.find("table")
    if tbl:
        lines = []
        for tr in tbl.find_all("tr"):
            cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
            if any(cells):
                lines.append("\t".join(cells))
        if lines:
            return "\n".join(lines)
    return div.get_text("\n", strip=True)


def parse_surya_html(raw_html: str) -> List[OCRBlock]:
    """Parse Surya high_accuracy_bbox HTML into structured OCRBlock objects."""
    cleaned = raw_html.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```[a-zA-Z]*\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)

    soup = BeautifulSoup(cleaned, "html.parser")
    divs = soup.find_all("div", attrs={"data-bbox": True})
    blocks: List[OCRBlock] = []

    for idx, div in enumerate(divs, start=1):
        label = str(div.get("data-label") or "Text")
        bbox_str = str(div.get("data-bbox") or "0 0 1000 1000")
        nums = [int(float(n)) for n in re.findall(r"-?\d+(?:\.\d+)?", bbox_str)]
        bbox = nums[:4] if len(nums) >= 4 else [0, 0, 1000, 1000]
        inner_html = div.decode_contents().strip()
        text = _extract_clean_text(div)
        kind = label_to_kind(label, inner_html)

        # Auto-format flat Burmese Table-of-Contents blocks into real 3-column HTML tables
        if "<table" not in inner_html.lower():
            toc_html = format_burmese_toc_html(text)
            if toc_html:
                inner_html = toc_html
                kind = "Table"
                text = _extract_clean_text(BeautifulSoup(toc_html, "html.parser"))

        align = detect_alignment(bbox, kind)
        auto_excl = kind in ("Page Header", "Page Footer")
        blocks.append(
            OCRBlock(
                index=idx,
                label=label,
                kind=kind,
                bbox=bbox,
                html=inner_html or text,
                text=text,
                excluded=auto_excl,
                align=align,
            )
        )

    if not blocks and cleaned:
        plain = soup.get_text("\n", strip=True) or cleaned
        blocks.append(
            OCRBlock(
                index=1,
                label="Text",
                kind="Paragraph",
                bbox=[40, 40, 960, 960],
                html=f"<p>{html_lib.escape(plain)}</p>",
                text=plain,
                excluded=False,
                align="left",
            )
        )
    return blocks


def encode_image_b64(image_path: str, max_side: int = 1600) -> tuple[str, str]:
    with Image.open(image_path) as im:
        rgb = im.convert("RGB")
        w, h = rgb.size
        if max(w, h) > max_side:
            scale = max_side / float(max(w, h))
            rgb = rgb.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.LANCZOS)
        buf = io.BytesIO()
        rgb.save(buf, format="JPEG", quality=92, optimize=True)
        return "image/jpeg", base64.b64encode(buf.getvalue()).decode("ascii")


def check_llama_server(base_url: str, api_key: str = "", timeout: float = 5.0) -> tuple[bool, str]:
    url = (base_url or "").strip().rstrip("/")
    if not url:
        return False, "No URL configured"
    headers = {"User-Agent": "SuryaRemoteStudio/1.0"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key.strip()}"
    try:
        req = urllib.request.Request(f"{url}/health", headers=headers, method="GET")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status == 200, f"HTTP {resp.status} OK"
    except Exception as exc:
        return False, str(exc)[:180]


def ocr_image_via_llama(
    image_path: str,
    base_url: str,
    api_key: str = "",
    max_side: int = 1600,
    max_tokens: int = 4096,
    timeout: int = 240,
) -> tuple[str, List[OCRBlock]]:
    mime, b64 = encode_image_b64(image_path, max_side=max_side)
    _LOOP_TAIL_RE = re.compile(r"(.{20,100}?)\1{3,}$", re.DOTALL)
    headers = {"Content-Type": "application/json", "User-Agent": "SuryaRemoteStudio/1.0"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key.strip()}"

    def _stream_once(temp: float) -> tuple[str, bool]:
        payload = {
            "model": "surya-ocr-burmese",
            "temperature": temp,
            "max_tokens": max_tokens,
            "stream": True,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}},
                        {"type": "text", "text": SURYA_PROMPT},
                    ],
                }
            ],
        }
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(
            f"{base_url.rstrip('/')}/v1/chat/completions",
            data=data,
            headers=headers,
            method="POST",
        )
        chunks = []
        total_len = 0
        next_chk = 250
        aborted_loop = False
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                for raw_line in resp:
                    line = raw_line.decode("utf-8", errors="replace").strip()
                    if not line.startswith("data:"):
                        continue
                    payload_str = line[5:].strip()
                    if payload_str == "[DONE]":
                        break
                    try:
                        evt = json.loads(payload_str)
                    except Exception:
                        continue
                    delta = ((evt.get("choices") or [{}])[0].get("delta") or {}).get("content") or ""
                    if delta:
                        chunks.append(delta)
                        total_len += len(delta)
                        if total_len >= next_chk:
                            next_chk = total_len + 180
                            tail = "".join(chunks)[-420:]
                            if _LOOP_TAIL_RE.search(tail):
                                aborted_loop = True
                                break
        except urllib.error.HTTPError as exc:
            err = exc.read().decode("utf-8", errors="replace")[:300]
            raise RuntimeError(f"llama-server HTTP {exc.code}: {err}") from exc
        out = "".join(chunks)
        if aborted_loop:
            out = _LOOP_TAIL_RE.sub(r"\1", out)
        return out, aborted_loop

    raw_html, was_loop = _stream_once(0.0)
    if was_loop and len(raw_html) < 200:
        raw_html, _ = _stream_once(0.15)
    blocks = parse_surya_html(raw_html)
    return raw_html, blocks
