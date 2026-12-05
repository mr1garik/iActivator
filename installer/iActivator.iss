; Windows installer for iActivator (Inno Setup 6.3 or newer).
; Built by the GitHub workflow after `python build.py`:
;   iscc /DAppVersion=3.0.1 installer\iActivator.iss
; Output: dist\iActivator-windows-setup.exe
;
; Installs for the current user only (%LOCALAPPDATA%\Programs\iActivator), so neither the
; installation nor the in-app updates ask for administrator rights. History, settings and
; logs live in %APPDATA%\iActivator and are not touched by installing, updating or removing.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

; The Edge WebView2 Runtime bootstrapper is downloaded by the CI build next to this script.
; If it is present we bundle it and install it silently when the runtime is missing (see
; [Code] below); if the download failed the installer is still built, just without it.
#if FileExists(AddBackslash(SourcePath) + "MicrosoftEdgeWebview2Setup.exe")
  #define HaveWebView2
#endif

[Setup]
AppId={{9B4A6E2C-3F1D-4C8E-A7B5-6D2E1F0C9A31}
AppName=iActivator
AppVersion={#AppVersion}
AppVerName=iActivator {#AppVersion}
AppPublisher=mr1garik
AppPublisherURL=https://github.com/mr1garik/iActivator
AppSupportURL=https://github.com/mr1garik/iActivator/issues
AppUpdatesURL=https://github.com/mr1garik/iActivator/releases
VersionInfoVersion={#AppVersion}
DefaultDirName={autopf}\iActivator
DisableProgramGroupPage=yes
DisableDirPage=auto
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir=..\dist
OutputBaseFilename=iActivator-windows-setup
SetupIconFile=..\assets\icon.ico
UninstallDisplayIcon={app}\iActivator.exe
UninstallDisplayName=iActivator
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
; The app is closed by the in-app updater before this runs; this covers a manual install
; while it is still open (it may sit in the tray).
CloseApplications=force
RestartApplications=no

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"
Name: "ukrainian"; MessagesFile: "compiler:Languages\Ukrainian.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[InstallDelete]
; Library files of the previous version; the new ones are copied right after.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\iActivator\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
#ifdef HaveWebView2
; Packed into the installer (dontcopy = not written to {app}); extracted to {tmp} on demand.
Source: "MicrosoftEdgeWebview2Setup.exe"; Flags: dontcopy
#endif

[Icons]
Name: "{autoprograms}\iActivator"; Filename: "{app}\iActivator.exe"
Name: "{autodesktop}\iActivator"; Filename: "{app}\iActivator.exe"; Tasks: desktopicon

[Run]
; After a normal install: a "Launch iActivator" checkbox on the last page.
Filename: "{app}\iActivator.exe"; Description: "{cm:LaunchProgram,iActivator}"; Flags: nowait postinstall skipifsilent
; After a silent in-app update: start the app again.
Filename: "{app}\iActivator.exe"; Flags: nowait skipifnotsilent

#ifdef HaveWebView2
[Code]
// The Evergreen Edge WebView2 Runtime registers its version under these keys (per-machine
// on 64-bit lives under WOW6432Node; per-user under HKCU). A present, non-zero "pv" means
// the runtime is installed — the GUID is Microsoft's fixed id for the Evergreen Runtime.
function WebView2Installed: Boolean;
var
  pv: String;
begin
  Result := False;
  if RegQueryStringValue(HKLM, 'SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}', 'pv', pv) and (pv <> '') and (pv <> '0.0.0.0') then
    Result := True;
  if RegQueryStringValue(HKCU, 'SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}', 'pv', pv) and (pv <> '') and (pv <> '0.0.0.0') then
    Result := True;
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  ResultCode: Integer;
begin
  if (CurStep = ssPostInstall) and (not WebView2Installed) then
  begin
    ExtractTemporaryFile('MicrosoftEdgeWebview2Setup.exe');
    // Best effort: with no internet the bootstrapper just fails and the app's browser
    // fallback covers it, so the exit code is intentionally ignored (no error shown).
    Exec(ExpandConstant('{tmp}\MicrosoftEdgeWebview2Setup.exe'), '/silent /install', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
  end;
end;
#endif
