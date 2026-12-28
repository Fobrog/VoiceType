[English](#voicetype--local-offline-voice-typing-for-windows) | [Русский](#voicetype--локальный-голосовой-ввод-в-любое-поле-на-windows) | [Español](#es) | [Deutsch](#de) | [Français](#fr) | [Português](#pt) | [中文](#zh) | [日本語](#ja) | [Українська](#uk) | [Türkçe](#tr) | [Italiano](#it) | [Polski](#pl) | [한국어](#ko)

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

- **Works in any app & keyboard layout:** reliable text insertion that preserves and restores your clipboard (including copied screenshots).
- **Multilingual UI & 99 speech languages:** interface in **10 languages** (English, Russian, Ukrainian, Spanish, German, French, Portuguese, Chinese, Japanese, Turkish — auto-detected from Windows) and offline Whisper recognition across **99 languages** with 20 popular languages selectable directly in Settings, automatic punctuation, and **Silero VAD** silence filtering.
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

- **Ввод в любое поле и в любой раскладке:** надёжная вставка текста с сохранением и восстановлением буфера обмена (включая скопированные скриншоты).
- **Мультиязычный интерфейс и 99 языков речи:** интерфейс на **10 языках** (автоопределение языка Windows или выбор в Настройках) и оффлайн-распознавание **99 языков** через Whisper (20 самых популярных вынесены в список), автоматическая пунктуация и фильтр тишины **Silero VAD**.
- **Удобное управление кнопкой:** плавающая кнопка с живым эквалайзером не забирает фокус у поля ввода, свободно перетаскивается, скрывается крестиком `×`, кликом по значку в трее или автоматически (**режим «Только при записи»**).
- **0% нагрузки в фоне и экономия VRAM:** в ожидании программа не нагружает процессор, а через 5 минут простоя автоматически освобождает видеопамять (~1.6 ГБ VRAM) для игр и мгновенно просыпается при следующей записи.
- **Приватность:** голос и продиктованный текст никогда не отправляются в интернет и не сохраняются в лог-файлах.
- **Автообновление:** программа автоматически проверяет выход новых версий на GitHub и обновляется в один клик с сохранением настроек и скачанных моделей.
- **Чистое удаление:** через кнопку **«Удалить приложение...»** в Настройках или через «Установку и удаление программ» Windows (вместе со скачанными моделями).

---

## More Languages / Другие языки

<a id="es"></a>
<details>
<summary><b>Español — Dictado por voz local sin conexión para Windows</b></summary>

**VoiceType** te permite dictar texto por voz en cualquier campo de Windows 10/11 (navegador, Telegram, Discord, juegos, Word, VS Code). Funciona **100% localmente** con GPU **NVIDIA (CUDA)** o **CPU** mediante `faster-whisper`, sin nube ni suscripciones.

- **Instalación:** descarga **`VoiceType_Setup.exe`** desde [Releases](https://github.com/Fobrog/VoiceType/releases/latest), elige la carpeta y el modo **NVIDIA GPU** o **CPU**. En Windows SmartScreen pulsa *«Más información» → «Ejecutar de todas formas»*.
- **Uso:** coloca el cursor en cualquier campo de texto, mantén pulsado **Ctrl derecho** (o haz clic en el botón flotante), habla y suelta.
- **Funciones:** interfaz en 10 idiomas + reconocimiento de 99 idiomas con Whisper, filtro de silencio Silero VAD, 0% de CPU en reposo, liberación automática de VRAM (~1.6 GB tras 5 min), actualizaciones automáticas desde GitHub y desinstalación limpia.

</details>

<a id="de"></a>
<details>
<summary><b>Deutsch — Lokale Offline-Spracheingabe für Windows</b></summary>

**VoiceType** ermöglicht schnelle Offline-Spracheingabe in jedem Textfeld unter Windows 10/11 (Browser, Telegram, Discord, Spiele, Word, VS Code). Die Erkennung läuft **vollständig lokal** auf **NVIDIA GPU (CUDA)** oder **CPU** über `faster-whisper` — ohne Cloud oder Abo.

- **Installation:** lade **`VoiceType_Setup.exe`** unter [Releases](https://github.com/Fobrog/VoiceType/releases/latest) herunter und wähle **NVIDIA GPU** oder **CPU**. Bei Windows SmartScreen klicke auf *„Weitere Informationen“ → „Trotzdem ausführen“*.
- **Nutzung:** Cursor in ein beliebiges Eingabefeld setzen, **Rechte Strg** gedrückt halten (oder schwebende Taste klicken), sprechen und loslassen.
- **Funktionen:** Oberfläche in 10 Sprachen + Spracherkennung für 99 Sprachen, Silero-VAD-Stillefilter, 0 % CPU im Leerlauf, automatische VRAM-Freigabe nach 5 Minuten, Auto-Updates über GitHub und saubere Deinstallation.

</details>

<a id="fr"></a>
<details>
<summary><b>Français — Dictée vocale locale hors ligne pour Windows</b></summary>

**VoiceType** permet de dicter du texte dans n'importe quel champ Windows 10/11 (navigateur, Telegram, Discord, jeux, Word, VS Code). La reconnaissance fonctionne **100 % localement** sur **GPU NVIDIA (CUDA)** ou **CPU** avec `faster-whisper`, sans cloud ni abonnement.

- **Installation :** téléchargez **`VoiceType_Setup.exe`** dans [Releases](https://github.com/Fobrog/VoiceType/releases/latest) et choisissez **NVIDIA GPU** ou **CPU**. Sur Windows SmartScreen, cliquez sur *« Informations complémentaires » → « Exécuter quand même »*.
- **Utilisation :** placez le curseur dans un champ de texte, maintenez **Ctrl droit** (ou cliquez sur le bouton flottant), parlez puis relâchez.
- **Fonctionnalités :** interface en 10 langues + reconnaissance vocale en 99 langues, filtre de silence Silero VAD, 0 % CPU au repos, libération automatique de la VRAM après 5 min, mises à jour automatiques GitHub et désinstallation propre.

</details>

<a id="pt"></a>
<details>
<summary><b>Português — Digitação por voz local offline para Windows</b></summary>

**VoiceType** é um aplicativo rápido de digitação por voz offline para qualquer campo do Windows 10/11 (navegador, Telegram, Discord, jogos, Word, VS Code). Roda **100% localmente** em **GPU NVIDIA (CUDA)** ou **CPU** com `faster-whisper`, sem nuvem e sem assinaturas.

- **Instalação:** baixe **`VoiceType_Setup.exe`** em [Releases](https://github.com/Fobrog/VoiceType/releases/latest) e selecione **NVIDIA GPU** ou **CPU**. No Windows SmartScreen clique em *«Mais informações» → «Executar assim mesmo»*.
- **Como usar:** coloque o cursor em qualquer campo de texto, segure **Ctrl direito** (ou clique no botão flutuante), fale e solte.
- **Recursos:** interface em 10 idiomas + reconhecimento de 99 idiomas com Whisper, filtro de silêncio Silero VAD, 0% de CPU ocioso, liberação automática de VRAM após 5 minutos, atualizações automáticas via GitHub e desinstalação limpa.

</details>

<a id="zh"></a>
<details>
<summary><b>中文 (简体) — Windows 本地离线语音输入工具</b></summary>

**VoiceType** 是一款快速的 Windows 10/11 本地离线语音输入软件，可在浏览器搜索栏、Telegram、Discord、游戏、Word、VS Code 等任意输入框中语音打字。基于 `faster-whisper` 在 **NVIDIA 显卡 (CUDA)** 或普通 **CPU** 上**完全本地运行**，无需云端 API，无订阅费用，语音绝不上传服务器。

- **下载与安装：** 前往 [Releases](https://github.com/Fobrog/VoiceType/releases/latest) 下载 **`VoiceType_Setup.exe`**（约 90 MB），选择安装目录及 **NVIDIA GPU** 或 **CPU** 模式。若出现 Windows SmartScreen 提示，点击「更多信息」→「仍要运行」。
- **使用方法：** 将光标放入任意输入框，按住 **右 Ctrl**（或点击屏幕悬浮麦克风按钮）说话，松开即自动粘贴文字。
- **核心特性：** 支持 10 种界面语言（自动跟随 Windows）及 99 种 Whisper 识别语言、Silero VAD 静音过滤、后台 0% CPU 占用、空闲 5 分钟自动释放显存 (~1.6 GB VRAM)、GitHub 一键自动更新与彻底卸载。

</details>

<a id="ja"></a>
<details>
<summary><b>日本語 — Windows 向けローカル・オフライン音声入力アプリ</b></summary>

**VoiceType** は、ブラウザ、Telegram、Discord、ゲーム、Word、VS Code など Windows 10/11 のあらゆる入力欄で使える高速オフライン音声入力アプリです。`faster-whisper` により **NVIDIA GPU (CUDA)** または **CPU** で**完全ローカル動作**し、音声データが外部サーバーに送信されることはありません。

- **インストール：** [Releases](https://github.com/Fobrog/VoiceType/releases/latest) から **`VoiceType_Setup.exe`** をダウンロードし、**NVIDIA GPU** または **CPU** を選択してインストールします。SmartScreen が表示された場合は「詳細情報」→「実行」をクリックしてください。
- **使い方：** 入力欄にカーソルを置き、**右 Ctrl** を押したまま（またはフローティングボタンをクリックして）話し、離すとテキストが自動入力されます。
- **主な機能：** 10 言語の UI（Windows 言語を自動検出）＋ 99 言語の音声認識、Silero VAD 無音フィルタ、待機時 CPU 負荷 0%、5 分無操作で VRAM 自動解放、GitHub 自動アップデート、完全アンインストール対応。

</details>

<a id="uk"></a>
<details>
<summary><b>Українська — локальне офлайн голосове введення для Windows</b></summary>

**VoiceType** — швидкий офлайн-додаток для голосового набору тексту в будь-якому полі Windows 10/11 (браузер, Telegram, Discord, ігри, Word, VS Code). Розпізнавання працює **повністю локально** на відеокарті **NVIDIA (CUDA)** або **CPU** через `faster-whisper` без хмарних сервісів і підписок.

- **Встановлення:** завантаж **`VoiceType_Setup.exe`** у розділі [Releases](https://github.com/Fobrog/VoiceType/releases/latest), обери папку та режим **NVIDIA GPU** або **CPU**. У Windows SmartScreen натисни *«Докладніше» → «Виконати в будь-якому разі»*.
- **Як користуватися:** постав курсор у будь-яке текстове поле, затисни **Правий Ctrl** (або натисни плаваючу кнопку мікрофона), промов фразу й відпусти.
- **Можливості:** інтерфейс 10 мовами (автовизначення Windows) + розпізнавання 99 мов Whisper, фільтр тиші Silero VAD, 0% навантаження CPU у фоні, автозвільнення VRAM через 5 хв, автооновлення з GitHub і повне видалення.

</details>

<a id="tr"></a>
<details>
<summary><b>Türkçe — Windows için Yerel Çevrimdışı Sesle Yazma</b></summary>

**VoiceType**, Windows 10/11 üzerindeki herhangi bir metin alanında (tarayıcı, Telegram, Discord, oyunlar, Word, VS Code) hızlı çevrimdışı sesle yazma sağlar. `faster-whisper` ile **NVIDIA GPU (CUDA)** veya **CPU** üzerinde **%100 yerel** çalışır; bulut API veya abonelik gerekmez.

- **Kurulum:** [Releases](https://github.com/Fobrog/VoiceType/releases/latest) sayfasından **`VoiceType_Setup.exe`** dosyasını indirin, **NVIDIA GPU** veya **CPU** modunu seçin. Windows SmartScreen uyarısında *«Ek bilgi» → «Yine de çalıştır»* seçeneğine tıklayın.
- **Kullanım:** İmleci herhangi bir metin kutusuna getirin, **Sağ Ctrl** tuşuna basılı tutarak (veya yüzen düğmeye tıklayarak) konuşun ve bırakın.
- **Özellikler:** 10 arayüz dili + 99 Whisper konuşma dili desteği, Silero VAD sessizlik filtresi, boşta %0 CPU kullanımı, 5 dakika sonra otomatik VRAM boşaltma, GitHub otomatik güncelleme ve temiz kaldırma.

</details>

<a id="it"></a>
<details>
<summary><b>Italiano — Dettatura vocale locale offline per Windows</b></summary>

**VoiceType** è un'app offline veloce per dettare testo in qualsiasi campo di Windows 10/11 (browser, Telegram, Discord, giochi, Word, VS Code). Funziona **100% in locale** su **GPU NVIDIA (CUDA)** o **CPU** tramite `faster-whisper`, senza cloud né abbonamenti.

- **Installazione:** scarica **`VoiceType_Setup.exe`** da [Releases](https://github.com/Fobrog/VoiceType/releases/latest) e scegli **NVIDIA GPU** o **CPU**. Su Windows SmartScreen clicca *«Ulteriori informazioni» → «Esegui comunque»*.
- **Utilizzo:** posiziona il cursore in un campo di testo, tieni premuto **Ctrl destro** (o clicca il pulsante fluttuante), parla e rilascia.
- **Funzionalità:** riconoscimento in 99 lingue con Whisper (incluso Italiano), filtro silenzio Silero VAD, 0% CPU in standby, rilascio automatico VRAM dopo 5 minuti, aggiornamenti automatici GitHub e disinstallazione pulita.

</details>

<a id="pl"></a>
<details>
<summary><b>Polski — Lokalne dyktowanie głosowe offline dla Windows</b></summary>

**VoiceType** to szybka aplikacja offline do dyktowania tekstu w dowolnym polu Windows 10/11 (przeglądarka, Telegram, Discord, gry, Word, VS Code). Działa **w 100% lokalnie** na karcie **NVIDIA (CUDA)** lub procesorze **CPU** przez `faster-whisper` — bez chmury i abonamentów.

- **Instalacja:** pobierz **`VoiceType_Setup.exe`** z [Releases](https://github.com/Fobrog/VoiceType/releases/latest) i wybierz **NVIDIA GPU** lub **CPU**. W Windows SmartScreen kliknij *„Więcej informacji” → „Uruchom mimo to”*.
- **Używanie:** ustaw kursor w dowolnym polu tekstowym, przytrzymaj **Prawy Ctrl** (lub kliknij pływający przycisk), mów i puść.
- **Funkcje:** rozpoznawanie 99 języków w Whisper (w tym Polski), filtr ciszy Silero VAD, 0% obciążenia CPU w tle, automatyczne zwalnianie VRAM po 5 minutach, autoaktualizacje z GitHub i czyste odinstalowanie.

</details>

<a id="ko"></a>
<details>
<summary><b>한국어 — Windows용 로컬 오프라인 음성 입력 앱</b></summary>

**VoiceType**은 브라우저, Telegram, Discord, 게임, Word, VS Code 등 Windows 10/11의 모든 입력창에서 사용할 수 있는 빠른 오프라인 음성 입력 앱입니다. `faster-whisper`를 통해 **NVIDIA GPU (CUDA)** 또는 **CPU**에서 **100% 로컬**로 동작하며 음성이 외부 서버로 전송되지 않습니다.

- **설치:** [Releases](https://github.com/Fobrog/VoiceType/releases/latest)에서 **`VoiceType_Setup.exe`**를 다운로드하고 **NVIDIA GPU** 또는 **CPU** 모드를 선택하세요. Windows SmartScreen이 표시되면 *「추가 정보」 → 「실행」*을 클릭하세요.
- **사용법:** 입력창에 커서를 두고 **오른쪽 Ctrl**을 누른 채(또는 플로팅 버튼 클릭) 말한 뒤 떼면 텍스트가 바로 입력됩니다.
- **주요 기능:** Whisper 99개 언어(한국어 포함) 인식, Silero VAD 무음 필터, 대기 시 CPU 0% 점유, 5분 유휴 시 VRAM 자동 해제, GitHub 자동 업데이트 및 깔끔한 제거 지원.

</details>
