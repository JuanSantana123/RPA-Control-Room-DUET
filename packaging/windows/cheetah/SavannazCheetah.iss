#define ProductName "SAVANNAZ Cheetah"
#define ProductVersion "1.0.0"
#define SourceRoot "{{SOURCE_ROOT}}"
#define SecretConfig "{{CONFIG_FILE}}"
#define AssetDir "{{ASSET_DIR}}"

[Setup]
AppId={{BFD46468-5320-4174-81AA-B5D94C9892EA}
AppName={#ProductName}
AppVersion={#ProductVersion}
AppPublisher=SAVANNAZ
DefaultDirName={autopf}\Savannaz\Cheetah
DefaultGroupName=SAVANNAZ
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=admin
OutputDir={{OUTPUT_DIR}}
OutputBaseFilename={{OUTPUT_BASE}}
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
WizardImageFile={#AssetDir}\wizard-light.bmp
WizardSmallImageFile={#AssetDir}\small.bmp
SetupIconFile={#AssetDir}\savannaz-cheetah.ico
UninstallDisplayIcon={app}\savannaz-cheetah.ico
CloseApplications=yes
RestartApplications=no
DisableProgramGroupPage=yes

[Languages]
Name: "brazilianportuguese"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Files]
Source: "{#SourceRoot}\agent\RPA-Agent.exe"; DestDir: "{app}"; Flags: ignoreversion restartreplace
Source: "{#SourceRoot}\agent\RPA-Agent-Service.exe"; DestDir: "{app}"; Flags: ignoreversion restartreplace
Source: "{#SourceRoot}\agent\RPA-Agent-Session-Broker.exe"; DestDir: "{app}"; Flags: ignoreversion restartreplace
Source: "{#SourceRoot}\agent\runtime\python\*"; DestDir: "{app}\runtime\python"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#SourceRoot}\agent\sdk\*"; DestDir: "{app}\sdk"; Excludes: "__pycache__\*;*.pyc"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#SourceRoot}\agent\native\credential_provider\*"; DestDir: "{app}\native\credential_provider"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#SourceRoot}\agent\runtime_bootstrap.ps1"; DestDir: "{app}\tools"; Flags: ignoreversion
Source: "{#SecretConfig}"; DestDir: "{app}"; DestName: "config.json"; Flags: ignoreversion
Source: "{#AssetDir}\savannaz-cheetah.ico"; DestDir: "{app}"; Flags: ignoreversion

[Dirs]
Name: "{commonappdata}\Savannaz\Cheetah\robots"; Permissions: admins-full system-full
Name: "{commonappdata}\Savannaz\Cheetah\logs"; Permissions: admins-full system-full
Name: "{commonappdata}\Savannaz\Cheetah\diagnostics"; Permissions: admins-full system-full

[Run]
Filename: "powershell.exe"; Parameters: "-NoProfile -NonInteractive -ExecutionPolicy Bypass -File ""{app}\tools\runtime_bootstrap.ps1"" -AgentRoot ""{app}"" -PythonVersion 3.12.3"; StatusMsg: "Validando runtime Python isolado..."; Flags: runhidden waituntilterminated
Filename: "{sys}\icacls.exe"; Parameters: """{app}\config.json"" /inheritance:r /grant:r *S-1-5-18:F *S-1-5-32-544:F"; StatusMsg: "Protegendo credenciais de inscrição..."; Flags: runhidden waituntilterminated
Filename: "powershell.exe"; Parameters: "-NoProfile -NonInteractive -ExecutionPolicy Bypass -File ""{app}\native\credential_provider\register_duet_credential_provider.ps1"""; StatusMsg: "Integrando sessão Windows..."; Flags: runhidden waituntilterminated
Filename: "{app}\RPA-Agent-Service.exe"; Parameters: "--startup auto install"; StatusMsg: "Registrando o serviço Cheetah..."; Flags: runhidden waituntilterminated; Check: not ServiceExists
Filename: "{app}\RPA-Agent-Service.exe"; Parameters: "--startup auto update"; StatusMsg: "Atualizando o serviço Cheetah..."; Flags: runhidden waituntilterminated; Check: ServiceExists
Filename: "{app}\RPA-Agent-Service.exe"; Parameters: "start --wait 30"; StatusMsg: "Conectando ao Control Room..."; Flags: runhidden waituntilterminated

[Icons]
Name: "{group}\Diagnóstico do Cheetah"; Filename: "explorer.exe"; Parameters: """{commonappdata}\Savannaz\Cheetah\diagnostics"""
Name: "{group}\Reparar Cheetah"; Filename: "{uninstallexe}"; Parameters: "/REPAIR"
Name: "{group}\Reinscrever Runner"; Filename: "{app}\RPA-Agent.exe"; Parameters: "--reenroll"

[UninstallRun]
Filename: "{app}\RPA-Agent-Service.exe"; Parameters: "stop --wait 30"; Flags: runhidden waituntilterminated skipifdoesntexist; RunOnceId: "StopCheetahService"
Filename: "{app}\RPA-Agent-Service.exe"; Parameters: "uninstall"; Flags: runhidden waituntilterminated skipifdoesntexist; RunOnceId: "RemoveCheetahService"
Filename: "powershell.exe"; Parameters: "-NoProfile -NonInteractive -ExecutionPolicy Bypass -File ""{app}\native\credential_provider\rollback_duet_credential_provider.ps1"""; Flags: runhidden waituntilterminated skipifdoesntexist; RunOnceId: "RemoveCheetahProvider"

[Code]
function ServiceExists: Boolean;
var ResultCode: Integer;
begin
  Exec(ExpandConstant('{sys}\sc.exe'), 'query DUETAgentService', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
  Result := ResultCode = 0;
end;

procedure InitializeWizard;
begin
  WizardForm.Caption := 'SAVANNAZ Cheetah · Runner seguro';
  WizardForm.WelcomeLabel1.Caption := 'Conecte este computador à sua savana de automações';
  WizardForm.WelcomeLabel2.Caption := 'O assistente validará runtime, inscrição, serviço e saúde sem depender de um Python instalado no Windows.';
end;

procedure CurInstallProgressChanged(CurProgress, MaxProgress: Integer);
var Ratio: Integer;
begin
  if MaxProgress = 0 then exit;
  Ratio := (CurProgress * 100) div MaxProgress;
  if Ratio < 25 then WizardForm.StatusLabel.Caption := 'Preparando ambiente isolado...'
  else if Ratio < 55 then WizardForm.StatusLabel.Caption := 'Instalando runtime e componentes...'
  else if Ratio < 80 then WizardForm.StatusLabel.Caption := 'Aplicando configuração protegida...'
  else WizardForm.StatusLabel.Caption := 'Concluindo integração do Runner...';
end;
