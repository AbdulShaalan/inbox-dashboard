# Shows one Windows notification. Reads {"title","body","open"} as JSON from stdin,
# so text from emails is never part of a command line.
$ErrorActionPreference = 'Stop'
$reader = New-Object System.IO.StreamReader([Console]::OpenStandardInput(), [Text.Encoding]::UTF8)
$note = $reader.ReadToEnd() | ConvertFrom-Json

$null = [Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime]
$null = [Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime]

$xml = New-Object Windows.Data.Xml.Dom.XmlDocument
$xml.LoadXml('<toast activationType="protocol"><visual><binding template="ToastGeneric"><text/><text/></binding></visual></toast>')
$texts = $xml.GetElementsByTagName('text')
$null = $texts.Item(0).AppendChild($xml.CreateTextNode($note.title))
$null = $texts.Item(1).AppendChild($xml.CreateTextNode($note.body))
$xml.DocumentElement.SetAttribute('launch', $note.open)

# install.ps1 registers the name. Until then, notifications appear as PowerShell.
$appId = 'InboxDashboard'
if (-not (Test-Path "HKCU:\Software\Classes\AppUserModelId\$appId")) {
    $appId = '{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\WindowsPowerShell\v1.0\powershell.exe'
}
$toast = New-Object Windows.UI.Notifications.ToastNotification $xml
[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($appId).Show($toast)
Start-Sleep -Milliseconds 500   # let Windows take it before this process ends
