[Setup]
AppName=JARVIS Desktop
AppVersion=9.0
DefaultDirName={localappdata}\Programs\JARVIS
PrivilegesRequired=lowest
OutputBaseFilename=JARVIS-Setup
[Files]
Source: "dist\JARVIS\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs
[Icons]
Name: "{autoprograms}\JARVIS"; Filename: "{app}\JARVIS.exe"; WorkingDir: "{app}"
