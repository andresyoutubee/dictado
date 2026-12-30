# Arma armar\salida\Instalar-Dictado.exe
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$py = '.\.venv\Scripts\python.exe'
& $py imagenes.py
& $py -m PyInstaller --noconfirm --log-level WARN dictado.spec
if ($LASTEXITCODE) { throw 'Falló el empaquetado' }
$iscc = @("$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe", "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
& $iscc /Qp instalador.iss
if ($LASTEXITCODE) { throw 'Falló el instalador' }
Get-Item salida\Instalar-Dictado.exe | Select-Object Name, @{n = 'MB'; e = { [math]::Round($_.Length / 1MB, 1) } }
