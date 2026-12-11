#define ProductName "SAVANNAZ Lion"
#define ProductVersion "{{VERSION}}"
#define BundleDir "{{BUNDLE_DIR}}"
#define OutputDirectory "{{OUTPUT_DIR}}"
#define AssetDir "{{ASSET_DIR}}"

[Setup]
AppId={{E9969C5A-68C8-4B12-A798-30C6E2059EA2}
AppName={#ProductName}
AppVersion={#ProductVersion}
AppPublisher=SAVANNAZ
DefaultDirName={autopf}\Savannaz\Lion
DefaultGroupName=SAVANNAZ
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=admin
OutputDir={#OutputDirectory}
OutputBaseFilename={{OUTPUT_BASE}}
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
WizardImageFile={#AssetDir}\wizard-light.bmp
WizardSmallImageFile={#AssetDir}\small.bmp
SetupIconFile={#AssetDir}\savannaz-lion.ico
UninstallDisplayIcon={app}\savannaz-lion.ico
ChangesEnvironment=no
DisableProgramGroupPage=yes
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "brazilianportuguese"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Files]
Source: "{#BundleDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#AssetDir}\savannaz-lion.ico"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#BundleDir}\scripts\Common.ps1"; Flags: dontcopy
Source: "{#BundleDir}\scripts\preflight.ps1"; Flags: dontcopy

[Icons]
Name: "{group}\Abrir SAVANNAZ Lion"; Filename: "https://localhost:{code:GetHttpPort}"
Name: "{group}\Diagnóstico"; Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\scripts\health.ps1"" -InputFile ""{commonappdata}\Savannaz\Lion\config\health-input.json"""

[UninstallRun]
Filename: "powershell.exe"; Parameters: "-NoProfile -NonInteractive -ExecutionPolicy Bypass -File ""{app}\scripts\uninstall.ps1"" -InputFile ""{commonappdata}\Savannaz\Lion\config\uninstall-input.json"""; Flags: runhidden waituntilterminated skipifdoesntexist; RunOnceId: "UninstallSavannazLionServices"

[Code]
var
  ModePage: TInputOptionWizardPage;
  NetworkPage: TInputQueryWizardPage;
  DatabaseModePage: TInputOptionWizardPage;
  DatabasePage: TInputQueryWizardPage;
  ServicePage: TInputQueryWizardPage;
  ReviewPage: TOutputMsgMemoWizardPage;

function JsonEscape(Value: String): String;
begin
  Result := Value;
  StringChangeEx(Result, '\', '\\', True);
  StringChangeEx(Result, '"', '\"', True);
end;

function GetHttpPort(Param: String): String;
begin
  Result := NetworkPage.Values[0];
end;

function GetDatabaseMode: String;
begin
  if DatabaseModePage.SelectedValueIndex = 0 then Result := 'local' else Result := 'external';
end;

function GetDatabaseModeLabel: String;
begin
  if DatabaseModePage.SelectedValueIndex = 0 then Result := 'Banco local gerenciado' else Result := 'PostgreSQL externo';
end;

procedure UpdateReview;
begin
  ReviewPage.RichEditViewer.Text :=
    'Modo: ' + IntToStr(ModePage.SelectedValueIndex) + #13#10 +
    'Porta: ' + NetworkPage.Values[0] + #13#10 +
    'Banco: ' + GetDatabaseModeLabel + #13#10 +
    'Conta: ' + ServicePage.Values[0] + #13#10 +
    'Senha: ••••••••';
end;

procedure InitializeWizard;
begin
  WizardForm.Caption := 'SAVANNAZ Lion · implantação segura';
  ModePage := CreateInputOptionPage(wpWelcome, 'Como deseja instalar?',
    'Escolha o nível de controle da implantação.',
    'A instalação expressa usa padrões seguros. A personalizada permite integrar sua infraestrutura.', True, False);
  ModePage.Add('Instalação expressa · banco local e portas recomendadas');
  ModePage.Add('Instalação personalizada · rede, caminhos e banco');
  ModePage.SelectedValueIndex := 0;

  NetworkPage := CreateInputQueryPage(ModePage.ID, 'Rede do Control Room',
    'Porta de acesso', 'A porta será validada antes de qualquer alteração no computador.');
  NetworkPage.Add('Porta HTTP:', False); NetworkPage.Values[0] := '9000';

  DatabaseModePage := CreateInputOptionPage(NetworkPage.ID, 'Banco de dados',
    'Selecione a origem dos dados.', 'O modo expresso usa o banco local gerenciado.', True, False);
  DatabaseModePage.Add('Banco local gerenciado');
  DatabaseModePage.Add('PostgreSQL externo · TLS recomendado');
  DatabaseModePage.SelectedValueIndex := 0;

  DatabasePage := CreateInputQueryPage(DatabaseModePage.ID, 'Conexão PostgreSQL',
    'Dados validados antes da instalação', 'Nenhuma senha será exibida no resumo ou na linha de comando.');
  DatabasePage.Add('Servidor:', False); DatabasePage.Values[0] := '127.0.0.1';
  DatabasePage.Add('Porta:', False); DatabasePage.Values[1] := '5432';
  DatabasePage.Add('Banco:', False); DatabasePage.Values[2] := 'savannaz';
  DatabasePage.Add('Usuário:', False); DatabasePage.Values[3] := 'savannaz';
  DatabasePage.Add('Senha:', True);

  ServicePage := CreateInputQueryPage(DatabasePage.ID, 'Identidade do serviço',
    'Conta de execução', 'Use LocalSystem ou uma conta de serviço dedicada com privilégio mínimo.');
  ServicePage.Add('Conta:', False); ServicePage.Values[0] := 'LocalSystem';

  ReviewPage := CreateOutputMsgMemoPage(ServicePage.ID, 'Pronto para instalar',
    'Revise as escolhas', 'Dados, repositório e backups são preservados por padrão na desinstalação.', '');
end;

function ShouldSkipPage(PageID: Integer): Boolean;
begin
  Result := False;
  if (ModePage.SelectedValueIndex = 0) and
     ((PageID = NetworkPage.ID) or (PageID = DatabaseModePage.ID) or
      (PageID = DatabasePage.ID) or (PageID = ServicePage.ID)) then Result := True;
end;

procedure CurPageChanged(CurPageID: Integer);
begin
  if CurPageID = ReviewPage.ID then UpdateReview;
end;

function NextButtonClick(CurPageID: Integer): Boolean;
var PortValue: Integer;
begin
  Result := True;
  if CurPageID = NetworkPage.ID then begin
    PortValue := StrToIntDef(NetworkPage.Values[0], -1);
    if (PortValue < 1024) or (PortValue > 65535) then begin
      MsgBox('Informe uma porta entre 1024 e 65535.', mbError, MB_OK); Result := False; exit;
    end;
  end;
  if CurPageID = ServicePage.ID then begin
    UpdateReview;
  end;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var InputPath, Payload: String; ResultCode: Integer;
begin
  Result := '';
  ExtractTemporaryFile('scripts\Common.ps1');
  ExtractTemporaryFile('scripts\preflight.ps1');
  InputPath := ExpandConstant('{tmp}\lion-preflight.json');
  Payload := '{"httpPort":' + NetworkPage.Values[0] +
    ',"databaseMode":"' + GetDatabaseMode +
    '","databasePort":' + DatabasePage.Values[1] +
    ',"installPath":"' + JsonEscape(ExpandConstant('{app}')) + '"}';
  SaveStringToFile(InputPath, Payload, False);
  if not Exec('powershell.exe', '-NoProfile -ExecutionPolicy Bypass -File "' +
    ExpandConstant('{tmp}\scripts\preflight.ps1') + '" -InputFile "' + InputPath + '"',
    '', SW_HIDE, ewWaitUntilTerminated, ResultCode) or (ResultCode <> 0) then
    Result := 'A validação do ambiente falhou. Revise portas, espaço e privilégios.';
  DeleteFile(InputPath);
end;

procedure CurStepChanged(CurStep: TSetupStep);
var InputPath, HealthInputPath, UninstallInputPath, Payload: String; ResultCode: Integer;
begin
  if CurStep = ssPostInstall then begin
    InputPath := ExpandConstant('{tmp}\lion-input.json');
    Payload := '{"httpPort":' + NetworkPage.Values[0] +
      ',"databaseMode":"' + GetDatabaseMode +
      '","databaseHost":"' + JsonEscape(DatabasePage.Values[0]) +
      '","databasePort":' + DatabasePage.Values[1] +
      ',"databaseName":"' + JsonEscape(DatabasePage.Values[2]) +
      '","databaseUser":"' + JsonEscape(DatabasePage.Values[3]) +
      '","databasePassword":"' + JsonEscape(DatabasePage.Values[4]) +
      '","installPath":"' + JsonEscape(ExpandConstant('{app}')) + '"}';
    SaveStringToFile(InputPath, Payload, False);
    Exec('powershell.exe', '-NoProfile -ExecutionPolicy Bypass -File "' +
      ExpandConstant('{app}\scripts\configure-database.ps1') + '" -InputFile "' + InputPath + '"',
      '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
    if ResultCode <> 0 then begin
      Exec('powershell.exe', '-NoProfile -ExecutionPolicy Bypass -File "' +
        ExpandConstant('{app}\scripts\rollback.ps1') + '" -InputFile "' + InputPath + '"',
        '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
      DeleteFile(InputPath);
      RaiseException('A configuração falhou e a recuperação foi acionada.');
    end;
    if not Exec('powershell.exe', '-NoProfile -ExecutionPolicy Bypass -File "' +
      ExpandConstant('{app}\scripts\install-services.ps1') + '" -InputFile "' + InputPath + '"',
      '', SW_HIDE, ewWaitUntilTerminated, ResultCode) or (ResultCode <> 0) then begin
      Exec('powershell.exe', '-NoProfile -ExecutionPolicy Bypass -File "' +
        ExpandConstant('{app}\scripts\rollback.ps1') + '" -InputFile "' + InputPath + '"',
        '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
      DeleteFile(InputPath); RaiseException('Não foi possível iniciar os serviços; a recuperação foi acionada.');
    end;
    Exec('powershell.exe', '-NoProfile -ExecutionPolicy Bypass -File "' +
      ExpandConstant('{app}\scripts\health.ps1') + '" -InputFile "' + InputPath + '"',
      '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
    if ResultCode <> 0 then begin
      Exec('powershell.exe', '-NoProfile -ExecutionPolicy Bypass -File "' +
        ExpandConstant('{app}\scripts\rollback.ps1') + '" -InputFile "' + InputPath + '"',
        '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
      DeleteFile(InputPath); RaiseException('A saúde falhou; a recuperação foi acionada.');
    end;
    UninstallInputPath := ExpandConstant('{commonappdata}\Savannaz\Lion\config\uninstall-input.json');
    SaveStringToFile(UninstallInputPath,
      '{"installPath":"' + JsonEscape(ExpandConstant('{app}')) + '","removeData":false}', False);
    HealthInputPath := ExpandConstant('{commonappdata}\Savannaz\Lion\config\health-input.json');
    SaveStringToFile(HealthInputPath, '{"httpPort":' + NetworkPage.Values[0] + '}', False);
    DeleteFile(InputPath);
  end;
end;
