# A_cai_moi.ps1 - Cach A: cai Phong Ban AI tren may CHUA CO OpenClaw. Chay bang PowerShell (Run as Administrator khuyen nghi):
#   powershell -ExecutionPolicy Bypass -File D:\PhongBanAI\setup\A_cai_moi.ps1
# May DA CO OpenClaw (dang chay agent khac) -> KHONG dung file nay, dung setup\B_gop_vao_openclaw_co_san.ps1
#   -GuardOnly : chi kiem tra may co phu hop Cach A khong, khong cai gi.
#   -Force     : van cai de len (doi ten .openclaw cu thanh .openclaw.old-<ngay>, agent cu se KHONG chay nua).
param([string]$Root = 'D:\PhongBanAI', [string]$OpenClawVersion = '2026.10.3', [string]$NodeVersion = '24.19.0',
      [string]$OpenClawHome = (Join-Path $env:USERPROFILE '.openclaw'), [switch]$GuardOnly, [switch]$Force)
$ErrorActionPreference = 'Continue'
function Step($m) { Write-Host "`n=== $m" -ForegroundColor Cyan }
function Refresh-Path { $env:Path = [Environment]::GetEnvironmentVariable('Path','Machine') + ';' + [Environment]::GetEnvironmentVariable('Path','User') }
if (-not (Test-Path "$Root\openclaw\openclaw.json")) { throw "Khong thay $Root\openclaw\openclaw.json. Giai nen dung vao $Root truoc." }

Step '0. Kiem tra may nay chua co OpenClaw'
$home_oc = $OpenClawHome
$item = Get-Item $home_oc -Force -EA SilentlyContinue
$isOurs = $item -and $item.LinkType -eq 'Junction' -and (($item.Target | Select -First 1).TrimEnd('\') -ieq "$Root\openclaw")
$blocked = $false
if ($item -and -not $isOurs) {
  Write-Host "May nay DA CO OpenClaw tai $home_oc (khong phai PhongBanAI)." -ForegroundColor Red
  $blocked = $true
}
if ($env:OPENCLAW_STATE_DIR -and (Test-Path (Join-Path $env:OPENCLAW_STATE_DIR 'openclaw.json')) -and ($env:OPENCLAW_STATE_DIR.TrimEnd('\') -ine "$Root\openclaw")) {
  Write-Host "May nay dang dat OPENCLAW_STATE_DIR=$($env:OPENCLAW_STATE_DIR) (co openclaw.json)." -ForegroundColor Red
  $blocked = $true
}
if ($blocked -and -not $Force) {
  Write-Host 'Cach A se THAY toan bo OpenClaw va agent dang co. De GIU agent cu va chi them PhongBanAI, dung Cach B:' -ForegroundColor Yellow
  Write-Host "  powershell -ExecutionPolicy Bypass -File $Root\setup\B_gop_vao_openclaw_co_san.ps1 -DryRun"
  Write-Host '(Neu that su muon thay het: chay lai Cach A voi -Force; thu muc cu duoc doi ten, khong bi xoa.)'
  exit 3
}
if ($isOurs) { Write-Host "Da tro san vao $Root\openclaw (chay lai Cach A) - OK" }
elseif (-not $item) { Write-Host 'Chua co OpenClaw home - OK, cai moi.' }
if (Get-Command openclaw -EA SilentlyContinue) { Write-Host 'Luu y: lenh openclaw da co san (chua dung). Script se cai dung ban yeu cau.' -ForegroundColor Yellow }
if ($GuardOnly) { Write-Host 'GuardOnly: may phu hop Cach A. Khong cai gi.' -ForegroundColor Green; exit 0 }
Step '1. Python 3.12'
function Find-Python {
  $c = @("$env:LOCALAPPDATA\Programs\Python\Python312\python.exe", "$env:ProgramFiles\Python312\python.exe")
  foreach ($p in $c) { if (Test-Path $p) { return (Resolve-Path $p).Path } }
  try { $p = & py -3.12 -c "import sys;print(sys.executable)" 2>$null; if ($p -and (Test-Path $p)) { return $p.Trim() } } catch {}
  return $null
}
$py = Find-Python
if (-not $py) { winget install -e --id Python.Python.3.12 --scope user --accept-package-agreements --accept-source-agreements; Refresh-Path; $py = Find-Python }
if (-not $py) { throw 'Khong tim thay python.exe 3.12 sau khi cai.' }
Write-Host "python: $py"

Step '2. Node 24'
$node = Get-Command node -EA SilentlyContinue
$nodeOk = $false; if ($node) { $nodeOk = ((& node --version) -like 'v24.*') }
if (-not $nodeOk) {
  winget install -e --id OpenJS.NodeJS --version $NodeVersion --accept-package-agreements --accept-source-agreements
  if ($LASTEXITCODE -ne 0) { winget install -e --id OpenJS.NodeJS.LTS --accept-package-agreements --accept-source-agreements }
  Refresh-Path
}
Write-Host ("node: " + (& node --version))
if (-not (Test-Path 'C:\Program Files\nodejs\node.exe')) { Write-Warning 'node.exe khong nam o C:\Program Files\nodejs - phai sua pattern node.exe trong setup\approvals.json.' }

Step "3. OpenClaw $OpenClawVersion"
& npm i -g "openclaw@$OpenClawVersion"
Refresh-Path

Step '4. Thu vien Python'
& $py -m pip install --upgrade pip
& $py -m pip install gspread google-auth requests python-dotenv google-api-python-client google-auth-oauthlib google-auth-httplib2 edge-tts
if (Test-Path "$Root\setup\requirements-python312.txt") { & $py -m pip install -r "$Root\setup\requirements-python312.txt" }

Step '5. video-factory: npm install + .venv_align'
if (Test-Path "$Root\video-factory\package.json") { Push-Location "$Root\video-factory"; & npm install; Pop-Location }
$venv = "$Root\video-factory\.venv_align"
if (-not (Test-Path "$venv\Scripts\python.exe")) { & $py -m venv $venv }
& "$venv\Scripts\python.exe" -m pip install --upgrade pip
& "$venv\Scripts\python.exe" -m pip install -r "$Root\setup\requirements-venv_align.txt"

Step '6. Sua duong dan python.exe trong cau hinh + approvals'
& $py "$Root\setup\fix_python_path.py" $py

Step ("7. OpenClaw home: junction %USERPROFILE%\.openclaw -> $Root\openclaw")
$item = Get-Item $home_oc -Force -EA SilentlyContinue
if ($item -and $item.LinkType -eq 'Junction' -and (($item.Target | Select -First 1) -eq "$Root\openclaw")) { Write-Host 'Junction da co.' }
else {
  if ($item) { $bak = "$home_oc.old-" + (Get-Date -Format yyyyMMdd-HHmmss); Rename-Item $home_oc $bak; Write-Host "Da doi ten .openclaw cu thanh $bak" }
  cmd /c mklink /J "$home_oc" "$Root\openclaw" | Out-Null
  Write-Host "Da tao junction $home_oc -> $Root\openclaw"
}

Step '8. Tao lai junction plugin-skills va plugin zalouser'
$npmRoot = (& npm root -g).Trim()
$oc = "$npmRoot\openclaw"
$links = @{
  "$Root\openclaw\plugin-skills\browser-automation" = "$oc\dist\extensions\browser\skills\browser-automation";
  "$Root\openclaw\plugin-skills\canvas" = "$oc\dist\extensions\canvas\skills\canvas"
}
Get-ChildItem "$Root\openclaw\npm\projects" -Directory -EA SilentlyContinue | % {
  $z = "$($_.FullName)\node_modules\@openclaw\zalouser"
  if (Test-Path $z) { $links["$z\node_modules\openclaw"] = $oc }
}
foreach ($k in $links.Keys) {
  if ((Test-Path $links[$k]) -and -not (Test-Path $k)) { New-Item -ItemType Directory -Force (Split-Path $k) | Out-Null; cmd /c mklink /J "$k" "$($links[$k])" | Out-Null; Write-Host "junction $k" }
}

Step '9. Kiem tra cau hinh'
& openclaw config validate 2>&1 | Out-Host

Step '9b. Kiem tra thong tin bi mat (token/key) - chi canh bao, khong dung script'
& $py "$Root\setup\check_secrets.py" 2>&1 | Out-Host
Write-Host 'Neu con muc CHUA DIEN: dien theo README (muc Dien lai thong tin bi mat) roi chay lai script. Thieu token Telegram thi bot se khong nhan tin.' -ForegroundColor Yellow

Write-Host "`n!!! Truoc khi bat gateway: OpenClaw tren MAY CU phai TAT (2 may cung 1 bot Telegram se gianh tin nhan)." -ForegroundColor Yellow
$ans = Read-Host 'May cu da tat OpenClaw chua? Go YES de cai va bat gateway'
if ($ans -ne 'YES') { Write-Host 'Dung o day. Khi san sang chay lai script, hoac chay tay: openclaw gateway install ; openclaw approvals set --file ' + "$Root\setup\approvals.json"; exit 0 }

Step '10. Cai + bat gateway, ap lai exec approvals'
& openclaw gateway install
Start-Sleep -Seconds 15
& openclaw approvals set --file "$Root\setup\approvals.json"
& openclaw approvals get 2>&1 | Out-Host
Write-Host "`nXong. Kiem tra: openclaw status ; nhan thu 1 tin cho @YOUR_TELEGRAM_BOT." -ForegroundColor Green
