# Descarga (si falta) el CLI standalone de Tailwind en una versión fijada, verifica su
# checksum y compila backend/static_src/app.css -> backend/static/css/app.css.
#
# Uso: scripts\tailwind.ps1           compila minificado
#      scripts\tailwind.ps1 -Watch    recompila al guardar
param([switch]$Watch)
$ErrorActionPreference = 'Stop'

$Version = 'v4.3.5'
$Asset = 'tailwindcss-windows-x64.exe'
$Sha = '2803583268c53f4713e89943e211081fddb186c0a4a7d07b5c342c6ae853ec95'
$Raiz = Split-Path -Parent $PSScriptRoot

$Bin = Join-Path $Raiz "bin\tailwindcss-$Version.exe"
if (-not (Test-Path $Bin)) {
    New-Item -ItemType Directory -Force (Join-Path $Raiz 'bin') | Out-Null
    $Tmp = "$Bin.descarga"
    Invoke-WebRequest -UseBasicParsing -OutFile $Tmp "https://github.com/tailwindlabs/tailwindcss/releases/download/$Version/$Asset"
    $Obtenido = (Get-FileHash -Algorithm SHA256 $Tmp).Hash.ToLower()
    if ($Obtenido -ne $Sha) {
        Remove-Item $Tmp
        throw "Checksum inválido para $Asset ($Obtenido)"
    }
    Move-Item $Tmp $Bin
}

Push-Location (Join-Path $Raiz 'backend')
try {
    if ($Watch) {
        & $Bin -i static_src/app.css -o static/css/app.css --watch
    } else {
        & $Bin -i static_src/app.css -o static/css/app.css --minify
    }
    if ($LASTEXITCODE -ne 0) { throw "Tailwind terminó con código $LASTEXITCODE" }
} finally {
    Pop-Location
}
