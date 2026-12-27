# Arma y prueba el instalador de Windows. Desde la carpeta del repo:
#   powershell -ExecutionPolicy Bypass -File instalador\compilar.ps1
# Necesita Python 3.12 o 3.13 de 64 bits. No instala nada en el equipo: todo queda en build\ y dist\.
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
Set-Location (Split-Path $PSScriptRoot -Parent)

function Revisar($paso) { if ($LASTEXITCODE -ne 0) { throw "Fallo: $paso (codigo $LASTEXITCODE)" } }

Write-Host "1/5 Entorno de Python"
$py = "build\venv\Scripts\python.exe"
if (-not (Test-Path $py)) {
    # Usa el 3.12 si esta; si no, el 3.13. El .exe lleva su propio Python: da igual cual compile.
    $lanzador, $opciones = "python", @()
    if (Get-Command py -ErrorAction SilentlyContinue) {
        $instalados = (py --list | Out-String)
        foreach ($v in "3.12", "3.13") {
            if ($instalados -match [regex]::Escape($v)) { $lanzador, $opciones = "py", @("-$v"); break }
        }
    }
    & $lanzador @opciones -m venv build\venv
    Revisar "crear el entorno"
}
& $py -c "import sys; sys.exit(0 if sys.version_info[:2] in ((3, 12), (3, 13)) and sys.maxsize > 2**32 else 1)"
Revisar "se necesita Python 3.12 o 3.13 de 64 bits"
& $py -m pip install --quiet --disable-pip-version-check -r requirements-dev.txt
Revisar "instalar dependencias"
$version = & $py -c "import control_interno; print(control_interno.__version__)"

Write-Host "2/5 Programa (PyInstaller)"
& $py -m PyInstaller --noconfirm --log-level WARN --distpath dist --workpath build\pyinstaller instalador\ControlInterno.spec
Revisar "PyInstaller"

Write-Host "3/5 Autoprueba del programa empaquetado"
$resultado = Join-Path (Get-Location) "build\autoprueba.txt"
if (Test-Path $resultado) { Remove-Item $resultado }
$p = Start-Process "dist\ControlInterno\ControlInterno.exe" -ArgumentList "--autoprueba", "`"$resultado`"" -PassThru -Wait
if (Test-Path $resultado) { Get-Content $resultado -Encoding UTF8 }
if ($p.ExitCode -ne 0) { throw "La autoprueba fallo (codigo $($p.ExitCode))" }

Write-Host "4/5 Inno Setup (copia portatil en build\)"
$inno = "6.7.3"
$huella = "f780898e402ff80612cc8d9fcb8c6e02932bd1cb4c900ffdaa31f9341cfb49f4"
$iscc = "build\inno-$inno\tools\ISCC.exe"
if (-not (Test-Path $iscc)) {
    $zip = "build\inno-$inno.zip"
    Invoke-WebRequest -UseBasicParsing "https://api.nuget.org/v3-flatcontainer/tools.innosetup/$inno/tools.innosetup.$inno.nupkg" -OutFile $zip
    if ((Get-FileHash $zip -Algorithm SHA256).Hash -ne $huella) { throw "La descarga de Inno Setup no coincide con la huella esperada" }
    Expand-Archive $zip "build\inno-$inno" -Force
}

Write-Host "5/5 Instalador"
& $iscc /Q "/DVersion=$version" instalador\ControlInterno.iss
Revisar "Inno Setup"
$final = Get-Item "dist\ControlInterno-Instalador-$version.exe"
Write-Host ("Listo: {0} ({1:N0} MB)" -f $final.FullName, ($final.Length / 1MB))
