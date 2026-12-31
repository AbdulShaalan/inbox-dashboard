// Moves messages between the Inbox and the clear-out mailbox. Nothing is ever deleted.
function run(argv) {
  const job = JSON.parse(argv[0])
  const mail = Application('Mail')
  const moved = []
  let failed = 0

  function clearedBox(account) {
    if (!account.mailboxes.byName(job.folder).exists()) {
      account.mailboxes.push(mail.Mailbox({ name: job.folder }))
    }
    return account.mailboxes.byName(job.folder)
  }
  function inboxOf(account) {
    const name = account.name()
    return mail.inbox.mailboxes().find(box => box.account().name() === name)
  }

  for (const entry of job.items) {
    try {
      const account = mail.accounts.byName(entry.storeId)
      const from = job.action === 'undo' ? clearedBox(account) : inboxOf(account)
      const to = job.action === 'undo' ? inboxOf(account) : clearedBox(account)
      const message = from.messages.whose({ messageId: entry.entryId })()[0]
      // Skip anything you have already moved or flagged yourself.
      if (!message || !to || (job.action === 'clear' && message.flaggedStatus())) { failed++; continue }
      mail.move(message, { to: to })
      moved.push({ key: entry.key, entryId: entry.entryId, storeId: entry.storeId })
    } catch (e) {
      failed++
    }
  }
  return JSON.stringify({ ok: true, moved: moved, failed: failed })
}
