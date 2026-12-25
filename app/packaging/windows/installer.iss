; Inno Setup 6 script: builds TailPrintTime-Setup-x.y.z.exe  (Server + Client, pick during setup)
#define MyAppName "TailPrint Time"
#define MyAppVersion "1.4.6"
#define ServerExe "TailPrintTimeServer.exe"
#define ClientExe "TailPrintTimeClient.exe"
; Windows caches icons by file path: give the shortcuts their own file, and rename it if the art changes again
#define IconFile "tailprint-printer.ico"

[Setup]
AppId={{6F1B7C52-3D0A-4E8B-9C57-7A1E2B9D4F10}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
; without this Windows lists the app as "TailPrint Time version x.y.z"
AppVerName={#MyAppName}
AppPublisher=Crescendo_BLYAT
AppPublisherURL=https://ko-fi.com/coffeetime_with_crescendo
AppSupportURL=https://www.reddit.com/r/CrescendoTime/
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
OutputDir=Output
OutputBaseFilename=TailPrintTime-Setup-{#MyAppVersion}
SetupIconFile=..\..\tailprint\assets\icon.ico
UninstallDisplayIcon={app}\{#IconFile}
; tell Explorer to redraw icons, or an update can leave the old picture on existing shortcuts
ChangesAssociations=yes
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

[Types]
Name: "full"; Description: "Server and Client"
Name: "server"; Description: "Server only (share this PC's printers)"
Name: "client"; Description: "Client only (print to other computers)"
Name: "custom"; Description: "Custom"; Flags: iscustom

[Components]
Name: "server"; Description: "TailPrint Time Server: share this PC's printers with phones and other computers"; Types: full server
Name: "client"; Description: "TailPrint Time Client: print files on another computer's printer (adds 'Send to' menu)"; Types: full client

[Tasks]
Name: "desktopicon"; Description: "Create desktop shortcuts"; Flags: unchecked
Name: "virtualprinter"; Description: "Add a ""TailPrint Time"" printer to Windows, so any app can print to a TailPrint Time server"; Components: client

[InstallDelete]
; An update must not mix old and new program files. Settings live in %APPDATA%\TailPrint and are not touched.
Type: filesandordirs; Name: "{app}\server"; Components: server
Type: filesandordirs; Name: "{app}\client"; Components: client
; the single-program layout of version 1.0
Type: filesandordirs; Name: "{app}\_internal"
Type: files; Name: "{app}\TailPrintTime.exe"
Type: files; Name: "{group}\TailPrint Time.lnk"
Type: files; Name: "{autodesktop}\TailPrint Time.lnk"

[Files]
Source: "..\..\..\LICENSE"; DestDir: "{app}"; DestName: "LICENSE.txt"; Flags: ignoreversion
Source: "..\..\..\THIRD-PARTY.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\..\tailprint\assets\icon.ico"; DestDir: "{app}"; DestName: "{#IconFile}"; Flags: ignoreversion
Source: "..\..\dist\server\TailPrintTimeServer\*"; DestDir: "{app}\server"; Components: server; Flags: recursesubdirs ignoreversion createallsubdirs
Source: "..\..\dist\client\TailPrintTimeClient\*"; DestDir: "{app}\client"; Components: client; Flags: recursesubdirs ignoreversion createallsubdirs
Source: "scripts\*"; DestDir: "{app}\client\scripts"; Components: client; Flags: ignoreversion

[Icons]
Name: "{group}\TailPrint Time Server"; Filename: "{app}\server\{#ServerExe}"; Components: server; IconFilename: "{app}\{#IconFile}"
Name: "{group}\TailPrint Time Client"; Filename: "{app}\client\{#ClientExe}"; Components: client; IconFilename: "{app}\{#IconFile}"
Name: "{group}\Uninstall {#MyAppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\TailPrint Time Server"; Filename: "{app}\server\{#ServerExe}"; Components: server; Tasks: desktopicon; IconFilename: "{app}\{#IconFile}"
Name: "{autodesktop}\TailPrint Time Client"; Filename: "{app}\client\{#ClientExe}"; Components: client; Tasks: desktopicon; IconFilename: "{app}\{#IconFile}"
; right-click a file > Send to > TailPrint Time
Name: "{sendto}\TailPrint Time"; Filename: "{app}\client\{#ClientExe}"; Components: client; IconFilename: "{app}\{#IconFile}"

[Run]
; rebuild the signed-in user's icon cache
Filename: "{sys}\ie4uinit.exe"; Parameters: "-show"; Flags: runhidden runasoriginaluser
; Only Tailscale addresses (100.64.0.0/10) may reach the server port
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=TailPrint"; Flags: runhidden; Components: server
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall add rule name=TailPrint dir=in action=allow protocol=TCP localport=8631 remoteip=100.64.0.0/10 profile=any"; Flags: runhidden; Components: server; StatusMsg: "Opening the firewall for Tailscale..."
Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\client\scripts\install-printer.ps1"""; Flags: runhidden waituntilterminated; Components: client; Tasks: virtualprinter; StatusMsg: "Adding the TailPrint Time virtual printer..."
Filename: "{app}\client\{#ClientExe}"; Parameters: "--agent"; Description: "Start the virtual printer helper now"; Components: client; Tasks: virtualprinter; Flags: nowait postinstall skipifsilent
; restart the start-before-sign-in task after an update (does nothing if that's switched off)
Filename: "{sys}\schtasks.exe"; Parameters: "/run /tn ""TailPrint Time Server"""; Flags: runhidden; Components: server
Filename: "{app}\server\{#ServerExe}"; Description: "Launch TailPrint Time Server"; Components: server; Flags: nowait postinstall skipifsilent
Filename: "{app}\client\{#ClientExe}"; Description: "Launch TailPrint Time Client"; Components: client; Flags: nowait postinstall skipifsilent unchecked

[Registry]
; start the virtual-printer helper at sign-in (all users)
Root: HKLM; Subkey: "SOFTWARE\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "TailPrintTimeAgent"; ValueData: """{app}\client\{#ClientExe}"" --agent"; Flags: uninsdeletevalue; Components: client; Tasks: virtualprinter

[UninstallRun]
Filename: "{sys}\schtasks.exe"; Parameters: "/delete /f /tn ""TailPrint Time Server"""; Flags: runhidden; RunOnceId: "DelTask"
Filename: "{sys}\taskkill.exe"; Parameters: "/f /im {#ServerExe}"; Flags: runhidden; RunOnceId: "KillServer"
Filename: "{sys}\taskkill.exe"; Parameters: "/f /im {#ClientExe}"; Flags: runhidden; RunOnceId: "KillClient"
Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\client\scripts\remove-printer.ps1"""; Flags: runhidden waituntilterminated; RunOnceId: "DelVirtualPrinter"
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=TailPrint"; Flags: runhidden; RunOnceId: "DelFirewall"

[Code]
function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Code: Integer;
begin
  // the start-before-sign-in server has no window to close, so stop it before replacing its files
  Exec(ExpandConstant('{sys}\schtasks.exe'), '/end /tn "TailPrint Time Server"', '', SW_HIDE, ewWaitUntilTerminated, Code);
  // a program that is still running (the tray helper has no window) would keep its old files locked
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/f /im {#ServerExe}', '', SW_HIDE, ewWaitUntilTerminated, Code);
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/f /im {#ClientExe}', '', SW_HIDE, ewWaitUntilTerminated, Code);
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/f /im TailPrintTime.exe', '', SW_HIDE, ewWaitUntilTerminated, Code);
  Result := '';
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usUninstall then
  begin
    // remove the "start with Windows" entry the server app created for the current user
    RegDeleteValue(HKEY_CURRENT_USER, 'Software\Microsoft\Windows\CurrentVersion\Run', 'TailPrint');
    DeleteFile(ExpandConstant('{userappdata}\TailPrint\background-task'));
  end;
end;
