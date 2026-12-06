$ErrorActionPreference = "Stop"

$ProjectRoot = Split-Path -Parent $PSScriptRoot
$VirtualEnvironment = Join-Path $ProjectRoot ".venv"
$PythonExecutable = Join-Path $VirtualEnvironment "Scripts\python.exe"
$EnvironmentFile = Join-Path $ProjectRoot ".env"
$EnvironmentExample = Join-Path $ProjectRoot ".env.example"

Set-Location $ProjectRoot

if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    throw "Python was not found. Install Python 3.12, restart VS Code, and run this script again."
}

if (-not (Get-Command node -ErrorAction SilentlyContinue)) {
    throw "Node.js was not found. Install Node.js 22, restart VS Code, and run this script again."
}

if (-not (Get-Command npm -ErrorAction SilentlyContinue)) {
    throw "npm was not found. Install Node.js 22, restart VS Code, and run this script again."
}

Write-Host "1/4 Creating the private Python environment..."
if (-not (Test-Path $PythonExecutable)) {
    python -m venv $VirtualEnvironment
    if ($LASTEXITCODE -ne 0) {
        throw "Python could not create the private environment."
    }
}

Write-Host "2/4 Installing Python packages..."
& $PythonExecutable -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) {
    throw "pip could not be updated. Check your internet connection and try again."
}

& $PythonExecutable -m pip install -r requirements-dev.txt
if ($LASTEXITCODE -ne 0) {
    throw "Python packages could not be installed. Check your internet connection and try again."
}

Write-Host "3/4 Creating local settings..."
if (-not (Test-Path $EnvironmentFile)) {
    Copy-Item -LiteralPath $EnvironmentExample -Destination $EnvironmentFile
    $Secret = & $PythonExecutable -c "import secrets; print(secrets.token_urlsafe(32))"
    $EnvironmentContent = Get-Content -LiteralPath $EnvironmentFile -Raw
    $EnvironmentContent = $EnvironmentContent.Replace(
        "replace-me-with-a-random-value",
        $Secret.Trim()
    )
    $Utf8WithoutBom = New-Object System.Text.UTF8Encoding($false)
    [System.IO.File]::WriteAllText($EnvironmentFile, $EnvironmentContent, $Utf8WithoutBom)
    Write-Host "Created .env with a random local secret."
}
else {
    Write-Host "Kept the existing .env file."
}

Write-Host "4/4 Installing frontend packages..."
npm install
if ($LASTEXITCODE -ne 0) {
    throw "Frontend packages could not be installed. Check your internet connection and try again."
}

Write-Host ""
Write-Host "Setup complete." -ForegroundColor Green
Write-Host "In VS Code, choose Terminal > Run Task > Development: start app."

