# Reporting a security issue

Email [support@animalbp.com](mailto:support@animalbp.com) privately. Include
the app version, operating system or browser, what happened and brief steps
to reproduce it with fictional records.

Keep customer records, attachments, passwords, one-time links, authenticator
codes and QR codes, device tokens, private keys and database files out of
reports. Do not post security details in a public issue or pull request.

## Checking a download

**Mac with Apple silicon.** Download the DMG and `SHA256SUMS.txt` from the
[same AnimalBP release](https://github.com/AnimalBP/animalbp-register-downloads/releases/latest).
In Terminal, type `shasum -a 256` followed by a space, drag the downloaded DMG
into the window and press Return. Compare the 64-character digest at the
start of the output with the digest beside that DMG in `SHA256SUMS.txt`.
If they differ, leave the file unopened and contact support.

A matching checksum shows that the file matches the published digest. A
checksum from the same download site cannot establish publisher identity on
its own. The Mac app is signed ad hoc and has no Apple notarization. Updates
require manual installation. Follow your organisation’s installation policy.

**Windows.** Install and update through the
[Microsoft Store](https://apps.microsoft.com/detail/9NP93BBMMZ4S).
The Store handles package verification. The GitHub checksums cover the Mac
disk image and the web release manifest. If you have an older standalone
Windows installation, consult your IT team before moving to the Store edition.
