// Reads mail from every account in Apple Mail and prints JSON. Changes nothing.
function run(argv) {
  const job = JSON.parse(argv[0])
  const mail = Application('Mail')
  const since = new Date(job.since), until = new Date(job.until)
  const messages = []
  let skipped = 0

  if (mail.accounts.length === 0) {
    return JSON.stringify({ ok: false, message: 'no account is set up in Apple Mail yet.' })
  }

  const pad = n => String(n).padStart(2, '0')
  const local = d => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}` +
    `T${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`
  const optional = (read, fallback) => { try { return read() } catch (e) { return fallback } }

  const folders = [
    ['inbox', () => mail.inbox, 'dateReceived'],
    ['junk', () => mail.junkMailbox, 'dateReceived'],
    ['sent', () => mail.sentMailbox, 'dateSent'],
  ]
  for (const [folder, mailbox, dateField] of folders) {
    let found
    try {
      found = mailbox().messages.whose({ _and: [
        { [dateField]: { _greaterThan: since } }, { [dateField]: { _lessThan: until } }] })()
    } catch (e) {
      if (folder === 'inbox') throw e
      continue   // not every account has Junk or Sent
    }
    for (const m of found) {
      try {
        const account = m.mailbox().account()
        const headers = optional(() => String(m.allHeaders()), '')
        const id = m.messageId()
        const record = {
          folder: folder, account: optional(() => account.emailAddresses()[0], account.name()),
          entryId: id, storeId: account.name(), messageId: id,
          subject: m.subject() || '', date: local(m[dateField]()),
        }
        if (folder === 'sent') {
          // Mail has no conversation id, so a reply points at the message it answers.
          const parent = headers.match(/^In-Reply-To:\s*<([^>\s]+)>/im)
          record.conversationId = parent ? parent[1] : ''
        } else {
          Object.assign(record, {
            conversationId: id, sender: m.sender() || '',
            body: optional(() => String(m.content() || ''), '').slice(0, job.bodyChars),
            headers: headers.slice(0, 60000), replied: m.wasRepliedTo(), unread: !m.readStatus(),
            flagged: m.flaggedStatus(), isMeeting: false,
          })
        }
        messages.push(record)
      } catch (e) {
        skipped++   // one unreadable message must not stop the check
      }
    }
  }
  return JSON.stringify({ ok: true, messages: messages, skipped: skipped })
}
