# Surya Burmese OCR — Remote T4 GPU Studio

မြန်မာ၊ ပါဠိ နှင့် နိဿယ PDF စာအုပ်ကြီးများကို **Cloud GPU (Google Colab / Kaggle T4)** ဖြင့် OCR ဖတ်ရှုပြီး Local PC ပေါ်တွင် ပေါ့ပေါ့ပါးပါး တည်းဖြတ်/စာလုံးပေါင်းစစ်ဆေး/Word & EPUB ထုတ်ယူနိုင်သော Studio ဖြစ်ပါသည်။

---

## ရည်ရွယ်ချက် (Purpose)

Local PC များတွင် RAM နှင့် GPU အရင်းအမြစ် နည်းပါးသဖြင့် ကြီးမားသော မြန်မာ/ပါဠိ PDF စာအုပ်များကို ကိုယ်ပိုင်စက်ပေါ်၌ OCR run ရန် အခက်အခဲရှိသူများအတွက် **Cloud GPU (Colab / Kaggle T4)** ကို ချိတ်ဆက်အသုံးပြုပြီး လိုအပ်သူတိုင်း အဆင်ပြေလွယ်ကူစွာ စာအုပ်ဒစ်ဂျစ်တယ် ပြုလုပ်နိုင်ရန် ရည်ရွယ်တည်ဆောက်ထားခြင်း ဖြစ်ပါသည်။

---

## လမ်းညွှန်စာမျက်နှာများ (Documentation)

- 📖 **[Setup Guide — တပ်ဆင်နည်းနှင့် Cloud GPU ချိတ်ဆက်နည်း](docs/SETUP_GUIDE.md)**
- 📘 **[User Guide — App အသုံးပြုနည်း အပြည့်အစုံနှင့် Keyboard Shortcuts](docs/USER_GUIDE.md)**

---

## အဓိက စွမ်းဆောင်ရည်များ (Key Features)

### 1. Remote Cloud GPU OCR & Multi-Worker Queue
- **Zero Local GPU/RAM Load**: Local တွင် ပေါ့ပါးသော Python GUI server (`127.0.0.1:8766`) သာ run ပြီး AI OCR ကို Colab / Kaggle T4 GPU (1–2 Workers + Concurrency) ပေါ်တွင် တွက်ချက်ပါသည်။
- **Auto-Retry & Worker Quarantine**: Tunnel ပြတ်တောက်မှု (`429/5xx/timeout`) များအတွက် 3 ကြိမ် exponential backoff auto-retry ပါဝင်ပြီး GPU worker တစ်လုံး ရပ်သွားပါက ကျန် worker ဖြင့် စာအုပ်မရပ်ဘဲ ဆက်လက်ဖတ်ရှုပေးပါသည်။

### 2. PDFlah-Style 4-Column Proofreading Workspace
- **Pages | Contents Sidebar**: စာမျက်နှာ Thumbnail များ၊ `All / Check / Edited / Verified` filter များ၊ နှင့် **Contents** (Chapter / Heading / Section) မာတိကာ ညွှန်တံ။
- **Start Page Number & Go Page (`G`)**: စာအုပ်၏ မူရင်းပုံနှိပ်စာမျက်နှာ (`Start: PDF [7] = # [1]`) သတ်မှတ်ပြီး `Go p.` တွင် အင်္ဂလိပ်/မြန်မာဂဏန်း (`120` / `၁၂၀`) ဖြင့် တိုက်ရိုက် ခုန်ကူးနိုင်ပါသည်။
- **600+ Page Pro UX**: `✓ Verify & Next (V)`, နောက်ဆုံးကြည့်ခဲ့သည့် စာမျက်နှာ (`last_page`) မှ အလိုအလျောက် ပြန်ဖွင့်ပေးခြင်း၊ Focus Mode (`F`) နှင့် Pane Toggle (`P`, `I`) တို့ ပါဝင်ပါသည်။

### 3. 3-Mode Burmese & Pāḷi Spell Check
- **Local Mode (`⚙ Local Rules`)**: **OCR Visual Rules** (`စ/ဓ`, `တ/ထ`, `မ/ပ` နှင့် သင်္ကေတထပ်ခြင်း), **Myanmar WordDict + ပါဠိ/ဓမ္မ Whitelist**, နှင့် **SymSpell** တို့ကို မိမိစိတ်ကြိုက် ရွေးချယ်စစ်ဆေးနိုင်ပါသည်။
- **saturngod Mode**: [`saturngod/myanmar_spelling_checker`](https://huggingface.co/saturngod/myanmar_spelling_checker) စနစ်တစ်ခုတည်းဖြင့် သီးသန့် စစ်ဆေးနိုင်ပါသည်။
- **✨ AI Mode (Gemini API)**: Context-aware မြန်မာ + ပါဠိ + နိဿယ စာလုံးပေါင်းစစ်ဆေးမှု (Live Model Auto-ranking, `Recheck (Skip Fixed)`, စာမျက်နှာ `X/Y` progress)။
- **Keyboard Proofreading Loop**: `N` (Next Issue), `Enter` (Accept), `I` (Ignore), `V` (Verify & Next Page), `+ Global Dict` (စာအုပ်အားလုံးအတွက် မှတ်သားခြင်း)။

### 4. Smart Book Tools & Exports
- **Smart Cleanup**: Running-head / Page number ဖယ်ရှားခြင်း၊ Auto-Classify Headings၊ Global Find & Replace၊ Myanmar Unicode Normalization။
- **Export Formats**: **Word (`.docx`)**, **Chapters ZIP (`_chapters.zip`)**, **EPUB (`.epub`)**, **HTML**, **Markdown (`.md`)**, **Plain Text (`.txt`)** (Title, Author, Cover, Running Header/Footer နှင့် Page Number စတင်မည့်နေရာ စိတ်ကြိုက်ချိန်ညှိနိုင်သည်)။

### 5. Data Safety & Local Security
- **Atomic Save + Backup**: `project.json` ကို `.tmp` + `fsync` + `.bak` ဖြင့် atomic သိမ်းဆည်းပြီး corrupt ဖြစ်ပါက `.bak` မှ အလိုအလျောက် ပြန်ဆယ်ယူပေးပါသည်။
- **Local Security**: `Host` (`127.0.0.1`/`localhost`) စစ်ဆေးခြင်း၊ `Origin`/`Referer` CSRF ကာကွယ်ခြင်း၊ `book_id` validation နှင့် Masked API Key များ ပါဝင်ပါသည်။

---

## အညွှန်းနှင့် အကိုးအကားများ (Credits & References)

ဤ Studio ကို **AI Agent** ၏ အကူအညီဖြင့် ပူးပေါင်းရေးသား တည်ဆောက်ထားခြင်း ဖြစ်ပြီး အောက်ပါ မူရင်း Project နှင့် Model များကို ကျေးဇူးတင်စွာ အခြေခံအသုံးပြုထားပါသည် —

| Component | Source / Reference |
| :--- | :--- |
| **UI & Workflow Inspiration** | **Saturngod** — **PDFlah** |
| **Burmese / Pāḷi OCR Model** | [pndaza/surya-ocr-burmese-8bit-GGUF](https://huggingface.co/pndaza/surya-ocr-burmese-8bit-GGUF) |
| **Burmese Spell Check Model** | [saturngod/myanmar_spelling_checker](https://huggingface.co/saturngod/myanmar_spelling_checker) |
| **Burmese Word Dictionary** | [myanmartools/myanmar-words](https://github.com/myanmartools/myanmar-words) |
| **AI Context Proofreading** | Google Gemini API (`aistudio.google.com`) |
| **Repository** | [uzinlay85/surya-burmese-ocr-remote-studio-github](https://github.com/uzinlay85/surya-burmese-ocr-remote-studio-github) |
