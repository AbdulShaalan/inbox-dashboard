# Checks what the dashboard needs, starts the widget with Windows and adds a desktop
# shortcut. Changes only your own account. Run it through install.cmd.
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot

function Stop-Install([string]$Message) {
    Write-Host "`nNot installed: $Message" -ForegroundColor Yellow
    exit 1
}

$user = New-Object Security.Principal.WindowsPrincipal ([Security.Principal.WindowsIdentity]::GetCurrent())
if ($user.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    Stop-Install 'run this normally, not as administrator. Otherwise it cannot reach Outlook.'
}

# Python 3.9 or later with its window toolkit, wherever it is installed.
$python = $null
$probe = "import sys, tkinter; print(sys.executable if sys.version_info >= (3, 9) else '')"
foreach ($candidate in @(@('py', '-3'), @('python'), @('python3'))) {
    if (-not (Get-Command $candidate[0] -ErrorAction SilentlyContinue)) { continue }
    $options = @($candidate | Select-Object -Skip 1) + @('-c', $probe)
    try { $found = & $candidate[0] @options 2>$null | Select-Object -Last 1 } catch { continue }
    if ($found) {
        $windowed = Join-Path (Split-Path $found) 'pythonw.exe'
        if (Test-Path $windowed) { $python = $windowed; break }
    }
}
if (-not $python) { Stop-Install 'Python 3.9 or later is needed. Get it from https://www.python.org/downloads/' }

if (-not (Test-Path 'Registry::HKEY_CLASSES_ROOT\Outlook.Application')) {
    Stop-Install 'classic Outlook for Windows is needed. The new Outlook app will not work.'
}

$claude = Join-Path $HOME '.local\bin\claude.exe'
if (-not (Test-Path $claude)) {
    $command = Get-Command claude.exe -ErrorAction SilentlyContinue
    if (-not $command) { Stop-Install 'Claude Code (the native version) is needed. See https://code.claude.com/docs/en/setup' }
    $claude = $command.Source
}
try { $signedIn = (& $claude auth status 2>$null | Out-String | ConvertFrom-Json).loggedIn } catch { $signedIn = $false }
if (-not $signedIn) { Stop-Install 'sign in to Claude Code first: open a terminal, run "claude" and follow the steps.' }

Get-ChildItem $root -Recurse -Include *.ps1, *.py, *.pyw, *.cmd | Unblock-File
if (-not (Test-Path "$root\config.json")) { Copy-Item "$root\config.example.json" "$root\config.json" }
$null = New-Item -ItemType Directory -Force "$root\data"

# The name shown on notifications.
$key = 'HKCU:\Software\Classes\AppUserModelId\InboxDashboard'
if (-not (Test-Path $key)) { $null = New-Item $key -Force }
Set-ItemProperty $key DisplayName 'Inbox dashboard'

# Older versions used a shortcut in the Startup folder.
$old = Join-Path ([Environment]::GetFolderPath('Startup')) 'Inbox dashboard widget.lnk'
if (Test-Path $old) { Remove-Item $old -Confirm:$false }

# A sign-in task starts at once. Entries in the Run key wait for every other startup
# program, which can take minutes, so that is used only if the task is refused.
$run = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run'
$account = "$env:USERDOMAIN\$env:USERNAME"
$task = @{
    TaskName  = 'Inbox dashboard'
    Action    = New-ScheduledTaskAction -Execute $python -Argument "`"$root\widget.pyw`"" -WorkingDirectory $root
    Trigger   = New-ScheduledTaskTrigger -AtLogOn -User $account
    Principal = New-ScheduledTaskPrincipal -UserId $account -LogonType Interactive -RunLevel Limited
    # No time limit, on battery too, and at normal instead of background priority.
    Settings  = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
        -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew -Priority 5
}
try {
    $null = Register-ScheduledTask @task -Force
    $usesTask = $true
    Remove-ItemProperty $run InboxDashboard -ErrorAction SilentlyContinue
} catch {
    $usesTask = $false
    Set-ItemProperty $run InboxDashboard "`"$python`" `"$root\widget.pyw`""
}

# A web shortcut, because ordinary ones cannot hold every folder name.
$desktop = [Environment]::GetFolderPath('Desktop')
$old = Join-Path $desktop 'Inbox dashboard.lnk'
if (Test-Path $old) { Remove-Item $old -Confirm:$false }
$link = ([Uri]"$root\data\dashboard.html").AbsoluteUri
[IO.File]::WriteAllText((Join-Path $desktop 'Inbox dashboard.url'),
    "[InternetShortcut]`r`nURL=$link`r`nIconFile=$env:SystemRoot\System32\imageres.dll`r`nIconIndex=15`r`n")

# Handy when other windows cover the widget. Skipped if the folder's name does not allow it.
try {
    $shortcut = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $desktop 'Clear out promotions.lnk'))
    $shortcut.TargetPath = $python
    $shortcut.Arguments = "`"$root\review.pyw`""
    $shortcut.WorkingDirectory = $root
    $shortcut.IconLocation = "$env:SystemRoot\System32\imageres.dll,50"
    $shortcut.Save()
} catch { Write-Host 'No "Clear out promotions" shortcut was added. Use the link on the widget instead.' }

if ($usesTask) { Start-ScheduledTask 'Inbox dashboard' }
else { Start-Process $python -ArgumentList "`"$root\widget.pyw`"" -WorkingDirectory $root }
Write-Host "`nInstalled. The widget is on your desktop and will start with Windows."
