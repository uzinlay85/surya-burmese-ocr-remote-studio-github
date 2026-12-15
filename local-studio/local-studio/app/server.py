"""Ultra-lightweight Local Python GUI server for Surya Burmese OCR (Remote Colab/Kaggle T4 GPU)."""

from __future__ import annotations

import argparse
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import threading
from urllib.parse import parse_qs, quote, unquote, urlparse
import webbrowser

from .book_store import BookManager, is_valid_book_id
from .exporters import (
    export_docx_bytes,
    export_chapters_docx_zip,
    export_epub_bytes,
    export_html,
    export_markdown,
    export_text,
)
from .surya_client import check_llama_server

STATIC_DIR = Path(__file__).parent / "static"


def make_handler(manager: BookManager):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args) -> None:
            pass

        def _send_json(self, obj, status: int = 200) -> None:
            data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _send_bytes(self, data: bytes, content_type: str, filename: str | None = None) -> None:
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            if content_type.startswith("text/html"):
                self.send_header("Cache-Control", "no-store")
            if filename:
                ascii_fb = "".join(
                    c if 32 <= ord(c) < 127 and c not in '"\\/' else "_" for c in filename
                )
                if not ascii_fb.strip("_."):
                    ascii_fb = "export" + (Path(filename).suffix or ".bin")
                self.send_header(
                    "Content-Disposition",
                    f'attachment; filename="{ascii_fb}"; filename*=UTF-8\'\'{quote(filename, safe="")}',
                )
            self.end_headers()
            self.wfile.write(data)

        def _read_json_body(self) -> dict:
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length) if length > 0 else b"{}"
            return json.loads(raw.decode("utf-8"))

        def _check_local_origin(self, require_same_origin: bool = False) -> bool:
            host = (self.headers.get("Host") or "").split(":")[0].lower()
            if host and host not in ("127.0.0.1", "localhost", "[::1]"):
                self._send_json({"error": "Forbidden host"}, status=403)
                return False
            if require_same_origin:
                for hdr in ("Origin", "Referer"):
                    val = self.headers.get(hdr)
                    if val:
                        u = urlparse(val)
                        h = (u.hostname or "").lower()
                        if h not in ("127.0.0.1", "localhost", "::1"):
                            self._send_json({"error": "Forbidden cross-origin request"}, status=403)
                            return False
            return True

        def do_GET(self) -> None:
            if not self._check_local_origin(False):
                return
            parsed = urlparse(self.path)
            path = parsed.path

            if path == "/" or path == "/index.html":
                html_bytes = (STATIC_DIR / "index.html").read_bytes()
                self._send_bytes(html_bytes, "text/html; charset=utf-8")
                return

            if path == "/api/health":
                workers = manager.get_remote_workers()
                online = 0
                statuses = []
                for w in workers:
                    ok, msg = check_llama_server(w["url"], w.get("api_key", ""), timeout=3.0)
                    if ok:
                        online += 1
                    statuses.append({"url": w["url"], "ok": ok, "message": msg})
                self._send_json(
                    {
                        "ok": True,
                        "llama_ready": online > 0,
                        "workers_configured": len(workers),
                        "workers_online": online,
                        "workers": statuses,
                    }
                )
                return

            if path == "/api/remote/config":
                self._send_json({"workers": manager.get_remote_workers_masked(), "concurrency": manager.get_concurrency()})
                return

            if path == "/api/gemini/models":
                try:
                    res = manager.fetch_gemini_models()
                    self._send_json(res)
                except Exception as exc:
                    self._send_json({"error": str(exc)}, status=400)
                return

            if path == "/api/gemini/config":
                self._send_json(manager.get_gemini_config_public())
                return

            if path == "/api/spellcheck/local-config":
                self._send_json(manager.get_local_spell_config())
                return

            if path == "/api/spellcheck/install-kenlm/status":
                self._send_json(manager.get_kenlm_install_status())
                return

            if path == "/api/books":
                self._send_json({"books": manager.list_books()})
                return

            parts = [p for p in path.split("/") if p]
            if len(parts) >= 3 and parts[0] == "api" and parts[1] == "books":
                if not is_valid_book_id(parts[2]):
                    self._send_json({"error": "Invalid book_id"}, status=400)
                    return
            if len(parts) == 3 and parts[0] == "api" and parts[1] == "books":
                book = manager.get_book(parts[2])
                if not book:
                    self._send_json({"error": "Book not found"}, status=404)
                    return
                self._send_json(book)
                return

            # /api/books/<id>/image/<page_num> or /api/books/<id>/thumb/<page_num>
            if (
                len(parts) == 5
                and parts[0] == "api"
                and parts[1] == "books"
                and parts[3] in ("image", "page-image", "thumb")
            ):
                book_id, kind = parts[2], parts[3]
                try:
                    page_num = int(parts[4])
                except ValueError:
                    self.send_error(400)
                    return
                book = manager.get_book(book_id)
                if not book:
                    self.send_error(404)
                    return
                idx = page_num - 1
                if not (0 <= idx < len(book["pages"])):
                    self.send_error(404)
                    return
                is_thumb = kind == "thumb"
                img_path = manager.ensure_page_rendered(book_id, page_num, thumb=is_thumb)
                if not img_path or not img_path.is_file():
                    self.send_error(404)
                    return
                ctype = "image/jpeg" if img_path.suffix.lower() in (".jpg", ".jpeg") else "image/png"
                self._send_bytes(img_path.read_bytes(), ctype)
                return

            if len(parts) == 5 and parts[0] == "api" and parts[1] == "books" and parts[3] == "export":
                book_id, fmt = parts[2], parts[4].lower()
                book = manager.get_book(book_id)
                if not book:
                    self.send_error(404)
                    return
                stem = book["title"]
                if fmt == "docx":
                    data = export_docx_bytes(book, manager.book_dir(book_id) / "pages")
                    self._send_bytes(
                        data,
                        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                        f"{stem}.docx",
                    )
                    return
                elif fmt == "chapters_zip":
                    data = export_chapters_docx_zip(book, manager.book_dir(book_id) / "pages")
                    self._send_bytes(data, "application/zip", f"{stem}_chapters.zip")
                    return
                if fmt == "epub":
                    data = export_epub_bytes(book, manager.book_dir(book_id) / "pages")
                    self._send_bytes(data, "application/epub+zip", f"{stem}.epub")
                elif fmt == "html":
                    data = export_html(book).encode("utf-8")
                    self._send_bytes(data, "text/html; charset=utf-8", f"{stem}.html")
                elif fmt == "md":
                    data = export_markdown(book).encode("utf-8")
                    self._send_bytes(data, "text/markdown; charset=utf-8", f"{stem}.md")
                else:
                    data = export_text(book).encode("utf-8")
                    self._send_bytes(data, "text/plain; charset=utf-8", f"{stem}.txt")
                return

            if len(parts) == 4 and parts[0] == "api" and parts[1] == "books" and parts[3] == "contents":
                res = manager.get_contents(parts[2])
                if res is None:
                    self._send_json({"error": "Not found"}, 404)
                else:
                    self._send_json({"contents": res})
                return
            if len(parts) == 4 and parts[0] == "api" and parts[1] == "books" and parts[3] == "running-heads":
                res = manager.get_running_heads(parts[2])
                if res is None:
                    self._send_json({"error": "Book not found"}, status=404)
                    return
                self._send_json({"candidates": res})
                return

            self.send_error(404)

        def do_POST(self) -> None:
            if not self._check_local_origin(True):
                return
            parsed = urlparse(self.path)
            path = parsed.path
            parts = [p for p in path.split("/") if p]

            if path == "/api/remote/config":
                body = self._read_json_body()
                saved = manager.set_remote_workers(body.get("workers") or [], concurrency=body.get("concurrency"))
                results = []
                for w in saved:
                    ok, msg = check_llama_server(w["url"], w.get("api_key", ""), timeout=5.0)
                    results.append({"url": w["url"], "ok": ok, "message": msg})
                self._send_json({"workers": manager.get_remote_workers_masked(), "concurrency": manager.get_concurrency(), "results": results})
                return

            if path == "/api/spellcheck/global-ignore":
                body = self._read_json_body()
                res = manager.add_global_spell_word(body.get("word", ""), book_id=body.get("book_id"))
                self._send_json(res)
                return

            if path == "/api/gemini/models":
                body = self._read_json_body()
                try:
                    res = manager.fetch_gemini_models(body.get("api_key", ""), key_id=body.get("key_id", ""))
                    self._send_json(res)
                except Exception as exc:
                    self._send_json({"error": str(exc)}, status=400)
                return

            if path == "/api/gemini/config":
                body = self._read_json_body()
                res = manager.set_gemini_config(
                    api_key=body.get("api_key", ""),
                    model=body.get("model", "gemini-2.5-flash"),
                    clear=bool(body.get("clear")),
                    action=body.get("action", ""),
                    key_id=body.get("key_id", ""),
                    label=body.get("label", ""),
                )
                self._send_json(res)
                return

            if path == "/api/spellcheck/local-config":
                body = self._read_json_body()
                res = manager.set_local_spell_config(body.get("engines") or {})
                self._send_json(res)
                return

            if path == "/api/spellcheck/install-kenlm":
                res = manager.start_kenlm_install()
                self._send_json(res)
                return

            if path == "/api/remote/test":
                body = self._read_json_body()
                t_url = (body.get("url") or "").strip().rstrip("/")
                t_key = (body.get("api_key") or "").strip()
                if not t_key or t_key == "***" or ("..." in t_key and len(t_key) <= 15):
                    for w in manager.get_remote_workers():
                        if w.get("url") == t_url:
                            t_key = w.get("api_key", "")
                            break
                ok, msg = check_llama_server(t_url, t_key, timeout=6.0)
                self._send_json({"ok": ok, "message": msg})
                return

            # Raw binary upload with ?filename=... (or X-Filename header)
            if path == "/api/books/upload":
                qs = parse_qs(parsed.query)
                filename = unquote(
                    (qs.get("filename") or [self.headers.get("X-Filename") or "book.pdf"])[0]
                )
                length = int(self.headers.get("Content-Length") or 0)
                if length <= 0:
                    self._send_json({"error": "Empty upload"}, status=400)
                    return
                raw = self.rfile.read(length)
                try:
                    book = manager.create_from_upload(filename, raw)
                    self._send_json(book)
                except Exception as exc:
                    self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
                return

            if len(parts) >= 3 and parts[0] == "api" and parts[1] == "books" and parts[2] != "upload":
                if not is_valid_book_id(parts[2]):
                    self._send_json({"error": "Invalid book_id"}, status=400)
                    return

            # /api/books/<id>/pause | resume | exclude | unexclude | delete
            if len(parts) == 4 and parts[0] == "api" and parts[1] == "books":
                book_id, action = parts[2], parts[3]
                if action == "pause":
                    manager.pause_worker(book_id)
                    self._send_json(manager.get_book(book_id) or {})
                    return
                if action in ("resume", "start"):
                    if not manager.get_remote_workers():
                        self._send_json({"error": "Colab / Remote GPU URL ကို အရင်ထည့်ပါ။"}, status=400)
                        return
                    manager.start_worker(book_id)
                    self._send_json(manager.get_book(book_id) or {})
                    return
                if action in ("exclude", "exclude-all"):
                    body = self._read_json_body()
                    pat = body.get("pattern") or body.get("text") or ""
                    self._send_json(manager.add_global_exclusion(book_id, pat) or {})
                    return
                if action in ("unexclude", "restore-all"):
                    body = self._read_json_body()
                    pat = body.get("pattern") or body.get("text") or ""
                    self._send_json(manager.remove_global_exclusion(book_id, pat) or {})
                    return
                if action == "last-page":
                    body = self._read_json_body()
                    res = manager.set_last_page(book_id, int(body.get("page_num") or 1))
                    self._send_json(res or {"error": "Not found"}, status=200 if res else 404)
                    return
                if action == "delete":
                    manager.delete_book(book_id)
                    self._send_json({"ok": True})
                    return
                if action == "metadata":
                    body = self._read_json_body()
                    res = manager.update_book_metadata(
                        book_id,
                        title=body.get("title"),
                        author=body.get("author"),
                        cover_page=body.get("cover_page"),
                        header_mode=body.get("header_mode"),
                        header_text=body.get("header_text"),
                        footer_text=body.get("footer_text"),
                        page_num_pos=body.get("page_num_pos"),
                        page_num_fmt=body.get("page_num_fmt"),
                        skip_scanned_hf=body.get("skip_scanned_hf"),
                        page_num_start_mode=body.get("page_num_start_mode"),
                        page_num_start_page=body.get("page_num_start_page"),
                        page_num_start_num=body.get("page_num_start_num"),
                        preserve_page_breaks=body.get("preserve_page_breaks"),
                    )
                    self._send_json(res or {"error": "Not found"}, status=200 if res else 404)
                    return
                if action == "normalize-myanmar":
                    res = manager.normalize_book_unicode(book_id)
                    self._send_json(res or {"error": "Not found"}, status=200 if res else 404)
                    return
                if action == "rescan-check":
                    res = manager.rescan_book_quality(book_id)
                    self._send_json(res or {"error": "Not found"}, status=200 if res else 404)
                    return
                if action == "auto-classify-headings":
                    res = manager.auto_classify_headings(book_id)
                    self._send_json(res or {"error": "Not found"}, 200 if res else 404)
                    return
                if action == "clean-false-headings":
                    res = manager.clean_false_headings_book(book_id)
                    self._send_json(res or {"error": "Not found"}, 200 if res else 404)
                    return
                if action == "find-replace":
                    body = self._read_json_body()
                    res = manager.find_replace_book(
                        book_id,
                        body.get("find", ""),
                        body.get("replace", ""),
                        preview_only=bool(body.get("preview", False)),
                    )
                    self._send_json(res or {"error": "Not found"}, 200 if res else 404)
                    return
                if action == "apply-similar-heading":
                    body = self._read_json_body()
                    res = manager.apply_heading_kind_like_this(book_id, body.get("signature", ""), body.get("kind", "Heading"))
                    self._send_json(res or {"error": "Not found"}, 200 if res else 404)
                    return
                if action == "apply-running-heads":
                    body = self._read_json_body()
                    res = manager.apply_running_heads(
                        book_id,
                        patterns=body.get("patterns") or [],
                        exclude_page_nums=bool(body.get("exclude_page_nums")),
                    )
                    self._send_json(res or {"error": "Not found"}, status=200 if res else 404)
                    return

                if action == "ai-spellcheck":
                    body = self._read_json_body()
                    pnum = body.get("page_num")
                    if pnum is not None:
                        pnum = int(pnum)
                    try:
                        res = manager.ai_spellcheck_book(book_id, page_num=pnum, skip_checked=bool(body.get("skip_checked")), force=bool(body.get("force")))
                    except Exception as exc:
                        self._send_json({"error": str(exc)}, status=400)
                        return
                    self._send_json(res or {"error": "Not found"}, status=200 if res is not None else 404)
                    return
                if action == "spellcheck":
                    body = self._read_json_body()
                    pnum = body.get("page_num")
                    if pnum is not None:
                        pnum = int(pnum)
                    try:
                        res = manager.spellcheck_book(book_id, page_num=pnum, skip_checked=bool(body.get("skip_checked")), engines=body.get("engines"))
                    except Exception as exc:
                        self._send_json({"error": str(exc)}, status=500)
                        return
                    self._send_json(res or {"error": "Not found"}, status=200 if res is not None else 404)
                    return
                if action == "spellcheck-apply":
                    body = self._read_json_body()
                    res = manager.apply_spellcheck_changes(book_id, body.get("items") or [])
                    self._send_json(res or {"error": "Not found"}, status=200 if res is not None else 404)
                    return
                if action == "detect-duplicates":
                    res = manager.detect_duplicate_pages(book_id)
                    self._send_json(res or {"error": "Not found"}, status=200 if res is not None else 404)
                    return

            if len(parts) == 5 and parts[0] == "api" and parts[1] == "books" and parts[3] == "spellcheck" and parts[4] == "session":
                body = self._read_json_body()
                res = manager.update_spellcheck_session(
                    parts[2],
                    last_page=body.get("last_page"),
                    clear=bool(body.get("clear")),
                )
                self._send_json(res or {"error": "Not found"}, status=200 if res is not None else 404)
                return
            if len(parts) == 5 and parts[0] == "api" and parts[1] == "books" and parts[3] == "spellcheck" and parts[4] == "ignore":
                body = self._read_json_body()
                res = manager.ignore_spelling(
                    parts[2],
                    word=body.get("word", ""),
                    page_num=body.get("page_num"),
                    block_idx=body.get("block_idx"),
                    whole_book=bool(body.get("whole_book")),
                )
                self._send_json(res or {"error": "Not found"}, status=200 if res is not None else 404)
                return
            if len(parts) == 5 and parts[0] == "api" and parts[1] == "books" and parts[3] == "spellcheck" and parts[4] == "apply":
                body = self._read_json_body()
                res = manager.apply_spellcheck_changes(parts[2], body.get("items") or [])
                self._send_json(res or {"error": "Not found"}, status=200 if res is not None else 404)
                return

            # /api/books/<id>/pages/<num>/read_again | update
            if len(parts) == 6 and parts[0] == "api" and parts[1] == "books" and parts[3] == "pages":
                book_id, page_num, action = parts[2], int(parts[4]), parts[5]
                if action in ("read_again", "retry"):
                    self._send_json(manager.read_page_again(book_id, page_num) or {})
                    return
                if action == "update":
                    body = self._read_json_body()
                    self._send_json(manager.update_page(book_id, page_num, body) or {})
                    return
                if action == "delete":
                    try:
                        res = manager.delete_page(book_id, page_num)
                    except ValueError as exc:
                        self._send_json({"error": str(exc)}, status=400)
                        return
                    self._send_json(res or {"error": "Not found"}, status=200 if res is not None else 404)
                    return
                if action == "insert":
                    qs = parse_qs(parsed.query)
                    position = (qs.get("position") or ["after"])[0]
                    kind = (qs.get("kind") or ["file"])[0]
                    filename = unquote((qs.get("filename") or [self.headers.get("X-Filename") or "page.png"])[0])
                    length = int(self.headers.get("Content-Length") or 0)
                    raw = self.rfile.read(length) if length > 0 else b""
                    try:
                        res = manager.insert_pages(book_id, page_num, position=position, kind=kind, filename=filename, raw_bytes=raw)
                    except Exception as exc:
                        self._send_json({"error": str(exc)}, status=400)
                        return
                    self._send_json(res or {"error": "Not found"}, status=200 if res is not None else 404)
                    return

            self.send_error(404)

        def do_DELETE(self) -> None:
            if not self._check_local_origin(True):
                return
            parts = [p for p in urlparse(self.path).path.split("/") if p]
            if len(parts) == 3 and parts[0] == "api" and parts[1] == "books":
                if not is_valid_book_id(parts[2]):
                    self._send_json({"error": "Invalid book_id"}, status=400)
                    return
                ok = manager.delete_book(parts[2])
                self._send_json({"ok": ok}, status=200 if ok else 404)
                return
            self.send_error(404)

    return Handler


def main() -> None:
    parser = argparse.ArgumentParser(description="Surya Burmese OCR Remote Studio (Lightweight Local GUI)")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8766)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()

    manager = BookManager()
    server = ThreadingHTTPServer((args.host, args.port), make_handler(manager))
    url = f"http://{args.host}:{args.port}"
    print(f"Surya Remote OCR Studio running at {url}")
    print("Zero local GPU/RAM load — connect your Colab/Kaggle T4 GPU Worker URL in the top bar!")
    if not args.no_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()