# Sobe a aplicação inteira em http://127.0.0.1:8000 (compila o frontend só se ele mudou).
$ErrorActionPreference = "Stop"
if (-not (Test-Path "$PSScriptRoot\backend\.venv")) { throw "Rode .\setup.ps1 primeiro." }

Set-Location "$PSScriptRoot\frontend"
$index = "dist\frontend\browser\index.html"
$stale = -not (Test-Path $index)
if (-not $stale) {
    $built = (Get-Item $index).LastWriteTime
    $sources = @(Get-ChildItem src, public -Recurse -File) + @(Get-Item package-lock.json, angular.json)
    $stale = [bool]($sources | Where-Object { $_.LastWriteTime -gt $built })
}
if ($stale) {
    if (-not (Test-Path "node_modules")) {
        npm ci
        if ($LASTEXITCODE -ne 0) { throw "npm ci falhou." }
    }
    npm run build
    if ($LASTEXITCODE -ne 0) { throw "O build do frontend falhou. Confira a versão do Node (22.22.3+ ou 24.15+)." }
}

Set-Location "$PSScriptRoot\backend"
& .\.venv\Scripts\python.exe -m app.serve @args
