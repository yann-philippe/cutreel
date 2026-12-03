$ErrorActionPreference = 'Continue'
$ProgressPreference = 'SilentlyContinue'

$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
$EnvDir = Join-Path $Root '_env'
$PyVer = '3.12.8'

if ($env:PROCESSOR_ARCHITECTURE -eq 'ARM64') { $pkg = 'pythonarm64'; $tag = 'arm64' }
else { $pkg = 'python'; $tag = 'amd64' }
$PyDir = Join-Path $EnvDir "python-$PyVer-$tag"
$Py = Join-Path $PyDir 'tools\python.exe'

# Tout reste dans le dossier du projet (_env)
foreach ($d in 'tmp', 'pipcache', 'pycache') {
    New-Item -ItemType Directory -Force -Path (Join-Path $EnvDir $d) | Out-Null
}
$env:TEMP = Join-Path $EnvDir 'tmp'
$env:TMP = $env:TEMP
$env:PIP_CACHE_DIR = Join-Path $EnvDir 'pipcache'
$env:PYTHONPYCACHEPREFIX = Join-Path $EnvDir 'pycache'
$env:PYTHONNOUSERSITE = '1'
$env:PYTHONUTF8 = '1'
$env:PIP_DISABLE_PIP_VERSION_CHECK = '1'

if (-not (Test-Path $Py)) {
    Write-Host "Premier lancement : telechargement de Python $PyVer (dans _env)..."
    $zip = Join-Path $EnvDir "python-$PyVer.nupkg.zip"
    $url = "https://www.nuget.org/api/v2/package/$pkg/$PyVer"
    try {
        [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
        Invoke-WebRequest -UseBasicParsing -Uri $url -OutFile $zip
    } catch {
        Write-Host "Echec du telechargement de Python : $_"
        exit 1
    }
    Expand-Archive -Path $zip -DestinationPath $PyDir -Force
    Remove-Item $zip -Force
    if (-not (Test-Path $Py)) { Write-Host 'Python introuvable apres extraction.'; exit 1 }
}

& $Py -m pip --version *> $null
if ($LASTEXITCODE -ne 0) {
    & $Py -m ensurepip --default-pip
    if ($LASTEXITCODE -ne 0) { Write-Host 'Echec de ensurepip.'; exit 1 }
}

$req = Join-Path $Root 'requirements.txt'
$stamp = Join-Path $EnvDir 'req.sha'
$cur = (Get-FileHash $req -Algorithm SHA256).Hash
$old = ''
if (Test-Path $stamp) { $old = (Get-Content $stamp -Raw).Trim() }
if ($cur -ne $old) {
    Write-Host 'Installation des dependances (une seule fois, quelques minutes)...'
    & $Py -m pip install --no-cache-dir -r $req
    if ($LASTEXITCODE -ne 0) { Write-Host 'Echec de pip.'; exit 1 }
    Set-Content -Path $stamp -Value $cur
}

& $Py (Join-Path $Root 'src\main.py')
exit $LASTEXITCODE
