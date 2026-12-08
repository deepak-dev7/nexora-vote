#define AppName "NEXORA Vote"
#define AppVersion "1.0.0"

[Setup]
AppId={{B297A8D5-9291-4BB4-A29C-F56988D57763}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=Deepak S
DefaultDirName={localappdata}\Programs\NEXORA Vote
DefaultGroupName=NEXORA Vote
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.10240
OutputDir=output
OutputBaseFilename=NEXORA-Vote-Setup-1.0.0
UninstallDisplayIcon={app}\NEXORA Vote.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Shortcuts"

[Files]
Source: "..\dist\NEXORA Vote\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\NEXORA Vote"; Filename: "{app}\NEXORA Vote.exe"
Name: "{group}\Uninstall NEXORA Vote"; Filename: "{uninstallexe}"
Name: "{userdesktop}\NEXORA Vote"; Filename: "{app}\NEXORA Vote.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\NEXORA Vote.exe"; Description: "Launch NEXORA Vote"; Flags: nowait postinstall skipifsilent
