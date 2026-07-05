; Inno Setup script cho Text Remover
; Mở file này bằng Inno Setup Compiler, chỉnh lại đường dẫn nếu cần, rồi Build.

#define MyAppName "Xoa Text Trong Video"
#define MyAppVersion "1.0"
#define MyAppExeName "TextRemover.exe"

[Setup]
AppId={{B8F1E2A0-0000-0000-0000-000000000001}}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
OutputBaseFilename=TextRemover_Setup
Compression=lzma2
SolidCompression=yes
OutputDir=installer_output
DisableProgramGroupPage=yes

[Languages]
Name: "vietnamese"; MessagesFile: "compiler:Languages\Vietnamese.isl"

[Files]
; Copy toàn bộ nội dung thư mục dist\TextRemover vào thư mục cài đặt
Source: "dist\TextRemover\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Chạy {#MyAppName}"; Flags: nowait postinstall skipifsilent
