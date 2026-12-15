"""Book project manager: PDF/image ingestion, thumbnails, background OCR queue with Pause/Resume, and global exclusions."""

from __future__ import annotations

import copy
import difflib
import io
import json
import os
from pathlib import Path
import re
import shutil
import threading
import time
from typing import Dict, List, Optional
import uuid
from PIL import Image

from .surya_client import OCRBlock, ocr_image_via_llama
from .spell_checker import add_to_global_dictionary, gemini_check_pages, get_kenlm_install_status, init_spell_checker, list_gemini_models, load_gemini_config, load_local_spell_config, save_gemini_config, save_local_spell_config, scan_book_spelling, start_kenlm_install
from .myanmar_tools import (
    check_page_quality,
    detect_running_heads,
    is_page_number_block,
    normalize_myanmar_unicode,
    auto_classify_headings_by_bbox,
    clean_false_headings,
    get_book_contents,
    global_find_replace,
    heading_pattern_signature,
    scan_book_quality,
)


BOOK_ID_RE = re.compile(r"^[A-Za-z0-9_-]{4,64}$")


def is_valid_book_id(book_id: str) -> bool:
    return bool(book_id and BOOK_ID_RE.match(book_id))


def get_app_data_dir() -> Path:
    import sys
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    d = base / "SuryaBurmeseOCR"
    d.mkdir(parents=True, exist_ok=True)
    return d

def get_workspace_dir() -> Path:
    d = get_app_data_dir() / "books"
    d.mkdir(parents=True, exist_ok=True)
    return d


class BookManager:
    """Manages book projects and sequential background OCR worker."""

    def __init__(self, root_dir: Optional[Path] = None) -> None:
        self.root_dir = Path(root_dir) if root_dir else (get_app_data_dir() / "books")
        self.root_dir.mkdir(parents=True, exist_ok=True)
        self.config_path = get_app_data_dir() / "remote_config.json"
        self._lock = threading.RLock()
        self._render_lock = threading.Lock()
        self._books: Dict[str, dict] = {}
        self._paused: Dict[str, bool] = {}
        self._workers: Dict[str, List[threading.Thread]] = {}
        self._concurrency: int = 1
        self._remote_workers: List[dict] = self._load_remote_config()
        self._load_existing()

    def _load_remote_config(self) -> List[dict]:
        if self.config_path.is_file():
            try:
                cfg = json.loads(self.config_path.read_text(encoding="utf-8"))
                self._concurrency = max(1, min(4, int(cfg.get("concurrency") or 1)))
                workers = cfg.get("workers") or []
                return [w for w in workers if isinstance(w, dict) and w.get("url")]
            except Exception:
                pass
        return []

    def get_remote_workers(self) -> List[dict]:
        with self._lock:
            return copy.deepcopy(self._remote_workers)

    def get_remote_workers_masked(self) -> List[dict]:
        with self._lock:
            out = []
            for w in self._remote_workers:
                k = (w.get("api_key") or "").strip()
                if len(k) > 10:
                    masked = k[:4] + "..." + k[-4:]
                elif k:
                    masked = "***"
                else:
                    masked = ""
                out.append({"url": w["url"], "api_key": masked, "has_key": bool(k)})
            return out

    def get_concurrency(self) -> int:
        with self._lock:
            return self._concurrency

    def set_remote_workers(self, workers: List[dict], concurrency: int | None = None) -> List[dict]:
        with self._lock:
            existing_by_url = {w["url"]: w.get("api_key", "") for w in self._remote_workers}
        cleaned = []
        for w in workers:
            url = (w.get("url") or "").strip().rstrip("/")
            key = (w.get("api_key") or "").strip()
            if key == "***" or ("..." in key and len(key) <= 15):
                key = existing_by_url.get(url, "")
            if url:
                cleaned.append({"url": url, "api_key": key})
        with self._lock:
            self._remote_workers = cleaned
            if concurrency is not None:
                self._concurrency = max(1, min(4, int(concurrency)))
            self.config_path.write_text(
                json.dumps({"workers": cleaned, "concurrency": self._concurrency}, indent=2, ensure_ascii=False), encoding="utf-8"
            )
            return copy.deepcopy(self._remote_workers)

    def _load_existing(self) -> None:
        for bdir in self.root_dir.iterdir():
            if not bdir.is_dir() or not is_valid_book_id(bdir.name):
                continue
            proj = bdir / "project.json"
            bak = bdir / "project.json.bak"
            data = None
            for candidate in (proj, bak):
                if candidate.is_file():
                    try:
                        data = json.loads(candidate.read_text(encoding="utf-8"))
                        if candidate == bak and data:
                            proj.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
                        break
                    except Exception:
                        data = None
            if not isinstance(data, dict) or not data.get("id"):
                continue
            for p in data.get("pages", []):
                if p.get("status") == "reading":
                    p["status"] = "not_read"
            self._books[data["id"]] = data
            self._paused[data["id"]] = True

    def book_dir(self, book_id: str) -> Path:
        if not is_valid_book_id(book_id):
            raise ValueError(f"Invalid book_id: {book_id}")
        return self.root_dir / book_id

    def _save(self, book_id: str) -> None:
        book = self._books.get(book_id)
        if not book:
            return
        d = self.book_dir(book_id)
        d.mkdir(parents=True, exist_ok=True)
        target = d / "project.json"
        tmp = d / "project.json.tmp"
        bak = d / "project.json.bak"
        payload = json.dumps(book, indent=2, ensure_ascii=False)
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(payload)
            f.flush()
            os.fsync(f.fileno())
        if target.is_file():
            try:
                shutil.copy2(target, bak)
            except Exception:
                pass
        os.replace(tmp, target)

    def list_books(self) -> List[dict]:
        with self._lock:
            out = []
            for b in self._books.values():
                pages = b.get("pages", [])
                done = sum(1 for p in pages if p.get("status") == "done")
                out.append(
                    {
                        "id": b["id"],
                        "title": b["title"],
                        "page_count": len(pages),
                        "done_count": done,
                        "created_at": b.get("created_at", 0),
                    }
                )
            return sorted(out, key=lambda x: -x["created_at"])

    def get_book(self, book_id: str) -> Optional[dict]:
        with self._lock:
            b = self._books.get(book_id)
            if not b:
                return None
            snap = copy.deepcopy(b)
            snap["paused"] = self._paused.get(book_id, True)
            return snap

    def create_from_upload(self, filename: str, raw_bytes: bytes) -> dict:
        book_id = uuid.uuid4().hex[:10]
        title = Path(filename).stem
        bdir = self.book_dir(book_id)
        pages_dir = bdir / "pages"
        thumbs_dir = bdir / "thumbs"
        pages_dir.mkdir(parents=True, exist_ok=True)
        thumbs_dir.mkdir(parents=True, exist_ok=True)

        ext = Path(filename).suffix.lower()
        pages: List[dict] = []

        need_bg_render = False
        if ext == ".pdf":
            pdf_path = bdir / "source.pdf"
            pdf_path.write_bytes(raw_bytes)
            import pypdfium2 as pdfium
            from concurrent.futures import ThreadPoolExecutor

            def _save_page_and_thumb(pil_im, p_out: Path, t_out: Path) -> None:
                rgb = pil_im.convert("RGB")
                rgb.save(p_out, format="JPEG", quality=92)
                th = rgb.copy()
                th.thumbnail((140, 200))
                th.save(t_out, format="JPEG", quality=80)

            pdf = pdfium.PdfDocument(str(pdf_path))
            total_pages = len(pdf)
            eager_count = min(total_pages, 8)
            need_bg_render = total_pages > eager_count

            with ThreadPoolExecutor(max_workers=4) as pool:
                eager_futs = []
                for i in range(total_pages):
                    img_name = f"page_{i + 1:04d}.jpg"
                    page = pdf[i]
                    if i < eager_count:
                        bitmap = page.render(scale=2.0)
                        pil_img = bitmap.to_pil()
                        eager_futs.append(
                            pool.submit(_save_page_and_thumb, pil_img, pages_dir / img_name, thumbs_dir / img_name)
                        )
                    try:
                        textpage = page.get_textpage()
                        pdf_text = textpage.get_text_range().strip()
                    except Exception:
                        pdf_text = ""

                    pages.append(
                        {
                            "page_num": i + 1,
                            "pdf_page_idx": i,
                            "image_file": img_name,
                            "status": "not_read",  # not_read | reading | done | error
                            "mode": "ocr",  # ocr | text_layer | picture | skip
                            "edited": False,
                            "needs_check": False,
                            "pdf_text": pdf_text,
                            "raw_html": "",
                            "blocks": [],
                            "original_blocks": [],
                            "retry_count": 0,
                            "error": "",
                        }
                    )
                for fut in eager_futs:
                    fut.result()
            pdf.close()
        else:
            img_name = "page_0001.png"
            im = Image.open(io.BytesIO(raw_bytes)).convert("RGB")
            im.save(pages_dir / img_name, format="PNG")
            thumb = im.copy()
            thumb.thumbnail((140, 200))
            thumb.save(thumbs_dir / img_name, format="PNG")
            pages.append(
                {
                    "page_num": 1,
                    "pdf_page_idx": None,
                    "image_file": img_name,
                    "status": "not_read",
                    "mode": "ocr",
                    "edited": False,
                    "needs_check": False,
                    "pdf_text": "",
                    "raw_html": "",
                    "blocks": [],
                    "original_blocks": [],
                    "retry_count": 0,
                    "error": "",
                }
            )

        book = {
            "id": book_id,
            "title": title,
            "created_at": time.time(),
            "avg_sec_per_page": 6.5,
            "left_out_patterns": [],
            "pages": pages,
        }
        with self._lock:
            self._books[book_id] = book
            self._paused[book_id] = False
            self._save(book_id)
        if need_bg_render:
            threading.Thread(
                target=self._render_remaining_pdf_pages,
                args=(book_id, 8),
                daemon=True,
            ).start()
        self.start_worker(book_id)
        return self.get_book(book_id)

    def _render_remaining_pdf_pages(self, book_id: str, start_idx: int) -> None:
        import pypdfium2 as pdfium
        from concurrent.futures import ThreadPoolExecutor

        bdir = self.book_dir(book_id)
        pdf_path = bdir / "source.pdf"
        if not pdf_path.is_file():
            return
        pages_dir = bdir / "pages"
        thumbs_dir = bdir / "thumbs"

        def _save_pt(pil_im, p_out: Path, t_out: Path) -> None:
            rgb = pil_im.convert("RGB")
            if not p_out.is_file():
                rgb.save(p_out, format="JPEG", quality=92)
            if not t_out.is_file():
                th = rgb.copy()
                th.thumbnail((140, 200))
                th.save(t_out, format="JPEG", quality=80)

        try:
            pdf_doc = pdfium.PdfDocument(str(pdf_path))
            try:
                total = len(pdf_doc)
                with ThreadPoolExecutor(max_workers=4) as pool:
                    futs = []
                    for i in range(start_idx, total):
                        with self._lock:
                            if book_id not in self._books:
                                return
                            pages_list = self._books[book_id].get("pages", [])
                            fname = None
                            for idx_p, pg in enumerate(pages_list):
                                p_idx = pg.get("pdf_page_idx", idx_p)
                                if p_idx == i:
                                    fname = pg.get("image_file")
                                    break
                            if not fname:
                                continue
                        p_out = pages_dir / fname
                        t_out = thumbs_dir / fname
                        if p_out.is_file() and t_out.is_file():
                            continue
                        with self._render_lock:
                            if p_out.is_file() and t_out.is_file():
                                continue
                            pil_im = pdf_doc[i].render(scale=2.0).to_pil()
                        futs.append(pool.submit(_save_pt, pil_im, p_out, t_out))
                        if len(futs) >= 12:
                            for f in futs:
                                f.result()
                            futs.clear()
                    for f in futs:
                        f.result()
            finally:
                pdf_doc.close()
        except Exception:
            pass

    def ensure_page_rendered(self, book_id: str, page_num: int, thumb: bool = False) -> Optional[Path]:
        with self._lock:
            book = self._books.get(book_id)
            if not book or not (1 <= page_num <= len(book.get("pages", []))):
                return None
            pg = book["pages"][page_num - 1]
            fname = pg.get("image_file") or ""
            pdf_idx = pg["pdf_page_idx"] if "pdf_page_idx" in pg else (page_num - 1)
        if not fname:
            return None
        bdir = self.book_dir(book_id)
        p_out = bdir / "pages" / fname
        t_out = bdir / "thumbs" / fname
        target = t_out if thumb else p_out
        if target.is_file():
            return target
        pdf_path = bdir / "source.pdf"
        if pdf_idx is None or not pdf_path.is_file():
            return None
        import pypdfium2 as pdfium
        with self._render_lock:
            if target.is_file():
                return target
            pdf = pdfium.PdfDocument(str(pdf_path))
            try:
                if pdf_idx < 0 or pdf_idx >= len(pdf):
                    return None
                pil_im = pdf[pdf_idx].render(scale=2.0).to_pil()
            finally:
                pdf.close()
            rgb = pil_im.convert("RGB")
            fmt = "PNG" if p_out.suffix.lower() == ".png" else "JPEG"
            if not p_out.is_file():
                if fmt == "PNG":
                    rgb.save(p_out, format="PNG", compress_level=1)
                else:
                    rgb.save(p_out, format="JPEG", quality=92)
            if not t_out.is_file():
                th = rgb.copy()
                th.thumbnail((140, 200))
                if fmt == "PNG":
                    th.save(t_out, format="PNG", compress_level=1)
                else:
                    th.save(t_out, format="JPEG", quality=80)
        return target if target.is_file() else None

    def start_worker(self, book_id: str) -> None:
        with self._lock:
            workers = list(self._remote_workers)
            if not workers:
                return
            book = self._books.get(book_id)
            if book:
                for p in book["pages"]:
                    if p.get("status") == "error" and p.get("mode") == "ocr":
                        p["status"] = "not_read"
                        p["error"] = ""
            self._paused[book_id] = False
            alive = [t for t in self._workers.get(book_id, []) if t.is_alive()]
            if alive:
                self._workers[book_id] = alive
                return
            threads = []
            conc = max(1, min(4, self._concurrency))
            for idx, w in enumerate(workers):
                for c_idx in range(conc):
                    t = threading.Thread(
                        target=self._run_book_ocr,
                        args=(book_id, w["url"], w.get("api_key", ""), idx * conc + c_idx),
                        daemon=True,
                    )
                    t.start()
                    threads.append(t)
            self._workers[book_id] = threads

    def pause_worker(self, book_id: str) -> None:
        with self._lock:
            self._paused[book_id] = True

    def _apply_global_exclusions(self, book: dict, blocks: List[dict]) -> None:
        patterns = [p.strip().lower() for p in book.get("left_out_patterns", []) if p.strip()]
        if not patterns:
            return
        for b in blocks:
            txt = (b.get("text") or "").strip().lower()
            if any(pat in txt or txt == pat for pat in patterns):
                b["excluded"] = True

    def _run_book_ocr(self, book_id: str, worker_url: str, api_key: str = "", worker_idx: int = 0) -> None:
        while True:
            with self._lock:
                if self._paused.get(book_id, True):
                    return
                book = self._books.get(book_id)
                if not book:
                    return
                next_page = next(
                    (p for p in book["pages"] if p["status"] == "not_read" and p["mode"] == "ocr"),
                    None,
                )
                if not next_page:
                    # Only mark paused when no other pages are currently reading
                    if not any(p["status"] == "reading" for p in book["pages"]):
                        self._paused[book_id] = True
                    return
                target_img_file = next_page["image_file"]
                page_num = next_page["page_num"]
                img_path = str(self.book_dir(book_id) / "pages" / target_img_file)
                max_side = 1600 if next_page.get("retry_count", 0) % 2 == 0 else 1150
                next_page["status"] = "reading"
                next_page["error"] = ""

            t0 = time.time()
            last_exc = None
            ocr_result = None
            for attempt, delay in enumerate((0, 2, 5, 10)):
                if delay:
                    time.sleep(delay)
                    with self._lock:
                        if self._paused.get(book_id, True):
                            pages_cur = self._books.get(book_id, {}).get("pages", [])
                            page = next((p for p in pages_cur if p.get("image_file") == target_img_file), None)
                            if page and page.get("status") == "reading":
                                page["status"] = "not_read"
                            return
                with self._lock:
                    pages_cur = self._books.get(book_id, {}).get("pages", [])
                    cur_p = next((p for p in pages_cur if p.get("image_file") == target_img_file), None)
                    cur_pnum = cur_p["page_num"] if cur_p else None
                if cur_pnum is None:
                    break
                self.ensure_page_rendered(book_id, cur_pnum, thumb=False)
                try:
                    ocr_result = ocr_image_via_llama(
                        img_path, base_url=worker_url, api_key=api_key, max_side=max_side
                    )
                    break
                except Exception as exc:
                    last_exc = exc
                    msg_low = str(exc).lower()
                    transient = any(
                        tok in msg_low
                        for tok in ("429", "500", "502", "503", "504", "timeout", "timed out", "connection", "reset", "remote", "eof")
                    )
                    if not transient or attempt == 3:
                        break

            if ocr_result is not None:
                raw_html, blocks_obj = ocr_result
                elapsed = time.time() - t0
                blocks = [b.to_dict() for b in blocks_obj]
                for b in blocks:
                    b["text"] = normalize_myanmar_unicode(b.get("text", ""))
                    b["html"] = normalize_myanmar_unicode(b.get("html", ""))
                with self._lock:
                    book = self._books.get(book_id)
                    if not book:
                        return
                    page = next((p for p in book["pages"] if p.get("image_file") == target_img_file), None)
                    if not page:
                        continue
                    self._apply_global_exclusions(book, blocks)
                    page["raw_html"] = raw_html
                    page["blocks"] = blocks
                    page["original_blocks"] = copy.deepcopy(blocks)
                    page["status"] = "done"
                    needs, reasons = check_page_quality(page)
                    page["needs_check"] = needs
                    page["check_reasons"] = reasons
                    book["avg_sec_per_page"] = round(
                        0.7 * book.get("avg_sec_per_page", 6.5) + 0.3 * elapsed, 2
                    )
                    self._save(book_id)
            else:
                with self._lock:
                    book = self._books.get(book_id)
                    if not book:
                        return
                    page = next((p for p in book["pages"] if p.get("image_file") == target_img_file), None)
                    if not page:
                        continue
                    me = threading.current_thread()
                    other_alive = sum(
                        1 for t in self._workers.get(book_id, [])
                        if t is not me and t.is_alive()
                    )
                    retries = int(page.get("retry_count") or 0)
                    if other_alive > 0 and retries < 2:
                        page["status"] = "not_read"
                        page["retry_count"] = retries + 1
                        page["error"] = f"Worker quarantined after retry: {last_exc}"
                    else:
                        page["status"] = "error"
                        page["needs_check"] = True
                        page["error"] = str(last_exc)
                        if other_alive == 0:
                            self._paused[book_id] = True
                    self._save(book_id)
                return

    def read_page_again(self, book_id: str, page_num: int) -> Optional[dict]:
        with self._lock:
            book = self._books.get(book_id)
            if not book or not (1 <= page_num <= len(book["pages"])):
                return None
            page = book["pages"][page_num - 1]
            page["mode"] = "ocr"
            page["status"] = "not_read"
            page["retry_count"] = page.get("retry_count", 0) + 1
            page["error"] = ""
            page["verified"] = False
            page["ai_checked"] = False
            page["ai_suggestions"] = []
            page["ai_engine"] = ""
            self._save(book_id)
        self.start_worker(book_id)
        return self.get_book(book_id)

    def update_page(self, book_id: str, page_num: int, patch: dict) -> Optional[dict]:
        with self._lock:
            book = self._books.get(book_id)
            if not book or not (1 <= page_num <= len(book["pages"])):
                return None
            page = book["pages"][page_num - 1]

            if "mode" in patch:
                mode = patch["mode"]
                page["mode"] = mode
                if mode == "text_layer":
                    txt = page.get("pdf_text", "")
                    blk = OCRBlock(
                        index=1,
                        label="Text",
                        kind="Paragraph",
                        bbox=[40, 40, 960, 960],
                        html=f"<p>{txt}</p>",
                        text=txt,
                        excluded=False,
                    ).to_dict()
                    page["blocks"] = [blk] if txt else []
                    page["status"] = "done"
                elif mode in ("picture", "skip"):
                    page["status"] = "done"
            if "blocks" in patch:
                page["blocks"] = patch["blocks"]
                page["edited"] = True
            if "verified" in patch:
                page["verified"] = bool(patch["verified"])
                if page["verified"]:
                    page["needs_check"] = False
                    page["ai_suggestions"] = []
                    sess = book.get("spellcheck_session")
                    if sess and isinstance(sess.get("suggestions"), list):
                        sess["suggestions"] = [s for s in sess["suggestions"] if s.get("page_num") != page_num]
            if patch.get("undo"):
                if page.get("original_blocks"):
                    page["blocks"] = copy.deepcopy(page["original_blocks"])
                    page["edited"] = False
                    page["verified"] = False
                    page["ai_checked"] = False
                    page["ai_suggestions"] = []
                    page["ai_engine"] = ""
            self._save(book_id)
        return self.get_book(book_id)

    def set_last_page(self, book_id: str, page_num: int) -> Optional[dict]:
        with self._lock:
            book = self._books.get(book_id)
            if not book:
                return None
            p = max(1, min(len(book.get("pages", [])) or 1, int(page_num)))
            if book.get("last_page") != p:
                book["last_page"] = p
                self._save(book_id)
            return {"ok": True, "last_page": p}

    def _remap_book_page_refs(self, book: dict, mapping: Dict[int, int]) -> None:
        total = len(book.get("pages", [])) or 1
        for p in book.get("pages", []):
            new_pn = p.get("page_num")
            if isinstance(p.get("ai_suggestions"), list):
                for s in p["ai_suggestions"]:
                    s["page_num"] = new_pn
            if p.get("duplicate_of") is not None:
                mapped_dup = mapping.get(p["duplicate_of"])
                if mapped_dup is not None:
                    p["duplicate_of"] = mapped_dup
                else:
                    p.pop("duplicate_of", None)

        sess = book.get("spellcheck_session")
        if sess:
            if isinstance(sess.get("suggestions"), list):
                new_sugs = []
                for s in sess["suggestions"]:
                    npn = mapping.get(s.get("page_num"))
                    if npn is not None:
                        s["page_num"] = npn
                        new_sugs.append(s)
                sess["suggestions"] = new_sugs
            if isinstance(sess.get("checked_pages"), list):
                sess["checked_pages"] = sorted(
                    {mapping[pn] for pn in sess["checked_pages"] if pn in mapping}
                )
            if sess.get("last_page") is not None:
                lp = mapping.get(sess["last_page"])
                sess["last_page"] = lp if lp is not None else max(1, min(total, int(sess["last_page"])))

        if isinstance(book.get("ignored_spell_spots"), list):
            new_spots = []
            for spot in book["ignored_spell_spots"]:
                parts = str(spot).split(":", 2)
                if len(parts) == 3 and parts[0].isdigit():
                    npn = mapping.get(int(parts[0]))
                    if npn is not None:
                        new_spots.append(f"{npn}:{parts[1]}:{parts[2]}")
                else:
                    new_spots.append(spot)
            book["ignored_spell_spots"] = new_spots

        if book.get("page_num_start_page"):
            old_sp = int(book["page_num_start_page"])
            if old_sp in mapping:
                book["page_num_start_page"] = mapping[old_sp]
            else:
                book["page_num_start_page"] = max(1, min(total, old_sp))

        if book.get("last_page"):
            old_lp = int(book["last_page"])
            book["last_page"] = mapping.get(old_lp, max(1, min(total, old_lp)))

    def delete_page(self, book_id: str, page_num: int) -> Optional[dict]:
        with self._lock:
            book = self._books.get(book_id)
            if not book:
                return None
            pages = book.get("pages", [])
            if not (1 <= page_num <= len(pages)):
                return None
            if len(pages) <= 1:
                raise ValueError("Cannot delete the only remaining page in the book")
            old_nums = [p["page_num"] for p in pages]
            pages.pop(page_num - 1)
            old_nums.pop(page_num - 1)
            mapping: Dict[int, int] = {}
            for new_idx, (old_pn, p) in enumerate(zip(old_nums, pages), 1):
                p["page_num"] = new_idx
                mapping[old_pn] = new_idx
            self._remap_book_page_refs(book, mapping)
            self._save(book_id)
        return self.get_book(book_id)

    def insert_pages(
        self,
        book_id: str,
        anchor_page_num: int,
        position: str = "after",
        kind: str = "file",
        filename: str = "",
        raw_bytes: bytes = b"",
    ) -> Optional[dict]:
        bdir = self.book_dir(book_id)
        pages_dir = bdir / "pages"
        thumbs_dir = bdir / "thumbs"
        pages_dir.mkdir(parents=True, exist_ok=True)
        thumbs_dir.mkdir(parents=True, exist_ok=True)

        new_pages: List[dict] = []
        uid = uuid.uuid4().hex[:8]
        if kind == "blank":
            fname = f"ins_{uid}_0001.jpg"
            im = Image.new("RGB", (600, 850), (255, 255, 255))
            im.save(pages_dir / fname, format="JPEG", quality=85)
            th = im.copy()
            th.thumbnail((140, 200))
            th.save(thumbs_dir / fname, format="JPEG", quality=80)
            blk = OCRBlock(
                index=1,
                label="Text",
                kind="Paragraph",
                bbox=[40, 40, 960, 960],
                html="<p></p>",
                text="",
                excluded=False,
            ).to_dict()
            new_pages.append(
                {
                    "page_num": 0,
                    "pdf_page_idx": None,
                    "image_file": fname,
                    "status": "done",
                    "mode": "text_layer",
                    "edited": True,
                    "needs_check": False,
                    "pdf_text": "",
                    "raw_html": "<p></p>",
                    "blocks": [blk],
                    "original_blocks": [],
                    "retry_count": 0,
                    "error": "",
                }
            )
        else:
            if not raw_bytes:
                raise ValueError("Empty file upload")
            ext = Path(filename or "page.png").suffix.lower()
            if ext == ".pdf":
                import pypdfium2 as pdfium
                tmp_pdf = bdir / f"_ins_{uid}.pdf"
                tmp_pdf.write_bytes(raw_bytes)
                try:
                    pdf = pdfium.PdfDocument(str(tmp_pdf))
                    try:
                        for i in range(len(pdf)):
                            fname = f"ins_{uid}_{i + 1:04d}.jpg"
                            pg = pdf[i]
                            pil_im = pg.render(scale=2.0).to_pil().convert("RGB")
                            pil_im.save(pages_dir / fname, format="JPEG", quality=92)
                            th = pil_im.copy()
                            th.thumbnail((140, 200))
                            th.save(thumbs_dir / fname, format="JPEG", quality=80)
                            try:
                                pdf_txt = pg.get_textpage().get_text_range().strip()
                            except Exception:
                                pdf_txt = ""
                            new_pages.append(
                                {
                                    "page_num": 0,
                                    "pdf_page_idx": None,
                                    "image_file": fname,
                                    "status": "not_read",
                                    "mode": "ocr",
                                    "edited": False,
                                    "needs_check": False,
                                    "pdf_text": pdf_txt,
                                    "raw_html": "",
                                    "blocks": [],
                                    "original_blocks": [],
                                    "retry_count": 0,
                                    "error": "",
                                }
                            )
                    finally:
                        pdf.close()
                finally:
                    tmp_pdf.unlink(missing_ok=True)
            else:
                fname = f"ins_{uid}_0001.jpg"
                im = Image.open(io.BytesIO(raw_bytes)).convert("RGB")
                im.save(pages_dir / fname, format="JPEG", quality=92)
                th = im.copy()
                th.thumbnail((140, 200))
                th.save(thumbs_dir / fname, format="JPEG", quality=80)
                new_pages.append(
                    {
                        "page_num": 0,
                        "pdf_page_idx": None,
                        "image_file": fname,
                        "status": "not_read",
                        "mode": "ocr",
                        "edited": False,
                        "needs_check": False,
                        "pdf_text": "",
                        "raw_html": "",
                        "blocks": [],
                        "original_blocks": [],
                        "retry_count": 0,
                        "error": "",
                    }
                )

        if not new_pages:
            raise ValueError("No pages found in uploaded file")

        with self._lock:
            book = self._books.get(book_id)
            if not book:
                return None
            pages = book.get("pages", [])
            anchor = max(1, min(len(pages) or 1, int(anchor_page_num)))
            insert_idx = (anchor - 1) if position == "before" else anchor
            old_nums = [p["page_num"] for p in pages]
            marker_old = old_nums + []
            updated_pages = pages[:insert_idx] + new_pages + pages[insert_idx:]
            updated_old_nums = marker_old[:insert_idx] + ([None] * len(new_pages)) + marker_old[insert_idx:]
            mapping: Dict[int, int] = {}
            for new_idx, (old_pn, p) in enumerate(zip(updated_old_nums, updated_pages), 1):
                p["page_num"] = new_idx
                if old_pn is not None:
                    mapping[old_pn] = new_idx
            book["pages"] = updated_pages
            self._remap_book_page_refs(book, mapping)
            self._save(book_id)
            should_wake = (kind != "blank") and (not self._paused.get(book_id, True))

        if should_wake:
            self.start_worker(book_id)

        return {
            "ok": True,
            "inserted_count": len(new_pages),
            "first_page_num": insert_idx + 1,
            "book": self.get_book(book_id),
        }

    def detect_duplicate_pages(self, book_id: str) -> Optional[dict]:
        with self._lock:
            book = self._books.get(book_id)
            if not book:
                return None
            pages = book.get("pages", [])
            bdir = self.book_dir(book_id)
            thumbs_dir = bdir / "thumbs"

            # Clear previous duplicate flags first so re-running cleans stale results
            for p in pages:
                p.pop("duplicate_of", None)
                reasons = p.get("check_reasons") or []
                cleaned = [r for r in reasons if not str(r).startswith("Possible duplicate of")]
                if len(cleaned) != len(reasons):
                    p["check_reasons"] = cleaned
                    if not cleaned and p.get("status") == "done":
                        p["needs_check"] = False

            def _page_text_norm(p: dict) -> str:
                if p.get("status") != "done" or p.get("mode") == "skip":
                    return ""
                parts = [
                    (b.get("text") or "")
                    for b in (p.get("blocks") or [])
                    if not b.get("excluded")
                ]
                return re.sub(r"[\s\u200b-\u200d\ufeff]+", "", " ".join(parts))

            def _thumb_vec(p: dict):
                fn = p.get("image_file") or ""
                if not fn:
                    return None
                tp = thumbs_dir / fn
                if not tp.is_file():
                    return None
                try:
                    with Image.open(tp) as im:
                        w, h = im.size
                        # Crop inner content area to ignore white margins
                        box = (int(w * 0.12), int(h * 0.10), int(w * 0.88), int(h * 0.90))
                        g = im.crop(box).convert("L").resize((48, 48))
                        return list(g.getdata())
                except Exception:
                    return None

            def _pearson(v1, v2) -> float:
                n = len(v1)
                m1 = sum(v1) / n
                m2 = sum(v2) / n
                num = sum((a - m1) * (b - m2) for a, b in zip(v1, v2))
                d1 = sum((a - m1) ** 2 for a in v1) ** 0.5
                d2 = sum((b - m2) ** 2 for b in v2) ** 0.5
                if d1 < 1e-6 or d2 < 1e-6:
                    return 0.0
                return num / (d1 * d2)

            duplicates = []
            prev_txt = _page_text_norm(pages[0]) if pages else ""
            prev_vec = _thumb_vec(pages[0]) if pages else None

            for i in range(1, len(pages)):
                cur = pages[i]
                prev = pages[i - 1]
                cur_txt = _page_text_norm(cur)
                cur_vec = _thumb_vec(cur)
                matched_reason = None
                score = 0.0

                both_have_text = (
                    prev.get("status") == "done"
                    and cur.get("status") == "done"
                    and len(prev_txt) >= 30
                    and len(cur_txt) >= 30
                )

                if both_have_text:
                    ratio = difflib.SequenceMatcher(None, prev_txt[:800], cur_txt[:800]).ratio()
                    if ratio >= 0.85:
                        matched_reason = "text"
                        score = round(ratio, 3)
                elif cur.get("mode") != "skip" and prev.get("mode") != "skip":
                    # Visual fallback ONLY when OCR text is not yet available on both pages
                    if prev_vec is not None and cur_vec is not None:
                        corr = _pearson(prev_vec, cur_vec)
                        mad = sum(abs(a - b) for a, b in zip(prev_vec, cur_vec)) / (255.0 * len(prev_vec))
                        if corr >= 0.94 and mad <= 0.025:
                            matched_reason = "visual"
                            score = round(corr, 3)

                if matched_reason and cur.get("mode") != "skip":
                    cur["needs_check"] = True
                    cur["duplicate_of"] = prev["page_num"]
                    reasons = cur.setdefault("check_reasons", [])
                    msg = f"Possible duplicate of p.{prev['page_num']}"
                    if not any(str(r).startswith("Possible duplicate of") for r in reasons):
                        reasons.append(msg)
                    duplicates.append(
                        {
                            "page_num": cur["page_num"],
                            "duplicate_of": prev["page_num"],
                            "reason": matched_reason,
                            "score": score,
                        }
                    )

                prev_txt = cur_txt
                prev_vec = cur_vec

            self._save(book_id)
        return {"ok": True, "count": len(duplicates), "duplicates": duplicates, "book": self.get_book(book_id)}

    def add_global_exclusion(self, book_id: str, pattern: str) -> Optional[dict]:
        pat = pattern.strip()
        if not pat:
            return self.get_book(book_id)
        with self._lock:
            book = self._books.get(book_id)
            if not book:
                return None
            if pat not in book["left_out_patterns"]:
                book["left_out_patterns"].append(pat)
            for p in book["pages"]:
                self._apply_global_exclusions(book, p.get("blocks", []))
            self._save(book_id)
        return self.get_book(book_id)

    def remove_global_exclusion(self, book_id: str, pattern: str) -> Optional[dict]:
        with self._lock:
            book = self._books.get(book_id)
            if not book:
                return None
            book["left_out_patterns"] = [p for p in book["left_out_patterns"] if p != pattern]
            self._save(book_id)
        return self.get_book(book_id)

    def delete_book(self, book_id: str) -> None:
        with self._lock:
            self._paused[book_id] = True
            self._books.pop(book_id, None)
        shutil.rmtree(self.book_dir(book_id), ignore_errors=True)

    def update_book_metadata(
        self,
        book_id: str,
        title: Optional[str] = None,
        author: Optional[str] = None,
        cover_page: Optional[int] = None,
        header_mode: Optional[str] = None,
        header_text: Optional[str] = None,
        footer_text: Optional[str] = None,
        page_num_pos: Optional[str] = None,
        page_num_fmt: Optional[str] = None,
        skip_scanned_hf: Optional[bool] = None,
        page_num_start_mode: Optional[str] = None,
        page_num_start_page: Optional[int] = None,
        page_num_start_num: Optional[int] = None,
        preserve_page_breaks: Optional[bool] = None,
    ) -> Optional[dict]:
        with self._lock:
            book = self._books.get(book_id)
            if not book:
                return None
            if title is not None and title.strip():
                book["title"] = title.strip()
            if author is not None:
                book["author"] = author.strip()
            if cover_page is not None:
                book["cover_page"] = int(cover_page)
            if header_mode is not None:
                book["header_mode"] = header_mode
            if header_text is not None:
                book["header_text"] = header_text.strip()
            if footer_text is not None:
                book["footer_text"] = footer_text.strip()
            if page_num_pos is not None:
                book["page_num_pos"] = page_num_pos
            if page_num_fmt is not None:
                book["page_num_fmt"] = page_num_fmt
            if skip_scanned_hf is not None:
                book["skip_scanned_hf"] = bool(skip_scanned_hf)
            if page_num_start_mode is not None:
                book["page_num_start_mode"] = page_num_start_mode
            if page_num_start_page is not None:
                book["page_num_start_page"] = max(1, int(page_num_start_page))
            if page_num_start_num is not None:
                book["page_num_start_num"] = max(1, int(page_num_start_num))
            if preserve_page_breaks is not None:
                book["preserve_page_breaks"] = bool(preserve_page_breaks)
            self._save(book_id)
            return self.get_book(book_id)

    def normalize_book_unicode(self, book_id: str) -> Optional[dict]:
        with self._lock:
            book = self._books.get(book_id)
            if not book:
                return None
            changed_blocks = 0
            for p in book.get("pages", []):
                for b in p.get("blocks", []):
                    old_t = b.get("text", "")
                    new_t = normalize_myanmar_unicode(old_t)
                    new_h = normalize_myanmar_unicode(b.get("html", ""))
                    if new_t != old_t or new_h != b.get("html", ""):
                        b["text"] = new_t
                        b["html"] = new_h
                        changed_blocks += 1
            self._save(book_id)
            return {"ok": True, "changed_blocks": changed_blocks, "book": self.get_book(book_id)}

    def rescan_book_quality(self, book_id: str) -> Optional[dict]:
        with self._lock:
            book = self._books.get(book_id)
            if not book:
                return None
            stats = scan_book_quality(book)
            self._save(book_id)
            return {"ok": True, **stats, "book": self.get_book(book_id)}

    def get_running_heads(self, book_id: str) -> Optional[List[dict]]:
        with self._lock:
            book = self._books.get(book_id)
            if not book:
                return None
            return detect_running_heads(book)

    def apply_running_heads(self, book_id: str, patterns: List[str], exclude_page_nums: bool = False) -> Optional[dict]:
        with self._lock:
            book = self._books.get(book_id)
            if not book:
                return None
            existing = book.setdefault("left_out_patterns", [])
            ex_lower = {x.strip().lower() for x in existing}
            for pat in patterns:
                p_clean = (pat or "").strip()
                if p_clean and p_clean != "__PAGE_NUMBERS__" and p_clean.lower() not in ex_lower:
                    existing.append(p_clean)
                    ex_lower.add(p_clean.lower())
            excluded_blocks = 0
            for p in book.get("pages", []):
                for b in p.get("blocks", []):
                    if b.get("excluded"):
                        continue
                    txt = (b.get("text") or "").strip()
                    low = txt.lower()
                    if any(pat in low or low == pat for pat in ex_lower):
                        b["excluded"] = True
                        excluded_blocks += 1
                    elif exclude_page_nums and is_page_number_block(txt, b.get("bbox")):
                        b["excluded"] = True
                        excluded_blocks += 1
            self._save(book_id)
            return {"ok": True, "excluded_blocks": excluded_blocks, "book": self.get_book(book_id)}

    def get_contents(self, book_id: str) -> Optional[List[dict]]:
        with self._lock:
            book = self._books.get(book_id)
            if not book:
                return None
            return get_book_contents(book)

    def apply_heading_kind_like_this(self, book_id: str, signature: str, new_kind: str) -> Optional[dict]:
        with self._lock:
            book = self._books.get(book_id)
            if not book:
                return None
            updated = 0
            sig = (signature or "").strip()
            if sig:
                for p in book.get("pages", []):
                    for b in p.get("blocks") or []:
                        if b.get("excluded"):
                            continue
                        if heading_pattern_signature(b.get("text") or "") == sig:
                            b["kind"] = new_kind
                            updated += 1
                if updated:
                    self._save(book_id)
            return {"updated": updated, "contents": get_book_contents(book)}

    def auto_classify_headings(self, book_id: str) -> Optional[dict]:
        with self._lock:
            book = self._books.get(book_id)
            if not book:
                return None
            stats = auto_classify_headings_by_bbox(book)
            self._save(book_id)
            return {"stats": stats, "contents": get_book_contents(book)}

    def clean_false_headings_book(self, book_id: str) -> Optional[dict]:
        with self._lock:
            book = self._books.get(book_id)
            if not book:
                return None
            cnt = clean_false_headings(book)
            self._save(book_id)
            return {"cleaned": cnt, "contents": get_book_contents(book)}

    def find_replace_book(self, book_id: str, find_text: str, replace_text: str, preview_only: bool = False) -> Optional[dict]:
        with self._lock:
            book = self._books.get(book_id)
            if not book:
                return None
            res = global_find_replace(book, find_text, replace_text, preview_only=preview_only)
            if not preview_only and res.get("replaced"):
                for p in book.get("pages", []):
                    if isinstance(p.get("ai_suggestions"), list):
                        p["ai_suggestions"] = [s for s in p["ai_suggestions"] if s.get("original") != find_text]
                sess = book.get("spellcheck_session")
                if sess and isinstance(sess.get("suggestions"), list):
                    before = len(sess["suggestions"])
                    sess["suggestions"] = [s for s in sess["suggestions"] if s.get("original") != find_text]
                    removed = before - len(sess["suggestions"])
                    sess["fixed_count"] = int(sess.get("fixed_count") or 0) + max(removed, int(res.get("matches") or 0))
                self._save(book_id)
            return res

    def _build_skip_pages(self, book: dict, for_ai: bool = False, skip_checked: bool = True) -> set:
        skip = {p.get("page_num") for p in book.get("pages", []) if p.get("verified")}
        if for_ai:
            for p in book.get("pages", []):
                if p.get("ai_checked"):
                    skip.add(p.get("page_num"))
                if skip_checked and p.get("edited"):
                    skip.add(p.get("page_num"))
            if skip_checked:
                sess = book.get("spellcheck_session") or {}
                if str(sess.get("engine") or "").startswith("gemini"):
                    for pnum in (sess.get("checked_pages") or []):
                        skip.add(pnum)
        else:
            for p in book.get("pages", []):
                if p.get("edited"):
                    skip.add(p.get("page_num"))
            sess = book.get("spellcheck_session") or {}
            for pnum in (sess.get("checked_pages") or []):
                skip.add(pnum)
        return {p for p in skip if p is not None}

    def _save_book_spell_session(self, book_id: str, res: dict, skip_checked: bool) -> dict:
        with self._lock:
            book = self._books.get(book_id)
            if not book:
                return res
            prev = book.get("spellcheck_session") or {}
            scanned_pages = res.get("scanned_pages") or []
            if skip_checked and prev.get("scanned"):
                checked_set = set(prev.get("checked_pages") or []) | set(scanned_pages)
                new_sugs = list(prev.get("suggestions") or [])
                existing_keys = {(s.get("page_num"), s.get("block_idx"), s.get("original")) for s in new_sugs}
                for s in (res.get("suggestions") or []):
                    k = (s.get("page_num"), s.get("block_idx"), s.get("original"))
                    if k not in existing_keys:
                        new_sugs.append(s)
                        existing_keys.add(k)
                book["spellcheck_session"] = {
                    "scanned": True,
                    "engine": res.get("engine", prev.get("engine", "symspell_only")),
                    "suggestions": new_sugs,
                    "checked_pages": sorted(checked_set),
                    "last_page": prev.get("last_page", 1),
                    "fixed_count": int(prev.get("fixed_count") or 0),
                }
                out = {
                    "engine": book["spellcheck_session"]["engine"],
                    "suggestions": new_sugs,
                    "newly_scanned_pages": len(scanned_pages),
                    "checked_pages": book["spellcheck_session"]["checked_pages"],
                    "checked_count": len(book["spellcheck_session"]["checked_pages"]),
                }
            else:
                book["spellcheck_session"] = {
                    "scanned": True,
                    "engine": res.get("engine", "symspell_only"),
                    "suggestions": res.get("suggestions", []),
                    "checked_pages": sorted(set(scanned_pages)),
                    "last_page": 1,
                    "fixed_count": 0,
                }
                out = {
                    "engine": res.get("engine", "symspell_only"),
                    "suggestions": res.get("suggestions", []),
                    "newly_scanned_pages": len(scanned_pages),
                    "checked_pages": book["spellcheck_session"]["checked_pages"],
                    "checked_count": len(book["spellcheck_session"]["checked_pages"]),
                }
            self._save(book_id)
            return out

    def get_local_spell_config(self) -> dict:
        cfg = load_local_spell_config(self.root_dir)
        kenlm_ok = False
        try:
            mode = init_spell_checker(self.root_dir)
            kenlm_ok = mode.startswith("kenlm+symspell")
        except Exception:
            pass
        return {"engines": cfg, "kenlm_available": kenlm_ok}

    def set_local_spell_config(self, engines: dict) -> dict:
        cfg = save_local_spell_config(self.root_dir, engines)
        return self.get_local_spell_config()

    def start_kenlm_install(self) -> dict:
        return start_kenlm_install(self.root_dir)

    def get_kenlm_install_status(self) -> dict:
        return get_kenlm_install_status()

    def spellcheck_book(self, book_id: str, page_num: Optional[int] = None, skip_checked: bool = False, engines: Optional[dict] = None) -> Optional[dict]:
        with self._lock:
            book = self._books.get(book_id)
            if not book:
                return None
            book_copy = copy.deepcopy(book)
            skip_pages = self._build_skip_pages(book) if (page_num is None and skip_checked) else None
        res = scan_book_spelling(book_copy, self.root_dir, page_num=page_num, skip_pages=skip_pages, engines=engines)
        if page_num is None:
            return self._save_book_spell_session(book_id, res, skip_checked=skip_checked)
        return res

    def apply_spellcheck_changes(self, book_id: str, items: List[dict]) -> Optional[dict]:
        with self._lock:
            book = self._books.get(book_id)
            if not book:
                return None
            pages_by_num = {p.get("page_num"): p for p in book.get("pages", [])}
            applied = 0
            touched_pages = set()
            applied_keys = set()
            last_p = None
            for item in items or []:
                pnum = item.get("page_num")
                bidx = item.get("block_idx")
                orig = item.get("original") or ""
                sugg = item.get("suggested") or ""
                if not orig or not sugg or orig == sugg:
                    continue
                p = pages_by_num.get(pnum)
                if not p:
                    continue
                blocks = p.get("blocks") or []
                if not isinstance(bidx, int) or bidx < 0 or bidx >= len(blocks):
                    continue
                b = blocks[bidx]
                if b.get("excluded"):
                    continue
                old_t = b.get("text") or ""
                if orig in old_t:
                    b["text"] = old_t.replace(orig, sugg)
                    if b.get("html"):
                        b["html"] = b["html"].replace(orig, sugg)
                    p["edited"] = True
                    applied += 1
                    touched_pages.add(pnum)
                    applied_keys.add((pnum, bidx, orig))
                    last_p = pnum
            if applied:
                for pnum in touched_pages:
                    p = pages_by_num.get(pnum)
                    if p and isinstance(p.get("ai_suggestions"), list):
                        p["ai_suggestions"] = [
                            s for s in p["ai_suggestions"]
                            if (s.get("page_num"), s.get("block_idx"), s.get("original")) not in applied_keys
                        ]
                sess = book.get("spellcheck_session")
                if sess and isinstance(sess.get("suggestions"), list):
                    sess["suggestions"] = [
                        s for s in sess["suggestions"]
                        if (s.get("page_num"), s.get("block_idx"), s.get("original")) not in applied_keys
                    ]
                    sess["fixed_count"] = int(sess.get("fixed_count") or 0) + applied
                    if last_p is not None:
                        sess["last_page"] = last_p
                self._save(book_id)
            return {"ok": True, "applied": applied, "pages": len(touched_pages)}

    def ignore_spelling(self, book_id: str, word: str, page_num: Optional[int] = None, block_idx: Optional[int] = None, whole_book: bool = False) -> Optional[dict]:
        with self._lock:
            book = self._books.get(book_id)
            if not book:
                return None
            w = (word or "").strip()
            if w:
                if whole_book:
                    lst = book.setdefault("ignored_spellings", [])
                    if w not in lst:
                        lst.append(w)
                elif page_num is not None and block_idx is not None:
                    spot = f"{int(page_num)}:{int(block_idx)}:{w}"
                    lst = book.setdefault("ignored_spell_spots", [])
                    if spot not in lst:
                        lst.append(spot)
                for p in book.get("pages", []):
                    if not isinstance(p.get("ai_suggestions"), list):
                        continue
                    if whole_book:
                        p["ai_suggestions"] = [s for s in p["ai_suggestions"] if s.get("original") != w]
                    elif page_num is not None and block_idx is not None and p.get("page_num") == int(page_num):
                        p["ai_suggestions"] = [
                            s for s in p["ai_suggestions"]
                            if not (s.get("block_idx") == int(block_idx) and s.get("original") == w)
                        ]
                sess = book.get("spellcheck_session")
                if sess and isinstance(sess.get("suggestions"), list):
                    if whole_book:
                        sess["suggestions"] = [s for s in sess["suggestions"] if s.get("original") != w]
                    elif page_num is not None and block_idx is not None:
                        sess["suggestions"] = [
                            s for s in sess["suggestions"]
                            if not (s.get("page_num") == int(page_num) and s.get("block_idx") == int(block_idx) and s.get("original") == w)
                        ]
                    if page_num is not None:
                        sess["last_page"] = int(page_num)
                self._save(book_id)
            return {"ok": True}

    def update_spellcheck_session(self, book_id: str, last_page: Optional[int] = None, clear: bool = False) -> Optional[dict]:
        with self._lock:
            book = self._books.get(book_id)
            if not book:
                return None
            if clear:
                book.pop("spellcheck_session", None)
                self._save(book_id)
                return {"ok": True}
            sess = book.get("spellcheck_session")
            if sess and last_page is not None:
                sess["last_page"] = max(1, int(last_page))
                self._save(book_id)
            return {"ok": True}

    def add_global_spell_word(self, word: str, book_id: Optional[str] = None) -> dict:
        words = add_to_global_dictionary(self.root_dir, word)
        w = (word or "").strip()
        if w and book_id:
            with self._lock:
                book = self._books.get(book_id)
                if book:
                    for p in book.get("pages", []):
                        if isinstance(p.get("ai_suggestions"), list):
                            p["ai_suggestions"] = [s for s in p["ai_suggestions"] if s.get("original") != w]
                    sess = book.get("spellcheck_session")
                    if sess and isinstance(sess.get("suggestions"), list):
                        sess["suggestions"] = [s for s in sess["suggestions"] if s.get("original") != w]
                    self._save(book_id)
        return {"ok": True, "count": len(words)}

    def get_gemini_config_public(self) -> dict:
        cfg = load_gemini_config(self.root_dir)
        active_id = cfg.get("active_id") or ""
        keys_pub = []
        for k in cfg.get("keys") or []:
            ak = k.get("api_key") or ""
            masked = (ak[:6] + "..." + ak[-4:]) if len(ak) > 12 else ("***" if ak else "")
            keys_pub.append({
                "id": k.get("id") or "",
                "label": k.get("label") or "Key",
                "masked_key": masked,
                "model": k.get("model") or "gemini-2.5-flash",
                "active": (k.get("id") == active_id),
            })
        key = cfg.get("api_key") or ""
        masked = (key[:6] + "..." + key[-4:]) if len(key) > 12 else ("***" if key else "")
        return {
            "has_key": bool(key),
            "masked_key": masked,
            "model": cfg.get("model", "gemini-2.5-flash"),
            "active_id": active_id,
            "keys": keys_pub,
        }

    def set_gemini_config(
        self,
        api_key: str = "",
        model: str = "gemini-2.5-flash",
        clear: bool = False,
        action: str = "",
        key_id: str = "",
        label: str = "",
    ) -> dict:
        save_gemini_config(
            self.root_dir,
            api_key=api_key,
            model=model,
            clear=clear,
            action=action,
            key_id=key_id,
            label=label,
        )
        return self.get_gemini_config_public()

    def ai_spellcheck_book(self, book_id: str, page_num: Optional[int] = None, skip_checked: bool = False, force: bool = False) -> Optional[dict]:
        with self._lock:
            book = self._books.get(book_id)
            if not book:
                return None
            if page_num is not None and not force:
                pages = book.get("pages", [])
                if 1 <= page_num <= len(pages):
                    p = pages[page_num - 1]
                    if p.get("ai_checked"):
                        return {
                            "engine": p.get("ai_engine") or "gemini",
                            "suggestions": copy.deepcopy(p.get("ai_suggestions") or []),
                            "scanned_pages": [page_num],
                            "cached": True,
                            "ai_checked": True,
                        }
            book_copy = copy.deepcopy(book)
            skip_pages = (
                None if (page_num is not None or force)
                else self._build_skip_pages(book, for_ai=True, skip_checked=skip_checked)
            )
        def _on_batch_done(batch_pnums: list, batch_sugs: list, eng_str: str) -> None:
            b_by_p: Dict[int, list] = {}
            for s in batch_sugs:
                pn = s.get("page_num")
                if pn is not None:
                    b_by_p.setdefault(int(pn), []).append(s)
            with self._lock:
                bk = self._books.get(book_id)
                if not bk:
                    return
                p_map = {p.get("page_num"): p for p in bk.get("pages", [])}
                for pn in batch_pnums:
                    pg = p_map.get(pn)
                    if not pg:
                        continue
                    p_sugs = b_by_p.get(pn, [])
                    pg["ai_checked"] = True
                    pg["ai_engine"] = eng_str
                    pg["ai_suggestions"] = copy.deepcopy(p_sugs)
                    if force and pg.get("verified") and p_sugs:
                        pg["verified"] = False
                if page_num is None:
                    merged = []
                    chk_all = []
                    for pg in bk.get("pages", []):
                        if pg.get("ai_checked"):
                            chk_all.append(pg.get("page_num"))
                            if not pg.get("verified"):
                                merged.extend(pg.get("ai_suggestions") or [])
                    prev_sess = bk.get("spellcheck_session") or {}
                    bk["spellcheck_session"] = {
                        "scanned": True,
                        "engine": eng_str,
                        "suggestions": merged,
                        "checked_pages": sorted(chk_all),
                        "last_page": prev_sess.get("last_page", 1),
                        "fixed_count": int(prev_sess.get("fixed_count") or 0),
                    }
                self._save(book_id)

        res = gemini_check_pages(
            book_copy,
            self.root_dir,
            page_num=page_num,
            skip_pages=skip_pages,
            on_batch_done=_on_batch_done,
        )
        scanned = res.get("scanned_pages") or []
        eng = res.get("engine") or "gemini"
        sugs = res.get("suggestions") or []
        by_page: Dict[int, list] = {}
        for s in sugs:
            pn = s.get("page_num")
            if pn is not None:
                by_page.setdefault(int(pn), []).append(s)

        with self._lock:
            book = self._books.get(book_id)
            if not book:
                return res
            pages_by_num = {p.get("page_num"): p for p in book.get("pages", [])}
            for pn in scanned:
                p = pages_by_num.get(pn)
                if not p:
                    continue
                p_sugs = by_page.get(pn, [])
                p["ai_checked"] = True
                p["ai_engine"] = eng
                p["ai_suggestions"] = copy.deepcopy(p_sugs)
                if force and p.get("verified") and p_sugs:
                    p["verified"] = False
            if page_num is not None:
                sess = book.get("spellcheck_session")
                if sess and str(sess.get("engine") or "").startswith("gemini"):
                    chk = set(sess.get("checked_pages") or [])
                    chk.add(page_num)
                    sess["checked_pages"] = sorted(chk)
                    sess["suggestions"] = [s for s in (sess.get("suggestions") or []) if s.get("page_num") != page_num] + list(by_page.get(page_num, []))
                self._save(book_id)
                res["cached"] = False
                res["ai_checked"] = True
                return res
            # For whole book: merge newly scanned pages with previously ai_checked non-verified pages
            merged_sugs = []
            all_ai_checked = []
            for p in book.get("pages", []):
                if p.get("ai_checked"):
                    all_ai_checked.append(p.get("page_num"))
                    if not p.get("verified"):
                        merged_sugs.extend(p.get("ai_suggestions") or [])
            res_for_sess = {
                "engine": eng,
                "suggestions": merged_sugs,
                "scanned_pages": sorted(set(scanned) | set(all_ai_checked)),
            }
        out = self._save_book_spell_session(book_id, res_for_sess, skip_checked=skip_checked)
        out["newly_scanned_pages"] = len(scanned)
        if res.get("partial_error"):
            out["partial_error"] = res["partial_error"]
        return out

    def fetch_gemini_models(self, api_key: str = "", key_id: str = "") -> dict:
        return list_gemini_models(self.root_dir, api_key=api_key, key_id=key_id)
