# Arma armar\salida\Instalar-Dictado.exe
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$py = '.\.venv\Scripts\python.exe'
$version = [regex]::Match((Get-Content ..\actualizar.py -Raw -Encoding utf8), '(?m)^VERSION = "([\d.]+)"').Groups[1].Value
if ($env:GITHUB_REF_NAME -like 'v*' -and $env:GITHUB_REF_NAME -ne "v$version") { throw "La etiqueta es $env:GITHUB_REF_NAME y el programa dice $version" }
& $py imagenes.py
& $py -m PyInstaller --noconfirm --log-level WARN dictado.spec
if ($LASTEXITCODE) { throw 'Falló el empaquetado' }
$iscc = @("$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe", "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
& $iscc /Qp "/DVersion=$version" instalador.iss
if ($LASTEXITCODE) { throw 'Falló el instalador' }
Get-Item salida\Instalar-Dictado.exe | Select-Object Name, @{n = 'MB'; e = { [math]::Round($_.Length / 1MB, 1) } }
