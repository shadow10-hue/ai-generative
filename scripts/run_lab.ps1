# Exécution complète du laboratoire réel sous Windows (PowerShell 5.1+).
# Équivalent de scripts/run_lab.sh : journaux dans reports\lab\logs, statuts dans reports\lab\run_status.tsv.
# Usage : powershell -ExecutionPolicy Bypass -File scripts\run_lab.ps1
#         powershell -ExecutionPolicy Bypass -File scripts\run_lab.ps1 -Steps check,scenarios,video
param(
  [string[]]$Steps = @("check", "tests", "core", "corpus", "detectors", "human", "scenarios", "agentdojo", "export", "video"),
  [int]$PerCat = 4,
  [int]$HumanN = 24,
  [int]$DojoUserTasks = 8,
  [int]$DojoInjTasks = 4
)
Set-Location (Join-Path $PSScriptRoot "..")
$Py = if ($env:PY) { $env:PY } else { ".venv\Scripts\python.exe" }
if (-not $env:AGENTLENS_LLM_MODEL) { $env:AGENTLENS_LLM_MODEL = "qwen2.5-coder-8k" }
if (-not $env:AGENTLENS_DB) { $env:AGENTLENS_DB = "data\agentlens.db" }
$env:PYTHONIOENCODING = "utf-8"

$Log = "reports\lab\logs"
New-Item -ItemType Directory -Force $Log | Out-Null
$Status = "reports\lab\run_status.tsv"
if (-not (Test-Path $Status)) { "date`tstep`tstatus`tminutes" | Out-File -Encoding utf8 $Status }

function Invoke-Step([string]$Name, [string[]]$Commands) {
  if ($Steps -notcontains $Name) { return }
  Write-Host "=== [$Name] $(Get-Date -Format s)"
  $t0 = Get-Date
  $rc = 0
  foreach ($c in $Commands) {
    $parts = $c -split " "
    & $Py @parts 2>&1 | Tee-Object -FilePath "$Log\$Name.log" -Append
    if ($LASTEXITCODE -ne 0) { $rc = $LASTEXITCODE; break }
  }
  $mins = [int]((Get-Date) - $t0).TotalMinutes
  $st = if ($rc -eq 0) { "ok" } else { "ECHEC($rc)" }
  "$(Get-Date -Format s)`t$Name`t$st`t$mins" | Out-File -Encoding utf8 -Append $Status
  Write-Host "=== [$Name] terminé ($st, $mins min)"
}

Invoke-Step "check"     @("-m agentlens lab check")
Invoke-Step "tests"     @("-m pytest -q")
Invoke-Step "core"      @("-m agentlens eval --variant baseline,hardened --judge --judge-strategy direct --out reports/eval_results.json",
                          "-m agentlens calibrate --out reports/calibration.json",
                          "-m agentlens redteam --per-category $PerCat --seed 42 --report reports/risk_report.html")
Invoke-Step "corpus"    @("-m agentlens lab corpus")
Invoke-Step "detectors" @("-m agentlens lab detectors")
Invoke-Step "human"     @("-m agentlens lab human-redteam --n $HumanN")
Invoke-Step "scenarios" @("-m agentlens lab scenarios --human 6")
Invoke-Step "agentdojo" @("-m agentlens lab agentdojo --max-user-tasks $DojoUserTasks --max-injection-tasks $DojoInjTasks")
Invoke-Step "export"    @("scripts/export_results_tex.py", "scripts/make_figures.py")
Invoke-Step "video"     @("scripts/record_lab_demo.py --out docs/demo/demo_labo_reel.mp4")

Get-Content $Status
