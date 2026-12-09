# Surya Burmese OCR — Lightweight Remote GPU Studio (Windows & Mac)

Uses **~1% CPU and ~80 MB RAM** on your local PC/Mac (no 840 MB model, no local `llama-server`). All heavy OCR runs on **Google Colab or Kaggle Tesla T4 GPU**.

## Quick Start
1. Open **`notebooks/Surya_Colab_GPU_Worker.ipynb`** in Google Colab (`Runtime -> T4 GPU`), optionally add `NGROK_AUTHTOKEN` to Colab Secrets, and run **Cell 1**.
2. Copy the printed **Remote GPU URL** and **API Key** (`surya-...`).
3. On your PC/Mac:
   - **Windows:** Double-click `Start-Remote-Studio-Windows.bat` (use `Stop-Remote-Studio-Windows.bat` to stop cleanly)
   - **Mac:** Double-click `Start-Remote-Studio-Mac.command` *(if blocked by Gatekeeper, run `xattr -cr .` in Terminal once)*
4. Click **Colab GPU URL** in the top bar -> paste URL & API Key -> **Save & Connect**.
5. Drag & drop your PDF! Use **Fit/Width** zoom, **Auto-Detect Headers / Footers**, **Smart Check Scan**, **Normalize Myanmar Unicode**, and **Export Settings** to export Pyidaungsu `.docx` or EPUB 3.
