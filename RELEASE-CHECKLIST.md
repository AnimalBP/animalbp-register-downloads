# Public release checklist

Use this checklist for stable AnimalBP Register releases. Keep prereleases,
private build records and customer data out of this repository. A checklist
or a passing test does not grant permission to publish.

## Prepare one release

- [ ] Use the same reviewed application commit for the Mac app, Windows Store
  package, web app and demo. Record the version, commit and build results
  privately. For a stable version `X.Y.Z`, check the Store package is
  `X.Y.Z.0` and can upgrade the previous Store version.
- [ ] Confirm package identity, signing status, production targets, installation
  instructions and upgrade behaviour. Check the Mac disk image and both
  languages of its installation guide. Mac installation is manual and the
  current build is signed ad hoc without Apple notarization.
- [ ] For 1.4.10 and later, prepare exactly four public GitHub attachments.
  Replace `X.Y.Z` with the approved version.

| File | Check |
| --- | --- |
| `AnimalBP-Register-X.Y.Z-mac-arm64.dmg` | Apple silicon disk image from the reviewed build |
| `release-content.json` | Web and demo manifest including the hash of `assets/desktop-downloads.json` |
| `SHA256SUMS.txt` | SHA-256 of the DMG and manifest, sorted by filename |
| `RELEASE-NOTES.md` | Reviewed release notes for this version |

- [ ] Distribute Windows through Microsoft Store. Exclude direct Windows
  installers, blockmaps, ZIP files, Store packages and updater feeds from the
  GitHub release. Any distribution change needs a separate review.
- [ ] Review the [README](README.md), [release notes](RELEASE-NOTES.md),
  [checksums](SHA256SUMS.txt) and [website policy](website-verification-policy.json)
  together. Check the Mac filename, Store product and package version, demo
  steps, support contact and distribution terms. Match both the notes and
  checksum files byte for byte with their release attachments.
- [ ] Run the offline tests on the proposed branch before pushing. Resolve
  discrepancies together to avoid unnecessary CI runs.

```sh
python3 -B -m unittest discover -s scripts -p 'test_verify*.py' -v
```

## Verify the website and demo

- [ ] Compare the web and demo build with the approved manifest. Check the
  delivered configuration, app assets and runtime URLs, including queries.
  The public app catalog determines the expected website catalog bytes.
- [ ] For each release, verify the production website source and deployment
  independently. Set the exact version, catalog hash, deployment ID, source
  commit and deployment URL in the website policy. A matching version label
  alone is insufficient.
- [ ] In protected mode, require the expected initial Access redirect from
  `https://animalbp.com/downloads.json` and matching, directly public catalog
  bytes at **both** the current Pages alias and reviewed deployment URL. A
  stale or redirected Pages copy fails. The verifier stops at the login.
  Check the signed-in homepage and its download chooser separately.
- [ ] Keep the existing checks for reviewed edge scripts, normalized HTML,
  request metadata and analytics integrity. If a vendor script changes,
  review the new bytes independently and test accepted and rejected cases
  before changing a pin. Never learn trusted values from the failed response
  or relax site protections to get a pass.

## Publish and verify each channel

1. Confirm the approved release order and stop conditions for this version.
   Submit the exact Store package for certification on manual hold when
   authorised. Read back the selected package, listing, images, privacy link,
   markets, distribution settings and reviewer instructions. Keep certification,
   publication and delivery to an installed app as separate checks.
2. Verify service compatibility, web sign-in and the hosted demo before
   releasing the matching desktop clients. Test the email demo in a browser
   and the desktop app with separate single-use links. Confirm the fictional
   records, countdown and expiry.
3. Publish only the authorised assets and Store submission. Verify the
   actual Store listing and availability. Update the website chooser when
   its targets work. Check its displayed version and final Mac and Windows
   destinations on desktop and mobile.
4. Read back the latest stable release, its tag, notes and all four attachments
   anonymously. Compare file sizes and hashes with the approved files and the
   documents on `main`. Run the live check from a checkout of the matching
   public branch.

```sh
python3 -B scripts/verify_public_release.py
```

A protected-site pass verifies the public web and demo files, the expected
sign-in boundary and both public catalog copies. It leaves public access to
the custom domain unconfirmed. In direct mode, an expected Access login or
a coherent older catalog can return `PENDING` (exit 2). An older stable web
configuration can also be pending. Treat every nonzero exit as unresolved.
Review any change of website access mode separately.

## Check installed updates and close the release

- [ ] Upgrade a previous Mac installation and confirm the new version and
  retained workspace. Verify the downloaded disk image independently.
- [ ] Update an earlier Store installation. Check the installed version,
  Store signature and retained workspace. For upgrades starting on 1.4.10
  or later, test download progress when provided, deferral, pending saves,
  installation and relaunch. Record a manual start separately.
- [ ] Verify the working downloads before retiring old uploads. Archive each
  distinct file once, verify it by reading it back, and obtain approval before
  removal. Preserve release pages and Git tags. Use a new version for a
  corrective binary.
- [ ] Record verified results and any outstanding checks separately for each
  channel. Confirm the public links and latest release again after cleanup.
