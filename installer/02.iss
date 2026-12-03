#define MyAppName "02"
#define MyAppVersion "1.0.0"
#define MyAppPublisher "Lord Aizen"
#define MyAppExeName "02.exe"

[Setup]
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={pf}\{#MyAppName}
DefaultGroupName={#MyAppName}
AllowNoIcons=yes
Compression=lzma
SolidCompression=yes
OutputDir=installer\output
OutputBaseFilename={#MyAppName}-setup-{#MyAppVersion}
PrivilegesRequired=lowest

[Files]
Source: "dist\02\*"; DestDir: "{app}"; Flags: recursivesubdirs createallsubdirs
Source: "resources\02-version.txt"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\Uninstall {#MyAppName}"; Filename: "{uninstallexe}"

[Run]
Filename: "{app}\{#MyAppExeName}"; Description="Launch {#MyAppName}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: filesandordirs; Name: "{app}"
