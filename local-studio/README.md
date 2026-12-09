# Surya Burmese OCR — Lightweight Remote GPU Studio (Windows & Mac)

Uses **~1% CPU and ~80 MB RAM** on your local PC/Mac (no 840 MB model, no local `llama-server`). All heavy OCR runs on **Google Colab or Kaggle free Tesla T4 GPU** via Cloudflare Quick Tunnel.

## Quick Start
1. Open **`Surya_Colab_GPU_Worker.ipynb`** in Google Colab (Runtime -> T4 GPU) and run **Cell 1** (~10 seconds).
2. Copy the printed **Remote GPU URL** (`https://xxxx.trycloudflare.com`) and **API Key** (`surya-...`).
3. On your PC/Mac:
   - **Windows:** Double-click `Start-Remote-Studio-Windows.bat`
   - **Mac:** Double-click `Start-Remote-Studio-Mac.command` *(if blocked by Gatekeeper, run `xattr -cr .` in Terminal once)*
4. Click **Colab GPU URL** in the top bar -> paste URL & API Key -> **Save & Connect**.
5. Drag & drop your PDF! Pages stream live, auto-save locally, and export directly to Pyidaungsu `.docx` / EPUB 3 / HTML / MD / TXT.
   - Tip: Add a **2nd Colab/Kaggle URL** as Worker 2 to OCR 2 pages at once (**2x speed**)!
