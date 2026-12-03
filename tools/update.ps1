param([string]$Zip)
$ErrorActionPreference = 'Continue'

$Root = Split-Path -Parent $PSScriptRoot
if (-not $Zip -or -not (Test-Path $Zip)) { Write-Host 'Zip introuvable.'; exit 1 }

$Tmp = Join-Path $Root '_env\update_tmp'
if (Test-Path $Tmp) { Remove-Item $Tmp -Recurse -Force }
New-Item -ItemType Directory -Force -Path $Tmp | Out-Null
Expand-Archive -Path $Zip -DestinationPath $Tmp -Force

$v = Get-ChildItem $Tmp -Recurse -Filter VERSION.txt | Select-Object -First 1
if (-not $v) { Write-Host 'VERSION.txt absent du zip : ce n est pas une version CUTREEL.'; exit 1 }
$Src = $v.DirectoryName

$new = (Get-Content $v.FullName -Raw).Trim()
$cur = (Get-Content (Join-Path $Root 'VERSION.txt') -Raw).Trim()
if ([version]$new -le [version]$cur) {
    $a = Read-Host "La version $new n'est pas plus recente que $cur. Continuer ? (o/N)"
    if ($a -ne 'o') { Remove-Item $Tmp -Recurse -Force; exit 1 }
}

$vd = Join-Path $Root '_env\versions'
New-Item -ItemType Directory -Force -Path $vd | Out-Null
Copy-Item $Zip (Join-Path $vd (Split-Path $Zip -Leaf)) -Force

# DATA, models et _env ne sont jamais touches
foreach ($d in 'src', 'tools', 'assets') {
    $s = Join-Path $Src $d
    if (Test-Path $s) {
        robocopy $s (Join-Path $Root $d) /MIR /XD __pycache__ /NFL /NDL /NJH /NJS /NP | Out-Null
    }
}
Get-ChildItem $Src -File | ForEach-Object { Copy-Item $_.FullName (Join-Path $Root $_.Name) -Force }
Remove-Item $Tmp -Recurse -Force

Write-Host "Mise a jour vers la version $new terminee. Relance LANCER.bat."
exit 0
