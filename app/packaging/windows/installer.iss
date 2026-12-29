; Inno Setup 6 script: builds TailPrintTime-Setup-x.y.z.exe  (a PC is a Server or a Client, picked during setup)
#define MyAppName "TailPrint Time"
#define MyAppVersion "1.4.13"
#define ServerExe "TailPrintTimeServer.exe"
#define ClientExe "TailPrintTimeClient.exe"
; Windows caches icons by file path: give the shortcuts their own file, and rename it if the art changes again
#define IconFile "tailprint-printer.ico"

[Setup]
; RoleKnown in [Code] looks the same id up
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
; the same look as Attendance Time's setup: white header with a line under it, grey page, small window
WizardStyle=classic
WizardSizePercent=100
; the printer in the top corner of each page, at 100%, 150%, 200% and 300% scaling
WizardSmallImageFile=wizard\small-55.bmp,wizard\small-83.bmp,wizard\small-110.bmp,wizard\small-165.bmp
PrivilegesRequired=admin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[LangOptions]
DialogFontName=Segoe UI
DialogFontSize=9

[Messages]
BeveledLabel={#MyAppName} {#MyAppVersion}

[Types]
Name: "server"; Description: "Server only (share this PC's printers)"
Name: "client"; Description: "Client only (print to other computers)"
Name: "custom"; Description: "Custom"; Flags: iscustom

[Components]
Name: "server"; Description: "TailPrint Time Server: share this PC's printers with phones and other computers"; Types: server
Name: "client"; Description: "TailPrint Time Client: print files on another computer's printer (adds 'Send to' menu)"; Types: client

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
Filename: "{app}\client\{#ClientExe}"; Parameters: "--agent"; Description: "Start the virtual printer helper now"; Components: client; Tasks: virtualprinter; Flags: nowait postinstall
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
// "What is this PC for?" stands in for Inno's component list. An update keeps what the PC is without
// asking; a first install, or a PC that still has both, has nothing chosen ahead.
var
  RolePage: TWizardPage;
  ServerButton, ClientButton: TNewRadioButton;

// A PC is a Server or a Client, never both. What is on it now is read from the program files.
function HasServer: Boolean;
begin
  Result := FileExists(ExpandConstant('{app}\server\{#ServerExe}'));
end;

function HasClient: Boolean;
begin
  Result := FileExists(ExpandConstant('{app}\client\{#ClientExe}'));
end;

function RoleGiven: Boolean;
begin
  Result := (ExpandConstant('{param:TYPE}') <> '') or (ExpandConstant('{param:COMPONENTS}') <> '');
end;

procedure RoleChosen(Sender: TObject);
begin
  WizardForm.NextButton.Enabled := True;
end;

function AddRole(Top: Integer; Title, Explanation: String): TNewRadioButton;
var
  Text: TNewStaticText;
begin
  Result := TNewRadioButton.Create(RolePage);
  Result.Parent := RolePage.Surface;
  Result.Top := ScaleY(Top);
  Result.Width := RolePage.SurfaceWidth;
  Result.Height := ScaleY(20);
  Result.Caption := Title;
  Result.OnClick := @RoleChosen;

  Text := TNewStaticText.Create(RolePage);
  Text.Parent := RolePage.Surface;
  Text.AutoSize := False;
  Text.WordWrap := True;
  Text.Left := ScaleX(18);
  Text.Top := ScaleY(Top + 23);
  Text.Width := RolePage.SurfaceWidth - ScaleX(18);
  Text.Height := ScaleY(36);
  Text.Caption := Explanation;
end;

procedure InitializeWizard;
begin
  RolePage := CreateCustomPage(wpSelectDir, 'What is this PC for?',
    'Choose one. To change it later, uninstall and run this setup again; your settings are kept.');
  ServerButton := AddRole(4, 'Server: this PC shares its printers',
    'Choose this for the PC your printer is connected to. Phones and other computers print through it.');
  ClientButton := AddRole(80, 'Client: this PC prints on another computer',
    'Choose this if the printer is on another PC or a Raspberry Pi. Adds TailPrint Time to the "Send to" menu.');
end;

procedure CurPageChanged(CurPageID: Integer);
var
  Note: TNewStaticText;
begin
  // a silent setup never waits for an answer
  if (CurPageID = RolePage.ID) and not WizardSilent then
  begin
    if ServerButton.Checked or ClientButton.Checked then
      exit;   // came back to the page: keep what was picked
    if RoleGiven then
    begin
      if WizardIsComponentSelected('client') then
        ClientButton.Checked := True
      else
        ServerButton.Checked := True;
      exit;
    end;
    WizardForm.NextButton.Enabled := False;
    if HasServer and HasClient then
    begin
      Note := TNewStaticText.Create(RolePage);
      Note.Parent := RolePage.Surface;
      Note.AutoSize := False;
      Note.WordWrap := True;
      Note.Top := ScaleY(160);
      Note.Width := RolePage.SurfaceWidth;
      Note.Height := ScaleY(48);
      Note.Caption := 'This PC has both now. A PC is one of them from this version on: the other is ' +
        'removed, and its settings and paired devices are kept.';
    end;
  end;
end;

function ShouldSkipPage(PageID: Integer): Boolean;
begin
  Result := PageID = wpSelectComponents;
  // A silent update of a PC that has both keeps both. It has to be said: the released installer recorded
  // a "full" type that is gone, and Inno would fall back to Server only and remove the Client.
  if (PageID = RolePage.ID) and WizardSilent and not RoleGiven and HasServer and HasClient then
    WizardSelectComponents('server,client');
  // an update of a PC that is already one of them
  if (PageID = RolePage.ID) and not RoleGiven and (HasServer <> HasClient) then
  begin
    if HasServer then
      WizardSelectComponents('server,!client')
    else
      WizardSelectComponents('!server,client');
    Result := True;
  end;
end;

function NextButtonClick(CurPageID: Integer): Boolean;
begin
  Result := True;
  // a silent setup keeps what the command line or the last install chose
  if (CurPageID = RolePage.ID) and not WizardSilent then
  begin
    if ServerButton.Checked then
      WizardSelectComponents('server,!client')
    else
      WizardSelectComponents('!server,client');
  end;
end;

procedure Run(Exe, Params: String);
var
  Code: Integer;
begin
  Exec(Exe, Params, '', SW_HIDE, ewWaitUntilTerminated, Code);
end;

procedure DeleteShortcuts(Name: String);
begin
  DeleteFile(ExpandConstant('{commonprograms}\{#MyAppName}\') + Name + '.lnk');
  DeleteFile(ExpandConstant('{autodesktop}\') + Name + '.lnk');
end;

// Both removals leave %APPDATA%\TailPrint alone: settings and paired devices are still there
// if the PC is ever set up that way again.
procedure RemoveServer;
begin
  Run(ExpandConstant('{sys}\schtasks.exe'), '/delete /f /tn "TailPrint Time Server"');
  Run(ExpandConstant('{sys}\netsh.exe'), 'advfirewall firewall delete rule name=TailPrint');
  RegDeleteValue(HKEY_CURRENT_USER, 'Software\Microsoft\Windows\CurrentVersion\Run', 'TailPrint');
  DeleteFile(ExpandConstant('{userappdata}\TailPrint\background-task'));
  DelTree(ExpandConstant('{app}\server'), True, True, True);
  DeleteShortcuts('TailPrint Time Server');
end;

procedure RemoveClient;
begin
  // while its script is still there
  Run('powershell.exe', ExpandConstant('-NoProfile -ExecutionPolicy Bypass -File "{app}\client\scripts\remove-printer.ps1"'));
  RegDeleteValue(HKLM, 'SOFTWARE\Microsoft\Windows\CurrentVersion\Run', 'TailPrintTimeAgent');
  DelTree(ExpandConstant('{app}\client'), True, True, True);
  DeleteShortcuts('TailPrint Time Client');
  DeleteFile(ExpandConstant('{usersendto}\TailPrint Time.lnk'));
end;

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
  // the part that was not chosen goes (a silent update of a PC with both has no choice made, so keeps both)
  if WizardIsComponentSelected('server') and not WizardIsComponentSelected('client') and HasClient then
    RemoveClient;
  if WizardIsComponentSelected('client') and not WizardIsComponentSelected('server') and HasServer then
    RemoveServer;
  Result := '';
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usUninstall then
  begin
    // remove the "start with Windows" entry the server app created for the current user
    RegDeleteValue(HKEY_CURRENT_USER, 'Software\Microsoft\Windows\CurrentVersion\Run', 'TailPrint');
    DeleteFile(ExpandConstant('{userappdata}\TailPrint\background-task'));
    // the name under which update notifications are shown
    RegDeleteKeyIncludingSubkeys(HKEY_CURRENT_USER, 'Software\Classes\AppUserModelId\Crescendo.TailPrintTime');
  end;
end;
