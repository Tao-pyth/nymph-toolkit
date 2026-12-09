"""Prepare selected ZIP versions from controlled public Release responses."""

# SPDX-License-Identifier: Apache-2.0
from contextlib import redirect_stdout
from hashlib import sha256
from http.client import IncompleteRead
from io import BytesIO, StringIO
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.request import Request
from zipfile import ZipFile

from nymph_toolkit.adapter_packages import AdapterCatalog, AdapterPlanError, Environment, prepare_updates
from nymph_toolkit.adapter_packages import __main__ as adapter_cli
from nymph_toolkit.adapter_packages._archive import MAX_ZIP_BYTES
from nymph_toolkit.adapter_packages._release_index import (
    INDEX_NAME, _INDEX_LIMIT, _RELEASE_LIMIT, _PublicRedirects, release_asset_url,
)
from tests.adapters.test_adapter_zip_catalog import CODE, MODULE, manifest

_VERSION = "1.18.0"
_BASE = "1.17.0"
_OFFICIAL = "nymph/toolkit"
_PARTNER = "partner/plugins"


def _archive(package, version, *, source="official", ntk=_VERSION, data_format="sqlite-1",
             python="3.12", migration=False, modified=False):
    data = manifest(package, source, python=python).replace(f'version = "{_BASE}"', f'version = "{version}"', 1)
    data = data.replace(f'ntk = ["{_BASE}"]', f'ntk = ["{ntk}"]')
    if modified:
        data = data.replace('ingest = "async"', 'fetch = "async"')
    buffer = BytesIO()
    with ZipFile(buffer, "w") as archive:
        archive.writestr("adapter.toml", data)
        archive.writestr(f"src/{MODULE}/__init__.py", CODE)
    zip_bytes = buffer.getvalue()
    return {"package": package, "version": version, "ntk": [ntk],
            "asset": f"{package}-{version}.zip", "sha256": sha256(zip_bytes).hexdigest(),
            "data_format": data_format, "migration": migration}, zip_bytes


class ReleaseResponses:
    def __init__(self):
        self.responses = {}
        self.listings = {}
        self.requests = []

    def publish(self, repository, tag, *archives, prerelease=False):
        entries = [entry for entry, _ in archives]
        self.listings.setdefault(repository, []).append({
            "tag_name": tag, "draft": False, "prerelease": prerelease,
            "assets": [{"name": name, "browser_download_url": "https://invalid.test/ignore"}
                       for name in [INDEX_NAME, *(entry["asset"] for entry in entries)]],
        })
        self.responses[release_asset_url(repository, tag, INDEX_NAME)] = json.dumps({
            "schema_version": 1, "packages": entries,
        }).encode()
        for entry, data in archives:
            self.responses[release_asset_url(repository, tag, entry["asset"])] = data

    def read(self, url, limit):
        self.requests.append(url)
        for repo, releases in self.listings.items():
            if url == f"https://api.github.com/repos/{repo}/releases?per_page=20&page=1":
                return json.dumps(releases[:20]).encode()
            if url == f"https://api.github.com/repos/{repo}/releases?per_page=20&page=2":
                return json.dumps(releases[20:]).encode()
        value = self.responses[url]
        if isinstance(value, Exception):
            raise value
        if len(value) > limit:
            raise ValueError("Oversized fixture response")
        return value


class AdapterReleaseIndexTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.catalog = AdapterCatalog(root, environment=Environment(_VERSION, "3.12", sys.platform))
        self.catalog.refresh()
        self.config = root / "ntk.toml"
        self.lock = root / "ntk.lock"
        self.lock.write_bytes(b"prior successful configuration")
        self.host = ReleaseResponses()

    def _configure(self, modules):
        config = f'schema_version = 1\n[sources.official]\nrepository = "{_OFFICIAL}"\n'
        config += f'[sources.partner]\nrepository = "{_PARTNER}"\n'
        for name, archive, label, alias, pinned in modules:
            index, data = archive
            (self.catalog.inbox / index["asset"]).write_bytes(data)
            pin = f'sha256 = "{index["sha256"]}"\n' if pinned else ""
            config += (f'[adapters.{name}]\npackage = "{index["package"]}"\nsource = "{label}"\n'
                       f'version = "{index["version"]}"\nplacement = "process"\n{pin}')
            if alias is not None:
                config += f'[updates.{name}]\nsource = "{alias}"\npolicy = "auto-compatible"\nbefore = "1.19.0"\n'
        self.config.write_text(config, encoding="utf-8")
        return config

    def test_selected_repositories_and_compatible_older_release_only(self):
        doc, manual = _archive("ntk.document", _BASE), _archive("ntk.calendar", _BASE)
        partner = _archive("vendor.reader", _BASE, source="third_party")
        pinned = _archive("vendor.fixed", _BASE, source="third_party")
        current = self._configure([
            ("document", doc, "official", "official", False),
            ("calendar", manual, "official", None, False),
            ("reader", partner, "third_party", "partner", False),
            ("fixed", pinned, "third_party", "partner", True),
        ])
        wrong_ntk = _archive("ntk.document", "1.18.6", ntk="1.19.0")
        migration = _archive("ntk.document", "1.18.5", data_format="sqlite-2", migration=True)
        changed = _archive("ntk.document", "1.18.2", modified=True)
        good = _archive("ntk.document", _VERSION)
        out_of_range = _archive("ntk.document", "1.19.0")
        prerelease = _archive("ntk.document", "1.18.9")
        other = _archive("ntk.calendar", _VERSION)
        partner_next = _archive("vendor.reader", "1.18.1", source="third_party")
        fixed_next = _archive("vendor.fixed", _VERSION, source="third_party")
        self.host.publish(_OFFICIAL, "v1.19.0", wrong_ntk, out_of_range, other)
        self.host.publish(_OFFICIAL, "test-candidate", prerelease, prerelease=True)
        self.host.publish(_OFFICIAL, "v1.18.6", migration, changed)
        self.host.publish(_OFFICIAL, "v1.18.0", good, other)
        self.host.publish(_OFFICIAL, "v1.17.0", doc, manual)
        self.host.publish(_PARTNER, "v1.18.0", partner_next, fixed_next)
        self.host.publish(_PARTNER, "v1.17.0", partner, pinned)
        result = {row.module_id: row for row in prepare_updates(self.catalog, reader=self.host.read)}
        self.assertEqual({name: row.status for name, row in result.items()}, {
            "document": "prepared", "calendar": "manual", "reader": "prepared", "fixed": "pinned",
        })
        self.assertEqual(result["document"].release, "v1.18.0")
        self.assertEqual(result["document"].sha256, good[0]["sha256"])
        self.assertEqual(result["reader"].repository, _PARTNER)
        self.assertEqual(result["reader"].version, "1.18.1")
        self.assertEqual(len(result["document"].details), 3)
        self.assertTrue(all(not any(name in url for name in (
            "invalid.test", wrong_ntk[0]["asset"], migration[0]["asset"],
            out_of_range[0]["asset"], prerelease[0]["asset"], other[0]["asset"], fixed_next[0]["asset"],
        )) for url in self.host.requests))
        self.assertEqual({item.manifest.version for item in self.catalog.refresh()[0]}, {_BASE, _VERSION, "1.18.1"})
        self.assertEqual(self.config.read_text(encoding="utf-8"), current)
        self.assertEqual(self.lock.read_bytes(), b"prior successful configuration")
        self.assertNotIn(MODULE, sys.modules)

    def test_download_failures_and_manifest_mismatch_leave_no_candidate_installed(self):
        base = _archive("ntk.document", _BASE)
        self._configure([("document", base, "official", "official", False)])
        self.host.publish(_OFFICIAL, "base", base)
        row, target = _archive("ntk.document", _VERSION)
        self.host.publish(_OFFICIAL, "target", (row, target))
        href = release_asset_url(_OFFICIAL, "target", row["asset"])
        for value, message in ((b"wrong bytes", "SHA-256"), (TimeoutError("Download interrupted"), "interrupted")):
            with self.subTest(message=message):
                self.host.responses[href] = value
                result, = prepare_updates(self.catalog, reader=self.host.read)
                self.assertEqual(result.status, "failed")
                self.assertIn(message, result.details[-1])
        wrong_manifest = _archive("ntk.document", _VERSION, source="third_party")
        self.host.listings[_OFFICIAL].pop()
        self.host.publish(_OFFICIAL, "wrong", wrong_manifest)
        result, = prepare_updates(self.catalog, reader=self.host.read)
        self.assertEqual(result.status, "failed")
        self.assertIn("declaration", result.details[-1])
        self.assertEqual([item.manifest.version for item in self.catalog.refresh()[0]], [_BASE])
        self.assertEqual(self.lock.read_bytes(), b"prior successful configuration")

    def test_truncated_release_asset_returns_failed_json_result(self):
        runtime_python = f"{sys.version_info.major}.{sys.version_info.minor}"
        base = _archive("ntk.document", _BASE, python=runtime_python)
        config = self._configure([("document", base, "official", "official", False)])
        self.host.publish(_OFFICIAL, "base", base)
        candidate, _ = _archive("ntk.document", _VERSION)
        self.host.publish(_OFFICIAL, "target", (candidate, b"unused"))
        target = release_asset_url(_OFFICIAL, "target", candidate["asset"])
        self.host.responses[target] = IncompleteRead(b"partial", 64)

        output = StringIO()
        with patch.object(
            adapter_cli, "prepare_updates",
            side_effect=lambda catalog: prepare_updates(catalog, reader=self.host.read),
        ), redirect_stdout(output):
            exit_code = adapter_cli.main(["--root", str(self.catalog.root), "prepare-updates"])

        self.assertEqual(exit_code, 2)
        result = json.loads(output.getvalue())
        self.assertEqual(set(result), {"updates"})
        self.assertEqual(len(result["updates"]), 1)
        self.assertEqual(result["updates"][0]["status"], "failed")
        self.assertIn("IncompleteRead", result["updates"][0]["details"][0])
        self.assertEqual(self.config.read_text(encoding="utf-8"), config)
        self.assertEqual(self.lock.read_bytes(), b"prior successful configuration")
        self.assertNotIn(MODULE, sys.modules)

    def test_oversized_index_and_release_listing_do_not_commit_any_candidate(self):
        base = _archive("ntk.document", _BASE)
        candidate = _archive("ntk.document", _VERSION)
        config = self._configure([("document", base, "official", "official", False)])
        self.host.publish(_OFFICIAL, "base", base)
        self.host.publish(_OFFICIAL, "candidate", candidate)

        for target, limit in ((INDEX_NAME, _INDEX_LIMIT), ("/releases?per_page=20&page=1", _RELEASE_LIMIT)):
            with self.subTest(target=target):
                seen_limits = []

                def reader(url, requested_limit):
                    if target == INDEX_NAME and url.endswith(INDEX_NAME):
                        seen_limits.append(requested_limit)
                        return b" " * (requested_limit + 1)
                    if target != INDEX_NAME and url.endswith(target):
                        seen_limits.append(requested_limit)
                        return b" " * (requested_limit + 1)
                    return self.host.read(url, requested_limit)

                result, = prepare_updates(self.catalog, reader=reader)
                self.assertEqual(seen_limits, [limit])
                self.assertEqual(result.status, "failed")
                self.assertIn("size limit", result.details[-1])
                installed, _ = self.catalog.refresh()
                self.assertEqual([item.manifest.version for item in installed], [_BASE])
                self.assertEqual(self.config.read_text(encoding="utf-8"), config)
                self.assertEqual(self.lock.read_bytes(), b"prior successful configuration")

    def test_oversized_candidate_zip_does_not_commit_any_candidate(self):
        base = _archive("ntk.document", _BASE)
        candidate = _archive("ntk.document", _VERSION)
        config = self._configure([("document", base, "official", "official", False)])
        self.host.publish(_OFFICIAL, "base", base)
        self.host.publish(_OFFICIAL, "candidate", candidate)
        target = release_asset_url(_OFFICIAL, "candidate", candidate[0]["asset"])
        seen_limits = []

        def reader(url, limit):
            if url == target:
                seen_limits.append(limit)
                return b"x" * (limit + 1)
            return self.host.read(url, limit)

        result, = prepare_updates(self.catalog, reader=reader)
        self.assertEqual(seen_limits, [MAX_ZIP_BYTES])
        self.assertEqual(result.status, "failed")
        self.assertIn("size limit", result.details[-1])
        installed, _ = self.catalog.refresh()
        self.assertEqual([item.manifest.version for item in installed], [_BASE])
        self.assertEqual(self.config.read_text(encoding="utf-8"), config)
        self.assertEqual(self.lock.read_bytes(), b"prior successful configuration")

    def test_oversized_listing_index_and_zip_leave_no_candidate_or_state_change(self):
        base = _archive("ntk.document", _BASE)
        candidate = _archive("ntk.document", _VERSION)
        authored = self._configure([("document", base, "official", "official", False)])
        self.host.publish(_OFFICIAL, "base", base)
        self.host.publish(_OFFICIAL, "candidate", candidate)
        listing_url = f"https://api.github.com/repos/{_OFFICIAL}/releases?per_page=20&page=1"
        index_url = release_asset_url(_OFFICIAL, "candidate", INDEX_NAME)
        zip_url = release_asset_url(_OFFICIAL, "candidate", candidate[0]["asset"])
        before_lock = self.lock.read_bytes()

        for label, oversized_url, limit in (
            ("release listing", listing_url, _RELEASE_LIMIT),
            ("adapter index", index_url, _INDEX_LIMIT),
            ("adapter ZIP", zip_url, MAX_ZIP_BYTES),
        ):
            seen_limits = []

            def read(url, response_limit):
                if url == oversized_url:
                    seen_limits.append(response_limit)
                    return b"x" * (limit + 1)
                return self.host.read(url, response_limit)

            with self.subTest(response=label):
                outcomes = prepare_updates(self.catalog, reader=read)
                self.assertEqual(seen_limits, [limit])
                self.assertEqual(outcomes[0].status, "failed")
                self.assertIn("size limit", outcomes[0].details[-1])
                installed, _ = self.catalog.refresh()
                self.assertEqual([item.manifest.version for item in installed], [_BASE])
                self.assertEqual(self.config.read_text(encoding="utf-8"), authored)
                self.assertEqual(self.lock.read_bytes(), before_lock)
                self.assertEqual(len(tuple(self.catalog.storage.rglob("adapter.zip"))), 1)
                self.assertFalse(any(
                    _VERSION in path.relative_to(self.catalog.storage).parts
                    or path.name.startswith(".stage-")
                    for path in self.catalog.storage.rglob("*")
                ))

    def test_pagination_and_ambiguous_baseline_fails_closed(self):
        base = _archive("ntk.document", _BASE)
        alternative = _archive("ntk.document", _BASE, modified=True)
        self._configure([("document", base, "official", "official", False)])
        for i in range(20):
            self.host.listings.setdefault(_OFFICIAL, []).append({
                "tag_name": f"empty-{i}", "assets": [], "draft": False, "prerelease": False,
            })
        self.host.publish(_OFFICIAL, "another", alternative)
        self.host.publish(_OFFICIAL, "baseline", base)
        result, = prepare_updates(self.catalog, reader=self.host.read)
        self.assertEqual(result.status, "review")
        self.assertIn("unambiguous", result.details[0])
        self.assertTrue(any("page=2" in href for href in self.host.requests))

    def test_manual_and_pinned_only_avoid_network_and_invalid_repo_is_rejected(self):
        base = _archive("ntk.document", _BASE)
        current = self._configure([("document", base, "official", "official", True)])
        result, = prepare_updates(self.catalog, reader=self.host.read)
        self.assertEqual(result.status, "pinned")
        self.assertEqual(self.host.requests, [])
        self.config.write_text(current.replace(_OFFICIAL, "https://github.com/nymph/toolkit"), encoding="utf-8")
        with self.assertRaises(AdapterPlanError):
            prepare_updates(self.catalog, reader=self.host.read)

    def test_github_asset_redirects_are_https_only_and_host_bounded(self):
        policy = _PublicRedirects()
        asset = Request(release_asset_url(_OFFICIAL, "tag", "a.zip"))
        good = "https://release-assets.githubusercontent.com/example?bounded=yes"
        self.assertEqual(policy.redirect_request(asset, None, 302, "found", {}, good).full_url, good)
        for url in ("http://release-assets.githubusercontent.com/example",
                    "https://release-assets.githubusercontent.com.invalid.test/a",
                    "https://user@release-assets.githubusercontent.com/a", "https://127.0.0.1/a"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                policy.redirect_request(asset, None, 302, "found", {}, url)
