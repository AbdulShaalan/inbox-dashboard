# Reads mail from every account in classic Outlook and prints JSON to stdout.
# Read only: this script never sends, saves, moves, deletes or marks anything.
param(
    [Parameter(Mandatory)][datetime]$Since,
    [datetime]$Until = (Get-Date).AddDays(1),
    [int]$BodyChars = 6000,
    [int]$SyncWaitSeconds = 60
)

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false

$CLASS_MAIL = 43
$CLASS_MEETING_REQUEST = 53
$MAPI = 'http://schemas.microsoft.com/mapi/proptag/'
$PROP_SENDER_SMTP = $MAPI + '0x5D01001F'
$PROP_MESSAGE_ID = $MAPI + '0x1035001F'
$PROP_HEADERS = $MAPI + '0x007D001F'
$PROP_LAST_VERB = $MAPI + '0x10810003'   # 102 = replied, 103 = replied to all
$FOLDERS = @(
    @{ id = 6; name = 'inbox'; date = 'ReceivedTime' },
    @{ id = 23; name = 'junk'; date = 'ReceivedTime' },
    @{ id = 5; name = 'sent'; date = 'SentOn' })

function Stop-WithError([string]$Message) {
    @{ ok = $false; message = $Message } | ConvertTo-Json -Compress
    exit 1
}

function Get-MapiProperty($Item, [string]$Name) {
    # Outlook throws when a message simply does not have the property.
    try { return $Item.PropertyAccessor.GetProperty($Name) } catch { return $null }
}

function Limit-Text([string]$Text, [int]$Length) {
    if ($Text.Length -gt $Length) { return $Text.Substring(0, $Length) }
    return $Text
}

# Without a profile, starting Outlook would open a setup window and hang.
$profileKey = 'HKCU:\Software\Microsoft\Office\16.0\Outlook\Profiles'
if (-not (Test-Path $profileKey) -or @(Get-ChildItem $profileKey).Count -eq 0) {
    Stop-WithError 'classic Outlook has no account set up yet. The new Outlook app will not work.'
}

$alreadyRunning = [bool](Get-Process OUTLOOK -ErrorAction SilentlyContinue)
try {
    $session = (New-Object -ComObject Outlook.Application).GetNamespace('MAPI')
    $session.Logon('', '', $false, $false)   # the default profile, without asking which
    $null = $session.GetDefaultFolder(6)
} catch {
    Stop-WithError $_.Exception.Message
}
if ($session.Offline) { Stop-WithError 'working offline, so new mail cannot be read.' }

# A freshly started Outlook needs time to download new mail.
if (-not $alreadyRunning) { Start-Sleep -Seconds $SyncWaitSeconds }

$messages = New-Object System.Collections.ArrayList
$accounts = 0
$skipped = 0

foreach ($account in $session.Accounts) {
    $store = $account.DeliveryStore
    if (-not $store) { continue }
    $accounts++

    foreach ($folder in $FOLDERS) {
        try {
            $items = $store.GetDefaultFolder($folder.id).Items
            # Outlook expects dates in the Windows regional short format.
            $found = $items.Restrict("[$($folder.date)] >= '" + $Since.ToString('g') +
                "' AND [$($folder.date)] < '" + $Until.ToString('g') + "'")
        } catch {
            if ($folder.name -eq 'inbox') { Stop-WithError "could not open an inbox. $($_.Exception.Message)" }
            continue   # not every account has Junk or Sent
        }

        foreach ($item in $found) {
            try {
                if ($item.Class -ne $CLASS_MAIL -and $item.Class -ne $CLASS_MEETING_REQUEST) { continue }
                $record = @{
                    folder         = $folder.name
                    account        = $account.SmtpAddress
                    entryId        = $item.EntryID
                    storeId        = $store.StoreID
                    messageId      = Get-MapiProperty $item $PROP_MESSAGE_ID
                    conversationId = $item.ConversationID
                    subject        = [string]$item.Subject
                    date           = $item.($folder.date).ToString('s')
                }
                if ($folder.name -ne 'sent') {
                    $verb = Get-MapiProperty $item $PROP_LAST_VERB
                    $smtp = Get-MapiProperty $item $PROP_SENDER_SMTP
                    $record.fromName = [string]$item.SenderName
                    $record.fromAddress = if ($smtp) { $smtp } else { [string]$item.SenderEmailAddress }
                    $record.body = Limit-Text ([string]$item.Body) $BodyChars
                    $record.headers = Limit-Text ([string](Get-MapiProperty $item $PROP_HEADERS)) 60000
                    $record.replied = ($verb -eq 102 -or $verb -eq 103)
                    $record.unread = [bool]$item.UnRead
                    $record.flagged = ($item.FlagStatus -eq 2)
                    $record.isMeeting = ($item.Class -eq $CLASS_MEETING_REQUEST)
                }
                [void]$messages.Add($record)
            } catch {
                $skipped++   # one unreadable message must not stop the check
            }
        }
    }
}

if ($accounts -eq 0) { Stop-WithError 'opened, but no mail account was found.' }
@{ ok = $true; messages = @($messages); skipped = $skipped } | ConvertTo-Json -Depth 5 -Compress
