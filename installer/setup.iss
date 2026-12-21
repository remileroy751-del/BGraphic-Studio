; Script Inno Setup — installateur Windows de B-Graphic Studio
#define MyAppName "B-Graphic Studio"
#define MyAppVersion "1.5.0"
#define MyAppExe "BGraphicStudio.exe"

[Setup]
AppId={{B6A1C0DE-5A11-4F0E-9C3B-2D7B9A6E1F01}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher=B-Graphic Studio
DefaultDirName={autopf}\BGraphicStudio
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
OutputDir=..\dist_installer
OutputBaseFilename=BGraphicStudio_Setup
SetupIconFile=..\assets\icon.ico
UninstallDisplayIcon={app}\{#MyAppExe}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=admin
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "french"; MessagesFile: "compiler:Languages\French.isl"

[Tasks]
Name: "desktopicon"; Description: "Créer une icône sur le Bureau"; GroupDescription: "Icônes :"

[Files]
Source: "..\dist\BGraphicStudio\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExe}"; Description: "Lancer {#MyAppName}"; Flags: nowait postinstall skipifsilent

[Code]
// À la désinstallation : proposer de supprimer aussi les données (base, factures, configuration)
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usPostUninstall then
  begin
    if MsgBox('Supprimer aussi toutes les données de B-Graphic Studio sur cet ordinateur' + #13#10 +
              '(base de données, factures, configuration) ?' + #13#10 + #13#10 +
              'Choisissez « Non » pour les conserver.', mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
    begin
      DelTree(ExpandConstant('{userappdata}\BGraphicStudio'), True, True, True);
      DelTree(ExpandConstant('{localappdata}\BGraphicStudio'), True, True, True);
    end;
  end;
end;
