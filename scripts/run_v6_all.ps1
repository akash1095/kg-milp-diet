# Run every v6 experiment in order, unattended. A failed step is logged and the next step still runs.
#   powershell -ExecutionPolicy Bypass -File scripts\run_v6_all.ps1
# Output: results_v6\<step>\...   Log: results_v6\run_v6.log   Each step can be rerun alone (see EXPERIMENTS.md, A7).
$ErrorActionPreference = "Continue"
Set-Location (Split-Path $PSScriptRoot -Parent)
$env:KGDIET_BACKEND = "memory"
$env:PYTHONPATH = "src"
New-Item -ItemType Directory -Force results_v6 | Out-Null
$log = "results_v6\run_v6.log"

function Step($name, $cmd) {
    "[{0}] START {1}" -f (Get-Date -Format "HH:mm:ss"), $name | Tee-Object -FilePath $log -Append
    Invoke-Expression $cmd 2>&1 | Tee-Object -FilePath $log -Append
    "[{0}] END   {1} (exit {2})" -f (Get-Date -Format "HH:mm:ss"), $name, $LASTEXITCODE | Tee-Object -FilePath $log -Append
}

$p = "--profiles profiles\v6 --results results_v6 --jobs 2"
Step "ladder (main table)"        "poetry run python scripts\run_all.py ladder $p"
Step "solvers"                    "poetry run python scripts\run_all.py solvers $p"
Step "sensitivity"                "poetry run python scripts\run_all.py sensitivity $p"
Step "scale"                      "poetry run python scripts\run_all.py scale --profiles profiles\v6 --results results_v6"
"[{0}] ALL DONE" -f (Get-Date -Format "HH:mm:ss") | Tee-Object -FilePath $log -Append
