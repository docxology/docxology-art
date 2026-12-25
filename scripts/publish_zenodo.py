#!/usr/bin/env python3
"""Publish a prepared docxology-art deposit to Zenodo.

This is a small standard-library client for the Zenodo REST API.  It updates
draft metadata from ``.zenodo.json``, uploads release files to the draft's
bucket, and optionally publishes the record.  Credentials are read only from
``ZENODO_TOKEN``; the token is never printed or written to disk.

The deposit id is read from ``--deposit-id`` or, when that is absent, from
``.cache/zenodo-deposit.json``.  A missing cache file is ignored.  Relative
paths are resolved against the repository root.

Set ``ZENODO_TOKEN`` in the environment (never in a file or command line).
Typical use::

    python3 scripts/publish_zenodo.py --status
    python3 scripts/publish_zenodo.py \\
        --upload release/docxology-art-v1.0.0.zip \\
        --upload docs/manuscript/output/pdf/docxology-art_combined.pdf \\
        --publish

The order of operations is fixed and intentional: metadata update, bucket
uploads, then publication.
"""

from __future__ import annotations

import argparse
import http.client
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
DEPOSIT_CACHE = REPO_ROOT / ".cache" / "zenodo-deposit.json"
API_BASE = "https://zenodo.org/api"
USER_AGENT = "docxology-art-publish/1.0 (+https://github.com/docxology/docxology-art)"
DEFAULT_TIMEOUT = 120.0
CHUNK_SIZE = 1 << 20
_ID_RE = re.compile(r"/(?:records?|deposits?|depositions|draft)/([0-9]+)(?:/|$)")


class PublishError(Exception):
    """A user-facing publishing failure."""


def _format_bytes(value: int) -> str:
    size = float(value)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024 or unit == "TB":
            return f"{int(size)} B" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return f"{value} B"


def _redact(text: str, token: str) -> str:
    if token:
        text = text.replace(token, "[REDACTED]")
    return " ".join(text.split())


def _response_detail(raw: bytes, token: str) -> str:
    text = raw.decode("utf-8", "replace").strip()
    if not text:
        return "empty response body"
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        return _redact(text, token)[:1200]
    if not isinstance(payload, dict):
        return _redact(text, token)[:1200]
    parts: list[str] = []
    message = payload.get("message")
    if message:
        parts.append(str(message))
    errors = payload.get("errors")
    if errors:
        items = errors if isinstance(errors, list) else [errors]
        for item in items:
            if isinstance(item, dict):
                field = item.get("field", [])
                if isinstance(field, list):
                    field = ".".join(str(part) for part in field if part)
                detail = item.get("message") or item.get("detail") or item
                parts.append(f"{field}: {detail}".strip(": "))
            else:
                parts.append(str(item))
    if parts:
        return _redact("; ".join(parts), token)[:1200]
    return _redact(text, token)[:1200]


def _request(
    method: str,
    url: str,
    token: str,
    *,
    payload: dict[str, Any] | None = None,
    timeout: float = DEFAULT_TIMEOUT,
) -> dict[str, Any]:
    headers = {"Accept": "application/json", "User-Agent": USER_AGENT}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data: bytes | None = None
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read()
    except urllib.error.HTTPError as exc:
        detail = _response_detail(exc.read(), token)
        raise PublishError(f"{method} {url} returned HTTP {exc.code}: {detail}") from None
    except urllib.error.URLError as exc:
        reason = getattr(exc, "reason", exc)
        raise PublishError(f"cannot reach Zenodo at {url}: {reason}") from None
    except TimeoutError:
        raise PublishError(f"request timed out: {method} {url}") from None
    except OSError as exc:
        raise PublishError(f"request failed: {method} {url}: {exc}") from None
    if not raw:
        return {}
    try:
        parsed = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise PublishError(f"{method} {url} returned non-JSON data: {exc}") from None
    if not isinstance(parsed, dict):
        raise PublishError(f"{method} {url} returned an unexpected JSON document")
    return parsed


def _token() -> str:
    value = os.environ.get("ZENODO_TOKEN", "").strip()
    if not value:
        raise PublishError(
            "ZENODO_TOKEN is not set. Export a Zenodo personal access token in the "
            "environment; tokens are never read from flags or files."
        )
    return value


def _clean_deposit_id(value: object) -> str:
    text = str(value).strip().rstrip("/")
    if text.isdigit():
        return text
    match = _ID_RE.search(text)
    if match:
        return match.group(1)
    raise PublishError(
        f"invalid deposit id {value!r}: expected digits or a Zenodo record URL"
    )


def _cached_deposit_id(path: Path) -> str | None:
    try:
        raw = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise PublishError(f"cannot read deposit cache {path}: {exc}") from None
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise PublishError(f"deposit cache {path} is not valid JSON: {exc}") from None
    if isinstance(payload, dict):
        for key in ("deposit_id", "record_id", "id"):
            value = payload.get(key)
            if value not in (None, ""):
                return _clean_deposit_id(value)
        for key in ("deposit", "draft", "record"):
            nested = payload.get(key)
            if isinstance(nested, dict):
                for nested_key in ("deposit_id", "record_id", "id"):
                    value = nested.get(nested_key)
                    if value not in (None, ""):
                        return _clean_deposit_id(value)
    elif isinstance(payload, (str, int)):
        return _clean_deposit_id(payload)
    raise PublishError(
        f"deposit cache {path} does not contain a deposit_id; "
        "pass --deposit-id explicitly"
    )


def _resolve_deposit_id(cli_value: str | None) -> str:
    if cli_value:
        return _clean_deposit_id(cli_value)
    cached = _cached_deposit_id(DEPOSIT_CACHE)
    if cached:
        return cached
    raise PublishError(
        "no deposit id: pass --deposit-id or create "
        f"{DEPOSIT_CACHE.relative_to(REPO_ROOT)}"
    )


def _resolve_path(value: str) -> Path:
    candidate = Path(value).expanduser()
    return candidate if candidate.is_absolute() else REPO_ROOT / candidate


def _load_metadata(path: Path) -> dict[str, Any]:
    try:
        raw = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise PublishError(f"metadata file not found: {path}") from None
    except OSError as exc:
        raise PublishError(f"cannot read metadata file {path}: {exc}") from None
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise PublishError(f"metadata file {path} is not valid JSON: {exc}") from None
    if not isinstance(payload, dict):
        raise PublishError(f"metadata file {path} must contain a JSON object")
    missing = [
        key
        for key in ("title", "creators", "description", "license", "upload_type")
        if not payload.get(key)
    ]
    if missing:
        raise PublishError(
            f"metadata file {path} is missing required field(s): {', '.join(missing)}"
        )
    if not isinstance(payload["creators"], list):
        raise PublishError(f"metadata file {path}: creators must be a list")
    return payload


def _get_deposition(
    api_base: str, deposit_id: str, token: str, timeout: float
) -> dict[str, Any]:
    draft = _request(
        "GET",
        f"{api_base}/deposit/depositions/{deposit_id}",
        token,
        timeout=timeout,
    )
    if not draft.get("links"):
        raise PublishError(f"draft {deposit_id} did not return API links")
    return draft


def _update_metadata(
    api_base: str,
    deposit_id: str,
    token: str,
    metadata: dict[str, Any],
    timeout: float,
) -> dict[str, Any]:
    draft = _get_deposition(api_base, deposit_id, token, timeout)
    links = draft.get("links") or {}
    self_url = links.get("self") or f"{api_base}/deposit/depositions/{deposit_id}"
    updated = _request(
        "PUT",
        self_url,
        token,
        payload={"metadata": metadata},
        timeout=timeout,
    )
    if not updated.get("links"):
        updated = _get_deposition(api_base, deposit_id, token, timeout)
    print(
        f"updated metadata for draft {deposit_id} "
        f"(version {metadata.get('version', 'unspecified')})"
    )
    return updated


def _upload_file(
    bucket_url: str, path: Path, token: str, timeout: float
) -> None:
    if not path.is_file():
        raise PublishError(f"upload path is not a file: {path}")
    size = path.stat().st_size
    if size <= 0:
        raise PublishError(f"refusing to upload empty file: {path}")

    parts = urllib.parse.urlsplit(bucket_url)
    host = (parts.hostname or "").lower()
    if parts.scheme != "https" or not host:
        raise PublishError(f"draft bucket URL is not an HTTPS URL: {bucket_url}")
    if host != "zenodo.org" and not host.endswith(".zenodo.org"):
        raise PublishError(f"refusing to send uploads outside Zenodo: {bucket_url}")
    target = parts.path.rstrip("/") + "/" + urllib.parse.quote(path.name, safe="")
    if parts.query:
        target += "?" + parts.query
    content_type = "application/octet-stream"

    connection = http.client.HTTPSConnection(
        parts.hostname, parts.port, timeout=timeout
    )
    try:
        connection.putrequest("PUT", target, skip_accept_encoding=True)
        connection.putheader("Authorization", f"Bearer {token}")
        connection.putheader("User-Agent", USER_AGENT)
        connection.putheader("Content-Type", content_type)
        connection.putheader("Content-Length", str(size))
        connection.endheaders()
        with path.open("rb") as handle:
            while True:
                chunk = handle.read(CHUNK_SIZE)
                if not chunk:
                    break
                connection.send(chunk)
        response = connection.getresponse()
        body = response.read()
        status = response.status
    except (OSError, http.client.HTTPException) as exc:
        raise PublishError(f"upload failed for {path}: {exc}") from None
    finally:
        try:
            connection.close()
        except OSError:
            pass

    if status not in (200, 201, 204):
        detail = _response_detail(body, token)
        raise PublishError(f"upload of {path} returned HTTP {status}: {detail}")
    print(f"uploaded {path.name} ({_format_bytes(size)})")


def _publish(
    api_base: str, deposit_id: str, token: str, timeout: float
) -> dict[str, Any]:
    draft = _get_deposition(api_base, deposit_id, token, timeout)
    links = draft.get("links") or {}
    publish_url = links.get("publish") or f"{api_base}/deposit/depositions/{deposit_id}/actions/publish"
    record = _request("POST", publish_url, token, timeout=timeout)
    doi = (
        record.get("doi") or record.get("conceptdoi")
        if isinstance(record, dict)
        else None
    )
    if doi:
        print(f"published deposit {deposit_id} with DOI {doi}")
    else:
        print(f"published deposit {deposit_id}")
    return record


def _status_payload(
    api_base: str, deposit_id: str, token: str, timeout: float
) -> dict[str, Any]:
    draft = _get_deposition(api_base, deposit_id, token, timeout)
    raw_metadata = draft.get("metadata")
    metadata = raw_metadata if isinstance(raw_metadata, dict) else {}
    links = draft.get("links") or {}
    prereserve = metadata.get("prereserve_doi")
    reserved_doi = prereserve.get("doi") if isinstance(prereserve, dict) else None
    concept_record_id = draft.get("conceptrecid")
    concept_doi = draft.get("conceptdoi") or draft.get("concept_doi")
    if not concept_doi and concept_record_id:
        concept_doi = f"10.5281/zenodo.{concept_record_id}"
    files: list[dict[str, Any]] = []
    raw_files = draft.get("files")
    if isinstance(raw_files, list):
        for item in raw_files:
            if isinstance(item, str):
                files.append({"name": item, "bytes": None})
                continue
            if not isinstance(item, dict):
                continue
            files.append(
                {
                    "name": item.get("key")
                    or item.get("filename")
                    or item.get("id"),
                    "bytes": item.get("size", item.get("filesize")),
                }
            )
    files.sort(key=lambda entry: str(entry.get("name") or ""))

    state = str(draft.get("state") or "")
    published = bool(draft.get("submitted")) or state in {"done", "published"}
    summary: dict[str, Any] = {
        "deposit_id": str(draft.get("id", deposit_id)),
        "status": "published" if published else "draft",
        "state": draft.get("state"),
        "submitted": draft.get("submitted"),
        "title": metadata.get("title"),
        "version": metadata.get("version"),
        "license": metadata.get("license"),
        "doi": draft.get("doi") or reserved_doi,
        "concept_doi": concept_doi,
        "files": files,
    }
    public_links = {}
    for key in ("self_html", "html", "doi", "publish"):
        value = links.get(key)
        if value:
            public_links[key] = value
    if public_links:
        summary["links"] = public_links
    return summary


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Update, upload, and publish a docxology-art Zenodo draft."
    )
    parser.add_argument(
        "--deposit-id",
        help="Zenodo draft/record id; defaults to .cache/zenodo-deposit.json",
    )
    parser.add_argument(
        "--metadata",
        default=".zenodo.json",
        help="deposit metadata JSON, resolved against the repository root",
    )
    parser.add_argument(
        "--upload",
        action="append",
        default=[],
        metavar="PATH",
        help="release file to upload to the draft bucket; repeatable",
    )
    parser.add_argument(
        "--publish",
        action="store_true",
        help="publish the draft after metadata and uploads are complete",
    )
    parser.add_argument(
        "--status",
        action="store_true",
        help="print draft metadata, files, and links without changing the draft",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=DEFAULT_TIMEOUT,
        help=f"per-request timeout in seconds (default: {DEFAULT_TIMEOUT:g})",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.status and (args.upload or args.publish):
            raise PublishError("--status cannot be combined with --upload or --publish")
        if args.timeout <= 0:
            raise PublishError("--timeout must be positive")
        token = _token()
        deposit_id = _resolve_deposit_id(args.deposit_id)

        if args.status:
            summary = _status_payload(API_BASE, deposit_id, token, args.timeout)
            print(json.dumps(summary, indent=2, ensure_ascii=False))
            return 0

        metadata_path = _resolve_path(args.metadata)
        metadata = _load_metadata(metadata_path)
        draft = _update_metadata(
            API_BASE, deposit_id, token, metadata, args.timeout
        )
        links = draft.get("links") or {}
        bucket_url = links.get("bucket")
        if args.upload and not bucket_url:
            raise PublishError(f"draft {deposit_id} did not return a file bucket URL")

        seen_paths: set[Path] = set()
        seen_names: set[str] = set()
        uploads: list[Path] = []
        for raw_path in args.upload:
            path = _resolve_path(raw_path)
            if path in seen_paths:
                raise PublishError(f"duplicate --upload path: {path}")
            if path.name in seen_names:
                raise PublishError(
                    f"duplicate upload filename {path.name!r}; remote files are "
                    "addressed by name"
                )
            seen_paths.add(path)
            seen_names.add(path.name)
            uploads.append(path)
        for path in uploads:
            _upload_file(bucket_url, path, token, args.timeout)

        if args.publish:
            _publish(API_BASE, deposit_id, token, args.timeout)
        else:
            print(json.dumps(_status_payload(API_BASE, deposit_id, token, args.timeout),
                             indent=2, ensure_ascii=False))
            print("draft remains unpublished; rerun with --publish when final.")
        return 0
    except PublishError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("interrupted", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
