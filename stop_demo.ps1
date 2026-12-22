Write-Host "Stopping JobSanthai demo processes on ports 8000, 8080, and 3000..." -ForegroundColor Cyan
foreach ($port in @(8000, 8080, 3000)) {
    $conns = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
    foreach ($c in $conns) {
        Stop-Process -Id $c.OwningProcess -Force -ErrorAction SilentlyContinue
        Write-Host "Stopped PID $($c.OwningProcess) on port $port" -ForegroundColor Yellow
    }
}
Write-Host "Done." -ForegroundColor Green
