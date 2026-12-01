# install.ps1 - giu ten cu cho tien. Day la Cach A (may CHUA CO OpenClaw), chuyen sang A_cai_moi.ps1.
# May DA CO OpenClaw: dung B_gop_vao_openclaw_co_san.ps1
& (Join-Path $PSScriptRoot 'A_cai_moi.ps1') @args
exit $LASTEXITCODE