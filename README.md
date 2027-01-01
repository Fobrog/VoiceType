<div align="center">

# 🎙️ VoiceType

### Fast, 100% Offline Voice Typing into Any Windows Input Field
### Быстрый оффлайн-голосовой ввод в любое поле на Windows

[![Platform](https://img.shields.io/badge/Windows-10%20%2F%2011%20x64-0078D6?style=for-the-badge&logo=windows&logoColor=white)](https://github.com/Fobrog/VoiceType/releases/latest)
[![Release](https://img.shields.io/github/v/release/Fobrog/VoiceType?style=for-the-badge&color=6366F1)](https://github.com/Fobrog/VoiceType/releases/latest)
[![Downloads](https://img.shields.io/github/downloads/Fobrog/VoiceType/total?style=for-the-badge&color=10B981)](https://github.com/Fobrog/VoiceType/releases/latest)
[![Engine](https://img.shields.io/badge/GPU-NVIDIA%20CUDA%20%7C%20AMD%20%26%20Intel%20Vulkan%20%7C%20CPU-F59E0B?style=for-the-badge)](https://github.com/Fobrog/VoiceType/releases/latest)
[![Privacy](https://img.shields.io/badge/Privacy-100%25%20Offline-22C55E?style=for-the-badge)](#)

<br>

### ⬇️ [Download VoiceType_Setup.exe (Latest Release)](https://github.com/Fobrog/VoiceType/releases/latest)

[🇬🇧 English](#-english) &nbsp;•&nbsp; [🇷🇺 Русский](#-русский) &nbsp;•&nbsp; [🌍 Other Languages](#-other-languages)

</div>

---

<a id="-english"></a>

## 🇬🇧 English

**VoiceType** turns your speech into text right inside **any** Windows app — browser search bars, Telegram, Discord, games, Word, Notion, VS Code, and more. Everything runs **locally on your NVIDIA GPU or CPU** via `faster-whisper`: no cloud APIs, no subscriptions, no internet required after setup, and zero voice data ever leaves your PC.

### ✨ Highlights

| Feature | What it gives you |
| :--- | :--- |
| ⚡ **Telegram TinyASR, GigaAM v4/v3, Parakeet v3 & 9 Whisper Models** | Ultra-fast ONNX engines (**Telegram TinyASR ~45–46 MB**, **Sber GigaAM v4 ~241 MB** RU+EN, **GigaAM v3 ~216 MB**, **Parakeet v3 ~630 MB**) + **NVIDIA CUDA**, **AMD/Intel Vulkan GPU**, and **CPU** — with one-click download & status right inside Settings |
| ✨ **Customizable Floating HUD (5 Presets, Shapes, Toggles & Live Preview)** | 60 FPS spring overlay with **Dot Scope / Wave / Bars / Minimal dot**, **Capsule / Rounded card / Thin edge bar** shapes, **Compact / Medium / Wide** sizes, **40–100% opacity**, quick presets (*Standard*, *No Mic*, *Wave Only*, *Thin Bar*, *Pro HUD*), and toggles for mic icon, status text, hotkey hint, recording timer, language badge, and border glow |
| 🔊 **8 Pleasant Sound Packs + Custom `.wav` & Volume** | Mechanical *Thock*, *Soft Drop*, *Minimal Click*, *Warm Wood*, *Crystal Chime*, *Analog*, *Pop*, *Classic*, or your own `.wav` files with a **0–100% volume slider** and live preview |
| ⌨️ **Hybrid Hotkey + Pre-Roll Buffer + Paste Last** | Hold to talk, **double-tap to lock** hands-free recording, **Esc** to cancel, **450 ms pre-roll** + **200 ms tail** so syllables are never clipped, and **`Ctrl+Alt+V`** to re-paste |
| 📝 **Word Replacements, Filler Cleanup & Searchable History** | Clean vocal fillers, set global or per-app word replacements & per-app Auto-Enter, and search **7-day local dictation history** |
| 🎨 **Modern Sidebar Settings + Custom Colors & Zoom** | Clean 6-tab sidebar layout, **9 color themes + 4 custom color pickers**, and live font zoom **80%–150%** (`A−` / `A+`) |
| 🌍 **Keyboard-Layout Mode & 10 UI Languages** | Automatically matches your active Windows keyboard layout (`RU` → Russian, `EN` → English, 40+ layouts) or Priority Language |
| 🎮 **0% Idle CPU, Smart VRAM Unload & Auto-Updates** | Frees GPU memory after 5 min idle for games, restores clipboard safely, auto-updates via GitHub, and uninstalls cleanly |

---

### 🚀 Quick Start

1. **Download** [**`VoiceType_Setup.exe`**](https://github.com/Fobrog/VoiceType/releases/latest) (~90 MB) from the **Releases** page.
2. **Run the installer:**
   - Pick any folder *(no administrator rights needed by default)*.
   - Confirm **NVIDIA GPU (CUDA)** or **CPU** mode *(auto-detected for your PC)*.
3. **First launch:** VoiceType shows a live **0–100% progress bar** while downloading the Whisper model (and CUDA runtime if on NVIDIA) directly into its own folder. Once it hits **100%**, you're ready!

> [!NOTE]
> **Windows SmartScreen:** Because VoiceType is a free open-source app without a paid Microsoft signing certificate, Windows may show *"Windows protected your PC"* on first run. Click **More info → Run anyway**.

---

### 🎙️ How to Use

1. Click into **any text field** (chat, search bar, document, game chat).
2. **Hold `Right Ctrl`** *(or click the floating microphone pill)* and speak.
3. **Release** — your text appears immediately with automatic punctuation!

| Action | Control |
| :--- | :--- |
| 🎤 **Dictate (Hybrid)** | Hold **`Right Ctrl`** to speak, or **double-tap** to lock hands-free recording (`Esc` cancels) |
| 🔁 **Paste Last Phrase** | Press **`Ctrl + Alt + V`** *(configurable in Settings)* |
| 📜 **Searchable History** | Tray menu → **Searchable history...** *(keeps 7 days by default)* |
| 🖱️ **Click-to-Talk** | Left-click the floating HUD pill |
| 🙈 **Hide / Show HUD** | Hover pill → click **`×`**, or **left-click** the tray mic icon |
| ⚙️ **Open Settings** | **Right-click** the floating pill or tray icon |
| 🔍 **Resize Settings Font** | **`A−` / `100%` / `A+`** buttons, **`Ctrl +` / `Ctrl −` / `Ctrl 0`**, or **`Ctrl + Wheel`** |

> [!TIP]
> Want messages sent automatically right after speaking? Enable **"Press Enter after pasting"** directly from the tray menu!

---

### 🧠 Speech Models (Telegram TinyASR, GigaAM v4/v3, Parakeet v3 & Whisper)

You can switch between **15 built-in models** anytime in **Settings → General**, see at a glance which models are already downloaded right inside the model dropdown (green check badge vs download icon + installed count), and download or remove models with one click *(language-specific models are automatically filtered by your interface or selected speech language)*:

| Model | Download Size | Speed | Best For |
| :--- | :---: | :---: | :--- |
| **`tinyasr-en-ru-uk`** *(RU / UK)* | **~46 MB** *(ONNX INT4)* | ⚡⚡⚡⚡⚡ Instant | Official Telegram TinyASR for Russian, English & Ukrainian — ultra-compact with punctuation, zero CUDA! |
| **`tinyasr-en-es-it-pt`** *(EN / ES / IT / PT)* | **~45 MB** *(ONNX INT4)* | ⚡⚡⚡⚡⚡ Instant | Official Telegram TinyASR for English, Spanish, Italian & Portuguese — ~45 MB on CPU |
| **`tinyasr-fr-de`** *(FR / DE)* | **~45 MB** *(ONNX INT4)* | ⚡⚡⚡⚡⚡ Instant | Official Telegram TinyASR for French & German — ~45 MB on CPU |
| **`gigaam-v4-e2e-rnnt`** *(RU / UK)* | **~241 MB** *(ONNX INT8)* | ⚡⚡⚡⚡⚡ Instant | Latest Sber GigaAM v4 (GigaChat) for Russian + English with punctuation & capitalization — no CUDA needed! |
| **`gigaam-v3-e2e-rnnt`** *(RU)* | **~216 MB** *(ONNX INT8)* | ⚡⚡⚡⚡⚡ Instant | Classic Sber GigaAM v3 (GigaChat) Russian ASR with built-in punctuation |
| **`parakeet-tdt-0.6b-v3`** | **~630 MB** *(ONNX INT8)* | ⚡⚡⚡⚡⚡ Instant | NVIDIA Parakeet v3 covering 25 European languages (incl. EN & RU) with punctuation, zero CUDA needed |
| **`large-v3-turbo-int8`** *(rec. GPU)* | ~770 MB *(547 MB Vulkan)* | ⚡⚡⚡⚡ Fastest GPU | 2× faster download & half VRAM, top accuracy across 99 languages |
| **`large-v3-turbo-ru`** *(Russian UI/speech)* | ~770 MB | ⚡⚡⚡⚡ Fast GPU | Fine-tuned specifically for Russian speech & punctuation |
| **`large-v3-turbo`** *(FP16)* | ~1.5 GB | ⚡⚡⚡ Fast GPU | Full-precision turbo model |
| **`large-v3`** | ~2.9 GB *(1.0 GB Vulkan)* | ⚡⚡ Heavy GPU | Maximum accuracy on tough accents & noisy audio |
| **`distil-large-v3.5`** *(English UI/speech)* | ~1.4 GB | ⚡⚡⚡⚡ Ultra-fast EN | Specialized ultra-fast English transcription |
| **`medium`** | ~1.4 GB *(514 MB Vulkan)* | ⚡⚡ Medium | High accuracy alternative |
| **`small`** *(rec. CPU)* | ~460 MB *(181 MB Vulkan)* | ⚡⚡⚡ Fast CPU | Laptops and PCs without dedicated GPU |
| **`base`** | ~140 MB *(57 MB Vulkan)* | ⚡⚡⚡⚡ Instant | Lightweight everyday typing |
| **`tiny`** | ~72 MB *(31 MB Vulkan)* | ⚡⚡⚡⚡⚡ Instant | Ultra-light / older PCs |

---

### ❓ FAQ

<details>
<summary><b>The first download is taking a few minutes — is that normal?</b></summary>

Yes! On the very first launch, VoiceType downloads the offline AI model (~500 MB on CPU, or ~1.5 GB model + ~1.2 GB CUDA runtime on NVIDIA) once into the app folder. You can watch the live percentage (`0–100%`) in the progress window. Every launch after that is completely offline and takes ~2–4 seconds.

</details>

<details>
<summary><b>What if Hugging Face is slow or blocked by my ISP?</b></summary>

VoiceType automatically falls back from Hugging Face Xet → direct HTTPS → public `hf-mirror.com` mirror. If a network error still happens, click **Retry** on the progress popup (or press your hotkey to retry).

</details>

<details>
<summary><b>How do I completely remove VoiceType and all downloaded models?</b></summary>

Open **Settings → Uninstall app...** or uninstall via **Windows Settings → Apps**. The uninstaller removes the app, shortcuts, startup entry, and offers to delete all downloaded Whisper models and CUDA libraries so zero leftover files remain.

</details>

---

<br>

<a id="-русский"></a>

## 🇷🇺 Русский

**VoiceType** позволяет диктовать текст голосом в **любом** окне Windows — поисковой строке браузера, Telegram, Discord, играх, Word, Notion, VS Code и других программах. Распознавание работает **полностью локально на вашей видеокарте NVIDIA или процессоре** через `faster-whisper`: без облачных API, подписок, интернета (после первой загрузки) и без отправки голоса на чужие серверы.

### ✨ Главные возможности

| Возможность | Что это даёт |
| :--- | :--- |
| ⚡ **Telegram TinyASR, GigaAM v4/v3, Parakeet v3 и 9 моделей Whisper** | Молниеносные ONNX-модели (**Telegram TinyASR всего ~46 МБ**, **Сбер GigaAM v4 / GigaChat ~241 МБ** для RU+EN, **GigaAM v3 ~216 МБ**, **Parakeet v3 ~630 МБ**) + **NVIDIA CUDA**, **AMD/Intel Vulkan GPU** и **CPU** — со скачиванием и статусом прямо в Настройках |
| ✨ **Настраиваемая плашка HUD (5 пресетов, формы, переключатели и предпросмотр)** | Плавная 60 FPS плашка с анимациями **Dot Scope / Волна / Столбики / Точка**, формами **Капсула / Карточка / Тонкая полоска**, размерами **Компактный / Средний / Широкий**, **непрозрачностью 40–100%**, быстрыми пресетами (*Стандарт*, *Без микрофона*, *Только волна*, *Полоска*, *Pro HUD*) и переключателями иконки микрофона, текста, клавиши, таймера, бейджа языка и свечения |
| 🔊 **8 приятных наборов звуков + свой `.wav` и громкость** | Механический *Thock*, *Мягкая капля*, *Клик*, *Дерево*, *Перезвон*, *Аналог*, *Поп*, *Классика* или свой `.wav` с **ползунком громкости 0–100%** и прослушиванием |
| ⌨️ **Гибридная клавиша + предзапись 450 мс + повтор вставки** | Удержание или **двойное нажатие для фиксации** без удержания, **`Esc`** для отмены, буфер **450 мс до нажатия + 200 мс хвост** и **`Ctrl+Alt+V`** для повторной вставки |
| 📝 **Автозамены слов, чистка слов-паразитов и история с поиском** | Очистка *«эээ / ммм / uh / um»*, глобальные и привязанные к программам замены слов, Авто-Enter по приложениям и **окно истории с поиском (7 дней)** |
| 🎨 **Современные Настройки с боковым меню, цветами и масштабом** | Аккуратные 6 вкладок без перегрузки, **9 готовых тем + 4 своих цвета** и масштаб шрифта **80%–150%** (`A−` / `A+`) |
| 🌍 **Язык по раскладке клавиатуры и 10 языков интерфейса** | Автоматически диктует на языке текущей раскладки Windows (`RU` → русский, `EN` → английский, 40+ раскладок) или через Приоритетный язык |
| 🎮 **0% нагрузки в фоне, освобождение VRAM и автообновление** | Через 5 минут простоя освобождает видеопамять для игр, бережно восстанавливает буфер обмена, обновляется с GitHub и удаляется без мусора |

---

### 🚀 Быстрый старт

1. **Скачайте** [**`VoiceType_Setup.exe`**](https://github.com/Fobrog/VoiceType/releases/latest) (~90 МБ) со страницы **Releases**.
2. **Запустите установщик:**
   - Выберите любую папку *(права администратора по умолчанию не нужны)*.
   - Выберите режим **NVIDIA GPU (CUDA)** или **Процессор (CPU)** *(установщик сам определит видеокарту и подставит лучший вариант)*.
3. **Первый запуск:** появится аккуратный **прогресс-бар (0–100%)** скачивания нейросети Whisper (и библиотек CUDA для NVIDIA) прямо внутрь папки программы. Как только дойдёт до **100%** — можно диктовать!

> [!NOTE]
> **Windows SmartScreen:** поскольку у бесплатного `.exe` нет платной цифровой подписи Microsoft, при первом запуске Windows может показать синее окно защиты. Нажмите **«Подробнее» → «Выполнить в любом случае»**.

---

### 🎙️ Как пользоваться

1. Поставьте курсор в **любое текстовое поле** (чат, поиск, документ, игра).
2. **Зажмите `Правый Ctrl`** *(или нажмите плавающую кнопку микрофона)* и произнесите фразу.
3. **Отпустите** — текст сразу вставится с автоматическими знаками препинания!

| Действие | Управление |
| :--- | :--- |
| 🎤 **Диктовать (гибридный режим)** | Зажать **`Правый Ctrl`** для диктовки или **нажать дважды** для фиксации без удержания (`Esc` — отмена) |
| 🔁 **Вставить последнюю фразу** | Нажать **`Ctrl + Alt + V`** *(настраивается в Настройках)* |
| 📜 **Поиск по истории диктовок** | Меню трея → **История диктовок (поиск)...** *(хранится 7 дней)* |
| 🖱️ **Диктовать мышкой** | Левый клик по плавающей плашке микрофона |
| 🙈 **Скрыть / показать плашку** | Навести на плашку → нажать **`×`** или **левый клик** по микрофону в трее |
| ⚙️ **Открыть Настройки** | **Правый клик** по плавающей плашке или по значку в трее (возле часов) |
| 🔍 **Изменить шрифт Настроек** | Кнопки **`A−` / `100%` / `A+`**, **`Ctrl +` / `Ctrl −` / `Ctrl 0`** или **`Ctrl + колёсико`** |

> [!TIP]
> Чтобы сообщения в чатах отправлялись сразу после диктовки, включите галочку **«Нажимать Enter после вставки»** прямо в меню трея!

---

### 🧠 Модели распознавания (Telegram TinyASR, GigaAM v4/v3, Parakeet v3 и Whisper)

В **Настройках → Основные** доступно **15 моделей** на выбор — прямо в выпадающем списке сразу видно, какие модели уже скачаны (зелёный значок и бейдж **«Скачана»** против значка загрузки), показан счётчик скачанных моделей, есть кнопка **«Скачать»** с прогресс-баром и кнопка удаления *(специализированные языковые модели показываются автоматически под язык интерфейса или выбранный язык речи)*:

| Модель | Размер | Скорость | Кому подходит |
| :--- | :---: | :---: | :--- |
| **`tinyasr-en-ru-uk`** *(для RU / UK)* | **~46 МБ** *(ONNX INT4)* | ⚡⚡⚡⚡⚡ Мгновенно | Официальная модель **Telegram TinyASR** (RU + EN + UK) со знаками препинания — весит всего 46 МБ, летает на любом CPU! |
| **`tinyasr-en-es-it-pt`** *(для EN / ES / IT / PT)* | **~45 МБ** *(ONNX INT4)* | ⚡⚡⚡⚡⚡ Мгновенно | Telegram TinyASR для английского, испанского, итальянского и португальского (~45 МБ) |
| **`tinyasr-fr-de`** *(для FR / DE)* | **~45 МБ** *(ONNX INT4)* | ⚡⚡⚡⚡⚡ Мгновенно | Telegram TinyASR для французского и немецкого (~45 МБ) |
| **`gigaam-v4-e2e-rnnt`** *(для RU / UK)* | **~241 МБ** *(ONNX INT8)* | ⚡⚡⚡⚡⚡ Мгновенно | Новейшая модель от **Сбера / GigaChat (GigaAM v4)** для русского и английского со знаками — без CUDA! |
| **`gigaam-v3-e2e-rnnt`** *(для RU)* | **~216 МБ** *(ONNX INT8)* | ⚡⚡⚡⚡⚡ Мгновенно | Классическая русская модель **Сбер / GigaChat (GigaAM v3)** со знаками препинания |
| **`parakeet-tdt-0.6b-v3`** | **~630 МБ** *(ONNX INT8)* | ⚡⚡⚡⚡⚡ Мгновенно | NVIDIA Parakeet v3 на 25 языков (RU + EN и др.) со знаками, без CUDA |
| **`large-v3-turbo-int8`** *(реком. GPU)* | ~770 МБ *(547 МБ Vulkan)* | ⚡⚡⚡⚡ Быстро | В 2× быстрее скачивается и меньше VRAM, топ-точность на 99 языках |
| **`large-v3-turbo-ru`** *(для RU)* | ~770 МБ | ⚡⚡⚡⚡ Быстро | Дообучена специально под русский язык и пунктуацию |
| **`large-v3-turbo`** *(FP16)* | ~1.5 ГБ | ⚡⚡⚡ Быстро | Полная точность FP16 |
| **`large-v3`** | ~2.9 ГБ *(1.0 ГБ Vulkan)* | ⚡⚡ Мощный GPU | Максимальная точность для сложного аудио и акцентов |
| **`distil-large-v3.5`** *(для EN)* | ~1.4 ГБ | ⚡⚡⚡⚡ Супер-EN | Сверхбыстрая модель специально для английского |
| **`medium`** | ~1.4 ГБ *(514 МБ Vulkan)* | ⚡⚡ Средне | Альтернатива высокой точности |
| **`small`** *(реком. CPU)* | ~460 МБ *(181 МБ Vulkan)* | ⚡⚡⚡ Быстро на CPU | Ноутбуки и ПК без отдельной видеокарты |
| **`base`** | ~140 МБ *(57 МБ Vulkan)* | ⚡⚡⚡⚡ Мгновенно | Лёгкая повседневная модель |
| **`tiny`** | ~72 МБ *(31 МБ Vulkan)* | ⚡⚡⚡⚡⚡ Мгновенно | Ультралёгкая для слабых ПК |

---

### ❓ Частые вопросы

<details>
<summary><b>Первый запуск качает модель несколько минут — это нормально?</b></summary>

Да! При самом первом запуске VoiceType один раз скачивает оффлайн-нейросеть (~500 МБ на CPU или ~1.5 ГБ модель + ~1.2 ГБ CUDA на NVIDIA) прямо в папку программы — точные проценты (`0–100%`) видны в окне загрузки. Все последующие запуски работают полностью оффлайн за ~2–4 секунды.

</details>

<details>
<summary><b>Что делать, если провайдер тормозит или блокирует Hugging Face?</b></summary>

VoiceType сам автоматически переключается по цепочке: обычный Hugging Face → прямой HTTPS без Xet → публичное зеркало `hf-mirror.com`. Если интернет всё же прервался, нажмите **«Повторить»** в окне загрузки (или просто нажмите клавишу записи).

</details>

<details>
<summary><b>Как полностью удалить программу вместе со скачанными моделями?</b></summary>

Нажмите **Настройки → Удалить приложение...** или удалите через стандартную **«Установку и удаление программ» Windows**. Деинсталлятор удалит программу, ярлыки, автозапуск и предложит удалить скачанные модели Whisper и библиотеки CUDA — на диске не останется лишних файлов.

</details>

---

### 🔐 Security & Code Signing Policy

- **License:** [MIT License](LICENSE) — 100% open-source, no closed-source modules, telemetry, or adware.
- **Build provenance:** Official release installers (`VoiceType_Setup.exe`) and SHA-256 checksums (`SHA256SUMS.txt`) are built exclusively by automated [GitHub Actions](.github/workflows/release.yml) from signed/tagged commits in `Fobrog/VoiceType`.
- **Code signing:** Free open-source Windows code signing is configured for [SignPath.io](https://signpath.io), with certificates provided by the [SignPath Foundation](https://signpath.org) (`VoiceType_Setup.exe` release builds only; third-party runtime downloads are not re-signed). Maintainer & release approver: `Fobrog`.

---

<a id="-other-languages"></a>

<details>
<summary><b>🌍 Other Languages — Español • Deutsch • Français • Português • 中文 • 日本語 • Українська • Türkçe</b></summary>

| Language | Quick Summary |
| :--- | :--- |
| 🇪🇸 **Español** | Dictado por voz 100% local para Windows 10/11 (NVIDIA GPU o CPU). Descarga [`VoiceType_Setup.exe`](https://github.com/Fobrog/VoiceType/releases/latest), mantén pulsado **Ctrl derecho** en cualquier campo y habla. Interfaz en 10 idiomas y 99 idiomas con Whisper. |
| 🇩🇪 **Deutsch** | 100 % lokale Offline-Spracheingabe für Windows 10/11 (NVIDIA GPU oder CPU). [`VoiceType_Setup.exe`](https://github.com/Fobrog/VoiceType/releases/latest) herunterladen, **Rechte Strg** gedrückt halten und sprechen. 10 Oberflächen- & 99 Erkennungssprachen. |
| 🇫🇷 **Français** | Dictée vocale 100 % locale hors ligne pour Windows 10/11 (GPU NVIDIA ou CPU). Téléchargez [`VoiceType_Setup.exe`](https://github.com/Fobrog/VoiceType/releases/latest), maintenez **Ctrl droit** dans n'importe quel champ et parlez. 10 langues d'interface, 99 langues Whisper. |
| 🇧🇷 **Português** | Digitação por voz 100% offline para Windows 10/11 (GPU NVIDIA ou CPU). Baixe [`VoiceType_Setup.exe`](https://github.com/Fobrog/VoiceType/releases/latest), segure **Ctrl direito** em qualquer campo e fale. 10 idiomas na interface e 99 idiomas no Whisper. |
| 🇨🇳 **中文** | 适用于 Windows 10/11 的 100% 本地离线语音输入工具（支持 NVIDIA GPU 与 CPU）。下载 [`VoiceType_Setup.exe`](https://github.com/Fobrog/VoiceType/releases/latest)，在任意输入框按住 **右 Ctrl** 说话即可。支持 10 种界面语言与 99 种 Whisper 语音识别。 |
| 🇯🇵 **日本語** | Windows 10/11 向けの完全ローカル音声入力アプリ（NVIDIA GPU・CPU 対応）。[`VoiceType_Setup.exe`](https://github.com/Fobrog/VoiceType/releases/latest) をインストールし、任意の入力欄で **右 Ctrl** を押しながら話すだけ。10 言語 UI・99 言語認識対応。 |
| 🇺🇦 **Українська** | 100% локальне офлайн голосове введення для Windows 10/11 (NVIDIA GPU або CPU). Завантаж [`VoiceType_Setup.exe`](https://github.com/Fobrog/VoiceType/releases/latest), затисни **Правий Ctrl** у будь-якому полі та говори. 10 мов інтерфейсу та 99 мов Whisper. |
| 🇹🇷 **Türkçe** | Windows 10/11 için %100 yerel çevrimdışı sesle yazma (NVIDIA GPU veya CPU). [`VoiceType_Setup.exe`](https://github.com/Fobrog/VoiceType/releases/latest) dosyasını kurun, herhangi bir metin alanında **Sağ Ctrl** tuşuna basılı tutup konuşun. 10 arayüz ve 99 Whisper dili. |

</details>
