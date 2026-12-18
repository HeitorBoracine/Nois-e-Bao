; Instalador do Nóis é Bão (Windows). Copia o programa para a pasta do usuário,
; prepara o ambiente Python (setup_env.ps1) e cria os atalhos.
; Compile com build_noisebao_installer.ps1.

#define AppName "Nóis é Bão"
#define AppPublisher "Heitor Boracine"
#define AppURL "https://github.com/HeitorBoracine/Nois-e-Bao"

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#ifndef StageDir
  #define StageDir "..\..\dist\stage"
#endif

[Setup]
AppId={{6B0E2C1A-4F57-4D1B-9E37-5C2A8D4F1B90}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#AppPublisher}
AppPublisherURL={#AppURL}
AppSupportURL={#AppURL}/issues
VersionInfoVersion={#AppVersion}

; Instala só para o usuário: o atualizador precisa poder escrever na pasta.
PrivilegesRequired=lowest
DefaultDirName={localappdata}\Programs\NoisEBao
DisableDirPage=yes
DisableProgramGroupPage=yes
UninstallDisplayIcon={app}\pikaraoke\static\icons\logo.ico
MinVersion=10.0.17763
ArchitecturesAllowed=x64compatible
OutputDir=..\..\dist
OutputBaseFilename=NoisEBao-{#AppVersion}-setup
SetupIconFile=..\..\pikaraoke\static\icons\logo.ico
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
SetupLogging=yes

[Languages]
Name: "brazilianportuguese"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Tasks]
Name: "desktopicon"; Description: "Criar um atalho na Área de Trabalho"; GroupDescription: "Atalhos:"

[Files]
Source: "{#StageDir}\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{sys}\wscript.exe"; Parameters: "//B //Nologo ""{app}\build_scripts\install\NoisEBao.vbs"""; WorkingDir: "{app}"; IconFilename: "{app}\pikaraoke\static\icons\logo.ico"
Name: "{autodesktop}\{#AppName}"; Filename: "{sys}\wscript.exe"; Parameters: "//B //Nologo ""{app}\build_scripts\install\NoisEBao.vbs"""; WorkingDir: "{app}"; IconFilename: "{app}\pikaraoke\static\icons\logo.ico"; Tasks: desktopicon

[Run]
Filename: "{sys}\wscript.exe"; Parameters: "//B //Nologo ""{app}\build_scripts\install\NoisEBao.vbs"""; WorkingDir: "{app}"; Description: "Abrir o Nóis é Bão agora"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: filesandordirs; Name: "{app}\.venv"
Type: filesandordirs; Name: "{app}\python"
Type: filesandordirs; Name: "{app}\tools"
Type: filesandordirs; Name: "{app}\.uv-cache"
Type: filesandordirs; Name: "{app}\data"
Type: filesandordirs; Name: "{app}\.update_backup"
Type: filesandordirs; Name: "{app}\.update"
Type: files; Name: "{app}\install.log"

[Code]
procedure OnInstallOutput(const S: String; const Error, FirstLine: Boolean);
begin
  if Trim(S) <> '' then
    WizardForm.StatusLabel.Caption := Copy(Trim(S), 1, 100);
end;

procedure PrepareEnvironment;
var
  Params: String;
  ResultCode: Integer;
begin
  Params := '-NoProfile -ExecutionPolicy Bypass -File "' + ExpandConstant('{app}\build_scripts\install\setup_env.ps1') +
            '" -AppDir "' + ExpandConstant('{app}') + '"';
  WizardForm.StatusLabel.Caption := 'Instalando FFmpeg, Python e dependências. Isso pode levar alguns minutos...';
  WizardForm.ProgressGauge.Style := npbstMarquee;
  try
    if not ExecAndLogOutput('powershell.exe', Params, '', SW_HIDE, ewWaitUntilTerminated, ResultCode, @OnInstallOutput) then
      RaiseException('Não consegui iniciar o PowerShell: ' + SysErrorMessage(DLLGetLastError));
  finally
    WizardForm.ProgressGauge.Style := npbstNormal;
  end;
  if ResultCode <> 0 then
    RaiseException('A preparação do ambiente falhou (código ' + IntToStr(ResultCode) + ').' + #13#10 + #13#10 +
                   'Veja o registro em:' + #13#10 + ExpandConstant('{app}\install.log'));
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
    PrepareEnvironment;
end;

// As músicas ficam em Documentos (não na pasta do programa): só saem se o usuário pedir.
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  MusicFolder: String;
begin
  if CurUninstallStep = usPostUninstall then
  begin
    // Instalações de antes do nome novo guardam as músicas na pasta antiga.
    MusicFolder := ExpandConstant('{userdocs}\PalcoLivre');
    if not DirExists(MusicFolder) then
      MusicFolder := ExpandConstant('{userdocs}\NoisEBao');
    if not UninstallSilent and DirExists(MusicFolder) and
       (MsgBox('Deseja apagar também as músicas baixadas?' + #13#10 + MusicFolder,
               mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES) then
      DelTree(MusicFolder, True, True, True);
  end;
end;
