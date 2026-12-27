; Inno Setup: arma el instalador a partir de dist\ControlInterno (lo llama compilar.ps1).
#ifndef Version
  #error Falta la version: ISCC /DVersion=0.1.0 ControlInterno.iss
#endif

[Setup]
; No cambiar AppId: con él Windows reconoce una versión anterior y la actualiza.
AppId={{7C0B6E0B-5B1C-4E0C-9B53-2D6B0C1F4A61}
AppName=Control Interno
AppVersion={#Version}
AppVerName=Control Interno {#Version}
DefaultDirName={autopf}\Control Interno
DefaultGroupName=Control Interno
DisableProgramGroupPage=yes
; Se instala solo para el usuario actual: no pide contraseña de administrador.
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir=..\dist
OutputBaseFilename=ControlInterno-Instalador-{#Version}
SetupIconFile=icono.ico
UninstallDisplayIcon={app}\ControlInterno.exe
UninstallDisplayName=Control Interno
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes

[Languages]
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
Name: "escritorio"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[InstallDelete]
; Al actualizar, quita las bibliotecas de la versión anterior.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\ControlInterno\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Control Interno"; Filename: "{app}\ControlInterno.exe"
Name: "{autodesktop}\Control Interno"; Filename: "{app}\ControlInterno.exe"; Tasks: escritorio

[Run]
Filename: "{app}\ControlInterno.exe"; Description: "{cm:LaunchProgram,Control Interno}"; Flags: nowait postinstall skipifsilent

; La base y los respaldos viven en %APPDATA%\ControlInterno. A propósito no hay nada aquí que
; los borre: al desinstalar o actualizar, la información del contador se queda.
