; Per-user installer for Screentime (no admin rights). Built by tools/build.py:
;   ISCC /DAppVersion=1.0.0 /DSourceDir=dist\Screentime /DIconFile=build\screentime.ico installer\screentime.iss
; The in-app updater runs it with /VERYSILENT; [Run] then starts Screentime again.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{6C1F3E2A-9B7D-4C55-8E0A-5A3B2D9F7C41}
AppName=Screentime
AppVersion={#AppVersion}
AppVerName=Screentime {#AppVersion}
AppPublisher=Screentime
AppPublisherURL=https://github.com/Kyyora/screentime
AppUpdatesURL=https://github.com/Kyyora/screentime/releases
DefaultDirName={localappdata}\Programs\Screentime
DefaultGroupName=Screentime
DisableProgramGroupPage=yes
DisableDirPage=yes
PrivilegesRequired=lowest
OutputBaseFilename=Screentime-Setup-{#AppVersion}
SetupIconFile={#IconFile}
UninstallDisplayIcon={app}\Screentime.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=no

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; Flags: unchecked

[Files]
; Replace the whole program folder on update (data lives in %LOCALAPPDATA%\Screentime, not here).
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[InstallDelete]
Type: filesandordirs; Name: "{app}\_internal"

[Icons]
Name: "{autoprograms}\Screentime"; Filename: "{app}\Screentime.exe"
Name: "{autodesktop}\Screentime"; Filename: "{app}\Screentime.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Screentime.exe"; Description: "Start Screentime"; Flags: nowait postinstall

[UninstallRun]
Filename: "{sys}\taskkill.exe"; Parameters: "/f /im Screentime.exe"; Flags: runhidden; RunOnceId: "StopScreentime"

[Code]
function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Code: Integer;
begin
  { Stop a running copy so its files can be replaced. }
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/f /im Screentime.exe', '', SW_HIDE, ewWaitUntilTerminated, Code);
  Sleep(800);
  Result := '';
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usPostUninstall then
    RegDeleteValue(HKEY_CURRENT_USER, 'Software\Microsoft\Windows\CurrentVersion\Run', 'Screentime');
end;
