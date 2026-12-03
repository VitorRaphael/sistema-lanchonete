; Instalador do Sistema Lanchonete (Inno Setup).
; Gera: packaging/output/SistemaLanchonete-Setup.exe
; Compilar com: ISCC.exe packaging\instalador.iss (a partir da raiz do repo)
;
; Instala o .exe já empacotado pelo PyInstaller (dist/SistemaLanchonete.exe)
; em Program Files, cria atalho no Menu Iniciar e (opcional) na Área de
; Trabalho. O banco de dados fica fora do diretório de instalação, em
; %APPDATA%\SistemaLanchonete\ (ver core/caminhos.py), então desinstalar o
; app NUNCA apaga os dados de venda. A pasta %USERPROFILE%\.sistema_lanchonete\
; do .exe anterior não é lida nem apagada por esta versão.
;
; O AppUserModelID dos atalhos é o mesmo que o programa declara no boot
; (main.ID_DO_APP_NO_WINDOWS, conferido por tests/unit/test_empacotamento.py):
; se divergissem, o programa fixado na barra de tarefas e o aberto virariam dois
; botões separados.
;
; O AppId é próprio deste programa (gerado em 2026-12-03). NUNCA reaproveitar o
; de outro projeto: o Windows trataria os dois como o mesmo programa, e instalar
; um desinstalaria o outro.

#define MyAppName "Sistema Lanchonete"
#define MyAppVersion "1.0.0"
#define MyAppExeName "SistemaLanchonete.exe"

[Setup]
AppId={{33FC785C-FC95-42A4-81C7-E139C319B669}}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
OutputDir=output
OutputBaseFilename=SistemaLanchonete-Setup
SetupIconFile=..\resources\icons\app_icon.ico
Compression=lzma
SolidCompression=yes
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=lowest
DisableWelcomePage=no
UninstallDisplayIcon={app}\{#MyAppExeName}

[Languages]
Name: "brazilianportuguese"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Tasks]
Name: "desktopicon"; Description: "Criar atalho na Área de Trabalho"; GroupDescription: "Atalhos adicionais:"

[Files]
Source: "..\dist\SistemaLanchonete.exe"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; AppUserModelID: "sistema.lanchonete.caixa"
Name: "{group}\Desinstalar {#MyAppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; AppUserModelID: "sistema.lanchonete.caixa"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Abrir {#MyAppName} agora"; Flags: nowait postinstall skipifsilent
