; Inno Setup 6 script: builds TailPrintTime-Setup-x.y.z.exe
#define MyAppName "TailPrint Time"
#define MyAppVersion "1.0.0"
#define MyAppExe "TailPrintTime.exe"

[Setup]
AppId={{6F1B7C52-3D0A-4E8B-9C57-7A1E2B9D4F10}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher=TailPrint Time
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
OutputDir=Output
OutputBaseFilename=TailPrintTime-Setup-{#MyAppVersion}
SetupIconFile=..\tailprint\assets\icon.ico
UninstallDisplayIcon={app}\{#MyAppExe}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=admin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; Flags: unchecked

[Files]
Source: "..\dist\TailPrintTime\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExe}"
Name: "{group}\Uninstall {#MyAppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExe}"; Tasks: desktopicon

[Run]
; Only Tailscale addresses (100.64.0.0/10) may reach the server port
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=TailPrint"; Flags: runhidden
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall add rule name=TailPrint dir=in action=allow protocol=TCP localport=8631 remoteip=100.64.0.0/10 profile=any"; Flags: runhidden; StatusMsg: "Opening the firewall for Tailscale..."
Filename: "{app}\{#MyAppExe}"; Description: "Launch TailPrint Time"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=TailPrint"; Flags: runhidden; RunOnceId: "DelFirewall"

[Code]
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usUninstall then
  begin
    // remove the "start with Windows" entry the app created for the current user
    RegDeleteValue(HKEY_CURRENT_USER, 'Software\Microsoft\Windows\CurrentVersion\Run', 'TailPrint');
  end;
end;
