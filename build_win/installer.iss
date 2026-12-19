; Inno Setup — إنستولر نسخة الديمو
[Setup]
AppName=AlGehanyTex Demo
AppVersion=1.0
DefaultDirName={autopf}\AlGehanyTex Demo
DefaultGroupName=AlGehanyTex Demo
OutputBaseFilename=AlGehanyTexDemoSetup
Compression=lzma2
SolidCompression=yes
PrivilegesRequired=lowest

[Files]
Source: "..\dist\AlGehanyTexDemo\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs

[Icons]
Name: "{group}\AlGehanyTex Demo"; Filename: "{app}\AlGehanyTexDemo.exe"
Name: "{autodesktop}\AlGehanyTex Demo"; Filename: "{app}\AlGehanyTexDemo.exe"

[Run]
Filename: "{app}\AlGehanyTexDemo.exe"; Description: "تشغيل النسخة التجريبية"; Flags: nowait postinstall skipifsilent
