# Removes what install.ps1 added and closes the widget. Keeps this folder and its results.
$ErrorActionPreference = 'Stop'
Get-CimInstance Win32_Process -Filter "Name = 'pythonw.exe'" |
    Where-Object { $_.CommandLine -and $_.CommandLine.Contains("$PSScriptRoot\widget.pyw") } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Confirm:$false }
$desktop = [Environment]::GetFolderPath('Desktop')
foreach ($path in @(
        (Join-Path ([Environment]::GetFolderPath('Startup')) 'Inbox dashboard widget.lnk'),
        (Join-Path $desktop 'Inbox dashboard.lnk'),
        (Join-Path $desktop 'Inbox dashboard.url'),
        (Join-Path $desktop 'Clear out promotions.lnk'),
        'HKCU:\Software\Classes\AppUserModelId\InboxDashboard')) {
    if (Test-Path $path) { Remove-Item $path -Recurse -Confirm:$false }
}
if (Get-ScheduledTask -TaskName 'Inbox dashboard' -ErrorAction SilentlyContinue) {
    Unregister-ScheduledTask -TaskName 'Inbox dashboard' -Confirm:$false
}
Remove-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run' InboxDashboard -ErrorAction SilentlyContinue
Write-Host 'Removed. Your saved results are still in the data folder.'
exit 0
