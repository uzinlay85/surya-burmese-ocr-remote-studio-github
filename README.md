# Surya Burmese OCR — Remote T4 GPU Studio (Colab & Kaggle + Local Python GUI)

Ultra-lightweight **4-column Burmese / Pāḷi / Nissaya Book OCR Studio** that runs on your local Windows PC or MacBook (**~1% CPU, ~80 MB RAM**) while offloading 100% of heavy AI OCR compute to free **Google Colab / Kaggle Tesla T4 GPUs** via Cloudflare Quick Tunnel.

Powered by [`pndaza/surya-ocr-burmese-8bit-GGUF`](https://huggingface.co/pndaza/surya-ocr-burmese-8bit-GGUF) (~0.2–0.5% CER on scanned Burmese books, native table support).

## Repository Structure

```text
surya-burmese-ocr-remote-studio/
├── README.md                                  # Overview & Quick Start
├── docs/
│   └── WORKFLOW-MY.md                         # မြန်မာဘာသာ အသေးစိတ် လုပ်ငန်းစဉ်လမ်းညွှန်
├── notebooks/
│   ├── Surya_Colab_GPU_Worker.ipynb           # ⭐ 1-Cell Colab/Kaggle T4 GPU Worker (Cloudflare Tunnel)
│   ├── Surya_Burmese_OCR_Colab_T4_v2.ipynb    # Standalone Google Colab + Drive Batch OCR
│   └── Surya_Burmese_OCR_Kaggle_T4.ipynb      # Standalone Kaggle T4 x2 Batch OCR (30 GPU-hrs/week)
└── local-studio/
    ├── Start-Remote-Studio-Windows.bat        # One-click Windows launcher
    ├── Start-Remote-Studio-Mac.command        # One-click macOS launcher
    ├── requirements.txt                       # Lightweight Python deps (no torch/llama locally)
    └── app/                                   # 4-column Web GUI, multi-worker client, Pyidaungsu exporters
```

## Key Features
- **Zero Local AI Load:** No 840 MB model or `llama-server` on your PC/Mac (~80 MB RAM, ~1% CPU).
- **Zero Drive Upload / ZIP Download Hassle:** Drag & drop PDFs directly on your PC; pages stream as fast JPEG (~150–250 KB) to Colab/Kaggle T4 and auto-save locally after every page.
- **2× Parallel GPU Speed:** Paste **2 Remote GPU URLs** (e.g., Colab + Kaggle or 2 Colab accounts) in `Colab GPU URL` to OCR 2 pages simultaneously (~3–4 sec/page effective).
- **Hot-Swappable Accounts:** If one Colab account hits its GPU quota, open a new Worker URL on another account, paste it into `Colab GPU URL`, and click **Resume** without restarting.
- **Full 4-Column Proofreading & Export:** Interactive `data-bbox` overlays, `Read` / `Edit text` / `HTML`, `Remove from all pages`, Burmese TOC Table auto-formatting, and **Pyidaungsu `.docx`** (with UTF-8 Burmese filename support), **EPUB 3**, **HTML**, **Markdown**, and **TXT** exports.

## Quick Start (3 Steps)

1. **Start T4 GPU Worker (10 seconds):**
   - Upload `notebooks/Surya_Colab_GPU_Worker.ipynb` to Google Colab (`Runtime -> Change runtime type -> T4 GPU`) and run **Cell 1**.
   - Copy the printed **Remote GPU URL** (`https://xxxx.trycloudflare.com`) and **API Key** (`surya-...`).
2. **Launch Local Python Studio:**
   - **Windows:** Double-click `local-studio/Start-Remote-Studio-Windows.bat`
   - **Mac:** Double-click `local-studio/Start-Remote-Studio-Mac.command` *(first time: run `xattr -cr local-studio/` in Terminal if macOS Gatekeeper blocks it)*
3. **Connect & OCR:**
   - Click **Colab GPU URL** in the top bar -> paste URL & API Key -> **Save & Connect**.
   - Drag & drop your PDF! When finished, export `.docx` and run **Cell 2** in Colab (`runtime.unassign()`) to immediately release the GPU.

See [`docs/WORKFLOW-MY.md`](docs/WORKFLOW-MY.md) for the complete Burmese handbook.
