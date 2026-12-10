# 註冊 Windows 工作排程器：每天早上推播「每日英文晨練」LINE 摘要
# （今天新文章的標題翻譯 + 重點單字 + 公開版網頁連結）。
#
# 排在抓文章排程 (EnglishReadingCoach-Fetch，預設 07:00) 之後，預設 07:30，
# 留 30 分鐘給 Gemini 翻譯/解析跑完。想改時間，直接帶 -At 參數：
#   powershell -ExecutionPolicy Bypass -File .\scripts\register_daily_digest_task.ps1 -At "08:00am"

param(
    [string]$At = "07:30am"
)

$ErrorActionPreference = "Stop"

$ProjectDir = Split-Path -Parent $PSScriptRoot
$PythonExe  = (Get-Command python).Source
$ScriptPath = Join-Path $ProjectDir "src\daily_digest.py"
$TaskName   = "EnglishReadingCoach-DailyDigest"

$Action = New-ScheduledTaskAction -Execute $PythonExe -Argument "`"$ScriptPath`"" -WorkingDirectory $ProjectDir

$Trigger = New-ScheduledTaskTrigger -Daily -At $At

$Settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew

Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Trigger -Settings $Settings -Force `
    -Description "每日英文晨練：推播當天新文章的標題翻譯/單字摘要到 LINE"

Write-Host "已註冊工作排程 '$TaskName'，每天 $At 推播一次。"
Write-Host "可用『工作排程器』(Task Scheduler) 圖形介面查看/停用，或執行："
Write-Host "  Unregister-ScheduledTask -TaskName '$TaskName' -Confirm:`$false"
