
#define MyAppName "S7VEN"
#define MyAppVersion "0.3.0"
#define MyAppPublisher "S7VEN"

[Setup]
AppId={{B7C9D8E1-4A62-4F35-9D81-2C7E6A5B103F}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
VersionInfoVersion={#MyAppVersion}
VersionInfoProductVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}

DefaultDirName={autopf}\S7VEN
DefaultGroupName=S7VEN
UninstallDisplayName=S7VEN
UninstallDisplayIcon={app}\S7VEN.exe

OutputDir=installer
OutputBaseFilename=S7VEN-Setup

SetupIconFile=src\seven\gui\frontend\assets\icons\s7ven-icon.ico

ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=admin

WizardStyle=modern
DisableProgramGroupPage=yes

Compression=lzma2
SolidCompression=yes

CloseApplications=yes
RestartApplications=no

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional shortcuts:"; Flags: unchecked

[Files]
Source: "dist\S7VEN\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\S7VEN"; Filename: "{app}\S7VEN.exe"; WorkingDir: "{app}"
Name: "{autodesktop}\S7VEN"; Filename: "{app}\S7VEN.exe"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\S7VEN.exe"; Description: "Launch S7VEN"; Flags: postinstall nowait skipifsilent
