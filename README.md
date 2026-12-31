# Inbox dashboard

A desktop widget that reads your email, has Claude sort it, and shows what matters:

- **Needs attention:** people waiting for your reply, urgent mail, and coming deadlines
- **Job applications:** each company and role, with its status (applied, assessment, interview, offer, rejected, no response)
- **Notifications:** new job and professor mail when you start your computer, urgent mail, and deadlines within 24 hours
- **Dashboard:** a full page with everything, including what was sorted as unimportant
- **Clear-out:** moves promotions out of your inbox once a day, and unsubscribes from senders you pick

It checks at 8:00 and 18:00, and at startup if the last check was over an hour ago.

| | Windows | Mac |
|---|---|---|
| Mail app | Classic Outlook | Apple Mail |
| State | In use | **Experimental.** Never tried with a real mailbox yet |

It does not run on iPhone or iPad.

## Before you start

You need:

1. **Claude Code**, signed in. [Set it up](https://code.claude.com/docs/en/setup) with the native installer, then run `claude` once and sign in. Checks count toward your Claude usage, and the first one is the largest.
2. **[Python](https://www.python.org/downloads/) 3.9 or later**, from python.org.
3. **Your accounts in the mail app:**
   - **Windows:** Outlook (classic). The new Outlook app will not work. For a work or school account, set *Mail to keep offline* to 6 months or more.
   - **Mac:** Apple Mail, with your accounts added in System Settings → Internet Accounts.

## Install

Download the project (**Code → Download ZIP**) and unzip it somewhere permanent. Avoid folders that sync to the cloud, such as OneDrive or iCloud Drive, because your results are saved inside it.

- **Windows:** double-click `install.cmd`.
- **Mac:** open Terminal, type `bash `, drag `install.command` into the window and press Return. When macOS asks whether Python may control Mail, choose OK.

To remove it, run `uninstall.cmd` or `uninstall.command`, then delete the folder.

## Use

- Double-click a row to open the email. Right-click for *Mark done*, *Check now*, *Open dashboard*, *Clear out promotions…* and *Quit*.
- Checks and notifications stop while the widget is closed.
- Settings are in `config.json`. Add professors by address, or by name if they write from a school address. Restart the widget after changing it.

### Clearing out promotions

Click *Clear out promotions* at the bottom of the widget, or use the desktop shortcut on Windows. Nothing moves until you choose senders and save. After that:

- Promotions move once a day to a folder called "Cleared by Inbox dashboard". **Nothing is deleted**, and *Put back last clear-out* reverses the latest one.
- Promotions from new senders move too, unless you untick them. Newsletters stay unless you tick them.
- Mail from people, schools, banks and employers, and anything flagged, answered or marked important, is left alone.
- Unsubscribing uses the standard one-click request that many senders support. It is sent only for senders you tick, and cannot be undone here.

## Privacy

- The sender, subject and up to 2,000 characters of each new email are **sent to Anthropic** through your own Claude account. Links and quoted replies are removed first. If your account belongs to a school or employer, their rules for it apply.
- Results are saved unencrypted in the `data` folder: names, subjects, summaries and unsubscribe links. Your settings are in `config.json`. Git ignores both. Do not share them.
- Claude is given no tools and no access to your mailbox. It only returns labels. The scripts do the moving, and never send or delete mail.

## Know its limits

- It can be wrong. Check the *Sorted as not important* list on the dashboard now and then, especially at first.
- An email can lie about who sent it. The dashboard shows full addresses, and an offer from a sender not seen before for that application is marked *Check sender*.
- Mail in Junk is shown only if it matches an application you already have.
- Job and receipt words in `config.json` are English. Add your own language if you need to.

## Develop

```
python -m unittest discover -s tests -t .     all tests, with made-up mail
python tests/demo.py                          the widget with made-up mail
python -m tests.try_claude                    sorts made-up mail with the real Claude
```

Shared code is in the main folder. Everything that differs between Windows and Mac is in `platforms/`.

## License

[MIT](LICENSE)
