#define ProductName "SAVANNAZ Cheetah"
#define ProductVersion "1.0.0"
#define SourceRoot "{{SOURCE_ROOT}}"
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
SetupLogging=yes

[Languages]
Name: "brazilianportuguese"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Files]
Source: "{#SourceRoot}\agent\SAVANNAZ-Cheetah.exe"; DestDir: "{app}"; Flags: ignoreversion restartreplace
Source: "{#SourceRoot}\agent\SAVANNAZ-Cheetah-Service.exe"; DestDir: "{app}"; Flags: ignoreversion restartreplace
Source: "{#SourceRoot}\agent\SAVANNAZ-Cheetah-Session-Broker.exe"; DestDir: "{app}"; Flags: ignoreversion restartreplace
Source: "{#SourceRoot}\agent\runtime\python\*"; DestDir: "{app}\runtime\python"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#SourceRoot}\agent\sdk\*"; DestDir: "{app}\sdk"; Excludes: "__pycache__\*;*.pyc"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#SourceRoot}\agent\native\credential_provider\*"; DestDir: "{app}\native\credential_provider"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#SourceRoot}\agent\runtime_bootstrap.ps1"; DestDir: "{app}\tools"; Flags: ignoreversion
Source: "{#AssetDir}\savannaz-cheetah.ico"; DestDir: "{app}"; Flags: ignoreversion

[Dirs]
Name: "{commonappdata}\Savannaz\Cheetah\robots"; Permissions: admins-full system-full
Name: "{commonappdata}\Savannaz\Cheetah\logs"; Permissions: admins-full system-full
Name: "{commonappdata}\Savannaz\Cheetah\diagnostics"; Permissions: admins-full system-full

[Run]
Filename: "powershell.exe"; Parameters: "-NoProfile -NonInteractive -ExecutionPolicy Bypass -File ""{app}\tools\runtime_bootstrap.ps1"" -AgentRoot ""{app}"" -PythonVersion 3.12.3"; StatusMsg: "Validando runtime Python isolado..."; Flags: runhidden waituntilterminated
Filename: "powershell.exe"; Parameters: "-NoProfile -NonInteractive -ExecutionPolicy Bypass -File ""{app}\native\credential_provider\register_savannaz_credential_provider.ps1"""; StatusMsg: "Integrando sessão Windows..."; Flags: runhidden waituntilterminated
Filename: "{app}\SAVANNAZ-Cheetah-Service.exe"; Parameters: "--startup auto install"; StatusMsg: "Registrando o serviço Cheetah..."; Flags: runhidden waituntilterminated; Check: not ServiceExists
Filename: "{app}\SAVANNAZ-Cheetah-Service.exe"; Parameters: "--startup auto update"; StatusMsg: "Atualizando o serviço Cheetah..."; Flags: runhidden waituntilterminated; Check: ServiceExists
Filename: "{app}\SAVANNAZ-Cheetah-Service.exe"; Parameters: "--wait 30 start"; StatusMsg: "Conectando ao Control Room..."; Flags: runhidden waituntilterminated

[Icons]
Name: "{group}\Diagnóstico do Cheetah"; Filename: "explorer.exe"; Parameters: """{commonappdata}\Savannaz\Cheetah\diagnostics"""
Name: "{group}\Reparar Cheetah"; Filename: "{uninstallexe}"; Parameters: "/REPAIR"
Name: "{group}\Reinscrever Runner"; Filename: "{app}\SAVANNAZ-Cheetah.exe"; Parameters: "--reenroll"

[UninstallRun]
Filename: "{app}\SAVANNAZ-Cheetah-Service.exe"; Parameters: "--wait 30 stop"; Flags: runhidden waituntilterminated skipifdoesntexist; RunOnceId: "StopCheetahService"
Filename: "{app}\SAVANNAZ-Cheetah-Service.exe"; Parameters: "remove"; Flags: runhidden waituntilterminated skipifdoesntexist; RunOnceId: "RemoveCheetahService"
Filename: "powershell.exe"; Parameters: "-NoProfile -NonInteractive -ExecutionPolicy Bypass -File ""{app}\native\credential_provider\rollback_savannaz_credential_provider.ps1"""; Flags: runhidden waituntilterminated skipifdoesntexist; RunOnceId: "RemoveCheetahProvider"

[Code]
var
  ConnectionPage: TInputQueryWizardPage;
  EnrollmentPage: TInputQueryWizardPage;
  ReviewPage: TOutputMsgMemoWizardPage;

function JsonEscape(Value: String): String;
begin
  Result := Value;
  StringChangeEx(Result, '\', '\\', True);
  StringChangeEx(Result, '"', '\"', True);
  StringChangeEx(Result, #13, '', True);
  StringChangeEx(Result, #10, '', True);
end;

function IsSecureControlRoomUrl(Value: String): Boolean;
var Normalized: String;
begin
  Normalized := Lowercase(Trim(Value));
  Result :=
    (Pos('https://', Normalized) = 1) or
    (Pos('http://localhost', Normalized) = 1) or
    (Pos('http://127.', Normalized) = 1) or
    (Pos('http://10.', Normalized) = 1) or
    (Pos('http://192.168.', Normalized) = 1) or
    (Pos('http://172.', Normalized) = 1);
end;

function ServiceExists: Boolean;
var ResultCode: Integer;
begin
  Exec(ExpandConstant('{sys}\sc.exe'), 'query SAVANNAZAgentService', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
  Result := ResultCode = 0;
end;

procedure UpdateReview;
begin
  ReviewPage.RichEditViewer.Text :=
    'Control Room: ' + Trim(ConnectionPage.Values[0]) + #13#10 +
    'Runner: ' + Trim(ConnectionPage.Values[1]) + #13#10 +
    'Porta local: ' + Trim(ConnectionPage.Values[2]) + #13#10 +
    'Runtime: Python 3.12.3 isolado' + #13#10 +
    'Token: ••••••••' + #13#10 + #13#10 +
    'Robôs, logs e diagnósticos permanecem em ProgramData.';
end;

procedure InitializeWizard;
begin
  WizardForm.Caption := 'SAVANNAZ Cheetah · Runner seguro';
  WizardForm.WelcomeLabel1.Caption := 'Conecte este computador à sua savana de automações';
  WizardForm.WelcomeLabel2.Caption := 'O assistente valida identidade, rede, runtime e serviço antes de colocar o Runner em operação.';

  ConnectionPage := CreateInputQueryPage(wpWelcome, 'Conexão e identidade',
    'Defina como este Runner será reconhecido.',
    'HTTPS é obrigatório fora de redes privadas. A porta local será validada antes da instalação.');
  ConnectionPage.Add('URL do Control Room:', False);
  ConnectionPage.Values[0] := '{{DEFAULT_CONTROL_ROOM_URL}}';
  ConnectionPage.Add('Nome do Runner:', False);
  ConnectionPage.Values[1] := '{{DEFAULT_RUNNER_NAME}}';
  ConnectionPage.Add('Porta local:', False);
  ConnectionPage.Values[2] := '{{DEFAULT_PORT}}';

  EnrollmentPage := CreateInputQueryPage(ConnectionPage.ID, 'Inscrição protegida',
    'Autentique este Runner uma única vez.',
    'Cole o token entregue pelo Control Room. Ele será mascarado, protegido por ACL e nunca aparecerá no log do instalador.');
  EnrollmentPage.Add('Token de inscrição:', True);

  ReviewPage := CreateOutputMsgMemoPage(EnrollmentPage.ID, 'Pronto para instalar',
    'Revise a integração',
    'O Cheetah instalará um runtime isolado, registrará o serviço e preservará dados operacionais na remoção.', '');
end;

function NextButtonClick(CurPageID: Integer): Boolean;
var PortValue: Integer;
begin
  Result := True;
  if CurPageID = ConnectionPage.ID then begin
    if not IsSecureControlRoomUrl(ConnectionPage.Values[0]) then begin
      MsgBox('Use HTTPS ou um endereço HTTP de rede privada.', mbError, MB_OK);
      Result := False;
      exit;
    end;
    if Trim(ConnectionPage.Values[1]) = '' then begin
      MsgBox('Informe um nome para o Runner.', mbError, MB_OK);
      Result := False;
      exit;
    end;
    PortValue := StrToIntDef(ConnectionPage.Values[2], -1);
    if (PortValue < 1024) or (PortValue > 65535) then begin
      MsgBox('Informe uma porta entre 1024 e 65535.', mbError, MB_OK);
      Result := False;
      exit;
    end;
  end;
  if CurPageID = EnrollmentPage.ID then begin
    if Length(Trim(EnrollmentPage.Values[0])) < 16 then begin
      MsgBox('O token de inscrição está incompleto.', mbError, MB_OK);
      Result := False;
      exit;
    end;
    UpdateReview;
  end;
end;

procedure WriteProtectedConfiguration;
var ConfigPath, Payload: String; ResultCode: Integer;
begin
  ConfigPath := ExpandConstant('{app}\config.json');
  Payload := '{' +
    '"schema_version":2,' +
    '"product":"SAVANNAZ Cheetah",' +
    '"control_room_url":"' + JsonEscape(Trim(ConnectionPage.Values[0])) + '",' +
    '"agent_token":"' + JsonEscape(Trim(EnrollmentPage.Values[0])) + '",' +
    '"runner_name":"' + JsonEscape(Trim(ConnectionPage.Values[1])) + '",' +
    '"agent_id":"{{DEFAULT_AGENT_ID}}",' +
    '"port":' + ConnectionPage.Values[2] + ',' +
    '"rpa_directory":"{{DEFAULT_RPA_DIRECTORY}}",' +
    '"execution_username":"{{DEFAULT_EXECUTION_USERNAME}}",' +
    '"execution_domain":"{{DEFAULT_EXECUTION_DOMAIN}}",' +
    '"tags":[],' +
    '"capabilities":["desktop","python"],' +
    '"runtime_version":"3.12.3",' +
    '"python_mode":"embedded",' +
    '"python_executable":"' + JsonEscape(ExpandConstant('{app}\runtime\python\python.exe')) + '"}';
  if not SaveStringToFile(ConfigPath, Payload, False) then
    RaiseException('Não foi possível gravar a configuração protegida.');
  if not Exec(ExpandConstant('{sys}\icacls.exe'), '"' + ConfigPath + '" /inheritance:r /grant:r *S-1-5-18:F *S-1-5-32-544:F',
    '', SW_HIDE, ewWaitUntilTerminated, ResultCode) or (ResultCode <> 0) then begin
    DeleteFile(ConfigPath);
    RaiseException('Não foi possível proteger a configuração do Runner.');
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then WriteProtectedConfiguration;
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
