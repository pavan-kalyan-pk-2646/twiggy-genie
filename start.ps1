# Starts Twiggy Genie: database (when it runs in Docker), backend and frontend. Each server gets its own window in the taskbar.
#   powershell -ExecutionPolicy Bypass -File .\start.ps1        stop again with .\stop.ps1
$root = $PSScriptRoot

function Test-Port($port) { [bool](Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue) }
function Test-Url($url) { try { (Invoke-WebRequest $url -UseBasicParsing -TimeoutSec 3).StatusCode -eq 200 } catch { $false } }
function Wait-For($what, $check, $seconds) {
  for ($i = 0; $i -lt $seconds; $i += 2) { if (& $check) { Write-Host "$what is ready."; return $true }; Start-Sleep 2 }
  return $false
}
# Opens a normal window, minimised to the taskbar. Closing that window stops the program in it.
function Start-Window($title, $line, $folder) {
  Start-Process cmd.exe -ArgumentList "/k title $title & $line" -WorkingDirectory $folder -WindowStyle Minimized
}

if (-not (Test-Path "$root\backend\.env")) { Write-Host 'backend\.env is missing. Copy backend\.env.example and set DATABASE_URL.'; exit 1 }
$port = 5432
if ((Get-Content "$root\backend\.env" | Where-Object { $_ -match '^DATABASE_URL=' }) -match '@[^/:]+:(\d+)/') { $port = [int]$Matches[1] }

if (-not (Test-Port $port)) {
  $docker = 'C:\Program Files\Docker\Docker\Docker Desktop.exe'
  if (Test-Path $docker) {
    Write-Host 'The database is not running. Opening Docker Desktop...'
    Start-Process $docker
    Wait-For 'Docker' { docker info *> $null; $LASTEXITCODE -eq 0 } 150 | Out-Null
    docker start twiggy-db *> $null
  }
  if (-not (Wait-For 'Database' { Test-Port $port } 60)) { Write-Host "Nothing is listening on port $port. Start PostgreSQL, then run this again."; exit 1 }
}

if (-not (Test-Url 'http://127.0.0.1:8000/health/ready')) {
  Start-Window 'Twiggy Genie backend' '.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000' "$root\backend"
  if (-not (Wait-For 'Backend' { Test-Url 'http://127.0.0.1:8000/health/ready' } 60)) { Write-Host 'The backend did not start. Its window in the taskbar shows why.'; exit 1 }
}
if (-not (Test-Port 5173)) {
  Start-Window 'Twiggy Genie website' 'node node_modules\vite\bin\vite.js --host 127.0.0.1 --port 5173 --strictPort' "$root\frontend"
}
if (-not (Wait-For 'Website' { Test-Url 'http://127.0.0.1:5173/health/ready' } 60)) { Write-Host 'The website did not start. Its window in the taskbar shows why.'; exit 1 }
Write-Host 'Open http://127.0.0.1:5173'
