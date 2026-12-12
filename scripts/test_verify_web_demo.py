"""Offline fixtures retain release-manifest trust independently of served files."""

import base64
import copy
import hashlib
import json
import unittest
from unittest.mock import patch

import verify_web_demo as guard
from verify_web_demo import APP_CATALOG_ASSET, DEMO, WEB, WEBSITE_CATALOG, WebsiteAccessPending, WebAlignmentPending, WebCheckError, verify_index, verify_web_demo


# All request fields in these fixtures are synthetic.
def precursor_parameters(ray):
    return (b"<script>window.__CF$cv$params={r:'" + ray + b"',t:'MTcwMDAwMDAwMA==',"
            b"u:'0123456789abcdef0123456789abcdef',ut:'" + b"a" * 43
            + b"-1700000000-1.2.1.1-" + b"b" * 107 + b"',i:60};")


PRECURSOR = precursor_parameters(b"0123456789abcdef") + (
    b"(function(){if(!document.body)return;var s=document.createElement('script');"
    b"s.src='/cdn-cgi/challenge-platform/scripts/precursor/main.js';"
    b"document.head.appendChild(s);})();</script>"
)


def november_precursor(ray):
    # Literal loader body from the 20 November app and demo responses.
    return precursor_parameters(ray) + (
        b"(function(){if(!document.body)return;var l=window.location,o;"
        b"try{o=new URL(l.origin).origin}catch(e){try{o=new URL(new URL(l.href).origin).origin}catch(e){o=''}}"
        b"var u='/cdn-cgi/challenge-platform/scripts/precursor/main.js?ray=" + ray
        + b"',s=document.createElement('script');s.src=o?new URL(u,o).href:u;"
        b"document.head.appendChild(s);})();</script>"
    )

# Literal public analytics tag observed on both app/demo entry points on
# 18 October 2026. Keep this independent of the guard's generated allowance.
OCTOBER_ANALYTICS = (
    b'<script type="module" src="https://static.cloudflareinsights.com/beacon.min.js/'
    b'vce701823e78c4301a35b7e07294d87301792088814092" '
    b'integrity="sha512-UKNk8GbxkABxKcXYuLkO16EleLGUkcvJWtpSNmExE0Too3ZaFAxTscNWEc1OdAv5/BikHawapSCaiD2XCmp+Bw==" '
    b'data-cf-beacon=\'{"version":"2024.11.0","token":"0d712fc37bc2466db5fdc49650594205",'
    b'"r":1,"spa":2}\' crossorigin="anonymous"></script>'
)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encode(value):
    return json.dumps(value, separators=(",", ":")).encode()


class WebDemoTests(unittest.TestCase):
    def setUp(self):
        self.repo = "AnimalBP/animalbp-register-downloads"
        self.version = "1.4.5"
        app = b"import {value} from './helper.js?ui=shared';\n"
        self.app_asset = f"app-{self.version}-{digest(app)[:12]}.js"
        release_base = "https://github.com/AnimalBP/animalbp-register-downloads/releases"
        self.catalog = {
            "schema": 1,
            "platforms": [
                {"id": "macos", "title": "Mac · " + self.version,
                 "url": f"{release_base}/download/v{self.version}/AnimalBP-Register-{self.version}-mac-arm64.dmg"},
                {"id": "windows", "title": "Windows", "url": "https://apps.microsoft.com/detail/9NP93BBMMZ4S?mode=direct"},
            ],
            "notes": ["Windows offers the version currently approved by Microsoft.",
                      f"Open AnimalBP-Register-{self.version}-mac-arm64.dmg.", "Manual Mac installation."],
            "links": [{"url": "https://support.apple.com/en-gb/102445", "label": "Apple guidance"},
                      {"url": f"{release_base}/tag/v{self.version}", "label": "Release notes"}],
        }
        self.catalog_bytes = encode(self.catalog)
        files = {"app.js": app, self.app_asset: app, "helper.js": b"export const value = 1;\n", "styles.css": b"body { color: green; }",
                 APP_CATALOG_ASSET: self.catalog_bytes}
        self.config = {"version": self.version, "environment": "production", "demoMode": False, "apiBaseUrl": "https://api.animalbp.com"}
        self.config_bytes = b"globalThis.ABP_CONFIG = Object.freeze(" + encode(self.config) + b");\n"
        html = ('<!doctype html><html><body><script src="./config.js"></script><link rel="stylesheet" href="./styles.css?v=1.4.5">'
                '<script type="module" src="./' + self.app_asset + '?ui=shared"></script></body>\n</html>\n').encode()
        assets = {name: digest(body) for name, body in sorted(files.items())}
        self.manifest = {
            "schema_version": 1, "scope": "public-web-and-demo", "version": self.version, "environment": "production",
            "demo_entry_path": "/?demo=1", "demo_uses_shared_web_bundle": True, "app_asset": self.app_asset,
            "assets": assets, "shared_content_sha256": digest(encode(assets)),
            "web_config_sha256": digest(self.config_bytes), "web_index_sha256": digest(html),
        }
        self.raw_manifest = encode(self.manifest)
        self.release_url = f"https://github.com/{self.repo}/releases/download/v{self.version}/release-content.json"
        self.release = {"tag_name": "v" + self.version, "draft": False, "prerelease": False,
                        "assets": [{"name": "release-content.json", "id": 12345, "state": "uploaded",
                                    "size": len(self.raw_manifest), "digest": "sha256:" + digest(self.raw_manifest)}]}
        self.responses = {self.release_url: self.raw_manifest, WEB: html, DEMO: html,
                          WEB + "config.js": self.config_bytes, WEB + "release-content.json": self.raw_manifest,
                          WEBSITE_CATALOG: self.catalog_bytes}
        self.responses.update({WEB + name: body for name, body in files.items()})
        self.responses.update({WEB + self.app_asset + "?ui=shared": app,
                               WEB + "styles.css?v=1.4.5": files["styles.css"],
                               WEB + "helper.js?ui=shared": files["helper.js"]})
        self.requests = []

    def fetch(self, url):
        self.requests.append(url)
        return self.responses[url]

    def verify(self):
        return verify_web_demo(self.repo, self.release, self.fetch)

    def test_legacy_release_missing_the_manifest_is_explicitly_unverified_without_web_requests(self):
        self.release.update({"tag_name": "v1.4.4", "assets": []})
        result = self.verify()
        self.assertEqual(result["status"], "legacy_not_configured")
        self.assertFalse(result["parity_verified"])
        self.assertEqual(self.requests, [])

    def test_a_new_release_cannot_silently_skip_a_missing_manifest(self):
        self.release["assets"] = []
        with self.assertRaisesRegex(WebCheckError, "require exactly one"):
            self.verify()

    def test_published_content_and_actual_browser_query_urls_match_the_release_anchor(self):
        result = self.verify()
        self.assertEqual(result["status"], "passed")
        self.assertEqual(result["release_manifest_asset_id"], 12345)
        self.assertEqual(result["release_manifest_sha256"], digest(self.raw_manifest))
        self.assertEqual(result["runtime_assets_verified"], 5)
        self.assertEqual(result["runtime_urls_verified"], 8)
        self.assertEqual(result["website_catalog"], {"status": "passed", "version": self.version,
                         "url": WEBSITE_CATALOG, "sha256": digest(self.catalog_bytes)})
        self.assertIn(WEBSITE_CATALOG, self.requests)
        self.assertFalse(any("/auth/" in url or "#demo=" in url for url in self.requests))
        self.assertEqual(result["html_readback"]["web"]["normalization"], "none")

    def add_precursor(self):
        for page in [WEB, DEMO]:
            script = PRECURSOR if page == WEB else PRECURSOR.replace(b"0123456789abcdef'", b"fedcba9876543210'")
            self.responses[page] = self.responses[page].replace(b"</body>", script + b"</body>")

    def test_inconsistent_edge_read_is_discarded_and_fresh_read_fully_verified(self):
        self.add_precursor()
        valid = self.responses[WEB]
        inconsistent = valid.replace(b"MTcwMDAwMDAwMA==", b"MTcwMDAwMDAwMQ==")
        reads = iter([inconsistent, valid])
        requests = []

        def fetch(url):
            requests.append(url)
            return next(reads) if url == WEB else self.fetch(url)

        result = verify_web_demo(self.repo, self.release, fetch)
        self.assertEqual(requests.count(WEB), 2)
        self.assertEqual(result["html_readback"]["web"]["readback_attempts"], 2)
        self.assertEqual(result["html_readback"]["web"]["raw_sha256"], digest(valid))

    def test_persistent_timestamp_mismatch_still_fails_after_three_reads(self):
        self.add_precursor()
        self.responses[WEB] = self.responses[WEB].replace(b"MTcwMDAwMDAwMA==", b"MTcwMDAwMDAwMQ==")
        with self.assertRaises(guard.EdgeTimestampMismatch):
            self.verify()
        self.assertEqual(self.requests.count(WEB), 3)

    def test_retry_does_not_accept_changed_application_bytes(self):
        self.add_precursor()
        valid = self.responses[WEB]
        reads = iter([valid.replace(b"MTcwMDAwMDAwMA==", b"MTcwMDAwMDAwMQ=="),
                      valid.replace(b"<!doctype html>", b"<!doctype html><!--changed-->"), valid])
        requests = []

        def fetch(url):
            requests.append(url)
            return next(reads)

        with self.assertRaisesRegex(WebCheckError, "release-pinned content"):
            guard.fetch_verified_index(fetch, WEB, self.manifest["web_index_sha256"])
        self.assertEqual(len(requests), 2)

    def test_opaque_field_requires_independent_response_metadata_and_exact_package(self):
        original = self.responses[WEB]
        legacy = b"a" * 43 + b"-1700000000-1.2.1.1-" + b"b" * 107
        opaque = b"X" * 194
        first, second = b"0123456789abcdef", b"fedcba9876543210"

        def response(ray, *, block=None, field=opaque, header_ray=None, date="Tue, 14 Nov 2023 22:13:20 GMT"):
            script = (november_precursor(ray) if block is None else block).replace(legacy, field)
            headers = {"cf-ray": (header_ray or ray).decode() + "-CPH", "date": date}
            return original.replace(b"</body>", script + b"</body>"), headers

        def read(responses):
            with patch.object(guard.time, "time", return_value=1700000000):
                return guard.fetch_verified_index(self.fetch, WEB, digest(original),
                                                  fetch_index=lambda _: next(responses))

        body, report = read(iter([response(first), response(second)]))
        self.assertEqual(body, original)
        self.assertEqual((report["readback_attempts"], report["independent_opaque_responses"]), (2, 2))
        with self.assertRaises(WebCheckError):
            verify_index(response(first)[0], digest(original))
        with self.assertRaisesRegex(WebCheckError, "independent confirmation"):
            read(iter([response(first)] * 3))
        with self.assertRaises(guard.EdgeTimestampMismatch):
            read(iter([response(first, date="Tue, 14 Nov 2023 22:13:50 GMT")] * 3))
        for item in (response(first, block=PRECURSOR), response(first, field=opaque[:-1]),
                     response(first, field=opaque[:-1] + b"."), response(first, header_ray=second),
                     response(first, date="invalid"), response(first, block=november_precursor(first) * 2),
                     response(first, block=november_precursor(first).replace(b"?ray=" + first, b"?ray=" + second)),
                     response(first, block=november_precursor(first).replace(b"main.js?", b"other.js?"))):
            with self.subTest(case=item[1]), self.assertRaises(WebCheckError):
                read(iter([item] * 3))
        raw, headers = response(second)
        with patch.object(guard.time, "time", return_value=1700000600):
            with self.assertRaises(guard.EdgeTimestampMismatch):
                guard.normalize_index(raw, digest(original), response_headers=headers)
        with self.assertRaisesRegex(WebCheckError, "timestamp"):
            guard.normalize_index(raw.replace(b"MTcwMDAwMDAwMA==", base64.b64encode(b"abcdefghij")),
                                  digest(original), response_headers=headers)
        for modified in (raw.replace(b"<!doctype html>", b"<!doctype html><!-- changed -->"),
                         raw.replace(b"</body>", b"<script>changed()</script></body>")):
            with self.assertRaises(WebCheckError):
                read(iter([response(first), (modified, headers)]))

    def test_opaque_web_and_demo_use_their_own_response_headers(self):
        rays = iter(b"%016x" % i for i in range(4))
        legacy = b"a" * 43 + b"-1700000000-1.2.1.1-" + b"b" * 107
        requested = []

        def read_document(url):
            requested.append(url)
            ray = next(rays)
            script = november_precursor(ray).replace(legacy, b"_" * 194)
            headers = {"cf-ray": ray.decode() + "-CPH", "date": "Tue, 14 Nov 2023 22:13:20 GMT"}
            return self.responses[url].replace(b"</body>", script + b"</body>"), headers

        with patch.object(guard.time, "time", return_value=1700000000):
            report = verify_web_demo(self.repo, self.release, self.fetch, fetch_index=read_document)
        self.assertEqual(requested, [WEB, WEB, DEMO, DEMO])
        for page in ("web", "demo"):
            self.assertEqual(report["html_readback"][page]["independent_opaque_responses"], 2)

    def test_exact_edge_bootstrap_retains_original_release_anchor_and_reports_raw_hashes(self):
        self.add_precursor()
        result = self.verify()
        for name, page in [("web", WEB), ("demo", DEMO)]:
            report = result["html_readback"][name]
            self.assertEqual(report["raw_sha256"], digest(self.responses[page]))
            self.assertNotEqual(report["raw_sha256"], report["normalized_sha256"])
            self.assertEqual(report["normalized_sha256"], self.manifest["web_index_sha256"])
            self.assertEqual(report["removed_bootstrap_count"], 1)
            self.assertEqual(report["removed_bytes"], len(PRECURSOR))
            self.assertEqual(report["normalization"], "cloudflare-precursor-bootstrap-v1")
        self.assertNotEqual(result["html_readback"]["web"]["raw_sha256"], result["html_readback"]["demo"]["raw_sha256"])
        self.assertEqual(result["runtime_assets_verified"], 5)
        self.assertEqual(result["runtime_urls_verified"], 8)

    def test_edge_normalization_does_not_relax_asset_or_actual_query_checks(self):
        self.add_precursor()
        for url in [WEB + "helper.js", WEB + "helper.js?ui=shared"]:
            with self.subTest(url=url):
                old = self.responses[url]
                self.responses[url] = b"unreviewed executable code"
                with self.assertRaisesRegex(WebCheckError, "differs.*content"):
                    self.verify()
                self.responses[url] = old

    def add_analytics(self):
        self.add_precursor()
        for page in [WEB, DEMO]:
            self.responses[page] = self.responses[page].replace(b"</body>\n</html>\n", guard._ANALYTICS_TAIL)

    def test_exact_reviewed_analytics_and_tail_restore_original_index(self):
        self.add_analytics()
        for page in [WEB, DEMO]:
            result = verify_index(self.responses[page], self.manifest["web_index_sha256"])
            self.assertEqual(result["removed_analytics_count"], 1)
            self.assertTrue(result["exact_analytics_tail_reconstructed"])
            self.assertEqual(result["normalization"], "cloudflare-precursor-and-analytics-v1")
            self.assertEqual(result["normalized_sha256"], self.manifest["web_index_sha256"])

    def test_second_observed_order_accepts_only_exact_analytics_newline_before_precursor(self):
        original = self.responses[WEB]
        served = original.replace(b"</body>", guard._ANALYTICS + b"\n" + PRECURSOR + b"</body>")
        result = verify_index(served, digest(original))
        self.assertEqual(result["edge_script_order"], "analytics-precursor")
        for gap in [b"", b"\n\n", b" ", b"<script>alert(1)</script>"]:
            with self.subTest(gap=gap):
                with self.assertRaises(WebCheckError):
                    verify_index(original.replace(b"</body>", guard._ANALYTICS + gap + PRECURSOR + b"</body>"), digest(original))

    def test_observed_october_analytics_restores_release_bytes_in_both_orders(self):
        original = self.responses[WEB]
        for order, additions in [
            ("precursor-analytics", PRECURSOR + OCTOBER_ANALYTICS + b"\n"),
            ("analytics-precursor", OCTOBER_ANALYTICS + b"\n" + PRECURSOR),
        ]:
            with self.subTest(order=order):
                served = original.replace(b"</body>", additions + b"</body>")
                normalized, report = guard.normalize_index(served, digest(original))
                self.assertEqual(normalized, original)
                self.assertEqual(report["edge_script_order"], order)
                self.assertEqual(report["removed_analytics_count"], 1)

    def test_november_loader_verifies_both_pages_and_the_downloaded_analytics_script(self):
        original = self.responses[WEB]
        for page, ray in [(WEB, b"0123456789abcdef"), (DEMO, b"fedcba9876543210")]:
            additions = november_precursor(ray) + OCTOBER_ANALYTICS + b"\n"
            self.responses[page] = original.replace(b"</body>", additions + b"</body>")

        body = b"synthetic analytics test bytes"
        self.responses[guard.ANALYTICS_URL] = body
        fixture_sri = "sha512-" + base64.b64encode(hashlib.sha512(body).digest()).decode()
        with patch.object(guard, "ANALYTICS_SRI", fixture_sri):
            result = self.verify()
            self.assertEqual(result["edge_analytics"]["status"], "integrity_verified")
            for name, page in [("web", WEB), ("demo", DEMO)]:
                report = result["html_readback"][name]
                self.assertEqual(report["raw_sha256"], digest(self.responses[page]))
                self.assertEqual(report["normalized_sha256"], digest(original))
                self.assertEqual(report["edge_script_order"], "precursor-analytics")
                self.assertEqual(report["removed_bootstrap_count"], 1)
                self.assertEqual(report["removed_analytics_count"], 1)

            self.responses[guard.ANALYTICS_URL] = body + b"\n"
            with self.assertRaisesRegex(WebCheckError, "reviewed SRI"):
                self.verify()

    def test_november_loader_rejects_changed_request_binding_code_and_page_bytes(self):
        original = self.responses[WEB]
        additions = november_precursor(b"0123456789abcdef") + OCTOBER_ANALYTICS + b"\n"
        served = original.replace(b"</body>", additions + b"</body>")
        changes = [
            (b"?ray=0123456789abcdef", b"?ray=fedcba9876543210"),
            (b"?ray=0123456789abcdef", b"?ray=0123456789abcdef&v=1"),
            (b"precursor/main.js", b"precursor/other.js"),
            (b"new URL(l.origin).origin", b"l.origin"),
            (b"MTcwMDAwMDAwMA==", b"MTcwMDAwMDAwMQ=="),
            (b"sha512-UKNk", b"sha512-AAAA"),
            (additions, PRECURSOR + additions),
            (b"<!doctype html>", b"<!doctype html>\n"),
        ]
        for before, after in changes:
            with self.subTest(change=before[:32]):
                self.assertIn(before, served)
                with self.assertRaises(WebCheckError):
                    verify_index(served.replace(before, after, 1), digest(original))

    def test_retired_or_mixed_analytics_pins_cannot_authorize_an_addition(self):
        original = self.responses[WEB]
        old_url = b"https://static.cloudflareinsights.com/beacon.min.js/v31edd6df95cf4e85bb4c19e7a9bdbcba1788362987495"
        old_sri = b"sha512-iIg7k2xntmwu6/uSb5tpc/hySgZc4eoL31yB29W6tJFo2akwjPWcEqnCEdJvGexCL0KEQwVYv5BlowfhVz26hg=="
        for tag in [
            OCTOBER_ANALYTICS.replace(guard.ANALYTICS_URL.encode(), old_url),
            OCTOBER_ANALYTICS.replace(guard.ANALYTICS_SRI.encode(), old_sri),
            OCTOBER_ANALYTICS.replace(guard.ANALYTICS_URL.encode(), old_url)
                .replace(guard.ANALYTICS_SRI.encode(), old_sri),
        ]:
            for additions in [PRECURSOR + tag + b"\n", tag + b"\n" + PRECURSOR]:
                with self.subTest(tag=tag, additions_start=additions[:20]):
                    self.assertNotEqual(tag, OCTOBER_ANALYTICS)
                    with self.assertRaises(WebCheckError):
                        verify_index(original.replace(b"</body>", additions + b"</body>"), digest(original))

    def test_analytics_integrity_is_fetched_and_checked_separately_from_app_assets(self):
        self.add_analytics()
        body = b"synthetic analytics test bytes"
        self.responses[guard.ANALYTICS_URL] = body
        # Offline bytes have their own SRI; production pins remain literal.
        sri = "sha512-" + base64.b64encode(hashlib.sha512(body).digest()).decode()
        with patch.object(guard, "ANALYTICS_SRI", sri):
            result = self.verify()
        self.assertEqual(result["edge_analytics"]["status"], "integrity_verified")
        self.assertFalse(result["edge_analytics"]["account_activation_verified"])
        self.assertEqual(result["runtime_assets_verified"], 5)
        self.assertEqual(result["runtime_urls_verified"], 8)
        self.assertIn(guard.ANALYTICS_URL, self.requests)
        with self.assertRaisesRegex(WebCheckError, "reviewed SRI"):
            self.verify()

    def test_analytics_recognition_cannot_authorize_changed_runtime_query(self):
        self.add_analytics()
        body = b"synthetic analytics test bytes"
        self.responses[guard.ANALYTICS_URL] = body
        self.responses[WEB + "helper.js?ui=shared"] = b"changed runtime"
        sri = "sha512-" + base64.b64encode(hashlib.sha512(body).digest()).decode()
        with patch.object(guard, "ANALYTICS_SRI", sri):
            with self.assertRaisesRegex(WebCheckError, "Actual browser query URL differs"):
                self.verify()

    def test_analytics_allowance_rejects_unknown_script_token_sri_code_and_position(self):
        original = self.responses[WEB]
        self.add_analytics()
        served = self.responses[WEB]
        changes = [
            (b"0d712fc37bc2466db5fdc49650594205", b"0" * 32),
            (b"beacon.min.js/", b"other.min.js/"),
            (b"static.cloudflareinsights.com", b"evil.invalid"),
            (b"sha512-", b"sha512-AAAA"),
            (b'"spa":2', b'"spa":3'), (b'"r":1', b'"r":2'),
            (b'crossorigin="anonymous"', b'onload="alert(1)"'),
            (b"</body>\n</html>\n", b"</body>\n</html>\n\n"),
            (guard._ANALYTICS, guard._ANALYTICS * 2),
        ]
        for before, after in changes:
            with self.subTest(before=before):
                self.assertIn(before, served)
                with self.assertRaises(WebCheckError):
                    verify_index(served.replace(before, after), digest(original))
        for changed in [served + b"<!-- extra -->", guard._ANALYTICS + served,
                        served.replace(PRECURSOR, b""),
                        served.replace(PRECURSOR, PRECURSOR + b"<script>alert(1)</script>")]:
            with self.assertRaises(WebCheckError):
                verify_index(changed, digest(original))

    def test_catalog_access_boundary_retains_verified_app_evidence_without_full_parity(self):
        original_fetch = self.fetch
        def protected_fetch(url):
            if url == WEBSITE_CATALOG:
                raise WebsiteAccessPending("Catalog requires authentication")
            return original_fetch(url)
        with self.assertRaises(WebsiteAccessPending) as caught:
            verify_web_demo(self.repo, self.release, protected_fetch)
        result = caught.exception.web_demo_result
        self.assertEqual(result["status"], "pending")
        self.assertFalse(result["parity_verified"])
        self.assertTrue(result["web_content_verified"])
        self.assertEqual(result["runtime_urls_verified"], 8)
        self.assertEqual(result["website_catalog"]["status"], "access_pending")

    def test_unknown_catalog_html_is_failure_not_an_access_exception(self):
        self.responses[WEBSITE_CATALOG] = b"<html>unrecognized page</html>"
        with self.assertRaises(WebCheckError) as caught:
            self.verify()
        result = caught.exception.web_demo_result
        self.assertEqual(result["status"], "failed")
        self.assertFalse(result["parity_verified"])
        self.assertTrue(result["web_content_verified"])
        self.assertEqual(result["website_catalog"]["status"], "failed")

    def test_unknown_injection_or_changed_application_html_still_fails(self):
        original = self.responses[WEB]
        for extra in [b"<script>alert(1)</script>", b"<img src=x onerror=alert(1)>", b"<!-- unknown addition -->"]:
            with self.subTest(extra=extra):
                served = original.replace(b"</body>", extra + PRECURSOR + b"</body>")
                with self.assertRaisesRegex(WebCheckError, "after exact edge normalization"):
                    verify_index(served, digest(original))
        changed = original.replace(b"<!doctype html>", b"<!doctype html>changed")
        with self.assertRaisesRegex(WebCheckError, "after exact edge normalization"):
            verify_index(changed.replace(b"</body>", PRECURSOR + b"</body>"), digest(original))

    def test_bootstrap_code_position_count_and_typed_parameters_are_fail_closed(self):
        original = self.responses[WEB]
        replacements = [
            (b"precursor/main.js", b"other/main.js"),
            (b"s.src='/cdn-cgi/", b"s.src='https://evil.invalid/cdn-cgi/"),
            (b"document.head.appendChild(s);", b"document.head.appendChild(s);alert(1);"),
            (b"<script>", b"<script nonce='anything'>"),
            (b"r:'0123456789abcdef'", b"r:'0123456789abcdef0'"),
            (b"u:'0123456789abcdef0123456789abcdef'", b"u:'wrong'"),
            (b"MTcwMDAwMDAwMA==", b"MTcwMDAwMDAwMQ=="),
            (b"-1700000000-", b"-17000000000-"),
            (b"-1.2.1.1-", b"-1.2.1.2-"),
            (b"a" * 43, b"a" * 44),
            (b"b" * 107, b"b" * 108),
            (b"b" * 107, b"b" * 106 + b"'"),
            (b"i:60", b"i:61"),
        ]
        for before, after in replacements:
            with self.subTest(before=before):
                with self.assertRaises(WebCheckError):
                    verify_index(original.replace(b"</body>", PRECURSOR.replace(before, after) + b"</body>"), digest(original))
        for served in [
            original.replace(b"</body>", PRECURSOR * 2 + b"</body>"),
            PRECURSOR + original,
            original + PRECURSOR,
            original.replace(b"</body>", PRECURSOR + b"\n</body>"),
            original.replace(b"</body>", PRECURSOR + b"</body>") + b"<script>alert(1)</script>",
            b"x" * (256 * 1024) + PRECURSOR + b"</body>\n</html>\n",
        ]:
            with self.subTest(served_tail=served[-60:]):
                with self.assertRaises(WebCheckError):
                    verify_index(served, digest(original))

    def test_release_download_must_match_its_api_digest_and_size(self):
        for field, value in [("digest", "sha256:" + "f" * 64), ("size", 0), ("state", "new"), ("id", True)]:
            with self.subTest(field=field):
                original = copy.deepcopy(self.release)
                self.release["assets"][0][field] = value
                with self.assertRaises(WebCheckError):
                    self.verify()
                self.release = original

    def test_a_served_manifest_cannot_authorize_different_web_bytes(self):
        forged = copy.deepcopy(self.manifest)
        forged["assets"]["helper.js"] = digest(b"changed helper")
        self.responses[WEB + "release-content.json"] = encode(forged)
        self.responses[WEB + "helper.js"] = b"changed helper"
        with self.assertRaisesRegex(WebCheckError, "cannot authorize changed web bytes"):
            self.verify()

    def test_changed_runtime_with_unchanged_labels_and_manifest_is_rejected(self):
        self.responses[WEB + "helper.js"] = b"old helper with the same 1.4.5 label"
        with self.assertRaisesRegex(WebCheckError, "Public runtime asset differs"):
            self.verify()

    def test_the_actual_import_query_variant_is_verified(self):
        self.responses[WEB + "helper.js?ui=shared"] = b"old CDN query variant"
        with self.assertRaisesRegex(WebCheckError, "Actual browser query URL differs"):
            self.verify()

    def test_an_early_github_publication_is_pending_alignment_not_parity_pass(self):
        self.config["version"] = "1.4.4"
        self.responses[WEB + "config.js"] = b"globalThis.ABP_CONFIG = Object.freeze(" + encode(self.config) + b");\n"
        with self.assertRaisesRegex(WebAlignmentPending, "pending deployment alignment"):
            self.verify()

    def test_missing_invalid_or_newer_web_version_is_a_failure(self):
        for version in (None, 42, "", "1.4.05", "1.4.5-beta.1", "1.4.10", "1.5.0"):
            with self.subTest(version=version):
                config = self.config.copy()
                if version is None:
                    del config["version"]
                else:
                    config["version"] = version
                self.responses[WEB + "config.js"] = b"globalThis.ABP_CONFIG = Object.freeze(" + encode(config) + b");\n"
                with self.assertRaisesRegex(WebCheckError, "stable version|ahead of") as raised:
                    self.verify()
                self.assertNotIsInstance(raised.exception, WebAlignmentPending)

    def test_older_consistent_website_catalog_is_pending_after_github_publication(self):
        self.responses[WEBSITE_CATALOG] = self.catalog_bytes.replace(b"1.4.5", b"1.4.4")
        with self.assertRaisesRegex(WebAlignmentPending, "website downloads are 1.4.4.*pending alignment"):
            self.verify()

    def test_same_version_website_text_changes_are_failures_not_pending(self):
        changed = copy.deepcopy(self.catalog)
        changed["notes"][2] = "Unreviewed instructions with the same version"
        self.responses[WEBSITE_CATALOG] = encode(changed)
        with self.assertRaisesRegex(WebCheckError, "Same-version website catalog differs") as caught:
            self.verify()
        self.assertNotIsInstance(caught.exception, WebAlignmentPending)

    def test_updating_both_public_catalogs_cannot_override_the_release_pinned_hash(self):
        changed = encode(self.catalog | {"extra": "unreviewed content"})
        self.responses[WEB + APP_CATALOG_ASSET] = changed
        self.responses[WEBSITE_CATALOG] = changed
        with self.assertRaisesRegex(WebCheckError, "Public runtime asset differs.*desktop-downloads"):
            self.verify()

    def test_mixed_website_versions_are_failures_not_an_early_publication_window(self):
        changed = copy.deepcopy(self.catalog)
        changed["notes"][1] = "Open AnimalBP-Register-1.4.4-mac-arm64.dmg."
        self.responses[WEBSITE_CATALOG] = encode(changed)
        with self.assertRaisesRegex(WebCheckError, "mixed release versions") as caught:
            self.verify()
        self.assertNotIsInstance(caught.exception, WebAlignmentPending)

    def test_a_website_version_ahead_of_github_is_not_classified_as_early_github_publication(self):
        self.responses[WEBSITE_CATALOG] = self.catalog_bytes.replace(b"1.4.5", b"1.4.6")
        with self.assertRaisesRegex(WebCheckError, "ahead of the latest stable") as caught:
            self.verify()
        self.assertNotIsInstance(caught.exception, WebAlignmentPending)

    def test_manifest_cannot_omit_the_app_catalog_and_silently_skip_website_parity(self):
        del self.manifest["assets"][APP_CATALOG_ASSET]
        self.manifest["shared_content_sha256"] = digest(encode(self.manifest["assets"]))
        raw = encode(self.manifest)
        self.release["assets"][0].update({"size": len(raw), "digest": "sha256:" + digest(raw)})
        self.responses[self.release_url] = self.responses[WEB + "release-content.json"] = raw
        with self.assertRaisesRegex(WebCheckError, "must pin the shared desktop download catalog"):
            self.verify()

    def test_website_store_candidate_label_is_not_accepted_as_catalog_parity(self):
        changed = copy.deepcopy(self.catalog)
        changed["platforms"][1]["title"] = "Windows · 1.4.5"
        self.responses[WEBSITE_CATALOG] = encode(changed)
        with self.assertRaisesRegex(WebCheckError, "truthful Microsoft Store availability"):
            self.verify()

    def test_demo_cannot_load_a_different_application(self):
        self.responses[DEMO] += b"<script src='./old-demo.js'></script>"
        with self.assertRaisesRegex(WebCheckError, "Web/demo HTML differs"):
            self.verify()

    def test_beta_static_demo_and_foreign_api_configs_are_not_public_parity(self):
        for field, value in [("environment", "beta"), ("demoMode", True), ("apiBaseUrl", "https://api-beta.animalbp.com")]:
            with self.subTest(field=field):
                self.responses[WEB + "config.js"] = b"globalThis.ABP_CONFIG = Object.freeze(" + encode(self.config | {field: value}) + b");\n"
                with self.assertRaisesRegex(WebCheckError, "session-protected production"):
                    self.verify()


if __name__ == "__main__":
    unittest.main()
