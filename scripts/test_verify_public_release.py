"""Offline fixtures exercise publication failures seen in real releases."""

import copy
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from verify_public_release import (
    ReleaseError, checksum_entries, expected_assets, fetch, main, validate_documents, validate_release,
)
from verify_protected_website import validate_policy
from verify_web_demo import ANALYTICS_URL, WEBSITE_CATALOG, WebsiteAccessPending


class PublicReleaseTests(unittest.TestCase):
    def test_index_readback_accepts_only_headers_from_the_exact_successful_response(self):
        from email.message import Message
        from unittest.mock import Mock
        from verify_protected_website import NoRedirect
        from verify_public_release import read_url
        from verify_web_demo import WEB, DEMO

        class Response(io.BytesIO):
            def __init__(self, final=WEB, code=200, duplicate=False):
                super().__init__(b"index")
                self.final, self.status = final, code
                self.headers = Message()
                self.headers["CF-Ray"] = "0123456789abcdef-CPH"
                self.headers["Date"] = "Tue, 14 Nov 2023 22:13:20 GMT"
                if duplicate:
                    self.headers["CF-Ray"] = "fedcba9876543210-CPH"

            def geturl(self):
                return self.final

        for url in (WEB, DEMO):
            transport = Mock(return_value=Response(final=url))
            with patch("verify_public_release.build_opener", return_value=Mock(open=transport)) as opener:
                body, headers = read_url(url, index=True)
                self.assertIsInstance(opener.call_args.args[0], NoRedirect)
                self.assertEqual(body, b"index")
                self.assertEqual(headers["cf-ray"], "0123456789abcdef-CPH")
                self.assertEqual(transport.call_args.args[0].get_header("Cache-control"), "no-cache")
        for reply in (Response(final=DEMO), Response(code=304), Response(duplicate=True)):
            with patch("verify_public_release.build_opener", return_value=Mock(open=Mock(return_value=reply))), self.assertRaises(ReleaseError):
                read_url(WEB, index=True)
        with patch("verify_public_release.build_opener") as transport, self.assertRaises(ReleaseError):
            read_url("https://external.invalid/", index=True)
        transport.assert_not_called()

    def test_pinned_analytics_fetch_refuses_any_redirect_target_change(self):
        class Response(io.BytesIO):
            def __init__(self, final):
                super().__init__(b"synthetic bytes")
                self.final = final
            def geturl(self):
                return self.final
        for target in [ANALYTICS_URL.replace("static.cloudflareinsights.com", "foreign.invalid"),
                       ANALYTICS_URL + "?changed=1", ANALYTICS_URL + "/changed"]:
            with self.subTest(target=target):
                with patch("verify_public_release.urlopen", return_value=Response(target)):
                    with self.assertRaisesRegex(ReleaseError, "must not redirect"):
                        fetch(ANALYTICS_URL)
        with patch("verify_public_release.urlopen", return_value=Response(ANALYTICS_URL)):
            self.assertEqual(fetch(ANALYTICS_URL), b"synthetic bytes")

    def test_only_exact_known_catalog_access_redirect_is_reported_as_pending(self):
        class Response(io.BytesIO):
            def __init__(self, final):
                super().__init__(b"<html>login</html>")
                self.final = final
            def geturl(self):
                return self.final
        access = "https://animalbp.cloudflareaccess.com/cdn-cgi/access/login/animalbp.com?synthetic=not-retained"
        with patch("verify_public_release.urlopen", return_value=Response(access)):
            with self.assertRaises(WebsiteAccessPending) as caught:
                fetch(WEBSITE_CATALOG)
        self.assertNotIn("synthetic", str(caught.exception))
        for original, final in [
            ("https://app.animalbp.com/", access),
            (WEBSITE_CATALOG, access.replace("animalbp.cloudflareaccess.com", "foreign.invalid")),
            (WEBSITE_CATALOG, access.replace("/login/animalbp.com", "/unknown")),
        ]:
            with self.subTest(original=original, final=final):
                with patch("verify_public_release.urlopen", return_value=Response(final)):
                    self.assertEqual(fetch(original), b"<html>login</html>")

    def setUp(self):
        self.repo = "AnimalBP/animalbp-register-downloads"
        base = f"https://github.com/{self.repo}/releases"
        self.updater = ("version: 1.4.4\nfiles:\n"
                        "  - url: AnimalBP-Register-1.4.4-win-x64.exe\n"
                        "path: AnimalBP-Register-1.4.4-win-x64.exe\n").encode()
        self.contents = {name: name.encode() for name in expected_assets("1.4.4")}
        self.contents["latest.yml"] = self.updater
        self.checksums = "".join(f"{hashlib.sha256(data).hexdigest()}  {name}\n"
                                 for name, data in sorted(self.contents.items())).encode()
        self.release = {"tag_name": "v1.4.4", "draft": False, "prerelease": False,
                        "assets": [{"name": name, "digest": f"sha256:{hashlib.sha256(data).hexdigest()}"}
                                   for name, data in {**self.contents, "SHA256SUMS.txt": self.checksums}.items()]}
        links = f"{base}/latest\n{base}/tag/v1.4.4\n"
        self.documents = {
            "README.md": ("## Current release: 1.4.4\n" + links +
                          f"{base}/download/v1.4.4/AnimalBP-Register-1.4.4-mac-arm64.dmg\n" +
                          f"{base}/download/v1.4.4/SHA256SUMS.txt\n").encode(),
            "RELEASE-NOTES.md": ("# AnimalBP Register 1.4.4\n" + links).encode(),
            "SHA256SUMS.txt": self.checksums,
        }
        self.release["assets"].append({
            "name": "RELEASE-NOTES.md",
            "digest": "sha256:" + hashlib.sha256(self.documents["RELEASE-NOTES.md"]).hexdigest(),
        })

    def validate(self):
        return validate_release(self.repo, self.release, self.documents, self.checksums, self.updater)

    def test_complete_matching_release_passes(self):
        self.assertEqual(self.validate(), "1.4.4")

    def test_cli_rejects_a_dangling_policy_link_instead_of_silently_selecting_direct_mode(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name, body in self.documents.items(): (root / name).write_bytes(body)
            (root / "website-verification-policy.json").symlink_to(root / "missing-policy.json")
            with patch("sys.argv", ["verify", "--repo", self.repo, "--root", str(root)]), \
                 patch("verify_public_release.fetch", side_effect=[json.dumps(self.release).encode(), self.checksums, self.updater]), \
                 patch("verify_public_release.verify_web_demo") as web, \
                 patch("sys.stdout", new_callable=io.StringIO), patch("sys.stderr", new_callable=io.StringIO) as errors:
                self.assertEqual(main(), 1)
                self.assertIn("bounded regular repository file", errors.getvalue())
                web.assert_not_called()

    def test_web_manifest_checksum_is_required_starting_at_145(self):
        self.assertNotIn("release-content.json", expected_assets("1.4.4"))
        for version in ("1.4.5", "1.4.7", "1.4.9"):
            with self.subTest(version=version):
                self.assertIn("release-content.json", expected_assets(version))
                self.assertEqual(len(expected_assets(version)), 7)

    def test_145_web_manifest_is_bound_by_root_checksums_release_checksums_and_api_digest(self):
        self.updater = self.updater.replace(b"1.4.4", b"1.4.5")
        self.contents = {name.replace("1.4.4", "1.4.5"): data.replace(b"1.4.4", b"1.4.5") for name, data in self.contents.items()}
        self.contents["release-content.json"] = b'{"reviewed":"web-content-fixture"}\n'
        self.checksums = "".join(f"{hashlib.sha256(data).hexdigest()}  {name}\n"
                                 for name, data in sorted(self.contents.items())).encode()
        self.documents = {name: data.replace(b"1.4.4", b"1.4.5") for name, data in self.documents.items()}
        self.documents["SHA256SUMS.txt"] = self.checksums
        self.release.update({"tag_name": "v1.4.5", "assets": [
            {"name": name, "digest": "sha256:" + hashlib.sha256(data).hexdigest()}
            for name, data in {**self.contents, "SHA256SUMS.txt": self.checksums,
                               "RELEASE-NOTES.md": self.documents["RELEASE-NOTES.md"]}.items()
        ]})
        self.assertEqual(self.validate(), "1.4.5")
        self.release["assets"] = [asset | ({"digest": "sha256:" + "f" * 64} if asset["name"] == "release-content.json" else {})
                                   for asset in self.release["assets"]]
        with self.assertRaisesRegex(ReleaseError, "GitHub asset digest differs.*release-content.json"):
            self.validate()

    def test_stale_root_listing_is_rejected(self):
        for name in ("README.md", "RELEASE-NOTES.md"):
            with self.subTest(name=name):
                before = self.documents[name]
                self.documents[name] = before.replace(b"1.4.4", b"1.4.1")
                with self.assertRaisesRegex(ReleaseError, "does not identify version"):
                    self.validate()
                self.documents[name] = before

    def test_stale_download_link_is_rejected_even_with_current_heading(self):
        self.documents["README.md"] += f"https://github.com/{self.repo}/releases/download/v1.4.1/old.dmg".encode()
        with self.assertRaisesRegex(ReleaseError, "stale download link"):
            self.validate()

    def test_stale_root_checksums_are_rejected(self):
        self.documents["SHA256SUMS.txt"] = b"old release checksums\n"
        with self.assertRaisesRegex(ReleaseError, "Root SHA256SUMS.txt differs"):
            self.validate()

    def test_missing_updater_assets_are_rejected(self):
        for name in ("latest.yml", "AnimalBP-Register-1.4.4-win-x64.exe.blockmap"):
            with self.subTest(name=name):
                release = copy.deepcopy(self.release)
                self.release["assets"] = [asset for asset in self.release["assets"] if asset["name"] != name]
                with self.assertRaisesRegex(ReleaseError, "Missing release assets"):
                    self.validate()
                self.release = release

    def test_changed_public_asset_digest_is_rejected(self):
        self.release["assets"][0]["digest"] = "sha256:" + "0" * 64
        with self.assertRaisesRegex(ReleaseError, "GitHub asset digest differs"):
            self.validate()

    def test_replaced_updater_content_is_rejected(self):
        self.updater = self.updater.replace(b"1.4.4", b"1.4.1")
        with self.assertRaisesRegex(ReleaseError, "Downloaded latest.yml differs"):
            self.validate()

    def test_internally_hashed_but_stale_updater_is_rejected(self):
        old = hashlib.sha256(self.updater).hexdigest()
        self.updater = self.updater.replace(b"version: 1.4.4", b"version: 1.4.1")
        new = hashlib.sha256(self.updater).hexdigest()
        self.checksums = self.checksums.replace(old.encode(), new.encode())
        self.documents["SHA256SUMS.txt"] = self.checksums
        for asset in self.release["assets"]:
            if asset["name"] == "latest.yml":
                asset["digest"] = "sha256:" + new
            if asset["name"] == "SHA256SUMS.txt":
                asset["digest"] = "sha256:" + hashlib.sha256(self.checksums).hexdigest()
        with self.assertRaisesRegex(ReleaseError, "latest.yml has a stale version"):
            self.validate()

    def test_automatic_mac_manifest_is_rejected(self):
        self.release["assets"].append({"name": "latest-mac.yml"})
        with self.assertRaisesRegex(ReleaseError, "Manual Mac distribution"):
            self.validate()

    def test_stale_release_notes_asset_is_rejected(self):
        for asset in self.release["assets"]:
            if asset["name"] == "RELEASE-NOTES.md":
                asset["digest"] = "sha256:" + hashlib.sha256(b"Old release notes").hexdigest()
        with self.assertRaisesRegex(ReleaseError, "RELEASE-NOTES.md asset differs"):
            self.validate()


class ManualMacStoreTests(unittest.TestCase):
    repo = "AnimalBP/animalbp-register-downloads"
    store = "https://apps.microsoft.com/detail/9NP93BBMMZ4S"

    def setUp(self):
        self.prepare("1.4.10")

    def prepare(self, version):
        self.base = f"https://github.com/{self.repo}/releases"
        self.download = f"{self.base}/download/v{version}/"
        prefix = f"AnimalBP-Register-{version}"
        dmg = prefix + "-mac-arm64.dmg"
        payload = {dmg: b"mac", "release-content.json": b"web fixture"}
        self.updater = None
        if version in {"1.4.7", "1.4.8", "1.4.9"}:
            exe = prefix + "-win-x64.exe"
            self.updater = f"version: {version}\npath: {exe}\nfiles:\n  - url: {exe}\n".encode()
            payload.update({prefix + "-mac-arm64.zip": b"zip", exe: b"exe", exe + ".blockmap": b"blocks",
                            prefix + "-win-x64.zip": b"windows", "latest.yml": self.updater})
        links = f"\n{self.base}/latest\n{self.base}/tag/v{version}\n[Windows]({self.store})\nStore **{version}.0**\n"
        self.docs = {
            "README.md": (f"## Current release: {version}" + links +
                          f"{self.download}{dmg}\n{self.download}SHA256SUMS.txt\n").encode(),
            "RELEASE-NOTES.md": (f"# AnimalBP Register {version}" + links).encode(),
            "SHA256SUMS.txt": "".join(f"{hashlib.sha256(data).hexdigest()}  {name}\n"
                                      for name, data in sorted(payload.items())).encode(),
        }
        self.sums = self.docs["SHA256SUMS.txt"]
        self.release = {"tag_name": "v" + version, "draft": False, "prerelease": False,
                        "assets": [{"name": name, "state": "uploaded", "size": len(data),
                                    "digest": "sha256:" + hashlib.sha256(data).hexdigest()}
                                   for name, data in {**payload, **self.docs}.items() if name != "README.md"]}

    def validate(self):
        return validate_release(self.repo, self.release, self.docs, self.sums, self.updater)

    def test_current_and_future_store_releases_use_the_exact_four_files(self):
        for version in ("1.4.10", "1.4.11", "1.5.0", "2.0.0"):
            with self.subTest(version=version):
                self.prepare(version)
                self.assertEqual(expected_assets(version), {
                    f"AnimalBP-Register-{version}-mac-arm64.dmg", "release-content.json",
                })
                self.assertEqual(self.validate(), version)
                self.release["assets"].append({"name": "latest.yml"})
                with self.assertRaisesRegex(ReleaseError, "Unexpected"):
                    self.validate()

    def test_previous_direct_releases_still_require_the_updater(self):
        for version in ("1.4.7", "1.4.8", "1.4.9"):
            with self.subTest(version=version):
                self.prepare(version)
                self.assertEqual(self.validate(), version)
                self.updater = None
                with self.assertRaisesRegex(ReleaseError, "Missing Windows updater"):
                    self.validate()
                self.release["assets"].pop(2)
                with self.assertRaisesRegex(ReleaseError, "Missing release assets"):
                    self.validate()

    def test_cli_fetches_updater_only_for_direct_windows_and_still_checks_web(self):
        for version in ("1.4.7", "1.4.10", "1.4.11", "1.5.0"):
            self.prepare(version)
            with self.subTest(version=version), tempfile.TemporaryDirectory() as directory:
                for name, data in self.docs.items():
                    (Path(directory) / name).write_bytes(data)
                responses = {f"https://api.github.com/repos/{self.repo}/releases/latest": json.dumps(self.release).encode(),
                             self.download + "SHA256SUMS.txt": self.sums}
                if self.updater is not None:
                    responses[self.download + "latest.yml"] = self.updater
                with patch("sys.argv", ["verify", "--repo", self.repo, "--root", directory]), \
                     patch("verify_public_release.fetch", side_effect=lambda url, *args: responses[url]) as fetcher, \
                     patch("verify_public_release.verify_web_demo", return_value={
                         "status": "passed", "runtime_assets_verified": 28, "runtime_urls_verified": 28}) as web, \
                     patch("sys.stdout", new_callable=io.StringIO):
                    self.assertEqual(main(), 0)
                    self.assertEqual([call.args[0] for call in fetcher.call_args_list], list(responses))
                    web.assert_called_once()

    def test_rejects_drafts_prereleases_and_missing_flags(self):
        for change in ({"draft": True}, {"prerelease": True}, {"tag_name": "v1.4.10-beta.5"},
                       {"draft": None}, {"prerelease": None}):
            with self.subTest(change=change), self.assertRaises(ReleaseError):
                validate_release(self.repo, self.release | change, self.docs, self.sums, None)

    def test_rejects_each_missing_renamed_or_altered_asset(self):
        for index, asset in enumerate(self.release["assets"]):
            for change in (None, {"name": "other.bin"}, {"digest": "sha256:" + "0" * 64},
                           {"state": "open"}, {"size": 0}):
                release = copy.deepcopy(self.release)
                if change is None:
                    release["assets"].pop(index)
                else:
                    release["assets"][index].update(change)
                with self.subTest(name=asset["name"], change=change), self.assertRaises(ReleaseError):
                    validate_release(self.repo, release, self.docs, self.sums, None)

    def test_rejects_automatic_update_and_unexpected_artifacts(self):
        for extra in ("latest.yml", "latest-mac.yml", "AnimalBP-Register-1.4.10-mac-arm64.zip",
                      "AnimalBP-Register-1.4.10-win-x64.exe", "app.appx", "other.txt", "SHA256SUMS.txt"):
            release = copy.deepcopy(self.release)
            release["assets"].append({"name": extra})
            with self.subTest(extra=extra), self.assertRaises(ReleaseError):
                validate_release(self.repo, release, self.docs, self.sums, None)
        self.updater = b"unexpected"
        with self.assertRaises(ReleaseError):
            self.validate()

    def test_rejects_mismatched_noncanonical_or_incomplete_checksums(self):
        first, second = self.sums.splitlines(keepends=True)
        for sums in (first, second, first + first, second + first, self.sums.rstrip(),
                     self.sums.replace(b"\n", b"\r\n"), self.sums.replace(b"  ", b" ")):
            release = copy.deepcopy(self.release)
            for item in release["assets"]:
                if item["name"] == "SHA256SUMS.txt":
                    item["digest"] = "sha256:" + hashlib.sha256(sums).hexdigest()
            with self.subTest(sums=sums), self.assertRaises(ReleaseError):
                validate_release(self.repo, release, self.docs | {"SHA256SUMS.txt": sums}, sums, None)
        self.docs["SHA256SUMS.txt"] = b"stale"
        with self.assertRaisesRegex(ReleaseError, "Root SHA256SUMS"):
            self.validate()

    def test_store_version_in_both_documents(self):
        for name in ("README.md", "RELEASE-NOTES.md"):
            for value in (b"", b"1.4.8.0", b"1.4.10.1", b"1.4.10.0 and 1.4.7.0",
                          b"1.4.10.0.1", b"1.4.10.0-beta", b"1.4.10.0+build"):
                docs = self.docs | {name: self.docs[name].replace(b"1.4.10.0", value)}
                with self.subTest(name=name, value=value), self.assertRaisesRegex(ReleaseError, "Store package version"):
                    validate_release(self.repo, self.release, docs, self.sums, None)

    def test_checkout_documents_agree_before_publication(self):
        # Offline consistency only. The live job independently checks the published bytes.
        root = Path(__file__).resolve().parents[1]
        policy = json.loads((root / "website-verification-policy.json").read_bytes())
        version = policy["version"]
        validate_policy(policy, version, policy["catalog_sha256"])
        docs = {name: (root / name).read_bytes() for name in ("README.md", "RELEASE-NOTES.md")}
        validate_documents(self.repo, version, docs)
        self.assertIn(b"https://app.animalbp.com/", docs["README.md"])
        checksums = (root / "SHA256SUMS.txt").read_bytes()
        entries = checksum_entries(checksums)
        self.assertEqual(set(entries), expected_assets(version))
        canonical = "".join(f"{entries[name]}  {name}\n" for name in sorted(entries))
        self.assertEqual(checksums, canonical.encode("ascii"))

    def test_requires_official_store_link_in_both_documents(self):
        for name in ("README.md", "RELEASE-NOTES.md"):
            for target in (b"", b"https://apps.microsoft.com/detail/OTHER"):
                docs = self.docs | {name: self.docs[name].replace(self.store.encode(), target)}
                with self.subTest(doc=name, target=target), self.assertRaisesRegex(ReleaseError, "Store product"):
                    validate_release(self.repo, self.release, docs, self.sums, None)


if __name__ == "__main__":
    unittest.main()
