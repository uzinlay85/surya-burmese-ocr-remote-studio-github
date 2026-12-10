# Surya Burmese OCR — Remote T4 GPU Studio (Colab & Kaggle + Local Python GUI)

> **မြန်မာဘာသာ အသုံးပြုနည်း အပြည့်အစုံ (Beginner-to-Pro Guide):**
> 👉 [**docs/WORKFLOW-MY.md — စတင်တပ်ဆင်နည်းနှင့် အသုံးပြုနည်း အပြည့်အစုံ ဖတ်ရှုရန်**](https://github.com/uzinlay85/surya-burmese-ocr-remote-studio-github/blob/main/docs/WORKFLOW-MY.md)
>
> **1-Click Colab Worker:**
> 👉 [**Open `Surya_Colab_GPU_Worker.ipynb` in Google Colab**](https://colab.research.google.com/github/uzinlay85/surya-burmese-ocr-remote-studio-github/blob/main/notebooks/Surya_Colab_GPU_Worker.ipynb)

Ultra-lightweight **4-column Burmese / Pāḷi / Nissaya Book OCR Studio** running on your local Windows PC or MacBook (**~1% CPU, ~80 MB RAM**) while offloading 100% of heavy AI OCR compute to **Google Colab / Kaggle Tesla T4 GPUs**.

Powered by [`pndaza/surya-ocr-burmese-8bit-GGUF`](https://huggingface.co/pndaza/surya-ocr-burmese-8bit-GGUF) (~0.2–0.5% CER on scanned Burmese books, native table support).

## Repository Structure

```text
surya-burmese-ocr-remote-studio-github/
├── README.md                                  # Overview, Quick Start & Links
├── docs/
│   └── WORKFLOW-MY.md                         # ⭐ မြန်မာဘာသာ အပြည့်အစုံ Setup & User Guide
├── notebooks/
│   ├── Surya_Colab_GPU_Worker.ipynb           # ⭐ 1-Cell Colab/Kaggle T4 GPU Worker (Static URL/Key + Keep-Alive)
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
- **Zero-Popup Fast Start (`USE_GOOGLE_DRIVE = False` by default):** No Google Drive OAuth login popup on every launch — Cell 1 downloads the prebuilt Tesla T4 `llama-server` (`v1.0-t4-bin`) and Surya Burmese GGUF models directly to fast Colab VM storage in ~20–30 seconds *(tick `USE_GOOGLE_DRIVE` only if you prefer Drive caching)*.
- **100% Static URL & Fixed API Key (Secrets Support):** Save `NGROK_AUTHTOKEN`, `NGROK_DOMAIN` *(optional)*, and `SURYA_API_KEY` *(optional)* in Colab **Secrets** so your **Remote GPU URL** and **API Key** never change between sessions.
- **Built-in Keep-Alive Loop:** Keeps the Colab runtime alive while you work in other browser tabs or apps *(keep the Colab tab open; click Stop ■ + run Cell 2 when finished to save compute units)*.
- **3-Tier Auto-Fallback Tunnel:** Uses **ngrok** (if `NGROK_AUTHTOKEN` is saved in Colab Secrets), otherwise **Cloudflare Quick Tunnel**, with automatic fallback to **`localhost.run`** if Cloudflare hits `429`.
- **2× Parallel GPU Speed:** Paste **2 Remote GPU URLs** (e.g., Colab + Kaggle or 2 Colab accounts) in `Colab GPU URL` to OCR 2 pages simultaneously.
- **Full-Page PDF Viewer (`Fit` / `Width` Zoom):** Auto-fits entire scanned pages in view with interactive `data-bbox` overlays and zero-lag incremental page list for 600+ page books.
- **Smart Book Tools:**
  - **Auto-Detect Headers / Footers / Page Numbers:** One-click removal of repeating running heads and Myanmar/Arabic page numbers across the entire book.
  - **Smart Check Scan (အမှားစစ်):** Flags repetition loops, blank/short OCR pages, or unexpected script artifacts into the `Check` tab.
  - **Myanmar Unicode Normalizer:** Enforces canonical Myanmar Unicode coding order automatically and on demand.
  - **TOC Table Formatter:** Formats single-row or multi-row Burmese Table of Contents blocks into clean 3-column tables.
- **Rich Exporters with Metadata & Cover:** Export to **Pyidaungsu Word (`.docx`)**, **EPUB 3** (with cover image, title & author), **HTML**, **Markdown**, and **TXT**.

## Quick Start (3 Steps)

1. **Download this Repository to your PC/Mac:**
   - Click **Code → Download ZIP** (and extract it), or run:
     ```bash
     git clone https://github.com/uzinlay85/surya-burmese-ocr-remote-studio-github.git
     ```
2. **Start T4 GPU Worker in Google Colab:**
   - Open [`Surya_Colab_GPU_Worker.ipynb`](https://colab.research.google.com/github/uzinlay85/surya-burmese-ocr-remote-studio-github/blob/main/notebooks/Surya_Colab_GPU_Worker.ipynb) (`Runtime -> Change runtime type -> T4 GPU`).
   - *(Recommended for Static URL & Fixed Key)* In Colab **Secrets** (key icon on the left), add `NGROK_AUTHTOKEN`, `NGROK_DOMAIN`, and `SURYA_API_KEY`, and toggle **Notebook access** ON.
   - Run **Cell 1** and copy the printed **Remote GPU URL** and **API Key** (`surya-...`).
3. **Launch Local Studio, OCR & Export:**
   - **Windows:** Double-click `local-studio/Start-Remote-Studio-Windows.bat` (use `Stop-Remote-Studio-Windows.bat` when closing).
   - **Mac:** Double-click `local-studio/Start-Remote-Studio-Mac.command` *(first time: run `xattr -cr local-studio/` in Terminal if macOS Gatekeeper blocks it)*.
   - Click **Colab GPU URL** -> paste URL & API Key -> **Save & Connect**, then drag & drop your PDF!

📖 **အသေးစိတ် လမ်းညွှန်အပြည့်အစုံ (မြန်မာဘာသာ):** [https://github.com/uzinlay85/surya-burmese-ocr-remote-studio-github/blob/main/docs/WORKFLOW-MY.md](https://github.com/uzinlay85/surya-burmese-ocr-remote-studio-github/blob/main/docs/WORKFLOW-MY.md)
