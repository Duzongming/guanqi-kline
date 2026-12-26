# 短线道场：电脑没开程序时，交易日也到点自动下载行情（Windows 计划任务，不用管理员）
#   设置：右键「用 PowerShell 运行」，或  powershell -ExecutionPolicy Bypass -File 设置自动下载.ps1
#   取消：powershell -ExecutionPolicy Bypass -File 设置自动下载.ps1 -Remove
# 周一到周五 9:26 下载当天集合竞价，15:03 下载收盘日线，15:37 再核对创业板、科创板盘后，18:40 补龙虎榜。
# 当时电脑关着或睡着，开机后会马上补；程序本身开着时任务直接退出，由程序自己下载。
# 用本机通达信日线时，下载的日线也写回通达信（vipdoc 里的 .day），打开通达信也是最新的；不想写回加 -NoTdx。
param([switch]$Remove, [switch]$NoTdx)
$ErrorActionPreference = 'Stop'
$Name = '短线道场-自动下载'
Unregister-ScheduledTask -TaskName '观棋K线-自动下载' -Confirm:$false -ErrorAction SilentlyContinue      # 改名前建的，换成新的
$Dir = $PSScriptRoot

$Flag = Join-Path $Dir 'data\同步到通达信.txt'
if ($Remove) {
    Remove-Item $Flag -ErrorAction SilentlyContinue
    Unregister-ScheduledTask -TaskName $Name -Confirm:$false -ErrorAction SilentlyContinue
    Write-Host "已取消自动下载"
    return
}

$exe = Join-Path $Dir '短线道场.exe'                      # 窗口版：和 exe 放在一起
if (Test-Path $exe) {
    $act = New-ScheduledTaskAction -Execute $exe -Argument '--job' -WorkingDirectory $Dir
} else {                                                  # 源码版：用 pythonw，不弹黑窗口
    $py = (Get-Command pythonw.exe -ErrorAction SilentlyContinue).Source
    if (-not $py) {
        $p = (Get-Command python.exe -ErrorAction SilentlyContinue).Source
        if ($p) { $py = Join-Path (Split-Path $p) 'pythonw.exe' }
    }
    if (-not $py -or -not (Test-Path $py)) { throw '没有找到 Python（pythonw.exe），请先安装 Python 3.9 以上' }
    $act = New-ScheduledTaskAction -Execute $py -Argument '"main.py" --job' -WorkingDirectory $Dir
}

$days = 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday'
$trig = '09:26', '15:03', '15:37', '18:40' | ForEach-Object { New-ScheduledTaskTrigger -Weekly -DaysOfWeek $days -At $_ }
$set = New-ScheduledTaskSettingsSet -StartWhenAvailable -WakeToRun -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 20) -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName $Name -Action $act -Trigger $trig -Settings $set `
    -Description '短线道场：交易日 9:26 下载集合竞价，15:03、15:37 下载收盘行情，18:40 补龙虎榜' -Force | Out-Null
if ($NoTdx) { Remove-Item $Flag -ErrorAction SilentlyContinue }
else { New-Item -ItemType Directory -Force (Split-Path $Flag) | Out-Null; Set-Content $Flag '有这个文件，下载的日线会写回本机通达信。删掉就不写。' -Encoding UTF8 }
Write-Host "已设置：周一到周五 9:26、15:03、15:37、18:40 自动下载。日志在 data\自动下载日志.txt$(if (-not $NoTdx) { '；日线同时写回本机通达信' })"
