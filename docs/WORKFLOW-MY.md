# Surya Burmese OCR Studio — အပြည့်အစုံ Setup နှင့် အသုံးပြုနည်းလမ်းညွှန်

ဤစနစ်သည် Local PC / MacBook တွင် CPU/RAM မလေးဘဲ (~1% CPU, ~80 MB RAM) **Google Colab / Kaggle Tesla T4 GPU** ကို အဝေးထိန်း (Remote Tunnel) ဖြင့် ချိတ်ဆက်ကာ မြန်မာ/ပါဠိ/နိဿယ PDF စာအုပ်များကို OCR ဖတ်၍ **Pyidaungsu Word (`.docx`)** နှင့် **EPUB 3** ထုတ်ယူနိုင်သော 4-Column Book Studio ဖြစ်ပါသည်။

---

## ၁။ ပထမဆုံးတစ်ကြိမ်သာ ပြင်ဆင်ရန် (One-Time Setup)

### (က) Local PC / Mac တွင် Python ပြင်ဆင်ခြင်း
- **Windows:** [python.org](https://www.python.org/downloads/) မှ Python 3.10+ (3.11 / 3.12) သွင်းပါ (*"Add python.exe to PATH"* ကို အမှန်ခြစ်ပါ)။
- **Mac:** `python3` ပါပြီးသားဖြစ်ပါမည် (macOS Gatekeeper တားပါက Terminal တွင် `xattr -cr local-studio/` တစ်ကြိမ် Run ပါ)။

### (ခ) Google Drive Cache ဖိုဒါ (Colab ၁၀ စက္ကန့်အတွင်း တက်စေရန်)
Google Drive ထဲတွင် အောက်ပါဖိုင်များ ရှိနေရပါမည်—
- `MyDrive/Surya_OCR/_bin_t4/llama-server` (~107 MB — မရှိသေးပါက Cell 1 က GitHub Release `v1.0-t4-bin` မှ အလိုအလျောက် ဒေါင်းပေးပါမည်)
- `MyDrive/Surya_OCR/_models/` (`surya-ocr-burmese-Q8_0.gguf` + `surya-ocr-burmese-mmproj-F16.gguf` — မရှိသေးပါက Cell 1 က အလိုအလျောက် ဒေါင်းပေးပါမည်)

### (ဂ) ngrok Authtoken ထည့်ထားခြင်း (အထူးအကြံပြု — မပြတ်မတောက် အမြန်ဆုံးသုံးရန်)
Cloudflare Quick Tunnel သည် တစ်ခါတစ်ရံ `HTTP 429` သို့မဟုတ် `530` ပြတ်တတ်သဖြင့် **ngrok (Free Account)** သုံးထားပါက တစ်မျက်နှာ ~၇–၁၀ စက္ကန့်ဖြင့် လုံးဝမပြတ်ဘဲ အမြန်ဆုံး ဖတ်နိုင်ပါသည်—
1. [dashboard.ngrok.com](https://dashboard.ngrok.com/get-started/your-authtoken) တွင် Free Account ဖွင့်ပြီး **Authtoken** ကို Copy ယူပါ။
2. Google Colab ဘယ်ဘက်ဘေးရှိ **Secrets (သော့ပုံ)** တွင် Name: `NGROK_AUTHTOKEN`၊ Value: *(Copy ယူထားသော token)* ကို ထည့်ပြီး **Notebook access** ကို ဖွင့်ထားပါ။ *(Static domain ရှိပါက `NGROK_DOMAIN` ပါ ထည့်နိုင်ပါသည်။)*

---

## ၂။ နေ့စဉ် စာအုပ် OCR ဖတ်သည့် လုပ်ငန်းစဉ် (၃ ဆင့်တည်း)

### အဆင့် (၁) — Colab တွင် T4 GPU Worker ဖွင့်ပါ
1. Google Colab တွင် **File → Open notebook → GitHub** မှ `uzinlay85/surya-burmese-ocr-remote-studio-github` → `notebooks/Surya_Colab_GPU_Worker.ipynb` ကို ဖွင့်ပါ။
2. **Runtime → Change runtime type → T4 GPU** ဖြစ်ကြောင်း စစ်ပါ။
3. **Cell 1** ကို Run ပါ — `NGROK_AUTHTOKEN` ရှိပါက ngrok URL တန်းထွက်လာမည် (မရှိပါက Cloudflare → `localhost.run` Auto-Fallback ဖြင့် ထွက်လာပါမည်)—
   - **Remote GPU URL** (ဥပမာ `https://xxxx.ngrok-free.dev` သို့မဟုတ် `https://xxxx.trycloudflare.com`)
   - **API Key** (`surya-xxxxxxxx`)

### အဆင့် (၂) — Local Python Studio ဖွင့်ပြီး ချိတ်ဆက်ပါ
1. **Windows:** `local-studio/Start-Remote-Studio-Windows.bat` ကို Double-click ဖွင့်ပါ။ *(Browser တွင် `http://127.0.0.1:8766` အလိုအလျောက် ပွင့်လာပါမည်။)*
2. အပေါ်ဘားရှိ **Colab GPU URL** ခလုတ်ကို နှိပ်၍ URL နှင့် API Key ကို ထည့်ပြီး **Save & Connect** နှိပ်ပါ (အစိမ်းရောင် `Remote T4 GPU Ready (1x)` ပေါ်လာပါမည်)။
   - **2× အမြန်နှုန်း လိုချင်ပါက:** ဒုတိယ Colab/Kaggle Worker ကို **Worker 2** တွင် ထပ်ချိတ်နိုင်ပါသည်။
3. PDF စာအုပ်ကို Drag & Drop ဆွဲထည့်ပါ — စာမျက်နှာတိုင်း Live တက်လာပြီး Local တွင် အလိုအလျောက် Save ဖြစ်သွားပါမည်။

### အဆင့် (၃) — စစ်ဆေး/သန့်စင်ပြီး Export ထုတ်ပါ
စာအုပ်ပြီးဆုံးလျှင် ညာဘက် panel ရှိ **Smart Book Tools** ကို အစဉ်အတိုင်း သုံးပါ—
1. **Auto-Detect Headers / Footers**: စာအုပ်တစ်အုပ်လုံးတွင် ထပ်နေသော ခေါင်းစီးများ၊ တံဆိပ်တုံးစာများနှင့် စာမျက်နှာနံပါတ်များ (`Standalone Page Numbers`) ကို တစ်ချက်တည်း ဖယ်ရှား (Exclude) ပါ။
2. **Smart Check Scan (အမှားစစ်)**: စာကြောင်းထပ်နေခြင်း (repetition loop)၊ စာဗလာ/အလွန်နည်းနေခြင်းတို့ကို စစ်ဆေး၍ `Check` tab တွင် ဝင်စစ်ပါ။
3. **Normalize Myanmar Unicode**: မြန်မာယူနီကုဒ် အစီအစဉ်မမှန်မှုများကို တစ်အုပ်လုံး ညှိပါ။
4. **Export → Export Settings (Title / Author / Cover)…**: စာအုပ်အမည်၊ ကျမ်းပြုဆရာတော်/စာရေးသူအမည် နှင့် မျက်နှာဖုံးစာမျက်နှာ (`Page 1` စသည်) ကို ထည့်ပြီး **Word (.docx — Pyidaungsu)** သို့မဟုတ် **EPUB** ထုတ်ယူပါ။
5. **GPU Quota မပိုကုန်စေရန်:** Colab သို့ ပြန်သွားပြီး **Cell 2** (`Stop Worker & Release Colab GPU Runtime`) ကို Run ပိတ်ပေးပါ။
6. **Local Studio ပိတ်ရန်:** Windows တွင် `local-studio/Stop-Remote-Studio-Windows.bat` ကို Double-click နှိပ်၍ သန့်သန့်ရှင်းရှင်း ပိတ်နိုင်ပါသည်။

---

## ၃။ PDF Viewer & Keyboard Shortcuts
- **Zoom Controls:** `Fit` (စာမျက်နှာတစ်ခုလုံး အပြည့်ကြည့်ရန်)၊ `Width` (အကျယ်အပြည့်)၊ `− / +` (`8%–300%`) သို့မဟုတ် `Ctrl + Mouse Wheel`။
- **Shortcuts:** `↑ / ↓` စာမျက်နှာပြောင်းရန် · `Delete` ရွေးထားသော block ကို ဖယ်ရန် · `R` စာမျက်နှာကို OCR ပြန်ဖတ်ရန်။

---

## ၄။ အဖြစ်များသော ပြဿနာများနှင့် ဖြေရှင်းနည်း (Troubleshooting)
- **`HTTP 530 (error code 1033)` / `[WinError 10054]`:** Colab Tunnel ပြတ်သွားခြင်း ဖြစ်ပါသည် (ဖတ်ပြီးသား စာမျက်နှာများ မပျောက်ပါ)။ Colab တွင် Cell 1 ပြန် Run (သို့ `NGROK_AUTHTOKEN` သုံး) ပြီး URL အသစ်ကို `Colab GPU URL` တွင် ပြန်ထည့်ကာ **`Resume`** နှိပ်ပါ။
- **`Cloudflare status 429`:** Notebook ဗားရှင်းအသစ်က `localhost.run` သို့ အလိုအလျောက် ပြောင်းပေးပါမည် (သို့ `NGROK_AUTHTOKEN` ထည့်ထားပါက လုံးဝမဖြစ်ပါ)။
- **`OSError: [Errno 26] Text file busy: '/tmp/surya-worker/llama-server'`:** အရင် `llama-server` process မပိတ်သေး၍ ဖြစ်ပါသည်။ Colab မီနူးမှ **Runtime → Restart session** နှိပ်ပြီး Cell 1 ပြန် Run ပါ။
- **Colab တွင် GitHub Update အသစ် မပေါ်လျှင်:** Browser Refresh (`F5`) အစား **File → Open notebook → GitHub** မှ `notebooks/Surya_Colab_GPU_Worker.ipynb` ကို ပြန်ရွေးဖွင့်ပါ။

---

## ၅။ စာအုပ်ဖိုင်များ သိမ်းသည့်နေရာနှင့် GitHub Update
- **Windows:** `%LOCALAPPDATA%\SuryaBurmeseOCR\books\`
- **Mac:** `~/Library/Application Support/SuryaBurmeseOCR/books/`
- **GitHub Push (CMD):**
  ```cmd
  cd C:\path\to\surya-burmese-ocr-remote-studio-github
  git add .
  git commit -m "Update local-studio / docs"
  git push
  ```
