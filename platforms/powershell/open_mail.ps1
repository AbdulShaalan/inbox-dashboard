# Opens one message in classic Outlook.
param([Parameter(Mandatory)][string]$EntryId, [Parameter(Mandatory)][string]$StoreId)
$ErrorActionPreference = 'Stop'
try {
    $outlook = New-Object -ComObject Outlook.Application
    $item = $outlook.GetNamespace('MAPI').GetItemFromID($EntryId, $StoreId)
    $item.Display()
    $item.GetInspector.Activate()
} catch {
    exit 1
}
