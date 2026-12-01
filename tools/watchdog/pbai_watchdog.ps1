# PhongBanAI Gateway Watchdog (24/10/2026)
# - Moi 5 phut (Task Scheduler "PhongBanAI Gateway Watchdog", lech pha voi "OpenClaw Gateway Watchdog" cu).
# - Kiem tra cong 18789 (Listen + TCP connect). Down 2 lan lien tiep -> Start-ScheduledTask 'OpenClaw Gateway' (KHONG kill)
#   neu PBAI_TG_CHAT_ID duoc dat thi bao qua bot Telegram (token doc tu openclaw.json luc chay, khong in ra).
# - Phoi hop voi watchdog cu: neu watchdog cu vua ghi log (<4 phut) hoac dang co tien trinh gateway moi khoi dong (<3 phut) -> hoan, khong khoi dong trung.
# - Watchdog cu tu restart (dong "restart result" moi trong log cua no) -> bao Anh 1 tin (toi da 1 tin/30 phut).
# - -CheckOnly: chi kiem tra + ghi log, khong khoi dong, khong nhan tin, khong doi trang thai.
param([switch]$CheckOnly)
$ErrorActionPreference = 'Stop'
$Port = 18789
$ChatId = $env:PBAI_TG_CHAT_ID
$StateDir = 'C:\PhongBanAI\state'
$Log = Join-Path $StateDir 'watchdog.log'
$StateFile = Join-Path $StateDir 'watchdog_state.json'
$OldLog = Join-Path $env:USERPROFILE '.openclaw\tools\watchdog-gateway.log'
$Cfg = Join-Path $env:USERPROFILE '.openclaw\openclaw.json'
New-Item -ItemType Directory -Force $StateDir | Out-Null

function Write-Log([string]$m) {
  $line = (Get-Date -Format 'yyyy-MM-dd HH:mm:ss') + ($(if ($CheckOnly) { ' [check-only] ' } else { ' ' })) + $m
  Add-Content -Path $Log -Value $line -Encoding UTF8
  Write-Output $line
}

function Test-Gateway {
  # 02/11/2026: chi dung TCP connect. Tren may nay gateway phuc vu duoc cong 18789 nhung
  # Get-NetTCPConnection -State Listen khong liet ke -> truoc day bao DOWN gia lien tuc.
  $connect = $false
  try {
    $c = New-Object Net.Sockets.TcpClient
    $iar = $c.BeginConnect('127.0.0.1', $Port, $null, $null)
    if ($iar.AsyncWaitHandle.WaitOne(3000) -and $c.Connected) { $connect = $true }
    $c.Close()
  } catch { $connect = $false }
  return $connect
}

function Get-State {
  if (Test-Path $StateFile) { try { return (Get-Content $StateFile -Raw -Encoding UTF8 | ConvertFrom-Json) } catch {} }
  return [pscustomobject]@{ consecutiveDown = 0; oldLogLines = -1; lastOldNotify = '' }
}
function Save-State($s) { if (-not $CheckOnly) { $s | ConvertTo-Json | Set-Content -Path $StateFile -Encoding UTF8 } }

function Send-Anh([string]$text) {
  if ($CheckOnly) { Write-Log ("(khong gui) tin se gui: " + $text); return }
  try {
    $tok = ((Get-Content $Cfg -Raw -Encoding UTF8 | ConvertFrom-Json).channels.telegram.accounts.'etl-ceo-bot'.botToken)
    if (-not ($tok -is [string]) -or $tok -notmatch '^\d+:') { Write-Log 'notify FAIL: khong doc duoc token etl-ceo-bot'; return }
    $body = [Text.Encoding]::UTF8.GetBytes((@{ chat_id = $ChatId; text = $text } | ConvertTo-Json -Compress))
    $r = Invoke-RestMethod -Method Post -Uri ('https://api.telegram.org/bot' + $tok + '/sendMessage') -ContentType 'application/json; charset=utf-8' -Body $body -TimeoutSec 20
    Write-Log ('notify ok=' + $r.ok)
  } catch {
    $msg = ($_.Exception.Message -replace '\d{6,}:[A-Za-z0-9_-]{20,}', '<token>')
    Write-Log ('notify FAIL: ' + $msg)
  } finally { $tok = $null }
}

# Khong chay chong len nhau
$mutex = New-Object Threading.Mutex($false, 'Local\PhongBanAI-Gateway-Watchdog')
if (-not $mutex.WaitOne(0)) { Write-Log 'lan chay truoc chua xong -> bo qua'; exit 0 }
try {
  $s = Get-State
  $up = Test-Gateway

  # Theo doi watchdog cu (OpenClaw Gateway Watchdog)
  $oldLines = @(); if (Test-Path $OldLog) { $oldLines = @(Get-Content $OldLog -Encoding UTF8) }
  $oldRecent = (Test-Path $OldLog) -and (((Get-Date) - (Get-Item $OldLog).LastWriteTime).TotalMinutes -lt 4)
  if ($s.oldLogLines -ge 0 -and $oldLines.Count -gt $s.oldLogLines) {
    $new = $oldLines[$s.oldLogLines..($oldLines.Count - 1)] | Where-Object { $_ -match 'restart result' }
    if ($new) {
      $last = @($new)[-1]
      Write-Log ('watchdog cu da restart gateway: ' + $last)
      $okNotify = (-not $s.lastOldNotify) -or (((Get-Date) - [datetime]$s.lastOldNotify).TotalMinutes -ge 30)
      if ($okNotify) {
        $res = if ($last -match 'ok=True') { 'đã chạy lại' } else { 'CHƯA lên lại' }
        Send-Anh ("Gateway OpenClaw (máy DESKTOP-16B0BSJ) vừa sập, watchdog cũ đã khởi động lại: " + $res + ". " + ($(if ($up) { 'Hiện gateway đang chạy.' } else { 'Hiện gateway vẫn chưa chạy, em theo dõi tiếp.' })))
        if (-not $CheckOnly) { $s.lastOldNotify = (Get-Date).ToString('o') }
      }
    }
  }
  $s.oldLogLines = $oldLines.Count

  if ($up) {
    if ($s.consecutiveDown -gt 0) { Write-Log ("gateway UP lai (truoc do down " + $s.consecutiveDown + " lan)") } else { Write-Log 'gateway UP' }
    $s.consecutiveDown = 0
    Save-State $s; exit 0
  }

  $n = [int]$s.consecutiveDown + 1
  Write-Log ("gateway DOWN (lan lien tiep thu " + $n + ")")
  if ($n -lt 2) { $s.consecutiveDown = $n; Save-State $s; exit 0 }

  # Phoi hop: watchdog cu vua xu ly, hoac gateway dang khoi dong
  $starting = @(Get-CimInstance Win32_Process -Filter "Name='node.exe'" -ErrorAction SilentlyContinue | Where-Object {
      $_.CommandLine -match 'openclaw' -and $_.CommandLine -match '\bgateway\b' -and ((Get-Date) - $_.CreationDate).TotalMinutes -lt 3 })
  if ($oldRecent -or $starting.Count -gt 0) {
    Write-Log ("hoan khoi dong: watchdog cu vua chay=" + $oldRecent + ", gateway dang khoi dong=" + ($starting.Count -gt 0))
    $s.consecutiveDown = $n; Save-State $s; exit 0
  }

  if ($CheckOnly) { Write-Log 'se Start-ScheduledTask "OpenClaw Gateway" + bao Anh (check-only: khong lam)'; exit 0 }

  Write-Log 'Start-ScheduledTask "OpenClaw Gateway"'
  try { Start-ScheduledTask -TaskName 'OpenClaw Gateway' } catch { Write-Log ('start FAIL: ' + $_.Exception.Message) }
  $ok = $false
  for ($i = 0; $i -lt 18; $i++) { Start-Sleep -Seconds 5; if (Test-Gateway) { $ok = $true; break } }
  Write-Log ("ket qua khoi dong ok=" + $ok)
  if ($ok) { Send-Anh 'Gateway OpenClaw (máy DESKTOP-16B0BSJ) bị tắt, em đã khởi động lại, hiện chạy bình thường.' }
  else { Send-Anh 'Gateway OpenClaw (máy DESKTOP-16B0BSJ) bị tắt, em khởi động lại CHƯA được. Anh kiểm tra máy giúp em.' }
  $s.consecutiveDown = 0
  Save-State $s
} finally { $mutex.ReleaseMutex(); $mutex.Dispose() }
