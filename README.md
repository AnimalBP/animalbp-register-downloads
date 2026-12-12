# AnimalBP Register desktop downloads

Open [AnimalBP Register in your browser](https://app.animalbp.com/) or install the desktop app. Both connect to your company workspace.

## Current release: 1.4.10

- [Download the Mac installer for Apple silicon](https://github.com/AnimalBP/animalbp-register-downloads/releases/download/v1.4.10/AnimalBP-Register-1.4.10-mac-arm64.dmg)
- [Get the Windows app from Microsoft Store](https://apps.microsoft.com/detail/9NP93BBMMZ4S)
- [Read the 1.4.10 release notes](https://github.com/AnimalBP/animalbp-register-downloads/releases/tag/v1.4.10)
- [Verify the SHA-256 checksums](https://github.com/AnimalBP/animalbp-register-downloads/releases/download/v1.4.10/SHA256SUMS.txt)
- [View the latest release](https://github.com/AnimalBP/animalbp-register-downloads/releases/latest)

Dates now appear as **10-Mar-2027** in the register and Excel exports. You can still type dates as day/month/year. Company administrators sign in with an authenticator. Each user can manage up to three authenticators under **Devices → My authenticators**.

## Installation and updates

**Mac with Apple silicon**

Verify the downloaded DMG against the checksum file. Open the DMG and follow the English or Danish guide in `READ ME FIRST.txt` to copy AnimalBP Register to Applications. This build has an ad hoc signature and lacks Apple notarization. Updates are manual. If your Mac restricts installation, contact your IT team.

**Windows**

Use Microsoft Store for installation and updates. The Store package for this release is **1.4.10.0**. Availability depends on Microsoft's rollout. Save your work before installing. If you have an earlier standalone Windows installation, check with your IT team before moving to the Store edition.

Earlier versions use their existing update window during this upgrade. From 1.4.10 onward, the app shows progress when the Store provides it. Choose **Install now** or **Later** after the download finishes. If Windows doesn't reopen the app, open it from Start.

## Try a one-hour demo

Choose **Request a one-hour demo** and enter an email address you can access. Open the link in your browser, or copy it without opening it and paste it into **One-time demo link** in the desktop app. Each link works once. Request a separate link to try the other option. The demo uses fictional records.

## Opening inventory documents

For an export with attachments, select **Include original documentation in a ZIP**. Extract the ZIP before opening `Inventory.xlsx`. Keep the workbook beside its `documentation` folder so the links work. The Documents sheet and HTML index also list the included files.

## Release verification

The Mac installer, Windows package and shared web and demo build use application source `eeb8121a5e2e6772cac13b4bfe80c044d2fe9ca4`. The checksum file covers the Mac disk image and `release-content.json`. The latter identifies the matching web files and download catalog.
