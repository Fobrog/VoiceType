; VoiceType — Inno Setup 6 Multilingual Windows Installer Script
; Features:
;  - 16 installer languages (auto-detects Windows language, English fallback)
;  - Folder selection (no admin required by default)
;  - Auto-detection of NVIDIA GPU + user choice: NVIDIA GPU (CUDA) vs CPU
;  - Desktop shortcut & Windows Startup options
;  - Silent auto-update relaunch & full clean uninstaller

#define MyAppName "VoiceType"
#define MyAppVersion "2.4.2-fixed"
#define MyAppNumericVersion "2.4.2.0"
#define MyAppPublisher "VoiceType"
#define MyAppURL "https://github.com/Fobrog/VoiceType"
#define MyAppExeName "VoiceType.exe"

[Setup]
AppId={{8D6E4A1C-4B2F-4E91-9A7B-2C9F5B3D1E80}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}/issues
AppUpdatesURL={#MyAppURL}/releases
VersionInfoVersion={#MyAppNumericVersion}
VersionInfoTextVersion={#MyAppVersion}
VersionInfoCompany={#MyAppPublisher}
VersionInfoDescription={#MyAppName} — Offline Voice Typing Setup
VersionInfoProductName={#MyAppName}
VersionInfoProductVersion={#MyAppNumericVersion}
VersionInfoProductTextVersion={#MyAppVersion}
DefaultDirName={localappdata}\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=..\setup
OutputBaseFilename=VoiceType_Setup
SetupIconFile=icon.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
UninstallDisplayName={#MyAppName}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=force
RestartApplications=yes
ShowLanguageDialog=auto

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"
Name: "ukrainian"; MessagesFile: "compiler:Languages\Ukrainian.isl"
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"
Name: "german"; MessagesFile: "compiler:Languages\German.isl"
Name: "french"; MessagesFile: "compiler:Languages\French.isl"
Name: "portuguese"; MessagesFile: "compiler:Languages\Portuguese.isl"
Name: "brazilianportuguese"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"
Name: "italian"; MessagesFile: "compiler:Languages\Italian.isl"
Name: "polish"; MessagesFile: "compiler:Languages\Polish.isl"
Name: "turkish"; MessagesFile: "compiler:Languages\Turkish.isl"
Name: "japanese"; MessagesFile: "compiler:Languages\Japanese.isl"
Name: "korean"; MessagesFile: "compiler:Languages\Korean.isl"
Name: "dutch"; MessagesFile: "compiler:Languages\Dutch.isl"
Name: "czech"; MessagesFile: "compiler:Languages\Czech.isl"
Name: "arabic"; MessagesFile: "compiler:Languages\Arabic.isl"

[CustomMessages]
; --- Default (English, also fallback for languages without custom overrides) ---
DesktopIcon=Create a desktop shortcut
AutostartTask=Launch VoiceType automatically with Windows
AdditionalTasks=Additional options:
LaunchNow=Launch VoiceType now
UninstallApp=Uninstall VoiceType
HwPageTitle=Speech recognition mode
HwPageSub=Choose how the local Whisper model will run on this computer.
DetectNvidia=NVIDIA GPU detected — CUDA mode is recommended (fastest and most accurate).
DetectVulkan=AMD / Intel GPU detected — Vulkan GPU mode is recommended (fast and lightweight ~565 MB).
DetectCpu=No dedicated GPU detected — CPU mode is recommended (works on any PC).
RadioNvidia=NVIDIA GPU (CUDA) — maximum speed and accuracy
RadioNvidiaDesc=Downloads compact CUDA libs (~590 MB) and large-v3-turbo INT8 (~770 MB) in parallel on first run.
RadioVulkan=AMD Radeon / Intel Arc & Iris / NVIDIA (Vulkan GPU) — fast & compact
RadioVulkanDesc=Works on AMD, Intel, and NVIDIA GPUs via Vulkan. Downloads only ~17 MB engine + ~547 MB model on first run!
RadioCpu=Processor (CPU) — universal mode without GPU
RadioCpuDesc=Runs on any processor without GPU drivers. Downloads the compact small model (~460 MB) on first run.
UninstallModelsPrompt=Also remove downloaded Whisper models and GPU runtimes (to free disk space completely)?

; --- Russian ---
russian.DesktopIcon=Создать ярлык на рабочем столе
russian.AutostartTask=Запускать VoiceType автоматически вместе с Windows
russian.AdditionalTasks=Дополнительные задачи:
russian.LaunchNow=Запустить VoiceType сейчас
russian.UninstallApp=Удалить VoiceType
russian.HwPageTitle=Режим распознавания речи
russian.HwPageSub=Выберите, на чём будет работать нейросеть Whisper на этом компьютере.
russian.DetectNvidia=Обнаружена видеокарта NVIDIA — рекомендуем режим GPU CUDA (максимальная скорость).
russian.DetectVulkan=Обнаружена видеокарта AMD / Intel — рекомендуем режим Vulkan GPU (быстро и всего ~565 МБ).
russian.DetectCpu=Подходящая видеокарта не обнаружена — рекомендуем режим CPU (работает на любом ПК).
russian.RadioNvidia=Видеокарта NVIDIA (GPU CUDA) — максимальная скорость и точность
russian.RadioNvidiaDesc=При первом запуске быстро (в 6 потоков) скачаются только нужные CUDA DLL (~590 МБ) и модель large-v3-turbo INT8 (~770 МБ).
russian.RadioVulkan=Видеокарта AMD Radeon / Intel Arc & Iris / NVIDIA (Vulkan GPU) — быстро и компактно
russian.RadioVulkanDesc=Работает на видеокартах AMD, Intel и NVIDIA через Vulkan. Скачивается всего ~17 МБ движка и ~547 МБ модели!
russian.RadioCpu=Процессор (CPU) — универсальный режим без видеокарты
russian.RadioCpuDesc=Работает на любом процессоре без GPU. При первом запуске скачается компактная модель small (~460 МБ).
russian.UninstallModelsPrompt=Удалить также скачанные модели Whisper и GPU-библиотеки (чтобы полностью освободить место на диске)?

; --- Ukrainian ---
ukrainian.DesktopIcon=Створити ярлик на робочому столі
ukrainian.AutostartTask=Запускати VoiceType автоматично разом із Windows
ukrainian.AdditionalTasks=Додаткові завдання:
ukrainian.LaunchNow=Запустити VoiceType зараз
ukrainian.UninstallApp=Видалити VoiceType
ukrainian.HwPageTitle=Режим розпізнавання мовлення
ukrainian.HwPageSub=Оберіть, на чому працюватиме нейромережа Whisper на цьому комп'ютері.
ukrainian.DetectNvidia=Виявлено відеокарту NVIDIA — рекомендуємо режим GPU CUDA.
ukrainian.DetectVulkan=Виявлено відеокарту AMD / Intel — рекомендуємо режим Vulkan GPU (~565 МБ).
ukrainian.DetectCpu=Відеокарту не виявлено — рекомендуємо режим CPU (працює на будь-якому ПК).
ukrainian.RadioNvidia=Відеокарта NVIDIA (GPU CUDA) — максимальна швидкість і точність
ukrainian.RadioNvidiaDesc=Під час першого запуску завантажаться потрібні CUDA DLL (~590 МБ) і модель large-v3-turbo INT8 (~770 МБ).
ukrainian.RadioVulkan=Відеокарта AMD Radeon / Intel Arc & Iris / NVIDIA (Vulkan GPU) — швидко й компактно
ukrainian.RadioVulkanDesc=Працює на відеокартах AMD, Intel і NVIDIA через Vulkan. Всього ~17 МБ рушія і ~547 МБ моделі!
ukrainian.RadioCpu=Процесор (CPU) — універсальний режим без відеокарти
ukrainian.RadioCpuDesc=Працює на будь-якому процесорі без GPU. Завантажиться компактна модель small (~460 МБ).
ukrainian.UninstallModelsPrompt=Видалити також завантажені моделі Whisper і GPU-бібліотеки (щоб повністю звільнити місце на диску)?

; --- Spanish ---
spanish.DesktopIcon=Crear un acceso directo en el escritorio
spanish.AutostartTask=Iniciar VoiceType automáticamente con Windows
spanish.AdditionalTasks=Opciones adicionales:
spanish.LaunchNow=Iniciar VoiceType ahora
spanish.UninstallApp=Desinstalar VoiceType
spanish.HwPageTitle=Modo de reconocimiento de voz
spanish.HwPageSub=Elige cómo funcionará el modelo local Whisper en este equipo.
spanish.DetectNvidia=Se detectó una GPU NVIDIA — se recomienda el modo GPU (más rápido y preciso).
spanish.DetectCpu=No se detectó una GPU NVIDIA — se recomienda el modo CPU (funciona en cualquier PC).
spanish.RadioNvidia=GPU NVIDIA (CUDA) — máxima velocidad y precisión
spanish.RadioNvidiaDesc=En el primer inicio se descargarán las bibliotecas CUDA (~1.2 GB) y el modelo large-v3-turbo (~1.5 GB) en la carpeta del programa.
spanish.RadioCpu=Sin NVIDIA / portátil (CPU) — modo ligero
spanish.RadioCpuDesc=Funciona en cualquier procesador sin CUDA. En el primer inicio se descargará el modelo compacto small (~500 MB) en la carpeta del programa.
spanish.UninstallModelsPrompt=¿Eliminar también los modelos Whisper descargados y las bibliotecas CUDA para liberar espacio en disco?

; --- German ---
german.DesktopIcon=Desktop-Verknüpfung erstellen
german.AutostartTask=VoiceType automatisch mit Windows starten
german.AdditionalTasks=Zusätzliche Optionen:
german.LaunchNow=VoiceType jetzt starten
german.UninstallApp=VoiceType deinstallieren
german.HwPageTitle=Spracherkennungsmodus
german.HwPageSub=Wählen Sie, wie das lokale Whisper-Modell auf diesem PC laufen soll.
german.DetectNvidia=NVIDIA-GPU erkannt — GPU-Modus wird empfohlen (schneller und genauer).
german.DetectCpu=Keine NVIDIA-GPU erkannt — CPU-Modus wird empfohlen (läuft auf jedem PC).
german.RadioNvidia=NVIDIA-GPU (CUDA) — maximale Geschwindigkeit und Genauigkeit
german.RadioNvidiaDesc=Beim ersten Start werden CUDA-Bibliotheken (~1.2 GB) und das Modell large-v3-turbo (~1.5 GB) automatisch in den Programmordner geladen.
german.RadioCpu=Ohne NVIDIA / Laptop (CPU) — leichter Modus
german.RadioCpuDesc=Läuft auf jedem Prozessor ohne CUDA. Beim ersten Start wird das kompakte Modell small (~500 MB) in den Programmordner geladen.
german.UninstallModelsPrompt=Auch heruntergeladene Whisper-Modelle und CUDA-Bibliotheken entfernen (um Speicherplatz freizugeben)?

; --- French ---
french.DesktopIcon=Créer un raccourci sur le bureau
french.AutostartTask=Lancer VoiceType automatiquement avec Windows
french.AdditionalTasks=Options supplémentaires :
french.LaunchNow=Lancer VoiceType maintenant
french.UninstallApp=Désinstaller VoiceType
french.HwPageTitle=Mode de reconnaissance vocale
french.HwPageSub=Choisissez comment le modèle local Whisper fonctionnera sur cet ordinateur.
french.DetectNvidia=GPU NVIDIA détecté — le mode GPU est recommandé (plus rapide et précis).
french.DetectCpu=Aucun GPU NVIDIA détecté — le mode CPU est recommandé (fonctionne sur tout PC).
french.RadioNvidia=GPU NVIDIA (CUDA) — vitesse et précision maximales
french.RadioNvidiaDesc=Au premier lancement, les bibliothèques CUDA (~1.2 Go) et le modèle large-v3-turbo (~1.5 Go) seront téléchargés dans le dossier du programme.
french.RadioCpu=Sans NVIDIA / portable (CPU) — mode léger
french.RadioCpuDesc=Fonctionne sur tout processeur sans CUDA. Au premier lancement, le modèle compact small (~500 Mo) sera téléchargé dans le dossier du programme.
french.UninstallModelsPrompt=Supprimer également les modèles Whisper téléchargés et les bibliothèques CUDA pour libérer l'espace disque ?

; --- Portuguese (PT & BR) ---
portuguese.DesktopIcon=Criar atalho no ambiente de trabalho
portuguese.AutostartTask=Iniciar o VoiceType automaticamente com o Windows
portuguese.AdditionalTasks=Opções adicionais:
portuguese.LaunchNow=Iniciar o VoiceType agora
portuguese.UninstallApp=Desinstalar o VoiceType
portuguese.HwPageTitle=Modo de reconhecimento de voz
portuguese.HwPageSub=Escolha como o modelo local Whisper irá funcionar neste computador.
portuguese.DetectNvidia=GPU NVIDIA detetada — recomenda-se o modo GPU (mais rápido e preciso).
portuguese.DetectCpu=GPU NVIDIA não detetada — recomenda-se o modo CPU (funciona em qualquer PC).
portuguese.RadioNvidia=GPU NVIDIA (CUDA) — velocidade e precisão máximas
portuguese.RadioNvidiaDesc=No primeiro arranque, as bibliotecas CUDA (~1.2 GB) e o modelo large-v3-turbo (~1.5 GB) serão transferidos para a pasta da aplicação.
portuguese.RadioCpu=Sem NVIDIA / portátil (CPU) — modo leve
portuguese.RadioCpuDesc=Funciona em qualquer processador sem CUDA. No primeiro arranque será transferido o modelo compacto small (~500 MB).
portuguese.UninstallModelsPrompt=Remover também os modelos Whisper transferidos e bibliotecas CUDA para libertar espaço em disco?

brazilianportuguese.DesktopIcon=Criar atalho na área de trabalho
brazilianportuguese.AutostartTask=Iniciar o VoiceType automaticamente com o Windows
brazilianportuguese.AdditionalTasks=Opções adicionais:
brazilianportuguese.LaunchNow=Iniciar o VoiceType agora
brazilianportuguese.UninstallApp=Desinstalar o VoiceType
brazilianportuguese.HwPageTitle=Modo de reconhecimento de voz
brazilianportuguese.HwPageSub=Escolha como o modelo local Whisper vai rodar neste computador.
brazilianportuguese.DetectNvidia=GPU NVIDIA detectada — recomendamos o modo GPU (mais rápido e preciso).
brazilianportuguese.DetectCpu=GPU NVIDIA não detectada — recomendamos o modo CPU (funciona em qualquer PC).
brazilianportuguese.RadioNvidia=GPU NVIDIA (CUDA) — velocidade e precisão máximas
brazilianportuguese.RadioNvidiaDesc=Na primeira execução, as bibliotecas CUDA (~1.2 GB) e o modelo large-v3-turbo (~1.5 GB) serão baixados para a pasta do programa.
brazilianportuguese.RadioCpu=Sem NVIDIA / notebook (CPU) — modo leve
brazilianportuguese.RadioCpuDesc=Funciona em qualquer processador sem CUDA. Na primeira execução será baixado o modelo compacto small (~500 MB).
brazilianportuguese.UninstallModelsPrompt=Remover também os modelos Whisper baixados e bibliotecas CUDA para liberar espaço em disco?

; --- Turkish ---
turkish.DesktopIcon=Masaüstü kısayolu oluştur
turkish.AutostartTask=VoiceType'ı Windows ile otomatik başlat
turkish.AdditionalTasks=Ek seçenekler:
turkish.LaunchNow=VoiceType'ı şimdi başlat
turkish.UninstallApp=VoiceType'ı kaldır
turkish.HwPageTitle=Konuşma tanıma modu
turkish.HwPageSub=Yerel Whisper modelinin bu bilgisayarda nasıl çalışacağını seçin.
turkish.DetectNvidia=NVIDIA GPU algılandı — GPU modu önerilir (daha hızlı ve doğru).
turkish.DetectCpu=NVIDIA GPU algılanmadı — CPU modu önerilir (her PC'de çalışır).
turkish.RadioNvidia=NVIDIA GPU (CUDA) — maksimum hız ve doğruluk
turkish.RadioNvidiaDesc=İlk açılışta CUDA kütüphaneleri (~1.2 GB) ve large-v3-turbo modeli (~1.5 GB) otomatik olarak uygulama klasörüne indirilir.
turkish.RadioCpu=NVIDIA yok / dizüstü (CPU) — hafif mod
turkish.RadioCpuDesc=CUDA olmadan her işlemcide çalışır. İlk açılışta kompakt small modeli (~500 MB) uygulama klasörüne indirilir.
turkish.UninstallModelsPrompt=İndirilen Whisper modelleri ve CUDA kütüphaneleri de silinsin mi (disk alanını tamamen boşaltmak için)?

; --- Japanese ---
japanese.DesktopIcon=デスクトップにショートカットを作成
japanese.AutostartTask=Windows 起動時に VoiceType を自動起動する
japanese.AdditionalTasks=追加オプション:
japanese.LaunchNow=今すぐ VoiceType を起動
japanese.UninstallApp=VoiceType をアンインストール
japanese.HwPageTitle=音声認識モード
japanese.HwPageSub=この PC でローカル Whisper モデルを実行する方法を選択してください。
japanese.DetectNvidia=NVIDIA GPU を検出しました — GPU モードを推奨します（高速・高精度）。
japanese.DetectCpu=NVIDIA GPU が検出されませんでした — CPU モードを推奨します（すべての PC で動作）。
japanese.RadioNvidia=NVIDIA GPU (CUDA) — 最高速度と最高精度
japanese.RadioNvidiaDesc=初回起動時に CUDA ライブラリ (~1.2 GB) と large-v3-turbo モデル (~1.5 GB) がアプリフォルダに自動ダウンロードされます。
japanese.RadioCpu=NVIDIA なし / ノート PC (CPU) — 軽量モード
japanese.RadioCpuDesc=CUDA なしでどの CPU でも動作します。初回起動時に軽量な small モデル (~500 MB) が自動ダウンロードされます。
japanese.UninstallModelsPrompt=ダウンロード済みの Whisper モデルと CUDA ライブラリも削除しますか（ディスク容量を完全に解放）？

[Tasks]
Name: "desktopicon"; Description: "{cm:DesktopIcon}"; GroupDescription: "{cm:AdditionalTasks}"
Name: "autostart"; Description: "{cm:AutostartTask}"; GroupDescription: "{cm:AdditionalTasks}"; Flags: unchecked

[Files]
Source: "..\dist\VoiceType\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs; Excludes: "config.json,config.json.bak,config.tmp,history.json,history.tmp,voicetype.log*"

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\{cm:UninstallApp}"; Filename: "{uninstallexe}"
Name: "{userdesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon
Name: "{userstartup}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: autostart

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchNow}"; Flags: nowait postinstall skipifsilent
Filename: "{app}\{#MyAppExeName}"; Parameters: "--restarting"; Flags: nowait skipifnotsilent

[UninstallDelete]
Type: files; Name: "{app}\voicetype.log"
Type: files; Name: "{app}\voicetype.log.1"
Type: files; Name: "{app}\config.json"
Type: files; Name: "{app}\config.json.bak"
Type: files; Name: "{app}\config.tmp"
Type: files; Name: "{app}\history.json"
Type: files; Name: "{app}\history.tmp"

[Code]
var
  HardwarePage: TWizardPage;
  DetectLabel: TNewStaticText;
  RadioNvidia: TNewRadioButton;
  RadioNvidiaDesc: TNewStaticText;
  RadioVulkan: TNewRadioButton;
  RadioVulkanDesc: TNewStaticText;
  RadioCpu: TNewRadioButton;
  RadioCpuDesc: TNewStaticText;
  HasNvidiaGpu: Boolean;
  HasVulkanGpu: Boolean;

function DetectNvidiaGpu(): Boolean;
var
  ResultCode: Integer;
begin
  Result := False;
  if Exec(ExpandConstant('{cmd}'), '/C nvidia-smi --query-gpu=name --format=csv,noheader >nul 2>&1', '', SW_HIDE, ewWaitUntilTerminated, ResultCode) then
  begin
    Result := (ResultCode = 0);
  end;
end;

function DetectVulkanGpu(): Boolean;
var
  SubKeys: TArrayOfString;
  I: Integer;
  Desc, LowDesc: String;
begin
  Result := False;
  if not FileExists(ExpandConstant('{sys}\vulkan-1.dll')) then
    Exit;
  if RegGetSubkeyNames(HKLM, 'SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}', SubKeys) then
  begin
    for I := 0 to GetArrayLength(SubKeys) - 1 do
    begin
      if RegQueryStringValue(HKLM, 'SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}\' + SubKeys[I], 'DriverDesc', Desc) then
      begin
        LowDesc := Lowercase(Desc);
        if (Pos('amd', LowDesc) > 0) or (Pos('radeon', LowDesc) > 0) or (Pos('intel', LowDesc) > 0) or (Pos('arc', LowDesc) > 0) then
        begin
          Result := True;
          Exit;
        end;
      end;
    end;
  end;
end;

procedure InitializeWizard();
var
  TopPos: Integer;
begin
  HasNvidiaGpu := DetectNvidiaGpu();
  HasVulkanGpu := (not HasNvidiaGpu) and DetectVulkanGpu();

  HardwarePage := CreateCustomPage(
    wpSelectDir,
    CustomMessage('HwPageTitle'),
    CustomMessage('HwPageSub')
  );

  DetectLabel := TNewStaticText.Create(HardwarePage);
  DetectLabel.Parent := HardwarePage.Surface;
  DetectLabel.Left := 0;
  DetectLabel.Top := 0;
  DetectLabel.Width := HardwarePage.SurfaceWidth;
  DetectLabel.AutoSize := True;
  DetectLabel.WordWrap := True;
  DetectLabel.Font.Style := [fsBold];
  if HasNvidiaGpu then
    DetectLabel.Caption := CustomMessage('DetectNvidia')
  else if HasVulkanGpu then
    DetectLabel.Caption := CustomMessage('DetectVulkan')
  else
    DetectLabel.Caption := CustomMessage('DetectCpu');

  TopPos := DetectLabel.Top + DetectLabel.Height + 14;

  RadioNvidia := TNewRadioButton.Create(HardwarePage);
  RadioNvidia.Parent := HardwarePage.Surface;
  RadioNvidia.Left := 0;
  RadioNvidia.Top := TopPos;
  RadioNvidia.Width := HardwarePage.SurfaceWidth;
  RadioNvidia.Caption := CustomMessage('RadioNvidia');
  RadioNvidia.Font.Style := [fsBold];
  RadioNvidia.Checked := HasNvidiaGpu;

  RadioNvidiaDesc := TNewStaticText.Create(HardwarePage);
  RadioNvidiaDesc.Parent := HardwarePage.Surface;
  RadioNvidiaDesc.Left := 20;
  RadioNvidiaDesc.Top := RadioNvidia.Top + RadioNvidia.Height + 2;
  RadioNvidiaDesc.Width := HardwarePage.SurfaceWidth - 20;
  RadioNvidiaDesc.AutoSize := True;
  RadioNvidiaDesc.WordWrap := True;
  RadioNvidiaDesc.Caption := CustomMessage('RadioNvidiaDesc');

  TopPos := RadioNvidiaDesc.Top + RadioNvidiaDesc.Height + 12;

  RadioVulkan := TNewRadioButton.Create(HardwarePage);
  RadioVulkan.Parent := HardwarePage.Surface;
  RadioVulkan.Left := 0;
  RadioVulkan.Top := TopPos;
  RadioVulkan.Width := HardwarePage.SurfaceWidth;
  RadioVulkan.Caption := CustomMessage('RadioVulkan');
  RadioVulkan.Font.Style := [fsBold];
  RadioVulkan.Checked := HasVulkanGpu;

  RadioVulkanDesc := TNewStaticText.Create(HardwarePage);
  RadioVulkanDesc.Parent := HardwarePage.Surface;
  RadioVulkanDesc.Left := 20;
  RadioVulkanDesc.Top := RadioVulkan.Top + RadioVulkan.Height + 2;
  RadioVulkanDesc.Width := HardwarePage.SurfaceWidth - 20;
  RadioVulkanDesc.AutoSize := True;
  RadioVulkanDesc.WordWrap := True;
  RadioVulkanDesc.Caption := CustomMessage('RadioVulkanDesc');

  TopPos := RadioVulkanDesc.Top + RadioVulkanDesc.Height + 12;

  RadioCpu := TNewRadioButton.Create(HardwarePage);
  RadioCpu.Parent := HardwarePage.Surface;
  RadioCpu.Left := 0;
  RadioCpu.Top := TopPos;
  RadioCpu.Width := HardwarePage.SurfaceWidth;
  RadioCpu.Caption := CustomMessage('RadioCpu');
  RadioCpu.Font.Style := [fsBold];
  RadioCpu.Checked := (not HasNvidiaGpu) and (not HasVulkanGpu);

  RadioCpuDesc := TNewStaticText.Create(HardwarePage);
  RadioCpuDesc.Parent := HardwarePage.Surface;
  RadioCpuDesc.Left := 20;
  RadioCpuDesc.Top := RadioCpu.Top + RadioCpu.Height + 2;
  RadioCpuDesc.Width := HardwarePage.SurfaceWidth - 20;
  RadioCpuDesc.AutoSize := True;
  RadioCpuDesc.WordWrap := True;
  RadioCpuDesc.Caption := CustomMessage('RadioCpuDesc');
end;

procedure WriteInitialConfig();
var
  CfgPath: String;
  DeviceVal, ModelVal, AutostartVal, JsonText: String;
begin
  CfgPath := ExpandConstant('{app}\config.json');
  if FileExists(CfgPath) or FileExists(CfgPath + '.bak') then
    Exit;

  if RadioNvidia.Checked then
  begin
    DeviceVal := 'auto';
    ModelVal := 'large-v3-turbo-int8';
  end
  else if RadioVulkan.Checked then
  begin
    DeviceVal := 'vulkan';
    ModelVal := 'large-v3-turbo-int8';
  end
  else
  begin
    DeviceVal := 'cpu';
    ModelVal := 'small';
  end;

  if WizardIsTaskSelected('autostart') then
    AutostartVal := 'true'
  else
    AutostartVal := 'false';

  JsonText :=
    '{' + #13#10 +
    '  "hotkey": "ctrl_r",' + #13#10 +
    '  "trigger_mode": "hybrid",' + #13#10 +
    '  "paste_last_hotkey": "ctrl+alt+v",' + #13#10 +
    '  "show_floating_button": true,' + #13#10 +
    '  "floating_mode": "always",' + #13#10 +
    '  "hud_animation": "dot_scope",' + #13#10 +
    '  "hud_position": "bottom",' + #13#10 +
    '  "model_size": "' + ModelVal + '",' + #13#10 +
    '  "device": "' + DeviceVal + '",' + #13#10 +
    '  "compute_type": "auto",' + #13#10 +
    '  "language": "keyboard",' + #13#10 +
    '  "priority_language": "auto",' + #13#10 +
    '  "idle_unload_minutes": 5,' + #13#10 +
    '  "sound_effects": true,' + #13#10 +
    '  "auto_enter": false,' + #13#10 +
    '  "restore_clipboard": true,' + #13#10 +
    '  "ui_language": "auto",' + #13#10 +
    '  "autostart": ' + AutostartVal + ',' + #13#10 +
    '  "auto_check_updates": true' + #13#10 +
    '}' + #13#10;

  SaveStringToFile(CfgPath, JsonText, False);
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
  begin
    WriteInitialConfig();
  end;
end;

function InitializeUninstall(): Boolean;
var
  ResultCode: Integer;
begin
  Exec('taskkill.exe', '/F /IM VoiceType.exe', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
  Exec('taskkill.exe', '/F /IM whisper-server.exe', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
  Sleep(400);
  Result := True;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  ModelsDir, CudaDir, VulkanDir, StartupLnk: String;
  ResultCode: Integer;
begin
  if CurUninstallStep = usPostUninstall then
  begin
    StartupLnk := ExpandConstant('{userstartup}\{#MyAppName}.lnk');
    if FileExists(StartupLnk) then
      DeleteFile(StartupLnk);

    ModelsDir := ExpandConstant('{app}\models');
    CudaDir := ExpandConstant('{app}\cuda_libs');
    VulkanDir := ExpandConstant('{app}\vulkan_bin');

    if MsgBox(
      CustomMessage('UninstallModelsPrompt'),
      mbConfirmation,
      MB_YESNO or MB_DEFBUTTON1
    ) = IDYES then
    begin
      if DirExists(ModelsDir) then
        DelTree(ModelsDir, True, True, True);
      if DirExists(CudaDir) then
        DelTree(CudaDir, True, True, True);
      if DirExists(VulkanDir) then
        DelTree(VulkanDir, True, True, True);
      // Also clean faster-whisper models from HF cache if present
      Exec(
        'powershell.exe',
        '-NoProfile -WindowStyle Hidden -Command "$h = Join-Path $env:USERPROFILE ''.cache\huggingface\hub''; if (Test-Path $h) { Get-ChildItem $h -Directory -Filter ''models--*faster-whisper*'' | Remove-Item -Recurse -Force -ErrorAction SilentlyContinue }"',
        '',
        SW_HIDE,
        ewWaitUntilTerminated,
        ResultCode
      );
      RemoveDir(ExpandConstant('{app}'));
    end;
  end;
end;
