# Prepara o ambiente do backend (venv + dependências). Rode uma vez.
$ErrorActionPreference = "Stop"
Set-Location "$PSScriptRoot\backend"

if (-not (Test-Path ".venv")) {
    Write-Host "Criando virtualenv em backend\.venv ..." -ForegroundColor Cyan
    python -m venv .venv
}
& .\.venv\Scripts\python.exe -m pip install --upgrade pip
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt
try {
    & .\.venv\Scripts\python.exe -m pip install -r requirements-speed.txt
} catch {
    Write-Warning "cryptg não instalou (opcional). O streaming funciona, só fica mais lento."
}

Write-Host "Compilando o frontend ..." -ForegroundColor Cyan
Push-Location "$PSScriptRoot\frontend"
npm ci
if ($LASTEXITCODE -ne 0) { throw "npm ci falhou. O frontend precisa do Node 22.22.3+ ou 24.15+." }
npm run build
if ($LASTEXITCODE -ne 0) { throw "O build do frontend falhou." }
Pop-Location

if (-not (Test-Path "$PSScriptRoot\.env")) {
    Copy-Item "$PSScriptRoot\.env.example" "$PSScriptRoot\.env"
    Write-Host "Criei .env a partir do .env.example - edite com seu TG_API_ID/TG_API_HASH." -ForegroundColor Yellow
}
Write-Host "Pronto. Próximo passo:  .\backend\.venv\Scripts\python.exe -m app.login  (dentro de backend\)" -ForegroundColor Green
