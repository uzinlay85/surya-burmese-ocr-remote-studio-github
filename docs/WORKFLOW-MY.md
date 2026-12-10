# Surya Burmese OCR Studio — စတင်တပ်ဆင်နည်းနှင့် အသုံးပြုနည်း အပြည့်အစုံ

ဤလမ်းညွှန်သည် **ပထမဆုံးအကြိမ် စတင်အသုံးပြုမည့်သူများ** အတွက် ကိုယ်ပိုင် Windows PC / MacBook ပေါ်တွင် CPU/RAM မလေးဘဲ (~1% CPU, ~80 MB RAM) **Google Colab / Kaggle Tesla T4 GPU** ကို ချိတ်ဆက်ကာ မြန်မာ/ပါဠိ/နိဿယ PDF စာအုပ်များကို OCR ဖတ်၍ **Pyidaungsu Word (`.docx`)** နှင့် **EPUB 3** ထုတ်ယူနိုင်ရန် အစအဆုံး ရေးသားထားသော လမ်းညွှန်ဖြစ်ပါသည်။

---

## ၁။ ပထမဆုံးတစ်ကြိမ်သာ ပြင်ဆင်ရန် (One-Time Setup)

### (က) GitHub မှ App ဖိုင်များ ဒေါင်းလုဒ်ဆွဲခြင်း
1. [GitHub Repository စာမျက်နှာ](https://github.com/uzinlay85/surya-burmese-ocr-remote-studio-github) သို့ သွားပါ။
2. အစိမ်းရောင် **`<> Code` → `Download ZIP`** ကို နှိပ်ပြီး ဒေါင်းလုဒ်ဆွဲကာ မိမိစက်ထဲသို့ Extract ဖြည်ထားပါ။ *(Git ရှိပါက `git clone https://github.com/uzinlay85/surya-burmese-ocr-remote-studio-github.git` ဖြင့် ဆွဲယူနိုင်ပါသည်။)*

### (ခ) Local PC / Mac တွင် Python ပြင်ဆင်ခြင်း
- **Windows:** [python.org](https://www.python.org/downloads/) မှ Python 3.10+ (3.11 သို့မဟုတ် 3.12) ကို Install လုပ်ပါ — Install လုပ်စဉ် **`Add python.exe to PATH`** ကို မဖြစ်မနေ အမှန်ခြစ်ပေးပါ။
- **Mac:** `python3` ပါပြီးသားဖြစ်ပါမည်။ ပထမဆုံးအကြိမ် Terminal တွင် `xattr -cr local-studio/` တစ်ကြိမ် Run ပေးပါ။

### (ဂ) ngrok Authtoken ထည့်ထားခြင်း (အထူးအကြံပြု — မပြတ်မတောက် အမြန်ဆုံးသုံးရန်)
Cloudflare Quick Tunnel သည် အခမဲ့ shared server ဖြစ်၍ တစ်ခါတစ်ရံ `HTTP 429` သို့မဟုတ် `530` ပြတ်တတ်ပါသည်။ **ngrok (Free Account)** ထည့်သုံးထားပါက တစ်မျက်နှာ ~၇–၁၀ စက္ကန့်ဖြင့် လုံးဝမပြတ်ဘဲ အမြန်ဆုံး ဖတ်နိုင်ပါသည်—
1. [dashboard.ngrok.com](https://dashboard.ngrok.com/get-started/your-authtoken) တွင် အခမဲ့ Account ဖွင့်ပြီး **Authtoken** ကို Copy ယူပါ။
2. Google Colab ဖွင့်ပြီး ဘယ်ဘက်ဘေးရှိ **Secrets (သော့ပုံ)** တွင် Name: `NGROK_AUTHTOKEN`၊ Value: *(Copy ယူထားသော token)* ကို ထည့်၍ **Notebook access** ခလုတ်ကို ဖွင့်ထားပါ။ *(Static domain ရှိပါက `NGROK_DOMAIN` ပါ ထည့်နိုင်ပါသည်။)*

*(မှတ်ချက် — Google Drive ထဲသို့ `llama-server` နှင့် Surya Burmese GGUF model များကို ကိုယ်တိုင် ရှာထည့်စရာမလိုပါ။ Colab Cell 1 ကို Run လိုက်သည်နှင့် `MyDrive/Surya_OCR/` ထဲသို့ အလိုအလျောက် တစ်ကြိမ် ဒေါင်းလုဒ်ဆွဲ သိမ်းဆည်းပေးသွားပါမည်။)*

---

## ၂။ နေ့စဉ် စာအုပ် OCR ဖတ်သည့် လုပ်ငန်းစဉ် (၃ ဆင့်တည်း)

### အဆင့် (၁) — Google Colab တွင် T4 GPU Worker ဖွင့်ပါ
1. [**Surya_Colab_GPU_Worker.ipynb ကို Colab တွင် တိုက်ရိုက်ဖွင့်ရန် နှိပ်ပါ**](https://colab.research.google.com/github/uzinlay85/surya-burmese-ocr-remote-studio-github/blob/main/notebooks/Surya_Colab_GPU_Worker.ipynb) *(သို့မဟုတ် Colab → File → Open notebook → GitHub မှ ရွေးဖွင့်ပါ)*။
2. အပေါ်မီနူးမှ **Runtime → Change runtime type → T4 GPU → Save** ကို ရွေးပါ။
3. **Cell 1** ဘေးရှိ Play (▶) ခလုတ်ကို နှိပ်ပါ—
   - ပထမဆုံးအကြိမ်တွင် `llama-server` (107 MB) နှင့် Surya Burmese model (840 MB) ကို Google Drive ထဲသို့ အလိုအလျောက် ဒေါင်းပေးပါမည် (~၁ မိနစ်)။ နောက်တစ်ကြိမ်များတွင် **၁၀ စက္ကန့်** အတွင်း တန်းတက်လာပါမည်။
   - ပြီးလျှင် အောက်ပါ ၂ ခု ထွက်လာပါမည် (`NGROK_AUTHTOKEN` ရှိပါက ngrok URL ထွက်လာမည်၊ မရှိပါက Cloudflare → `localhost.run` Auto-Fallback ဖြင့် ထွက်လာပါမည်)—
     - **Remote GPU URL** (ဥပမာ `https://xxxx.ngrok-free.dev` သို့မဟုတ် `https://xxxx.trycloudflare.com`)
     - **API Key** (`surya-xxxxxxxx`)

### အဆင့် (၂) — Local Python Studio ဖွင့်ပြီး ချိတ်ဆက်ပါ
1. **Windows:** ဖြည်ထားသော ဖိုဒါထဲမှ `local-studio\Start-Remote-Studio-Windows.bat` ကို Double-click ဖွင့်ပါ။ *(ပထမဆုံးအကြိမ်တွင် လိုအပ်သော Python library အနည်းငယ်ကို အလိုအလျောက် သွင်းပြီး Browser ၌ `http://127.0.0.1:8766` ပွင့်လာပါမည်။)*
   **Mac:** `local-studio/Start-Remote-Studio-Mac.command` ကို Double-click ဖွင့်ပါ။
2. Studio အပေါ်ဘားရှိ **`Colab GPU URL`** ခလုတ်ကို နှိပ်၍ Colab မှ **Remote GPU URL** နှင့် **API Key** ကို ကူးထည့်ပြီး **Save & Connect** နှိပ်ပါ (အစိမ်းရောင် **`Remote T4 GPU Ready (1x)`** ပေါ်လာပါမည်)။
   - **2× အမြန်နှုန်း လိုချင်ပါက:** ဒုတိယ Colab/Kaggle Worker တစ်ခုထပ်ဖွင့်ပြီး **Worker 2** တွင် ထည့်ချိတ်ပါက စာမျက်နှာ ၂ မျက်နှာ ပြိုင်ဖတ်ပေးပါမည်။
3. မိမိစက်ထဲက PDF စာအုပ်ကို Drag & Drop ဆွဲထည့်လိုက်ပါ — စာမျက်နှာတိုင်း Live တက်လာပြီး Local တွင် အလိုအလျောက် Save ဖြစ်သွားပါမည်။

### အဆင့် (၃) — စစ်ဆေး/သန့်စင်ပြီး Word / EPUB ထုတ်ပါ
စာအုပ်တစ်အုပ်လုံး ဖတ်ပြီးသွားလျှင် ညာဘက် panel ရှိ **Smart Book Tools** ကို အစဉ်အတိုင်း သုံးပါ—
1. **Auto-Detect Headers / Footers**: စာအုပ်တစ်အုပ်လုံးတွင် ထပ်ခါထပ်ခါ ပေါ်နေသော ခေါင်းစီးများ၊ တံဆိပ်တုံးစာများနှင့် စာမျက်နှာနံပါတ်များ (`Standalone Page Numbers`) ကို ရွေးချယ်ပြီး တစ်ချက်တည်း ဖယ်ရှား (Exclude) ပါ။
2. **Smart Check Scan (အမှားစစ်)**: စာကြောင်းထပ်နေခြင်း (repetition loop)၊ စာဗလာ/အလွန်နည်းနေခြင်းတို့ကို စစ်ဆေး၍ **`Check`** tab တွင် ဝင်စစ်ပြင်ဆင်ပါ။
3. **Normalize Myanmar Unicode**: မြန်မာယူနီကုဒ် အစီအစဉ်မမှန်မှုများကို တစ်အုပ်လုံး ညှိပါ။
4. **မာတိကာဇယား ပြုလုပ်ရန် (လိုအပ်ပါက):** မာတိကာစာမျက်နှာတွင် မာတိကာ block ကို ရွေး၍ **`Format as TOC Table (မာတိကာဇယား)`** နှိပ်ပါက ကပ်လျက် မာတိကာစာကြောင်းများကို 3-Column ဇယားအဖြစ် ပေါင်းစည်းပေးပါမည်။
5. **Export ထုတ်ရန်:** အပေါ်ညာဘက် **Export → Export Settings (Title / Author / Cover)…** တွင် စာအုပ်အမည်၊ ကျမ်းပြုဆရာတော်/စာရေးသူအမည် နှင့် မျက်နှာဖုံးစာမျက်နှာ (`Page 1` စသည်) ကို သတ်မှတ်ပြီး **Word (.docx — Pyidaungsu)** သို့မဟုတ် **EPUB** ထုတ်ယူပါ။ *(မျက်နှာဖုံးစာမျက်နှာကို `Cover Image Page` တွင် ရွေးထားပြီး စာကိုယ်ထဲ မပါစေလိုပါက Page 1 ကို `Skip` ရွေးထားနိုင်ပါသည်။)*
6. **GPU Quota မပိုကုန်စေရန်:** Colab သို့ ပြန်သွားပြီး **Cell 2** (`Stop Worker & Release Colab GPU Runtime`) ကို Run ပိတ်ပေးပါ။
7. **Local Studio ပိတ်ရန်:** Windows တွင် `local-studio\Stop-Remote-Studio-Windows.bat` ကို Double-click နှိပ်၍ သန့်သန့်ရှင်းရှင်း ပိတ်နိုင်ပါသည်။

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

## ၅။ စာအုပ်ဖိုင်များ သိမ်းသည့်နေရာ (PC နှင့် Mac အပြန်အလှန် ကူးရန်)
- **Windows:** `%LOCALAPPDATA%\SuryaBurmeseOCR\books\`
- **Mac:** `~/Library/Application Support/SuryaBurmeseOCR/books/`

---

## ၆။ Kaggle (https://www.kaggle.com/) တွင် Setup လုပ်နည်းနှင့် အသုံးပြုနည်း (အပတ်စဉ် 30 GPU Hours အခမဲ့)

Google Colab Quota ပြည့်သွားချိန် (သို့မဟုတ် Colab + Kaggle ၂ ခုပြိုင်ချိတ်ပြီး **2× မြန်နှုန်း** သုံးချင်ချိန်) တွင် Kaggle ၏ အခမဲ့ **Tesla T4 x2 GPU** ကို အောက်ပါအတိုင်း အသုံးပြုနိုင်ပါသည်—

### (က) ပထမဆုံးတစ်ကြိမ်သာ ပြင်ဆင်ရန် (Kaggle Account)
1. [kaggle.com](https://www.kaggle.com/) တွင် Account ဖွင့်ပြီး **Settings → Phone verification** တွင် ဖုန်းနံပါတ်ဖြင့် Verify လုပ်ထားပါ *(Verify လုပ်ပြီးမှ GPU နှင့် Internet ဖွင့်ခွင့်ရပါမည်)*။
2. Kaggle Notebook အသစ်တစ်ခု ဖန်တီးပါ (**Create → New Notebook** → **File → Import Notebook** မှ `notebooks/Surya_Colab_GPU_Worker.ipynb` ကို Upload / GitHub မှ Import လုပ်ပါ)။
3. ညာဘက်ဘေး **Notebook options / Session options** တွင်—
   - **Accelerator:** **`GPU T4 x2`** ကို ရွေးပါ။
   - **Internet:** **`On`** (အပြာရောင်) ဖွင့်ထားပါ။
4. **(အကြံပြု) ngrok Authtoken ထည့်ခြင်း:**
   - Kaggle Notebook အပေါ်ဘား **Add-ons → Secrets → Add a new secret** ကို နှိပ်ပါ။
   - Label: `NGROK_AUTHTOKEN` ၊ Value: *(ngrok dashboard မှ token)* ကို ထည့်ပြီး **Save** နှိပ်ကာ **Attach to notebook** (အမှန်ခြစ်) ဖွင့်ထားပါ။

### (ခ) Kaggle တွင် Run ပြီး Local Studio နှင့် ချိတ်နည်း
1. **Cell 1** ကို Run ပါ — Kaggle ၏ မြန်နှုန်းမြင့် server မှ `llama-server` (107 MB) နှင့် Surya Burmese model (840 MB) ကို ~၃၀ စက္ကန့်အတွင်း အလိုအလျောက် ဒေါင်းပြီး **Remote GPU URL** နှင့် **API Key** ထုတ်ပေးပါမည်။
2. Local Studio အပေါ်ဘား **`Colab GPU URL`** တွင် **Worker 1** (သို့မဟုတ် Colab နှင့် ပြိုင်ချိတ်လိုပါက **Worker 2**) ၌ ကူးထည့်ပြီး **Save & Connect** နှိပ်ပါ။
3. **အရေးကြီး (GPU Quota မကုန်စေရန်):** OCR ပြီးဆုံးပါက Kaggle Notebook ညာဘက်အပေါ်ရှိ **Power / Stop Session (■)** ခလုတ်ကို နှိပ်၍ Session ကို ပိတ်ပေးပါ။
