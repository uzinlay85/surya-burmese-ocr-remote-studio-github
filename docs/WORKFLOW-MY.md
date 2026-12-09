# Surya Burmese OCR — အပြည့်အစုံ လုပ်ငန်းစဉ်လမ်းညွှန် (Colab / Kaggle + Local Python GUI)

ဤလမ်းညွှန်သည် Local PC / MacBook တွင် CPU/RAM မလေးဘဲ (~1% CPU, ~80 MB RAM) **Google Colab / Kaggle အခမဲ့ Tesla T4 GPU** ကို တိုက်ရိုက်ချိတ်ဆက်၍ မြန်မာ/ပါဠိ/နိဿယ PDF စာအုပ်များကို အမြန် OCR ဖတ်ပြီး **Pyidaungsu Word (`.docx`)** ထုတ်ယူသည့် စနစ်တကျ လုပ်ငန်းစဉ်ဖြစ်ပါသည်။

---

## ၁။ ပထမဆုံးတစ်ကြိမ်သာ ပြင်ဆင်ရန် (One-Time Setup)

### (က) Google Drive Cache ဖိုဒါ (Colab ၁၀ စက္ကန့်အတွင်း တက်စေရန်)
Google Drive ထဲတွင် အောက်ပါဖိုင် ၂ မျိုး ရှိနေရပါမည်—
- `MyDrive/Surya_OCR/_bin_t4/llama-server` (~107 MB — T4 `sm_75` အတွက် compile ပြီးသား)
- `MyDrive/Surya_OCR/_models/` (`surya-ocr-burmese-Q8_0.gguf` + `surya-ocr-burmese-mmproj-F16.gguf` — မရှိသေးပါက Cell 1 က အလိုအလျောက် ၂၀ စက္ကန့်အတွင်း ဒေါင်းပေးပါမည်)

*(အကောင့်အသစ် ပြောင်းသုံးလျှင် `_bin_t4/llama-server` ၁ ဖိုင်တည်းကိုသာ အကောင့်အသစ် Drive ထဲ ကူးထည့်ထားရုံဖြင့် compile ထပ်စောင့်စရာ မလိုတော့ပါ။)*

### (ခ) Local PC / Mac တွင် Python 3.10+ ရှိထားရန်
- **Windows:** [python.org](https://www.python.org/downloads/) မှ Python 3.11/3.12 သွင်းပါ (*Add python.exe to PATH* ကို အမှန်ခြစ်ပါ)။
- **Mac:** `python3` ရှိပြီးသားဖြစ်ပါမည် (Terminal တွင် `xattr -cr local-studio/` တစ်ကြိမ် Run ထားပါ)။

---

## ၂။ နေ့စဉ် စာအုပ် OCR ဖတ်သည့် လုပ်ငန်းစဉ် (၃ ဆင့်တည်း)

### အဆင့် (၁) — Colab တွင် T4 GPU Worker ဖွင့်ပါ (၁၀ စက္ကန့်)
1. Google Colab တွင် `notebooks/Surya_Colab_GPU_Worker.ipynb` ကို ဖွင့်ပါ။
2. **Runtime → Change runtime type → T4 GPU → Save** ဖြစ်ကြောင်း စစ်ပါ (ညာဘက်အောက်တွင် `T4 (Python 3)` ပေါ်ရမည်)။
3. **Cell 1** ကို Run ပါ — ၁၀–၁၅ စက္ကန့်အတွင်း အောက်ပါအတိုင်း ထွက်လာပါမည်—
   - **Remote GPU URL:** `https://xxxx.trycloudflare.com`
   - **API Key:** `surya-xxxxxxxx`

### အဆင့် (၂) — Local Python Studio ဖွင့်ပြီး ချိတ်ဆက်ပါ
1. **Windows:** `local-studio/Start-Remote-Studio-Windows.bat` ကို Double-click ဖွင့်ပါ။
   **Mac:** `local-studio/Start-Remote-Studio-Mac.command` ကို Double-click ဖွင့်ပါ။
   *(Browser တွင် `http://127.0.0.1:8766` အလိုအလျောက် ပွင့်လာပါမည်။)*
2. အပေါ်ဘားရှိ **Colab GPU URL** ခလုတ်ကို နှိပ်၍ URL နှင့် API Key ကို ထည့်ပြီး **Save & Connect** နှိပ်ပါ။
   - **2× အမြန်နှုန်း လိုချင်ပါက:** ဒုတိယ Colab Account (သို့) Kaggle တွင် Worker တစ်ခုထပ်ဖွင့်ပြီး **Worker 2** အကွက်တွင် ထည့်ချိတ်ပါ — စာမျက်နှာ ၂ မျက်နှာ ပြိုင်ဖတ်ပေးပါမည်။
3. ကိုယ့်စက်ထဲက PDF စာအုပ်ကို Drag & Drop ဆွဲထည့်လိုက်ပါ — စာမျက်နှာတိုင်း Live တက်လာပြီး Local တွင် အလိုအလျောက် Save ဖြစ်သွားပါမည်။

### အဆင့် (၃) — စစ်ဆေး/Export ထုတ်ပြီး GPU ပြန်ပိတ်ပါ (အရေးကြီး)
1. စာမျက်နှာများ ပြီးဆုံးလျှင် 4-column Studio ထဲ၌ မူရင်းပုံနှင့် ယှဉ်စစ်ခြင်း၊ စာပြင်ခြင်း၊ `Remove from all pages` လုပ်ခြင်းများ ပြုလုပ်ပြီး **Export → Word (.docx)** (Pyidaungsu) ထုတ်ယူပါ။
2. **GPU Quota မပိုကုန်စေရန်:** Colab သို့ ပြန်သွားပြီး **Cell 2** (`runtime.unassign()`) ကို Run လိုက်ပါ — GPU Runtime ကို ချက်ချင်း ဖြုတ်ပိတ်ပေးပါမည်။

---

## ၃။ အကောင့် Quota ပြည့်သွားလျှင် ၅ စက္ကန့်အတွင်း ပြောင်းချိတ်နည်း
- Colab Account (၁) Quota ပြည့်သွားပါက Local Studio တွင် အလိုအလျောက် Pause ဖြစ်သွားပါမည် (ပြီးပြီးသား စာမျက်နှာများ မပျောက်ပါ)။
- Colab Account (၂) (သို့) Kaggle တွင် `Surya_Colab_GPU_Worker.ipynb` ကို ဖွင့်၍ URL + API Key အသစ်ယူပါ။
- Local Studio အပေါ်ဘား **Colab GPU URL** ထဲ URL အသစ်အစားထိုး → **Save & Connect** → **Resume** နှိပ်လိုက်ရုံဖြင့် ရပ်သွားသည့် စာမျက်နှာမှ ချက်ချင်း ဆက်ဖတ်သွားပါမည်။

---

## ၄။ စာအုပ်ဖိုင်များ သိမ်းသည့်နေရာ (PC နှင့် Mac အပြန်အလှန် ကူးရန်)
- **Windows:** `%LOCALAPPDATA%\SuryaBurmeseOCR\books\`
- **Mac:** `~/Library/Application Support/SuryaBurmeseOCR/books/`

---

## ၅။ GitHub တွင် သိမ်းဆည်းနည်း (Push to GitHub)
1. GitHub တွင် Repository အသစ်တစ်ခု ဖန်တီးပါ (ဥပမာ `surya-burmese-ocr-remote-studio` — Private သို့မဟုတ် Public)။
2. ဤ Zip ကို ဖြည်ထားသည့် ဖိုဒါထဲတွင် Terminal / PowerShell ဖွင့်ပြီး အောက်ပါအတိုင်း Run ပါ—

```bash
git init
git add .
git commit -m "Initial commit: Surya Burmese OCR Remote T4 GPU Studio"
git branch -M main
git remote add origin https://github.com/<YOUR_USERNAME>/surya-burmese-ocr-remote-studio.git
git push -u origin main
```
*(`.gitignore` ထဲတွင် `.venv/`, `*.gguf`, `*.pdf`, `remote_config.json`, `llama-server` တို့ကို ဖယ်ထုတ်ထားပြီးသားမို့ ဖိုင်အကြီးများနှင့် API Key များ GitHub ပေါ် မတက်သွားအောင် ကာကွယ်ပြီးသားဖြစ်ပါသည်။)*
