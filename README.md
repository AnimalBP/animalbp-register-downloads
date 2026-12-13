# AnimalBP Register desktop downloads

Open [AnimalBP Register in your browser](https://app.animalbp.com/) or install the desktop app. Both connect to your company workspace.

## Current release: 1.4.10

- [Download the Mac installer for Apple silicon](https://github.com/AnimalBP/animalbp-register-downloads/releases/download/v1.4.10/AnimalBP-Register-1.4.10-mac-arm64.dmg)
- [Get the Windows app from Microsoft Store](https://apps.microsoft.com/detail/9NP93BBMMZ4S)
- [Read the 1.4.10 release notes](https://github.com/AnimalBP/animalbp-register-downloads/releases/tag/v1.4.10)
- [Verify the SHA-256 checksums](https://github.com/AnimalBP/animalbp-register-downloads/releases/download/v1.4.10/SHA256SUMS.txt)
- [View the latest release](https://github.com/AnimalBP/animalbp-register-downloads/releases/latest)

Dates appear as **10-Mar-2027** in the register and Excel exports. You can also type **10/03/2027** using two digits each for the day and month.

Company administrators sign in with an authenticator. In a company workspace, open **Settings** or **User settings** and choose **Devices → My authenticators** to manage up to three authenticators.

## Installation and updates

**Mac with Apple silicon**

[Check the downloaded DMG against the checksum file](SECURITY.md#checking-a-download). Open the DMG and follow the English or Danish guide in `READ ME FIRST.txt` to copy AnimalBP Register to Applications. This build has an ad hoc signature and lacks Apple notarization. Updates are manual. If your Mac restricts installation, contact your IT team.

**Windows**

Use Microsoft Store for installation and updates. The Store package for this release is **1.4.10.0**. Availability depends on Microsoft's rollout. Save your work before installing. If you have an earlier standalone Windows installation, check with your IT team before moving to the Store edition.

Earlier versions use their existing update window during this upgrade. For future updates from 1.4.10, the app shows progress when the Store provides it. Select **Keep working** to hide the download window. When the download finishes, choose **Install now** or **Later**.

To install later, finish any open forms and pending saves. Open **Settings** or **User settings**, then **Updates → Install update**. If Windows doesn't reopen the app, open it from Start.

## Try a one-hour demo

On the sign-in screen, choose **Request a one-hour demo**. Enter an email address you can access and select **Email one-hour demo link**. The demo uses fictional records.

- **In a browser**, open the link in your email.
- **For the desktop app**, copy the link from your email without opening it. In the app, paste it into **One-time demo link** and select **Open demo in this app**. If you have left that screen, choose **Request a one-hour demo → I already have a demo link**.

Each link works once. Request another link if you want to try both.

## Opening inventory documents

1. In your company workspace, choose **Overview → Complete inventory Excel** and select a **History period**.
2. Select **Include original documentation in a ZIP** and then **Prepare download**. The checkbox requires document download permission.
3. Extract the entire ZIP before opening `Inventory.xlsx`. Keep the workbook, `Documents.html` and the `documentation` folder together. The **Documents** sheet and HTML index list the included files.

The demo offers **Complete inventory CSV**.

## Release verification

The Mac installer, Windows package and shared web and demo build use application source `eeb8121a5e2e6772cac13b4bfe80c044d2fe9ca4`. The checksum file covers the Mac disk image and `release-content.json`. The latter identifies the matching web files and download catalog.

## Support and permitted use

[Contact support privately about a security issue](SECURITY.md) or read the [distribution notice](LICENSE.md) for company and demo use.
