$ErrorActionPreference = 'Stop'
$project = Split-Path -Parent $PSScriptRoot
$exe = Join-Path $project '.venv\Scripts\python.exe'
$listeners = Get-NetTCPConnection -LocalAddress 127.0.0.1 -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue
foreach ($listener in $listeners) {
    $server = Get-CimInstance Win32_Process -Filter "ProcessId=$($listener.OwningProcess)"
    $parent = Get-CimInstance Win32_Process -Filter "ProcessId=$($server.ParentProcessId)"
    if ($server.CommandLine -notlike '*-m uvicorn backend.app:app --host 127.0.0.1 --port 8000 --no-access-log' -or
        ($server.ExecutablePath -ne $exe -and $parent.ExecutablePath -ne $exe)) {
        throw 'Port 8000 is in use by another application.'
    }
    Stop-Process -Id $server.ProcessId
}
