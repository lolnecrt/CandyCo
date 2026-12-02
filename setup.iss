#define AppName "Отдача"
#define AppVersion "5"
#define AppExe "Отдача.exe"

[Setup]
AppId={{A7B3E1C4-6D20-4F5A-9C11-0E2F8B7A4D61}
AppName={#AppName}
AppVersion={#AppVersion}
DefaultDirName={localappdata}\{#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=готово
OutputBaseFilename=Setup
SetupIconFile=иконка.ico
UninstallDisplayIcon={app}\{#AppExe}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Files]
Source: "выпуск\app\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"

[Run]
Filename: "{app}\{#AppExe}"; Description: "Открыть «Отдача»"; Flags: nowait postinstall skipifsilent
