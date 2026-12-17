#define AppName "SUN TIME"
#define AppVersion "3.2.0"
#define AppPublisher "SUN TIME"

[Setup]
AppId={{D0E21D87-1D5D-4D1C-A8C9-9F6D80A34D11}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#AppPublisher}
DefaultDirName={localappdata}\Programs\SUN TIME
DefaultGroupName=SUN TIME
OutputDir=dist_installer
OutputBaseFilename=Setup_SUN_TIME_3_2
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64
UninstallDisplayIcon={app}\SUN_TIME.exe

[Languages]
Name: "vietnamese"; MessagesFile: "installer_languages\Vietnamese.isl"

[Tasks]
Name: "desktopicon"; Description: "Tạo biểu tượng ngoài màn hình Desktop"; GroupDescription: "Tùy chọn:"

[Files]
Source: "dist\SUN_TIME\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\SUN TIME"; Filename: "{app}\SUN_TIME.exe"
Name: "{autodesktop}\SUN TIME"; Filename: "{app}\SUN_TIME.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\SUN_TIME.exe"; Description: "Khởi chạy SUN TIME"; Flags: nowait postinstall skipifsilent