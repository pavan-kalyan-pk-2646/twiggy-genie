# Stops the backend and frontend that start.ps1 started. The database keeps running.
foreach ($port in 8000, 5173) {
  Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue | Select-Object -ExpandProperty OwningProcess -Unique | ForEach-Object {
    $line = (Get-CimInstance Win32_Process -Filter "ProcessId=$_").CommandLine
    if ($line -match 'uvicorn app\.main:app|vite') { Stop-Process -Id $_ -Force; Write-Host "Stopped the program on port $port." }
    else { Write-Host "Port $port is used by another program, so it was left alone." }
  }
}
