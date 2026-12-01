# B_gop_vao_openclaw_co_san.ps1 - Cach B: may DA CO OpenClaw (dang chay agent cu), chi THEM cac agent PhongBanAI (aid-*).
# Khong cai lai OpenClaw/Node, khong doi agent cu, khong tu khoi dong lai gateway.
#   Xem truoc (khong ghi gi):  powershell -ExecutionPolicy Bypass -File D:\PhongBanAI\setup\B_gop_vao_openclaw_co_san.ps1 -DryRun
#   Gop that:                  powershell -ExecutionPolicy Bypass -File D:\PhongBanAI\setup\B_gop_vao_openclaw_co_san.ps1
# Tham so:
#   -OpenClawHome <thu muc>     Thu muc OpenClaw dang co (mac dinh: $env:OPENCLAW_STATE_DIR hoac %USERPROFILE%\.openclaw)
#   -TelegramAccountId <ten>    Ten tai khoan bot Telegram cho aid-coordinator (mac dinh etl-ceo-bot)
#   -SkipDeps                   Bo qua cai thu vien Python / video-factory
#   -SkipApprovals              Khong gop exec approvals (chi in lenh lam tay)
#   -NoRestartPrompt            Khong hoi khoi dong lai gateway
param(
  [string]$Root = 'D:\PhongBanAI',
  [string]$OpenClawHome = '',
  [string]$TelegramAccountId = 'etl-ceo-bot',
  [string]$ExpectedVersion = '2026.10.3',
  [switch]$DryRun, [switch]$SkipDeps, [switch]$SkipApprovals, [switch]$NoRestartPrompt
)
$ErrorActionPreference = 'Continue'
function Get-AgentList { $t = (& openclaw agents list --json 2>$null | Out-String); $o = $t | ConvertFrom-Json; foreach ($i in $o) { $i } }
function Step($m) { Write-Host "`n=== $m" -ForegroundColor Cyan }
function Fail($m) { Write-Host "`nDUNG: $m" -ForegroundColor Red; exit 2 }
function Warn($m) { Write-Host "CANH BAO: $m" -ForegroundColor Yellow }
$ts = Get-Date -Format yyyyMMdd-HHmmss
$work = Join-Path $env:TEMP "phongbanai-gop-$ts"
New-Item -ItemType Directory -Force $work | Out-Null
$env:PYTHONIOENCODING = 'utf-8'

Step '0. Tim OpenClaw dang co tren may nay'
if (-not (Test-Path "$Root\openclaw\openclaw.json")) { Fail "Khong thay $Root\openclaw\openclaw.json. Giai nen goi vao $Root truoc." }
$oldState = $env:OPENCLAW_STATE_DIR; $oldCfg = $env:OPENCLAW_CONFIG_PATH
if ($OpenClawHome) {
  $ocHome = $OpenClawHome; $cfgPath = Join-Path $ocHome 'openclaw.json'
  $env:OPENCLAW_STATE_DIR = $ocHome; $env:OPENCLAW_CONFIG_PATH = $cfgPath
} else {
  $ocHome = if ($env:OPENCLAW_STATE_DIR) { $env:OPENCLAW_STATE_DIR } else { Join-Path $env:USERPROFILE '.openclaw' }
  $cfgPath = if ($env:OPENCLAW_CONFIG_PATH) { $env:OPENCLAW_CONFIG_PATH } else { Join-Path $ocHome 'openclaw.json' }
}
if (-not (Test-Path $cfgPath)) { Fail "Khong thay OpenClaw tren may nay ($cfgPath). May chua co OpenClaw thi dung Cach A: setup\A_cai_moi.ps1" }
$homeItem = Get-Item $ocHome -Force
$realHome = if ($homeItem.LinkType) { ($homeItem.Target | Select -First 1) } else { $homeItem.FullName }
if ((Resolve-Path $realHome).Path.TrimEnd('\') -ieq (Resolve-Path "$Root\openclaw").Path.TrimEnd('\')) {
  Fail "OpenClaw cua may nay CHINH LA $Root\openclaw (da cai theo Cach A). Khong can gop."
}
Write-Host "OpenClaw home: $ocHome"
Write-Host "Cau hinh:      $cfgPath"
$oc = Get-Command openclaw -EA SilentlyContinue
if (-not $oc) { Fail 'Khong tim thay lenh openclaw. Cai OpenClaw truoc hoac dung Cach A.' }
$ver = ((& openclaw --version 2>$null) | Out-String)
if ($ver -notmatch [regex]::Escape($ExpectedVersion)) { Warn "OpenClaw may nay: $($ver.Trim()) - PhongBanAI lam tren $ExpectedVersion. Script KHONG tu nang cap. Neu loi cau hinh: npm install -g openclaw@$ExpectedVersion" }
else { Write-Host "openclaw $ExpectedVersion - OK" }

Step '1. Python 3.12'
function Find-Python {
  $c = @("$env:LOCALAPPDATA\Programs\Python\Python312\python.exe", "$env:ProgramFiles\Python312\python.exe")
  foreach ($p in $c) { if (Test-Path $p) { return (Resolve-Path $p).Path } }
  try { $p = & py -3.12 -c "import sys;print(sys.executable)" 2>$null; if ($p -and (Test-Path $p)) { return $p.Trim() } } catch {}
  return $null
}
$py = Find-Python
if (-not $py -and -not $DryRun) {
  winget install -e --id Python.Python.3.12 --scope user --accept-package-agreements --accept-source-agreements
  $env:Path = [Environment]::GetEnvironmentVariable('Path','Machine') + ';' + [Environment]::GetEnvironmentVariable('Path','User'); $py = Find-Python
}
if (-not $py) { $py = (Get-Command python -EA SilentlyContinue).Source; if ($py) { Warn "Khong co Python 3.12, tam dung $py" } }
if (-not $py) { Fail 'Khong co Python. Cai Python 3.12 roi chay lai.' }
Write-Host "python: $py"
$nodeExe = (Get-Command node -EA SilentlyContinue).Source
if (-not $nodeExe) { $nodeExe = 'C:\Program Files\nodejs\node.exe' }
Write-Host "node:   $nodeExe"

Step '2. Lap ke hoach gop (chi doc, chua ghi gi)'
$json5 = Join-Path ((& npm root -g).Trim()) 'openclaw\node_modules\json5'
& node "$Root\setup\lib\oc_skeleton.js" $cfgPath $json5 "$work\skeleton.json"
if ($LASTEXITCODE -ne 0) { Fail "Khong doc duoc $cfgPath" }
& $py "$Root\setup\lib\merge_phongbanai.py" --skeleton "$work\skeleton.json" --bundle-config "$Root\openclaw\openclaw.json" --root $Root --state-dir $ocHome --tg-account $TelegramAccountId --out-patch "$work\patch.json" --out-report "$work\report.json"
$planRc = $LASTEXITCODE
$rep = Get-Content -Raw -Encoding utf8 "$work\report.json" | ConvertFrom-Json
if ($planRc -ne 0) { Fail 'Co xung dot (xem dong X LOI o tren). Khong ghi gi ca.' }
if (-not $rep.strictJson) { Warn 'openclaw.json cua may nay la JSON5 (co ghi chu). OpenClaw se ghi lai qua "config patch" - cac dong ghi chu co the bi mat.' }

Step '3. Kiem tra hop le (openclaw config patch --dry-run, khong ghi)'
& openclaw config patch --file "$work\patch.json" --dry-run 2>&1 | Out-Host
if ($LASTEXITCODE -ne 0) { Fail 'Cau hinh sau khi gop KHONG hop le. Khong ghi gi ca. Gui man hinh nay cho em.' }
$beforeList = @(Get-AgentList)
Write-Host ("Agent dang co: " + ((@($beforeList | % { $_.id })) -join ', '))

Step '4. Exec approvals (xem truoc)'
$apprGet = "$work\approvals-get.json"; $apprNew = "$work\approvals-new.json"; $apprRc = 9
if (-not $SkipApprovals) {
  & openclaw approvals get --json 2>$null | Out-File -Encoding utf8 $apprGet
  if ($LASTEXITCODE -eq 0) { & $py "$Root\setup\lib\merge_approvals.py" $apprGet "$Root\setup\approvals.json" $py $nodeExe $Root $apprNew; $apprRc = $LASTEXITCODE }
  else { Warn 'Khong doc duoc approvals hien tai (openclaw approvals get).' }
}

if ($DryRun) {
  Write-Host "`nDRY RUN: chua ghi gi. Ban patch se ap dung: $work\patch.json" -ForegroundColor Green
  Write-Host 'Chay lai KHONG co -DryRun de gop that.'
  $env:OPENCLAW_STATE_DIR = $oldState; $env:OPENCLAW_CONFIG_PATH = $oldCfg
  exit 0
}

Step '5. Sao luu'
$bak = "$cfgPath.bak-truoc-phongbanai-$ts"
Copy-Item $cfgPath $bak -Force
if (-not (Test-Path $bak)) { Fail "Khong sao luu duoc $cfgPath" }
Write-Host "Da sao luu cau hinh: $bak"
if (Test-Path $apprGet) {
  $apprBak = Join-Path $ocHome "exec-approvals.bak-truoc-phongbanai-$ts.json"
  try { $doc = (Get-Content -Raw -Encoding utf8 $apprGet | ConvertFrom-Json).file; [IO.File]::WriteAllText($apprBak, ($doc | ConvertTo-Json -Depth 30), (New-Object Text.UTF8Encoding $false)); Write-Host "Da sao luu approvals: $apprBak (hoan tac: openclaw approvals set --file `"$apprBak`")" }
  catch { Warn "Khong sao luu duoc approvals: $_" }
}

if (-not $SkipDeps) {
  Step '6. Thu vien Python + video-factory (khong dung toi Node/OpenClaw)'
  & $py -m pip install --upgrade pip
  & $py -m pip install gspread google-auth requests python-dotenv google-api-python-client google-auth-oauthlib google-auth-httplib2 edge-tts
  if (Test-Path "$Root\setup\requirements-python312.txt") { & $py -m pip install -r "$Root\setup\requirements-python312.txt" }
  if (Test-Path "$Root\video-factory\package.json") { Push-Location "$Root\video-factory"; & npm install; Pop-Location }
  $venv = "$Root\video-factory\.venv_align"
  if (-not (Test-Path "$venv\Scripts\python.exe")) { & $py -m venv $venv }
  & "$venv\Scripts\python.exe" -m pip install --upgrade pip
  & "$venv\Scripts\python.exe" -m pip install -r "$Root\setup\requirements-venv_align.txt"
  & $py "$Root\setup\fix_python_path.py" $py
} else { Step '6. Bo qua thu vien (-SkipDeps)' }

Step '7. Gop cau hinh'
foreach ($d in $rep.agentDirs) { if (-not (Test-Path $d)) { New-Item -ItemType Directory -Force $d | Out-Null } }
& openclaw config patch --file "$work\patch.json" 2>&1 | Out-Host
$ok = ($LASTEXITCODE -eq 0)
if ($ok) { & openclaw config validate 2>&1 | Out-Host; $ok = ($LASTEXITCODE -eq 0) }
$afterList = @()
if ($ok) {
  $afterList = @(Get-AgentList)
  foreach ($o in $beforeList) {
    $n = $afterList | Where-Object { $_.id -eq $o.id } | Select -First 1
    if (-not $n) { Warn "Agent cu '$($o.id)' bien mat!"; $ok = $false; continue }
    foreach ($k in 'workspace','agentDir','model','isDefault') {
      if ("$($o.$k)" -ne "$($n.$k)") { Warn "Agent cu '$($o.id)' bi doi '$k': '$($o.$k)' -> '$($n.$k)'"; $ok = $false }
    }
    if ([int]$n.bindings -lt [int]$o.bindings) { Warn "Agent cu '$($o.id)' bi mat binding ($($o.bindings) -> $($n.bindings))"; $ok = $false }
    elseif ([int]$n.bindings -gt [int]$o.bindings) { Write-Host "  (OpenClaw tu them binding giu kenh cho agent cu '$($o.id)': $($o.bindings) -> $($n.bindings) - binh thuong)" }
  }
  foreach ($i in $rep.agentsToAdd) { if (-not ($afterList | Where-Object { $_.id -eq $i })) { Warn "Khong thay agent moi '$i'"; $ok = $false } }
}
if (-not $ok) {
  Copy-Item $bak $cfgPath -Force
  Fail "Gop that bai hoac agent cu bi anh huong -> DA KHOI PHUC cau hinh cu tu $bak. Gateway chua bi khoi dong lai."
}
Write-Host "Gop cau hinh OK. Agent cu giu nguyen: $(@($beforeList | % id) -join ', ')" -ForegroundColor Green

Step '8. Exec approvals'
if ($SkipApprovals) { Write-Host "Bo qua. Lam tay: openclaw approvals get --json > a.json ; python $Root\setup\lib\merge_approvals.py a.json $Root\setup\approvals.json `"$py`" `"$nodeExe`" $Root moi.json ; openclaw approvals set --file moi.json" }
elseif ($apprRc -eq 0) {
  & openclaw approvals set --file $apprNew 2>&1 | Out-Host
  if ($LASTEXITCODE -ne 0) { Warn "Khong ghi duoc approvals. Lam tay sau khi gateway chay: openclaw approvals set --file $apprNew (file nay giu lai)." }
  else { Write-Host 'Da them approvals cho agent aid-*.' -ForegroundColor Green }
} elseif ($apprRc -eq 3) { Write-Host 'Approvals: khong co gi can them.' }
else { Warn 'Approvals chua gop (xem thong bao o tren). aid-video / aid-coordinator se bi chan lenh cho den khi them.' }

Step '9. Thong tin bi mat con trong'
& $py "$Root\setup\check_secrets.py" --config $cfgPath --tg-account $TelegramAccountId 2>&1 | Out-Host
Write-Host "Dien token bot @YOUR_TELEGRAM_BOT (hoac bot moi) roi bat tai khoan:" -ForegroundColor Yellow
Write-Host "  openclaw config set channels.telegram.accounts.$TelegramAccountId.botToken `"<TOKEN>`""
Write-Host "  openclaw config set channels.telegram.accounts.$TelegramAccountId.enabled true --strict-json"
Write-Host '!!! KHONG chay cung 1 bot Telegram tren 2 may cung luc.' -ForegroundColor Yellow

if (-not $NoRestartPrompt) {
  $ans = Read-Host "`nKhoi dong lai gateway de nhan agent moi? Go YES"
  if ($ans -eq 'YES') { & openclaw gateway restart 2>&1 | Out-Host; Start-Sleep -Seconds 10 }
  else { Write-Host 'Chua khoi dong lai. Khi san sang: openclaw gateway restart' }
}
Step 'Danh sach agent sau khi gop'
& openclaw agents list --bindings 2>&1 | Out-Host
$env:OPENCLAW_STATE_DIR = $oldState; $env:OPENCLAW_CONFIG_PATH = $oldCfg
Remove-Item "$work\skeleton.json","$work\approvals-get.json" -Force -EA SilentlyContinue
Write-Host "`nXong. File tam: $work (khong chua token)." -ForegroundColor Green
