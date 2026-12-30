; Instalador (Inno Setup 6). Quem chama é tools/build.py:
;   ISCC /DAppVersion=2.0.0 /DRoot=<repo> /DOutName=<arquivo> tools\installer.iss
; Instala só para o usuário (sem administrador) em %LOCALAPPDATA%\Programs\Video Downloader. Rodar de novo atualiza.
; Os dados (%USERPROFILE%\.videodownloader) e os vídeos baixados nunca são apagados, nem na desinstalação.

[Setup]
AppId={{E71B1B66-D758-43BB-8A68-EBE8E89B681A}
AppName=Video Downloader
AppVersion={#AppVersion}
AppPublisher=TheVino
AppPublisherURL=https://github.com/TheVino/VideoDownloader
DefaultDirName={autopf}\Video Downloader
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir={#Root}\dist
OutputBaseFilename={#OutName}
SetupIconFile={#Root}\assets\icon.ico
UninstallDisplayIcon={app}\Video Downloader.exe
LicenseFile={#Root}\LICENSE
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "pt"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[InstallDelete]
; arquivos da versão anterior
Type: filesandordirs; Name: "{app}\_internal"
Type: filesandordirs; Name: "{app}\engine"

[Files]
Source: "{#Root}\dist\Video Downloader\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Video Downloader"; Filename: "{app}\Video Downloader.exe"
Name: "{autodesktop}\Video Downloader"; Filename: "{app}\Video Downloader.exe"; Tasks: desktopicon

[Registry]
; o protocolo videodownloader:// (botão do navegador) é o app que registra; a desinstalação só limpa
Root: HKCU; Subkey: "Software\Classes\videodownloader"; Flags: dontcreatekey uninsdeletekey

[Run]
Filename: "{app}\Video Downloader.exe"; Description: "{cm:LaunchProgram,Video Downloader}"; Flags: nowait postinstall skipifsilent
