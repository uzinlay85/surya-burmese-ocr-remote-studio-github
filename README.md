# Surya Burmese OCR — Remote T4 GPU Studio (Colab & Kaggle + Local Python GUI)

Ultra-lightweight **4-column Burmese / Pāḷi / Nissaya Book OCR Studio** running on your local Windows PC or MacBook (**~1% CPU, ~80 MB RAM**) while offloading 100% of heavy AI OCR compute to **Google Colab / Kaggle Tesla T4 GPUs**.

Powered by [`pndaza/surya-ocr-burmese-8bit-GGUF`](https://huggingface.co/pndaza/surya-ocr-burmese-8bit-GGUF) (~0.2–0.5% CER on scanned Burmese books, native table support).

## Repository Structure

```text
surya-burmese-ocr-remote-studio-github/
├── README.md                                  # Overview, Quick Start & Features
├── docs/
│   └── WORKFLOW-MY.md                         # မြန်မာဘာသာ အပြည့်အစုံ Setup & User Guide
├── notebooks/
│   ├── Surya_Colab_GPU_Worker.ipynb           # ⭐ 1-Cell Colab/Kaggle T4 GPU Worker (ngrok / Cloudflare / localhost.run)
│   ├── Surya_Burmese_OCR_Colab_T4_v2.ipynb    # Standalone Google Colab + Drive Batch OCR
│   └── Surya_Burmese_OCR_Kaggle_T4.ipynb      # Standalone Kaggle T4 x2 Batch OCR
└── local-studio/
    ├── Start-Remote-Studio-Windows.bat        # One-click Windows launcher
    ├── Stop-Remote-Studio-Windows.bat         # Cleanly stop Studio (port 8766) & clear __pycache__
    ├── Start-Remote-Studio-Mac.command        # One-click macOS launcher
    ├── requirements.txt                       # Lightweight Python deps (no torch/llama locally)
    └── app/                                   # 4-column Web GUI, Smart Book Tools, Pyidaungsu & EPUB 3 exporters
```

## Key Features
- **Zero Local AI Load:** No 840 MB model or `llama-server` on your PC/Mac (~80 MB RAM, ~1% CPU).
- **3-Tier Auto-Fallback Tunnel:** Uses **ngrok** (if `NGROK_AUTHTOKEN` is saved in Colab Secrets for maximum speed & stability), otherwise **Cloudflare Quick Tunnel**, with automatic fallback to **`localhost.run`** if Cloudflare hits `429`.
- **2× Parallel GPU Speed:** Paste **2 Remote GPU URLs** (e.g., Colab + Kaggle or 2 Colab accounts) in `Colab GPU URL` to OCR 2 pages simultaneously.
- **Full-Page PDF Viewer (`Fit` / `Width` Zoom):** Auto-fits entire scanned pages in view with interactive `data-bbox` overlays and zero-lag incremental page list for 600+ page books.
- **Smart Book Tools:**
  - **Auto-Detect Headers / Footers / Page Numbers:** One-click removal of repeating running heads and Myanmar/Arabic page numbers across the entire book.
  - **Smart Check Scan (အမှားစစ်):** Flags repetition loops, blank/short OCR pages, or unexpected script artifacts into the `Check` tab.
  - **Myanmar Unicode Normalizer:** Enforces canonical Myanmar Unicode coding order automatically and on demand.
- **Rich Exporters with Metadata & Cover:** Export to **Pyidaungsu Word (`.docx`)**, **EPUB 3** (with cover image, title & author), **HTML**, **Markdown**, and **TXT**.

## Quick Start (3 Steps)

1. **Start T4 GPU Worker (10 seconds):**
   - Open `notebooks/Surya_Colab_GPU_Worker.ipynb` in Google Colab (`Runtime -> Change runtime type -> T4 GPU`) — Cell 1 automatically downloads the prebuilt T4 `llama-server` binary (`v1.0-t4-bin`) and Surya Burmese GGUF model.
   - *(Recommended for fastest, drop-free OCR)* Add `NGROK_AUTHTOKEN` in Colab **Secrets** (key icon on the left) and enable **Notebook access**.
   - Run **Cell 1** and copy the printed **Remote GPU URL** and **API Key** (`surya-...`).
2. **Launch Local Python Studio:**
   - **Windows:** Double-click `local-studio/Start-Remote-Studio-Windows.bat` (use `Stop-Remote-Studio-Windows.bat` when closing).
   - **Mac:** Double-click `local-studio/Start-Remote-Studio-Mac.command` *(first time: run `xattr -cr local-studio/` in Terminal if macOS Gatekeeper blocks it)*.
3. **Connect, OCR & Export:**
   - Click **Colab GPU URL** -> paste URL & API Key -> **Save & Connect**.
   - Drag & drop your PDF! When finished, run **Auto-Detect Headers / Footers** and **Smart Check Scan**, set Title/Author/Cover in **Export Settings**, export `.docx` / `.epub`, and run **Cell 2** in Colab (`runtime.unassign()`) to release the GPU.

See [`docs/WORKFLOW-MY.md`](docs/WORKFLOW-MY.md) for the complete Burmese setup, usage, and troubleshooting guide.
