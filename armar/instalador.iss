; Instalador de Dictado. Se instala solo para la persona que lo abre: no pide permisos de administrador.
[Setup]
AppId={{7C1D2E64-5B0B-4E0B-9C39-5D1C7A0DC7A1}
AppName=Dictado
AppVersion={#Version}
AppVerName=Dictado
AppPublisher=Andresito
AppPublisherURL=https://x.com/andresyoutubee
DefaultDirName={autopf}\Dictado
PrivilegesRequired=lowest
DisableDirPage=yes
DisableProgramGroupPage=yes
DisableReadyPage=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
OutputDir=salida
OutputBaseFilename=Instalar-Dictado
SetupIconFile=..\dictado.ico
UninstallDisplayIcon={app}\Dictado.exe
WizardStyle=modern
WizardImageFile=lateral.bmp
WizardSmallImageFile=chico.bmp
Compression=lzma2/max
SolidCompression=yes
CloseApplications=no

[Languages]
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
Name: "escritorio"; Description: "Poner un acceso directo en el escritorio"

[InstallDelete]
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "dist\Dictado\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{autoprograms}\Dictado"; Filename: "{app}\Dictado.exe"; AppUserModelID: "Dictado.Comunidad"
Name: "{autodesktop}\Dictado"; Filename: "{app}\Dictado.exe"; AppUserModelID: "Dictado.Comunidad"; Tasks: escritorio

[Run]
Filename: "{app}\Dictado.exe"; Description: "Abrir Dictado"; Flags: nowait postinstall skipifsilent
Filename: "{app}\Dictado.exe"; Parameters: "--actualizado"; Flags: nowait; Check: DesdeElBoton

[Code]
{ El botón «Actualizar» del programa instala en silencio y con /ABRIR=1 }
function DesdeElBoton: Boolean;
begin
  Result := ExpandConstant('{param:ABRIR|0}') = '1';
end;

procedure Cerrar;
var r: Integer;
begin
  { Queda en la bandeja y no se cierra sola: hay que cerrarla para reemplazar los archivos }
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /IM Dictado.exe', '', SW_HIDE, ewWaitUntilTerminated, r);
  Sleep(400);
end;

{ Verdadero si el programa instalado sigue abierto: hasta que se cierre no se puede reemplazar }
function EnUso: Boolean;
var f: TFileStream; i: Integer;
begin
  Result := False;
  if not FileExists(ExpandConstant('{app}\Dictado.exe')) then exit;
  for i := 1 to 10 do begin
    try
      f := TFileStream.Create(ExpandConstant('{app}\Dictado.exe'), fmOpenReadWrite or fmShareExclusive);
      f.Free;
      Result := False;
      exit;
    except
      Result := True;
    end;
    Sleep(300);
  end;
end;

{ Se comprueba antes de tocar ningún archivo: si no se puede cerrar, el Dictado que tenías queda entero }
function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  Result := '';
  Cerrar;
  while EnUso do begin
    if SuppressibleMsgBox('Dictado sigue abierto y Windows no deja cerrarlo desde aquí.' + #13#10#13#10 +
        'Ciérralo tú: clic derecho en su ícono, junto al reloj, y Salir. Después toca Reintentar.' + #13#10#13#10 +
        'Si no ves el ícono, cancela, reinicia la PC y abre otra vez este instalador.',
        mbError, MB_RETRYCANCEL, IDCANCEL) <> IDRETRY then begin
      Result := 'Dictado sigue abierto, así que no se cambió nada. Ciérralo o reinicia la PC y abre otra vez este instalador.';
      exit;
    end;
    Cerrar;
  end;
end;

procedure CurUninstallStepChanged(Paso: TUninstallStep);
var datos, inicio: String;
begin
  if Paso = usUninstall then begin
    Cerrar;
    { El arranque con Windows se quita solo si es el de esta copia }
    if RegQueryStringValue(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Run', 'Dictado', inicio) then
      if Pos(Lowercase(ExpandConstant('{app}\')), Lowercase(inicio)) > 0 then
        RegDeleteValue(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Run', 'Dictado');
  end;
  datos := ExpandConstant('{localappdata}\Dictado');
  if (Paso = usPostUninstall) and DirExists(datos) then
    if SuppressibleMsgBox('¿Borrar también tus dictados guardados, tus ajustes y tu clave de Groq?', mbConfirmation, MB_YESNO or MB_DEFBUTTON2, IDNO) = IDYES then
      DelTree(datos, True, True, True);
end;
