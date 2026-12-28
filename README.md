[English](#voicetype--local-offline-voice-typing-for-windows) | [Русский](#voicetype--локальный-голосовой-ввод-в-любое-поле-на-windows)

# VoiceType — Local Offline Voice Typing for Windows

**VoiceType** is a fast offline voice-typing desktop app that works in any Windows 10/11 input field: browser search bars, Telegram, Discord, games, Word, VS Code, and any other program.
Speech recognition runs **100% locally** on an **NVIDIA GPU (CUDA)** or regular **CPU** powered by `faster-whisper` — no cloud APIs, no subscriptions, and no voice data ever leaves your PC.

---

## Download & Install (Windows 10 / 11 x64)

1. Open the **[Releases](https://github.com/Fobrog/VoiceType/releases/latest)** section on the right and download **`VoiceType_Setup.exe`** (~90 MB).
2. Run the installer:
   - Choose the installation folder (no administrator rights required by default).
   - Select **NVIDIA GPU (CUDA)** or **CPU** mode *(the installer automatically detects your GPU and pre-selects the best option)*.
3. On first launch, the app automatically downloads the required Whisper model right into its own folder (`models\`).

> **Windows SmartScreen:** because this free `.exe` does not have a paid Microsoft code-signing certificate, click **"More info" → "Run anyway"** on first launch.

---

## How to Use

1. Place the text cursor into any input field (chat, search bar, document).
2. Hold **Right Ctrl** (or click the floating microphone button), speak your phrase, and release — the text is pasted right into the active field.
3. Open **Settings** by right-clicking the floating button or the microphone icon in the system tray (near the clock).

---

## Key Features

- **Works in any app & keyboard layout (RU / EN):** reliable text insertion that preserves and restores your clipboard (including copied screenshots).
- **Smart RU + EN recognition:** automatic punctuation, **Silero VAD** silence filtering, and smart language detection resistant to false triggers on short phrases.
- **Unobtrusive floating button:** non-focus-stealing pill with a live voice visualizer, freely draggable, hideable via the hover `×` button, tray icon click, or auto-hidden (**"Only while recording"** mode).
- **0% idle CPU & automatic VRAM release:** uses zero CPU while idle and automatically frees ~1.6 GB of GPU VRAM after 5 minutes of inactivity for games, waking up seamlessly on your next recording.
- **Privacy first:** neither your voice nor dictated text is ever sent over the internet or written to log files.
- **Built-in auto-updates:** automatically checks GitHub for new releases and updates in one click while keeping your settings and downloaded models.
- **Clean uninstall:** remove everything (including downloaded models and CUDA libraries) via **"Uninstall app..."** in Settings or Windows Apps & Features.

---

<br>

# VoiceType — локальный голосовой ввод в любое поле на Windows

**VoiceType** — быстрое оффлайн-приложение для голосового набора текста в любом окне Windows 10/11: поисковой строке браузера, Telegram, Discord, играх, Word, VS Code и любых других программах.
Распознавание работает **полностью локально** на видеокарте **NVIDIA (CUDA)** или на обычном процессоре (**CPU**) через `faster-whisper` — без облачных API, подписок и передачи голоса на сторонние серверы.

---

## Скачать и установить (Windows 10 / 11 x64)

1. Открой раздел **[Releases](https://github.com/Fobrog/VoiceType/releases/latest)** справа и скачай **`VoiceType_Setup.exe`** (~90 МБ).
2. Запусти установщик:
   - Выбери папку установки (по умолчанию не требует прав администратора).
   - Выбери режим **NVIDIA GPU (CUDA)** или **Процессор (CPU)** *(установщик сам определит видеокарту и подставит оптимальный режим)*.
3. При первом запуске программа автоматически скачает нужную нейросеть Whisper прямо внутрь папки программы (`models\`).

> **Windows SmartScreen:** так как у бесплатного `.exe` нет платной цифровой подписи Microsoft, при первом запуске нажми **«Подробнее» → «Выполнить в любом случае»**.

---

## Как пользоваться

1. Поставь курсор в любое текстовое поле (чат, поиск, документ).
2. Зажми **Правый Ctrl** (или нажми на плавающую кнопку микрофона), произнеси фразу и отпусти — текст сразу вставится в поле ввода.
3. **Настройки** открываются правым кликом по плавающей кнопке или по значку микрофона в трее (возле часов).

---

## Главные возможности

- **Ввод в любое поле и в любой раскладке (RU / EN):** надёжная вставка текста с сохранением и восстановлением буфера обмена (включая скопированные скриншоты).
- **Умное распознавание RU + EN:** автоматическая пунктуация, фильтр тишины **Silero VAD** и приоритет русского языка против ложных срабатываний на коротких фразах.
- **Удобное управление кнопкой:** плавающая кнопка с живым эквалайзером не забирает фокус у поля ввода, свободно перетаскивается, скрывается крестиком `×`, кликом по значку в трее или автоматически (**режим «Только при записи»**).
- **0% нагрузки в фоне и экономия VRAM:** в ожидании программа не нагружает процессор, а через 5 минут простоя автоматически освобождает видеопамять (~1.6 ГБ VRAM) для игр и мгновенно просыпается при следующей записи.
- **Приватность:** голос и продиктованный текст никогда не отправляются в интернет и не сохраняются в лог-файлах.
- **Автообновление:** программа автоматически проверяет выход новых версий на GitHub и обновляется в один клик с сохранением настроек и скачанных моделей.
- **Чистое удаление:** через кнопку **«Удалить приложение...»** в Настройках или через «Установку и удаление программ» Windows (вместе со скачанными моделями).
