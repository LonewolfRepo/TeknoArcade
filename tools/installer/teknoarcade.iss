; TeknoArcade's one-click Windows installer (Inno Setup 6), built by .github/workflows/installer.yml
; from a staging folder: python\ (Python's embeddable build + PyYAML, pygame-ce), app\teknoarcade\,
; menu\ (our ES-DE build), wal\ (windowsarcadeloader + our fixes), dirs.iss (one Games folder per system).
#ifndef Version
  #define Version "0.1.0"
#endif
#define Stage "..\..\build\stage"

[Setup]
AppId=TeknoArcade
AppName=TeknoArcade
AppVersion={#Version}
AppPublisher=TeknoArcade (open source, GPL-3.0)
AppPublisherURL=https://github.com/LonewolfRepo/TeknoArcade
DefaultDirName={%USERPROFILE}\TeknoArcade
DirExistsWarning=no
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\..\build
OutputBaseFilename=TeknoArcade-Setup
SetupIconFile=..\..\teknoarcade\data\brand\teknoarcade.ico
UninstallDisplayIcon={app}\app\teknoarcade\data\brand\teknoarcade.ico
LicenseFile=..\..\LICENSE
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern

[Tasks]
Name: desktopicon; Description: "Desktop shortcut"
Name: runtimes; Description: "Windows runtimes games need, if missing (Visual C++, PhysX: from Microsoft and NVIDIA, signature checked)"

[InstallDelete]
; the program itself is replaced whole, so no old module lingers; settings, saves and games are elsewhere
Type: filesandordirs; Name: "{app}\app\teknoarcade"

[Files]
Source: "{#Stage}\python\*"; DestDir: "{app}\python"; Flags: recursesubdirs ignoreversion
Source: "{#Stage}\app\*"; DestDir: "{app}\app"; Flags: recursesubdirs ignoreversion
; where TeknoArcade looks for its programs (launcher.find_exe: %APPDATA%\TeknoArcade\emulators\<id>)
Source: "{#Stage}\menu\*"; DestDir: "{userappdata}\TeknoArcade\emulators\es-de"; Flags: recursesubdirs ignoreversion
Source: "{#Stage}\wal\*"; DestDir: "{userappdata}\TeknoArcade\emulators\windowsarcadeloader"; Excludes: "launcher.yaml"; Flags: recursesubdirs ignoreversion
Source: "{#Stage}\wal\launcher.yaml"; DestDir: "{userappdata}\TeknoArcade\emulators\windowsarcadeloader"; Flags: onlyifdoesntexist uninsneveruninstall

[Dirs]
#include Stage + "\dirs.iss"

[Icons]
Name: "{userprograms}\TeknoArcade"; Filename: "{app}\python\pythonw.exe"; Parameters: "-m teknoarcade menu"; WorkingDir: "{app}\app"; IconFilename: "{app}\app\teknoarcade\data\brand\teknoarcade.ico"
Name: "{userdesktop}\TeknoArcade"; Filename: "{app}\python\pythonw.exe"; Parameters: "-m teknoarcade menu"; WorkingDir: "{app}\app"; IconFilename: "{app}\app\teknoarcade\data\brand\teknoarcade.ico"; Tasks: desktopicon

[Run]
Filename: "{app}\python\python.exe"; Parameters: "-m teknoarcade runtimes"; WorkingDir: "{app}\app"; StatusMsg: "Installing the Windows runtimes games need..."; Flags: runhidden waituntilterminated; Tasks: runtimes
Filename: "{app}\python\pythonw.exe"; Parameters: "-m teknoarcade menu"; WorkingDir: "{app}\app"; Description: "Start TeknoArcade now"; Flags: postinstall nowait skipifsilent

[Messages]
FinishedLabel=TeknoArcade is installed. To add games, put them in [name]\Games (one folder per system is made for you), or pick any folder in Settings > Game Library.%n%nTo remove it, use Windows Settings > Apps. Your games and saves stay.

[Code]
// A first install keeps games in {app}\Games; an existing settings.yaml is the user's and stays.
procedure CurStepChanged(CurStep: TSetupStep);
var
  Settings: String;
begin
  if CurStep = ssPostInstall then
  begin
    Settings := ExpandConstant('{userappdata}\TeknoArcade\settings.yaml');
    if not FileExists(Settings) then
      SaveStringToFile(Settings, 'library:' + #13#10 + '  roms: ''' + ExpandConstant('{app}\Games') + '''' + #13#10, False);
  end;
end;
