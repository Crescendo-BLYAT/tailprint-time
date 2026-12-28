; Inno Setup 6 script: builds TailPrintTime-Setup-x.y.z.exe  (Server + Client, pick during setup)
#define MyAppName "TailPrint Time"
#define MyAppVersion "1.4.10"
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
// "What is this PC for?" stands in for Inno's component list. It ticks the same components, so
// /COMPONENTS= and /TYPE= on the command line and the choice made last time keep working.
var
  RolePage: TWizardPage;
  ServerButton, ClientButton, BothButton: TNewRadioButton;

// As in Attendance Time, a first install has nothing chosen ahead, so the page is never passed by
// without reading. An update, or a choice on the command line, starts with what it already says.
function RoleKnown: Boolean;
begin
  Result := (ExpandConstant('{param:TYPE}') <> '') or (ExpandConstant('{param:COMPONENTS}') <> '') or
    RegKeyExists(HKA, 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{6F1B7C52-3D0A-4E8B-9C57-7A1E2B9D4F10}_is1');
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
    'Choose one. You can run this setup again to add the other.');
  ServerButton := AddRole(4, 'Server: this PC shares its printers',
    'Choose this for the PC your printer is connected to. Phones and other computers print through it.');
  ClientButton := AddRole(80, 'Client: this PC prints on another computer',
    'Choose this if the printer is on another PC or a Raspberry Pi. Adds TailPrint Time to the "Send to" menu.');
  BothButton := AddRole(156, 'Both: share printers and print elsewhere',
    'Choose this if this PC has a printer to share and also prints on another computer''s printer.');
end;

procedure CurPageChanged(CurPageID: Integer);
begin
  // a silent setup never waits for an answer
  if (CurPageID = RolePage.ID) and not WizardSilent then
  begin
    if ServerButton.Checked or ClientButton.Checked or BothButton.Checked then
      exit;   // came back to the page: keep what was picked
    if not RoleKnown then
      WizardForm.NextButton.Enabled := False
    else if not WizardIsComponentSelected('client') then
      ServerButton.Checked := True
    else if not WizardIsComponentSelected('server') then
      ClientButton.Checked := True
    else
      BothButton.Checked := True;
  end;
end;

function ShouldSkipPage(PageID: Integer): Boolean;
begin
  Result := PageID = wpSelectComponents;
end;

function NextButtonClick(CurPageID: Integer): Boolean;
begin
  Result := True;
  // a silent setup keeps what the command line or the last install chose
  if (CurPageID = RolePage.ID) and not WizardSilent then
  begin
    if ServerButton.Checked then
      WizardSelectComponents('server,!client')
    else if ClientButton.Checked then
      WizardSelectComponents('!server,client')
    else
      WizardSelectComponents('server,client');
  end;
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
  Result := '';
end;

// The uninstaller offers the same choice as setup. Removing both is the normal uninstall; removing one part
// takes out only that part's files, shortcuts and start-up entries, and leaves TailPrint installed.
// /REMOVE=server or /REMOVE=client on the command line does the same without asking.
const
  UninstallKey = 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{6F1B7C52-3D0A-4E8B-9C57-7A1E2B9D4F10}_is1';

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

// so that an update, or setup run again, doesn't quietly bring the removed part back
procedure RememberOnly(Kept, Removed: String);
begin
  RegWriteStringValue(HKA, UninstallKey, 'Inno Setup: Selected Components', Kept);
  RegWriteStringValue(HKA, UninstallKey, 'Inno Setup: Deselected Components', Removed);
end;

procedure RemoveServer;
begin
  Run(ExpandConstant('{sys}\schtasks.exe'), '/end /tn "TailPrint Time Server"');
  Run(ExpandConstant('{sys}\schtasks.exe'), '/delete /f /tn "TailPrint Time Server"');
  Run(ExpandConstant('{sys}\taskkill.exe'), '/f /im {#ServerExe}');
  Run(ExpandConstant('{sys}\netsh.exe'), 'advfirewall firewall delete rule name=TailPrint');
  RegDeleteValue(HKEY_CURRENT_USER, 'Software\Microsoft\Windows\CurrentVersion\Run', 'TailPrint');
  DeleteFile(ExpandConstant('{userappdata}\TailPrint\background-task'));
  DelTree(ExpandConstant('{app}\server'), True, True, True);
  DeleteShortcuts('TailPrint Time Server');
  RememberOnly('client', 'server');
end;

procedure RemoveClient;
begin
  Run(ExpandConstant('{sys}\taskkill.exe'), '/f /im {#ClientExe}');
  // while its script is still there
  Run('powershell.exe', ExpandConstant('-NoProfile -ExecutionPolicy Bypass -File "{app}\client\scripts\remove-printer.ps1"'));
  RegDeleteValue(HKLM, 'SOFTWARE\Microsoft\Windows\CurrentVersion\Run', 'TailPrintTimeAgent');
  DelTree(ExpandConstant('{app}\client'), True, True, True);
  DeleteShortcuts('TailPrint Time Client');
  DeleteFile(ExpandConstant('{usersendto}\TailPrint Time.lnk'));
  RememberOnly('server', 'client');
end;

function AddChoice(Form: TSetupForm; Top: Integer; Title: String): TNewRadioButton;
begin
  Result := TNewRadioButton.Create(Form);
  Result.Parent := Form;
  Result.Left := ScaleX(20);
  Result.Top := ScaleY(Top);
  Result.Width := Form.ClientWidth - ScaleX(40);
  Result.Height := ScaleY(22);
  Result.Caption := Title;
end;

// 'server', 'client', 'both', or '' for Cancel
function AskWhatToRemove: String;
var
  Form: TSetupForm;
  Question: TNewStaticText;
  Server, Client, Both: TNewRadioButton;
  Ok, Cancel: TNewButton;
begin
  Result := '';
  // unscaled: Inno 6.7 scales the form itself
  Form := CreateCustomForm(400, 190, True, True);
  try
    Form.Caption := 'Uninstall {#MyAppName}';
    Question := TNewStaticText.Create(Form);
    Question.Parent := Form;
    Question.Left := ScaleX(20);
    Question.Top := ScaleY(16);
    Question.Caption := 'What do you want to remove? Your settings are kept.';
    Server := AddChoice(Form, 48, 'Server: stop sharing this PC''s printers');
    Client := AddChoice(Form, 76, 'Client: stop printing to other computers from this PC');
    Both := AddChoice(Form, 104, 'Both: remove TailPrint Time completely');
    Both.Checked := True;

    Ok := TNewButton.Create(Form);
    Ok.Parent := Form;
    Ok.Caption := 'Uninstall';
    Ok.ModalResult := mrOk;
    Ok.Default := True;
    Ok.SetBounds(Form.ClientWidth - ScaleX(196), Form.ClientHeight - ScaleY(44), ScaleX(84), ScaleY(28));
    Cancel := TNewButton.Create(Form);
    Cancel.Parent := Form;
    Cancel.Caption := 'Cancel';
    Cancel.ModalResult := mrCancel;
    Cancel.Cancel := True;
    Cancel.SetBounds(Form.ClientWidth - ScaleX(104), Form.ClientHeight - ScaleY(44), ScaleX(84), ScaleY(28));

    if Form.ShowModal = mrOk then
    begin
      if Server.Checked then
        Result := 'server'
      else if Client.Checked then
        Result := 'client'
      else
        Result := 'both';
    end;
  finally
    Form.Free;
  end;
end;

function InitializeUninstall: Boolean;
var
  Choice: String;
begin
  Result := True;
  // only one part installed: there is nothing to choose
  if not (FileExists(ExpandConstant('{app}\server\{#ServerExe}')) and
          FileExists(ExpandConstant('{app}\client\{#ClientExe}'))) then
    exit;
  Choice := Lowercase(ExpandConstant('{param:REMOVE}'));
  if (Choice = '') and not UninstallSilent then
  begin
    Choice := AskWhatToRemove;
    if Choice = '' then
    begin
      Result := False;
      exit;
    end;
  end;
  if (Choice <> 'server') and (Choice <> 'client') then
    exit;   // both: carry on with the normal uninstall
  if Choice = 'server' then
    RemoveServer
  else
    RemoveClient;
  if Choice = 'server' then
    SuppressibleMsgBox('TailPrint Time Server was removed. The Client is still installed.', mbInformation, MB_OK, IDOK)
  else
    SuppressibleMsgBox('TailPrint Time Client was removed. The Server is still installed.', mbInformation, MB_OK, IDOK);
  Result := False;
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
