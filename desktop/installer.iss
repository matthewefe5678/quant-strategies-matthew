; Crystal Desk Windows installer (Inno Setup 6). Built by .github/workflows/windows-release.yml:
;   iscc /DAppVersion=1.2.3 /DSourceDir=..\build\dist desktop\installer.iss
; Installs per user (no administrator rights) into %LOCALAPPDATA%\Programs\Crystal Desk.
; Upgrades keep app\data (your simulated account, settings, alerts and caches).

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#ifndef SourceDir
  #define SourceDir "..\build\dist"
#endif

[Setup]
AppId={{6F1C2B7E-3D4A-4E59-9B8C-C7A1D2E3F405}
AppName=Crystal Desk
AppVersion={#AppVersion}
AppVerName=Crystal Desk {#AppVersion}
AppPublisher=Crystal Desk
DefaultDirName={localappdata}\Programs\Crystal Desk
DefaultGroupName=Crystal Desk
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\build\installer
OutputBaseFilename=CrystalDesk-Setup-{#AppVersion}
SetupIconFile=crystal.ico
UninstallDisplayIcon={app}\desktop\crystal.ico
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=force
RestartApplications=no
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Shortcuts:"

[InstallDelete]
; a clean Python and code on every upgrade, so no stale package is left behind; app\data is kept
Type: filesandordirs; Name: "{app}\python"
Type: filesandordirs; Name: "{app}\strategies\_lib"
Type: files; Name: "{app}\app\*.py"

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{group}\Crystal Desk"; Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\desktop\launcher.py"""; WorkingDir: "{app}"; IconFilename: "{app}\desktop\crystal.ico"
Name: "{userdesktop}\Crystal Desk"; Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\desktop\launcher.py"""; WorkingDir: "{app}"; IconFilename: "{app}\desktop\crystal.ico"; Tasks: desktopicon

[Run]
; after a normal install: offer to start; after a silent update: start again by itself
Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\desktop\launcher.py"""; WorkingDir: "{app}"; Description: "Start Crystal Desk"; Flags: nowait postinstall skipifsilent
Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\desktop\launcher.py"""; WorkingDir: "{app}"; Flags: nowait; Check: WizardSilent

[UninstallDelete]
Type: filesandordirs; Name: "{app}\python"
