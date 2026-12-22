param(
    [string]$FlutterDevice = "chrome"
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$AiDir = Join-Path $Root "ai-service"
$BackendDir = Join-Path $Root "backend"
$FrontendDir = Join-Path $Root "frontend"

# Ensure JDK 21 is active in this session if installed under LocalAppData
$localJdk21 = Get-ChildItem -Path "$env:LOCALAPPDATA\Programs\Eclipse Adoptium\jdk-21*" -Directory -ErrorAction SilentlyContinue | Select-Object -First 1
if ($localJdk21) {
    $env:JAVA_HOME = $localJdk21.FullName
    $env:PATH = "$($localJdk21.FullName)\bin;$env:PATH"
}

Write-Host "=== JobSanthai Unified Demo Startup ===" -ForegroundColor Cyan

# Check disk space on C:
$freeBytes = (Get-PSDrive C).Free
if ($freeBytes -lt 500MB) {
    Write-Host "[WARN] Low disk space on C: ($([math]::Round($freeBytes/1MB)) MB free). Flutter compiler may fail if disk fills up." -ForegroundColor Yellow
}

# 1. Check required config files (never overwrite existing)
$AiEnv = Join-Path $AiDir ".env"
$JavaProps = Join-Path $BackendDir "src\main\resources\application.properties"

if (-not (Test-Path $AiEnv)) {
    Write-Host "[ERROR] Missing ai-service\.env" -ForegroundColor Red
    exit 1
}
if (-not (Test-Path $JavaProps)) {
    Write-Host "[ERROR] Missing backend\src\main\resources\application.properties" -ForegroundColor Red
    exit 1
}

# 2. Check MySQL on port 3306
$mysqlUp = Test-NetConnection -ComputerName 127.0.0.1 -Port 3306 -InformationLevel Quiet -WarningAction SilentlyContinue
if (-not $mysqlUp) {
    Write-Host "[ERROR] MySQL is not listening on localhost:3306. Start MySQL first." -ForegroundColor Red
    exit 1
}
Write-Host "[OK] MySQL reachable on localhost:3306" -ForegroundColor Green

# 3. Run Alembic migrations for additive AI tables
Write-Host "[1/4] Applying AI service database migrations..." -ForegroundColor Cyan
Push-Location $AiDir
.\.venv\Scripts\alembic.exe upgrade head
if ($LASTEXITCODE -ne 0) {
    Pop-Location
    Write-Host "[ERROR] Alembic migration failed. Check ai-service\.env MySQL credentials." -ForegroundColor Red
    exit 1
}
Pop-Location

# 4. Start FastAPI AI Service (0.0.0.0:8000) or reuse healthy instance
$aiAlreadyUp = $false
try {
    $existingAi = Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/ai/health" -TimeoutSec 2
    if ($existingAi.status -eq "ok") { $aiAlreadyUp = $true }
} catch {}

if (-not $aiAlreadyUp) {
    # Clean up any stale/unhealthy listener on port 8000
    $stale8000 = Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue
    foreach ($c in $stale8000) {
        Stop-Process -Id $c.OwningProcess -Force -ErrorAction SilentlyContinue
        Write-Host "[WARN] Cleared stale process $($c.OwningProcess) on port 8000" -ForegroundColor Yellow
    }

    Write-Host "[2/4] Starting Python FastAPI AI service on 0.0.0.0:8000..." -ForegroundColor Cyan
    $uvicornExe = Join-Path $AiDir ".venv\Scripts\uvicorn.exe"
    $aiLogOut = Join-Path $AiDir "uvicorn.out.log"
    $aiLogErr = Join-Path $AiDir "uvicorn.err.log"
    $aiProc = Start-Process -FilePath $uvicornExe `
        -ArgumentList "app.main:app", "--host", "0.0.0.0", "--port", "8000" `
        -WorkingDirectory $AiDir `
        -RedirectStandardOutput $aiLogOut `
        -RedirectStandardError $aiLogErr `
        -PassThru

    $aiReady = $false
    for ($i = 0; $i -lt 30; $i++) {
        try {
            $resp = Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/ai/health" -TimeoutSec 2
            if ($resp.status -eq "ok") { $aiReady = $true; break }
        } catch {}
        Start-Sleep -Seconds 1
    }
    if (-not $aiReady) {
        Write-Host "[ERROR] FastAPI AI service failed to become healthy on port 8000." -ForegroundColor Red
        if (Test-Path $aiLogErr) { Get-Content $aiLogErr -Tail 20 }
        exit 1
    }
}
Write-Host "[OK] FastAPI AI Service running at http://127.0.0.1:8000 (Docs: http://127.0.0.1:8000/docs)" -ForegroundColor Green

# 5. Locate Maven & start Java Spring Boot (:8080) if not already listening
$mvnCmd = (Get-Command mvn -ErrorAction SilentlyContinue).Source
if (-not $mvnCmd) {
    $candidates = @(
        "$env:ProgramFiles\JetBrains\IntelliJ IDEA*\plugins\maven\lib\maven3\bin\mvn.cmd",
        "$env:LOCALAPPDATA\Programs\IntelliJ IDEA*\plugins\maven\lib\maven3\bin\mvn.cmd",
        "C:\ProgramData\chocolatey\bin\mvn.cmd",
        "C:\apache-maven*\bin\mvn.cmd"
    )
    foreach ($pat in $candidates) {
        $found = Get-ChildItem -Path $pat -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($found) { $mvnCmd = $found.FullName; break }
    }
}

$javaAlreadyUp = Test-NetConnection -ComputerName 127.0.0.1 -Port 8080 -InformationLevel Quiet -WarningAction SilentlyContinue
if (-not $javaAlreadyUp) {
    if (-not $mvnCmd) {
        Write-Host "[ERROR] Maven (mvn) not found in PATH." -ForegroundColor Red
        exit 1
    }
    Write-Host "[3/4] Starting Java Spring Boot backend on port 8080..." -ForegroundColor Cyan
    $javaProc = Start-Process -FilePath $mvnCmd `
        -ArgumentList "spring-boot:run" `
        -WorkingDirectory $BackendDir `
        -PassThru

    $javaReady = $false
    for ($i = 0; $i -lt 90; $i++) {
        if (Test-NetConnection -ComputerName 127.0.0.1 -Port 8080 -InformationLevel Quiet -WarningAction SilentlyContinue) {
            $javaReady = $true
            break
        }
        Start-Sleep -Seconds 1
    }
    if (-not $javaReady) {
        Write-Host "[ERROR] Java Spring Boot did not open port 8080 within 90s." -ForegroundColor Red
        exit 1
    }
}
Write-Host "[OK] Java Spring Boot running at http://localhost:8080" -ForegroundColor Green

# 6. Clear any stale listener on port 3000 and launch Flutter Web
$stale3000 = Get-NetTCPConnection -LocalPort 3000 -State Listen -ErrorAction SilentlyContinue
foreach ($c in $stale3000) {
    Stop-Process -Id $c.OwningProcess -Force -ErrorAction SilentlyContinue
    Write-Host "[WARN] Cleared stale process $($c.OwningProcess) on port 3000" -ForegroundColor Yellow
}

Write-Host "[4/4] Launching Flutter frontend..." -ForegroundColor Cyan
if ($FlutterDevice -eq "chrome" -or $FlutterDevice -eq "web-server") {
    Write-Host "Flutter Web URL: http://localhost:3000" -ForegroundColor Green
    Write-Host "FastAPI Docs URL: http://127.0.0.1:8000/docs" -ForegroundColor Green
    # Start background watcher to open Chrome once port 3000 is ready
    if ($FlutterDevice -eq "chrome") {
        Start-Job -ScriptBlock {
            for ($i = 0; $i -lt 90; $i++) {
                try {
                    $r = Invoke-WebRequest -Uri "http://localhost:3000" -UseBasicParsing -TimeoutSec 2
                    if ($r.StatusCode -eq 200) {
                        Start-Process "chrome.exe" "http://localhost:3000"
                        break
                    }
                } catch {}
                Start-Sleep -Seconds 1
            }
        } | Out-Null
    }
    Push-Location $FrontendDir
    try {
        flutter run -d web-server --web-hostname localhost --web-port 3000
    } finally {
        Pop-Location
    }
} else {
    Push-Location $FrontendDir
    try {
        flutter run -d $FlutterDevice
    } finally {
        Pop-Location
    }
}
