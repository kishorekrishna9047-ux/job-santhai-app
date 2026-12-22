$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$AiDir = Join-Path $Root "ai-service"
$PyExe = Join-Path $AiDir ".venv\Scripts\python.exe"
$AlembicExe = Join-Path $AiDir ".venv\Scripts\alembic.exe"
$InitScript = Join-Path $AiDir "scripts\init_mysql.py"

Write-Host "=== JobSanthai Secure MySQL, Java 21 & Config Setup ===" -ForegroundColor Cyan

# 1. Ensure JDK 21 & Maven take priority over system JDK 17 in current session
$jdk21 = "C:\Users\HARI\AppData\Local\Programs\Eclipse Adoptium\jdk-21.0.13.1+2"
$mvnBin = "C:\Program Files\JetBrains\IntelliJ IDEA 2026.1.1\plugins\maven\lib\maven3\bin"
if (Test-Path $jdk21) {
    $env:JAVA_HOME = $jdk21
    $env:PATH = "$jdk21\bin;$mvnBin;$env:PATH"
    Write-Host "[OK] Active Java:" -ForegroundColor Green
    cmd /c "java -version 2>&1"
    cmd /c "javac -version 2>&1"
} else {
    Write-Host "[WARN] JDK 21 directory not found at $jdk21" -ForegroundColor Yellow
}

# 2. Securely prompt for MySQL credentials (masked input, never echoed or logged)
$dbUser = Read-Host "Enter MySQL username [default: root]"
if ([string]::IsNullOrWhiteSpace($dbUser)) { $dbUser = "root" }

$securePw = Read-Host "Enter MySQL password for '$dbUser'" -AsSecureString
$bstr = [System.Runtime.InteropServices.Marshal]::SecureStringToBSTR($securePw)
try {
    $dbPass = [System.Runtime.InteropServices.Marshal]::PtrToStringBSTR($bstr)
} finally {
    [System.Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr)
}

$env:SETUP_MYSQL_USER = $dbUser
$env:SETUP_MYSQL_PASS = $dbPass

try {
    # 3. Run Python MySQL initializer & config updater
    & $PyExe $InitScript
    if ($LASTEXITCODE -ne 0) {
        Write-Host "[ERROR] MySQL setup failed." -ForegroundColor Red
        exit 1
    }

    # 4. Run Alembic migrations & verify FastAPI DB connectivity
    Push-Location $AiDir
    & $AlembicExe upgrade head
    if ($LASTEXITCODE -ne 0) {
        Pop-Location
        Write-Host "[ERROR] Alembic upgrade failed." -ForegroundColor Red
        exit 1
    }
    & $PyExe -c "from app.db.session import check_db_connection; ok, msg = check_db_connection(); print(f'[OK] FastAPI DB check: {ok} ({msg})'); exit(0 if ok else 1)"
    Pop-Location
    if ($LASTEXITCODE -ne 0) { exit 1 }

    Write-Host "`n=== Setup Complete! ===" -ForegroundColor Green
    Write-Host "Next: Run .\start_demo.ps1 to launch FastAPI (:8000), Spring Boot (:8080), and Flutter in Chrome." -ForegroundColor Cyan
} finally {
    Remove-Item Env:SETUP_MYSQL_USER -ErrorAction SilentlyContinue
    Remove-Item Env:SETUP_MYSQL_PASS -ErrorAction SilentlyContinue
}
