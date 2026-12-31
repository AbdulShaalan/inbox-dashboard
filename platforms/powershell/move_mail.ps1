# Moves messages between the Inbox and the clear-out folder. Nothing is ever deleted.
# Reads {"action":"clear"|"undo","folder":"...","items":[{"key","entryId","storeId"}]} from stdin.
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false
$reader = New-Object System.IO.StreamReader([Console]::OpenStandardInput(), [Text.Encoding]::UTF8)
$job = $reader.ReadToEnd() | ConvertFrom-Json

$session = (New-Object -ComObject Outlook.Application).GetNamespace('MAPI')
$folders = @{}

function Get-Folders([string]$StoreId) {
    if (-not $folders.ContainsKey($StoreId)) {
        $store = $session.GetStoreFromID($StoreId)
        $root = $store.GetRootFolder()
        $target = $null
        foreach ($folder in $root.Folders) { if ($folder.Name -eq $job.folder) { $target = $folder } }
        if (-not $target) { $target = $root.Folders.Add($job.folder) }
        $folders[$StoreId] = @{ inbox = $store.GetDefaultFolder(6); cleared = $target }
    }
    return $folders[$StoreId]
}

$moved = @()
$failed = 0
foreach ($entry in $job.items) {
    try {
        $pair = Get-Folders $entry.storeId
        if ($job.action -eq 'undo') { $from = $pair.cleared; $to = $pair.inbox }
        else { $from = $pair.inbox; $to = $pair.cleared }
        $item = $session.GetItemFromID($entry.entryId, $entry.storeId)
        # Skip anything you have already moved or flagged yourself.
        if (-not $session.CompareEntryIDs($item.Parent.EntryID, $from.EntryID) -or
            ($job.action -eq 'clear' -and $item.FlagStatus -eq 2)) { $failed++; continue }
        $new = $item.Move($to)
        $moved += @{ key = $entry.key; entryId = $new.EntryID; storeId = $entry.storeId }
    } catch { $failed++ }
}
@{ ok = $true; moved = @($moved); failed = $failed } | ConvertTo-Json -Depth 4 -Compress
