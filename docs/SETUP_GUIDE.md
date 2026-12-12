# Setup Guide — တပ်ဆင်နည်းနှင့် Cloud GPU ချိတ်ဆက်နည်း

[← Back to README](../README.md) · [User Guide (အသုံးပြုနည်း) →](USER_GUIDE.md)

---

## ၁။ လိုအပ်ချက်များ (Requirements)

- **Local PC**: Windows 10/11 (သို့) macOS, **Python 3.10+** (Windows တွင် `Add Python to PATH` ဖွင့်ထားရန်), RAM 2–4 GB ခန့်သာ လိုအပ်ပါသည်။
- **Cloud GPU (အခမဲ့)**: Google Colab (သို့) Kaggle Notebook (Tesla T4 GPU)။
- *(Optional)* Gemini AI Spell Check အတွက် [Google AI Studio](https://aistudio.google.com/) မှ Gemini API Key။

---

## ၂။ Local Studio ဒေါင်းလုဒ်လုပ်၍ စတင်ခြင်း

### Repository ရယူခြင်း
```cmd
git clone https://github.com/uzinlay85/surya-burmese-ocr-remote-studio-github.git
cd surya-burmese-ocr-remote-studio-github
```

### Windows တွင် ဖွင့်ခြင်း
- Folder ထဲရှိ **`Start-Remote-Studio-Windows.bat`** (သို့မဟုတ် `local-studio\Start-Remote-Studio-Windows.bat`) ကို Double-click နှိပ်၍ ဖွင့်ပါ။
- ပထမဆုံးအကြိမ်တွင် `.venv` ကို အလိုအလျောက် တည်ဆောက်ပြီး လိုအပ်သော package များ (`pypdfium2`, `pillow`, `python-docx`, `beautifulsoup4`, `symspellpy`, `myanmar-words`, `huggingface_hub`) ကို သွင်းပေးပါမည်။
- ပြီးပါက Browser တွင် **`http://127.0.0.1:8766`** အလိုအလျောက် ပွင့်လာပါမည်။
- Server ပိတ်လိုပါက **`Stop-Remote-Studio-Windows.bat`** ကို နှိပ်ပါ။

### macOS တွင် ဖွင့်ခြင်း
- **`Start-Remote-Studio-Mac.command`** ကို Double-click နှိပ်၍ ဖွင့်ပါ။

---

## ၃။ Cloud GPU (Colab / Kaggle T4) ချိတ်ဆက်ခြင်း

1. `notebooks/` folder ထဲရှိ Colab / Kaggle Notebook ကို ဖွင့်ပြီး GPU (`T4`) ရွေးချယ်၍ Run ပါ။
2. Notebook မှ ထွက်လာသော **Cloudflare Tunnel URL** (ဥပမာ `https://xxxx.trycloudflare.com`) နှင့် API Key (ရှိပါက) ကို Copy ကူးပါ။
3. Local Studio ညာဘက်အပေါ်ရှိ **`Colab GPU URL`** ခလုတ်ကို နှိပ်ပါ။
4. **Worker 1** (နှင့် ရှိပါက **Worker 2**) URL နေရာတွင် ထည့်ပြီး **`Test`** → **`Save & Verify`** နှိပ်ပါ။
5. အပေါ်ဘားတွင် **`Remote GPU Online`** (အစိမ်းရောင်) ဖြစ်သွားပါက PDF တင်၍ OCR စတင်နိုင်ပါပြီ။

---

## ၄။ Gemini API ချိတ်ဆက်ခြင်း (Optional — AI Spell Check)

1. အပေါ်ဘားရှိ **`✨ Gemini API`** ခလုတ်ကို နှိပ်ပါ။
2. Google AI Studio မှ ရရှိထားသော API Key (`AIzaSy...`) ကို ထည့်ပြီး **`Load Models`** ကို နှိပ်ပါ။
3. စာလုံးစစ်ဆေးရန် အသင့်တော်ဆုံး Model ကို အပေါ်ဆုံးတွင် အလိုအလျောက် ရွေးချယ်ပေးပါမည်။ **`Save`** နှိပ်၍ သိမ်းဆည်းပါ။
4. API Key ကို သင့်စက်ထဲရှိ Local AppData (`gemini_config.json`) တွင်သာ သိမ်းဆည်းပြီး Delete / Change အချိန်မရွေး ပြုလုပ်နိုင်ပါသည်။

---

## ၅။ Update တင်ခြင်းနှင့် မှတ်ချက်များ

- **GitHub မှ Update ဆွဲခြင်း**:
  ```cmd
  git pull
  ```
  ထို့နောက် Server ကို ပိတ်၍ ပြန်ဖွင့်ပြီး Browser တွင် **`Ctrl + Shift + R`** (Hard Refresh) နှိပ်ပါ။
- **Windows တွင် KenLM မှတ်ချက်**:
  - `saturngod/myanmar_spelling_checker` ၏ `KenLM` module သည် Windows တွင် Microsoft C++ Build Tools (~4–6 GB) လိုအပ်ပါသည်။
  - Build Tools မသွင်းလိုပါက KenLM မပါဘဲ **`saturngod` (SymSpell)**, **`Local` (OCR Rules + WordDict + SymSpell)**, နှင့် **`✨ AI (Gemini)`** စနစ်များဖြင့် အပြည့်အဝ အသုံးပြုနိုင်ပါသည်။
- **Project Data သိမ်းဆည်းရာနေရာ**:
  - Windows: `%LOCALAPPDATA%\SuryaBurmeseOCR\books\`
  - macOS: `~/Library/Application Support/SuryaBurmeseOCR/books/`
