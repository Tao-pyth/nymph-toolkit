"""Read the bounded public adapter indexes on an explicitly registered GitHub repository."""

# SPDX-License-Identifier: Apache-2.0
from dataclasses import dataclass
import json
import re
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from ._manifest import VERSION, _NAME, _PACKAGE, _match, _table, _unique

INDEX_NAME = "ntk-adapter-index.json"
_INDEX_LIMIT = 64 * 1024
_RELEASE_LIMIT = 1024 * 1024
_PAGE_SIZE = 20
_PAGES = 5
_DIGEST = re.compile(r"[0-9a-f]{64}\Z")
_FILE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,119}\Z")
_DELIVERY = {"release-assets.githubusercontent.com", "objects.githubusercontent.com"}


def release_asset_url(repository, tag, asset):
    return f"https://github.com/{repository}/releases/download/{tag}/{asset}"


class _PublicRedirects(HTTPRedirectHandler):
    def redirect_request(self, request, file, code, message, headers, newurl):
        source = urlsplit(request.full_url)
        destination = urlsplit(newurl)
        if (source.hostname not in {"github.com", *_DELIVERY}
                or not source.path or destination.scheme != "https"
                or destination.netloc not in _DELIVERY or not destination.path or destination.fragment):
            raise ValueError("GitHub redirect destination is outside the public asset delivery hosts")
        return super().redirect_request(request, file, code, message, headers, newurl)


def fetch_public(url, limit):
    request = Request(url, headers={"User-Agent": "nymph-toolkit-adapter-updates", "Accept": "*/*"})
    opener = build_opener(ProxyHandler({}), _PublicRedirects())
    with opener.open(request, timeout=8) as response:
        encoded = response.read(limit + 1)
    if len(encoded) > limit:
        raise ValueError("Published response exceeds its size limit")
    return encoded


def _object(rows):
    value = dict(rows)
    if len(value) != len(rows):
        raise ValueError("Repeated field in published Release JSON")
    return value


def _json(reader, url, limit):
    encoded = reader(url, limit)
    if type(encoded) is not bytes or len(encoded) > limit:
        raise ValueError("Published response exceeds its size limit")
    return json.loads(encoded.decode("utf-8"), object_pairs_hook=_object)


@dataclass(frozen=True)
class PublishedAdapter:
    package: str
    version: str
    asset: str
    sha256: str
    ntk: tuple[str, ...]
    data_format: str
    migration: bool
    tag: str


def _index(reader, repository, tag, assets):
    url = release_asset_url(repository, tag, INDEX_NAME)
    document = _json(reader, url, _INDEX_LIMIT)
    _table(document, {"schema_version", "packages"}, set(), "published adapter index")
    schema, items = document["schema_version"], document["packages"]
    if type(schema) is not int or schema != 1 or type(items) is not list or not 1 <= len(items) <= 64:
        raise ValueError("Invalid published adapter index")
    rows = []
    for item in items:
        _table(item, {"package", "version", "asset", "sha256", "ntk", "data_format", "migration"},
               set(), "published adapter")
        asset = _match(item["asset"], _FILE, "ZIP asset")
        compatible = item["ntk"]
        if (asset not in assets or not asset.endswith(".zip") or type(item["migration"]) is not bool
                or type(compatible) is not list or not 1 <= len(compatible) <= 32):
            raise ValueError("An index entry must reference an attached ZIP and valid compatibility")
        rows.append(PublishedAdapter(
            _match(item["package"], _PACKAGE, "package"), _match(item["version"], VERSION, "version"), asset,
            _match(item["sha256"], _DIGEST, "ZIP SHA-256"),
            _unique((_match(v, VERSION, "compatible NTK version") for v in compatible), "compatible NTK version"),
            _match(item["data_format"], _NAME, "data format"), item["migration"], tag,
        ))
    _unique(((row.package, row.version) for row in rows), "package and version")
    _unique((row.asset for row in rows), "ZIP asset")
    return rows


def public_adapters(repository, reader):
    rows = []
    for page in range(1, _PAGES + 1):
        url = f"https://api.github.com/repos/{repository}/releases?per_page={_PAGE_SIZE}&page={page}"
        releases = _json(reader, url, _RELEASE_LIMIT)
        if type(releases) is not list or len(releases) > _PAGE_SIZE:
            raise ValueError("Invalid public Release listing")
        for release in releases:
            if type(release) is not dict or any(type(release.get(name)) is not bool for name in ("draft", "prerelease")):
                raise ValueError("Invalid public Release status")
            if release["draft"] or release["prerelease"]:
                continue
            assets = release.get("assets")
            if type(assets) is not list or any(type(asset) is not dict for asset in assets):
                raise ValueError("Invalid public Release asset listing")
            index_count = sum(asset.get("name") == INDEX_NAME for asset in assets)
            if index_count > 1:
                raise ValueError("Duplicate index attachment in a Release")
            if index_count == 1:
                tag = _match(release.get("tag_name"), _FILE, "Release tag")
                names = _unique((asset.get("name") for asset in assets if type(asset.get("name")) is str), "asset name")
                rows.extend(_index(reader, repository, tag, names))
        if len(releases) < _PAGE_SIZE:
            break
    return rows
