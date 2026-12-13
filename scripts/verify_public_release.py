#!/usr/bin/env python3
"""Read-only guard for public GitHub release files; does not infer Store status."""

from __future__ import annotations

import argparse
from functools import partial
import hashlib
import json
import os
from pathlib import Path
import re
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, urlopen

from verify_web_demo import ANALYTICS_URL, DEMO, WEB, WEBSITE_CATALOG, WebsiteAccessPending, WebAlignmentPending, WebCheckError, verify_web_demo
from verify_protected_website import NoRedirect, verify_protected_website


STABLE_TAG = re.compile(r"v((?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*))")
REPOSITORY = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")
# Explicit release policy. Never infer the channel from missing updater assets.
FIRST_MANUAL_MAC_AND_STORE = (1, 4, 10)
STORE_URL = "https://apps.microsoft.com/detail/9NP93BBMMZ4S"


class ReleaseError(ValueError):
    pass


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ReleaseError(message)


def manual_mac_and_store(version: str) -> bool:
    """The stable distribution changed at 1.4.10. Each release still needs exact asset and website checks."""
    return tuple(map(int, version.split("."))) >= FIRST_MANUAL_MAC_AND_STORE


def expected_assets(version: str) -> set[str]:
    prefix = f"AnimalBP-Register-{version}"
    if manual_mac_and_store(version):
        return {f"{prefix}-mac-arm64.dmg", "release-content.json"}
    assets = {
        f"{prefix}-mac-arm64.dmg", f"{prefix}-mac-arm64.zip",
        f"{prefix}-win-x64.exe", f"{prefix}-win-x64.exe.blockmap",
        f"{prefix}-win-x64.zip", "latest.yml",
    }
    if tuple(map(int, version.split("."))) >= (1, 4, 5):
        assets.add("release-content.json")
    return assets


def checksum_entries(content: bytes) -> dict[str, str]:
    result: dict[str, str] = {}
    for line in content.decode("utf-8").splitlines():
        match = re.fullmatch(r"([0-9a-f]{64})  ([A-Za-z0-9_.-]+)", line)
        require(match is not None, "SHA256SUMS.txt has an invalid entry")
        digest, name = match.groups()
        require(name not in result, f"Duplicate checksum entry: {name}")
        result[name] = digest
    return result


def yaml_values(text: str, key: str) -> list[str]:
    """Read plain/quoted scalar fields from electron-builder's small manifest."""
    values = re.findall(rf"^\s*(?:-\s*)?{re.escape(key)}:\s*([^\r\n]+)\s*$", text, re.M)
    return [value.strip().strip("\"'") for value in values]


def published_version(release: dict) -> str:
    require(release.get("draft") is False and release.get("prerelease") is False,
            "The latest release must be published and stable")
    match = STABLE_TAG.fullmatch(release.get("tag_name", ""))
    require(match is not None, "The latest release tag must be vMAJOR.MINOR.PATCH")
    return match.group(1)


def validate_documents(repo: str, version: str, documents: dict[str, bytes]) -> None:
    base = f"https://github.com/{repo}/releases"
    tag_url = f"{base}/tag/v{version}"
    download_base = f"{base}/download/v{version}/"
    for filename in ("README.md", "RELEASE-NOTES.md"):
        text = documents[filename].decode("utf-8")
        heading = (f"## Current release: {version}" if filename == "README.md"
                   else f"# AnimalBP Register {version}")
        require(heading in text.splitlines(), f"{filename} does not identify version {version}")
        require(f"{base}/latest" in text, f"{filename} is missing the latest-release link")
        require(tag_url in text, f"{filename} is missing the exact release link")
        urls = re.findall(r"https://[^\s)<>]+", text)
        if manual_mac_and_store(version):
            require({url for url in urls if url.startswith("https://apps.microsoft.com/")} == {STORE_URL},
                    f"{filename} must link to the approved Microsoft Store product")
            store_versions = {
                value for line in text.splitlines() if "Store" in line
                for value in re.findall(r"(?<![\w.])[0-9]+(?:\.[0-9]+){3,}(?:[-+][\w.-]+)?\b", line)
            }
            require(store_versions == {f"{version}.0"},
                    f"{filename} must identify Store package version {version}.0")
        for url in urls:
            if url.startswith(f"{base}/download/"):
                require(url.startswith(download_base), f"{filename} has a stale download link: {url}")
                require(url[len(download_base):] in expected_assets(version) | {"SHA256SUMS.txt"},
                        f"{filename} links an unexpected release asset: {url}")
            elif url.startswith(f"{base}/tag/"):
                require(url == tag_url, f"{filename} has a stale release link: {url}")
    readme = documents["README.md"].decode("utf-8")
    require(f"{download_base}AnimalBP-Register-{version}-mac-arm64.dmg" in readme,
            "README.md is missing the current Mac installer link")
    require(f"{download_base}SHA256SUMS.txt" in readme,
            "README.md is missing the current checksum link")


def validate_release(repo: str, release: dict, documents: dict[str, bytes],
                     release_checksums: bytes, updater: bytes | None) -> str:
    version = published_version(release)
    validate_documents(repo, version, documents)
    items = release.get("assets", [])
    assets = {item["name"]: item for item in items}
    require(len(assets) == len(items), "The release contains duplicate asset names")
    required = expected_assets(version) | {"SHA256SUMS.txt", "RELEASE-NOTES.md"}
    require(required <= assets.keys(), f"Missing release assets: {sorted(required - assets.keys())}")
    require("latest-mac.yml" not in assets,
            "Manual Mac distribution must not publish latest-mac.yml")
    if manual_mac_and_store(version):
        require(assets.keys() == required, "Unexpected manual Mac or Store release assets")
        require(all(item.get("state") == "uploaded" and type(item.get("size")) is int
                    and item["size"] > 0 for item in items), "Incomplete manual release upload")
        require(updater is None, "Manual Mac and Store distribution has no updater feed")
    require(documents["SHA256SUMS.txt"] == release_checksums,
            "Root SHA256SUMS.txt differs from the published release checksum file")
    checksums = checksum_entries(release_checksums)
    require(set(checksums) == expected_assets(version),
            "SHA256SUMS.txt must cover exactly the required current public files")
    if manual_mac_and_store(version):
        canonical = "".join(f"{checksums[name]}  {name}\n" for name in sorted(checksums))
        require(release_checksums == canonical.encode("ascii"), "Noncanonical manual release checksums")
    for name, digest in checksums.items():
        require(assets[name].get("digest") == f"sha256:{digest}",
                f"GitHub asset digest differs from SHA256SUMS.txt: {name}")
    require(assets["SHA256SUMS.txt"].get("digest") ==
            f"sha256:{hashlib.sha256(release_checksums).hexdigest()}",
            "Published SHA256SUMS.txt content differs from its GitHub asset digest")
    require(assets["RELEASE-NOTES.md"].get("digest") ==
            f"sha256:{hashlib.sha256(documents['RELEASE-NOTES.md']).hexdigest()}",
            "Published RELEASE-NOTES.md asset differs from the root release notes")
    if manual_mac_and_store(version):
        return version
    require(updater is not None, "Missing Windows updater manifest")
    require(hashlib.sha256(updater).hexdigest() == checksums["latest.yml"],
            "Downloaded latest.yml differs from its published checksum")
    manifest = updater.decode("utf-8")
    installer = f"AnimalBP-Register-{version}-win-x64.exe"
    require(yaml_values(manifest, "version") == [version], "latest.yml has a stale version")
    require(yaml_values(manifest, "path") == [installer], "latest.yml has an incorrect installer path")
    require(yaml_values(manifest, "url") == [installer], "latest.yml has an incorrect installer URL")
    return version


def read_url(url: str, token: str | None = None, *, index=False):
    headers = {"User-Agent": "AnimalBP-public-release-verifier"}
    if token:
        require(url.startswith("https://api.github.com/"), "API token restricted to GitHub API")
        headers.update({"Authorization": f"Bearer {token}",
                        "Accept": "application/vnd.github+json",
                        "X-GitHub-Api-Version": "2022-11-28"})
    if index:
        require(url in (WEB, DEMO) and token is None, "Unexpected index readback target")
        headers["Cache-Control"] = "no-cache"
    open_request = build_opener(NoRedirect()).open if index else urlopen
    with open_request(Request(url, headers=headers), timeout=30) as response:
        evidence = {}
        if index:
            require(response.status == 200 and response.geturl() == url,
                    "Index response must be HTTP 200 from the requested address")
            for name in ("cf-ray", "date"):
                values = response.headers.get_all(name, [])
                require(len(values) <= 1, "Ambiguous index response header")
                if values:
                    evidence[name] = values[0]
        require(url != ANALYTICS_URL or response.geturl() == ANALYTICS_URL,
                "Reviewed analytics URL must not redirect to a different host, path or query")
        final = urlsplit(response.geturl())
        if (url == WEBSITE_CATALOG and final.scheme == "https"
                and final.netloc == "animalbp.cloudflareaccess.com"
                and final.path == "/cdn-cgi/access/login/animalbp.com"):
            raise WebsiteAccessPending("The public website catalog requires Cloudflare Access authentication; anonymous catalog parity is not verified.")
        data = response.read(2_000_001)
    require(len(data) <= 2_000_000, "Release metadata exceeds the size limit")
    return data, evidence


def fetch(url: str, token: str | None = None) -> bytes:
    data, _ = read_url(url, token)
    return data


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY", "AnimalBP/animalbp-register-downloads"))
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    try:
        require(REPOSITORY.fullmatch(args.repo) is not None, "Invalid owner/repository")
        release = json.loads(fetch(f"https://api.github.com/repos/{args.repo}/releases/latest",
                                   os.environ.get("GITHUB_TOKEN")))
        version = published_version(release)
        tag = release["tag_name"]
        base = f"https://github.com/{args.repo}/releases/download/{tag}/"
        documents = {name: (args.root / name).read_bytes()
                     for name in ("README.md", "RELEASE-NOTES.md", "SHA256SUMS.txt")}
        # Public downloads use no API token, including redirects to asset storage.
        checksums = fetch(base + "SHA256SUMS.txt")
        updater = None if manual_mac_and_store(version) else fetch(base + "latest.yml")
        validate_release(args.repo, release, documents, checksums, updater)
        print(f"PASS: GitHub {version} documents and {len(expected_assets(version))} release checksums agree.")
        policy_path = args.root / "website-verification-policy.json"
        website_verifier = None
        if os.path.lexists(policy_path):
            require(not policy_path.is_symlink() and policy_path.is_file() and policy_path.stat().st_size <= 32 * 1024,
                    "Website policy must be a bounded regular repository file")
            website_verifier = partial(verify_protected_website, policy=json.loads(policy_path.read_text()))
        web = verify_web_demo(args.repo, release, fetch, website_verifier=website_verifier,
                              fetch_index=partial(read_url, index=True))
        if web["status"] == "legacy_not_configured":
            print("SKIP: Web/demo and website catalog byte parity was not configured for this legacy release; no parity pass is claimed.")
        elif web["status"] == "passed_with_protected_website":
            print(f"PASS: Web/demo {version} match the release-pinned manifest across {web['runtime_assets_verified']} assets and {web['runtime_urls_verified']} runtime URLs.")
            print(f"POLICY PASS: Website Access protection, current production Pages catalog and reviewed deployment catalog match the explicit {version} policy. Authenticated custom-domain content is not verified.")
        else:
            print(f"PASS: Web/demo {version} match the release-pinned manifest across {web['runtime_assets_verified']} assets and {web['runtime_urls_verified']} runtime URLs; the public website catalog matches its release-pinned app catalog.")
        print(json.dumps({"github_version": version, "web_demo": web}, sort_keys=True))
        print("Microsoft Store publication and installed-app acceptance require separate evidence.")
        return 0
    except WebAlignmentPending as error:
        print(f"PENDING: {error}", file=sys.stderr)
        if hasattr(error, "web_demo_result"):
            print(json.dumps({"github_version": version, "web_demo": error.web_demo_result}, sort_keys=True))
        return 2
    except (ReleaseError, WebCheckError, OSError, HTTPError, URLError, KeyError, TypeError,
            UnicodeError, json.JSONDecodeError) as error:
        print(f"FAIL: {error}", file=sys.stderr)
        if hasattr(error, "web_demo_result"):
            print(json.dumps({"github_version": version, "web_demo": error.web_demo_result}, sort_keys=True))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
