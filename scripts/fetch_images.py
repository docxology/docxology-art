#!/usr/bin/env python3
"""Download the high-resolution archive and its grid thumbnails.

The stage is deliberately resumable: every finished artwork is recorded in
``data/image-manifest.json`` through an atomic write, so an interrupted run
continues where it stopped.  Candidate URLs come from the untouched Flickr
``sizes`` map; a missing tier falls back to the next preferred label before the
artwork is considered a failure.
"""

from __future__ import annotations

import argparse
import hashlib
import http.client
import os
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

try:  # imported as ``scripts.fetch_images`` by the tests
    from . import common, image_probe
except ImportError:  # direct execution: ``python3 scripts/fetch_images.py``
    import common
    import image_probe

SCHEMA_VERSION = "docxology-art.images.v1"
USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36 "
    "docxology-art-fetch/1.0"
)
CHUNK_SIZE = 1 << 16
FALLBACK_STATUS = frozenset({403, 404, 410})
BACKOFF_BASE = 0.5
BACKOFF_MAX = 8.0
RATE_LIMIT_STATUS = 429
RATE_LIMIT_MIN_ATTEMPTS = 6
RATE_LIMIT_BASE_DELAY = 5.0
RATE_LIMIT_MAX_DELAY = 60.0


class CandidateUnavailable(Exception):
    """The candidate URL exists but does not serve a usable image."""


class DownloadFailed(Exception):
    """A candidate repeatedly failed for a transient reason."""


class RateLimited(Exception):
    """The candidate stayed rate-limited after its retry budget."""


class ThumbnailError(Exception):
    """A local thumbnail could not be generated or read."""


class ImageFetchError(Exception):
    """Every candidate for one artwork failed."""


class _TransientHTTP(Exception):
    """A retryable non-2xx HTTP response."""


class _RateLimitedResponse(Exception):
    """A 429 response carrying its advertised retry delay."""

    def __init__(self, retry_after: float | None):
        super().__init__("HTTP 429")
        self.retry_after = retry_after


class RequestThrottle:
    """Serialize request starts with a minimum spacing across threads."""

    def __init__(self, min_interval: float, *, clock=None, sleep=None):
        self.min_interval = max(0.0, float(min_interval))
        self._clock = clock or time.monotonic
        self._sleep = sleep or time.sleep
        self._lock = threading.Lock()
        self._next_at = 0.0

    def wait(self) -> None:
        if self.min_interval <= 0:
            return
        with self._lock:
            now = self._clock()
            if self._next_at > now:
                self._sleep(self._next_at - now)
                now = self._clock()
            self._next_at = now + self.min_interval


class RateLimitCooldown:
    """A process-wide 429 cooldown shared by every worker."""

    def __init__(self, seconds: float, *, clock=None, sleep=None):
        self.seconds = max(0.0, float(seconds))
        self._clock = clock or time.monotonic
        self._sleep = sleep or time.sleep
        self._lock = threading.Lock()
        self._not_before = 0.0

    def penalize(self, retry_after: float | None = None) -> None:
        delay = max(self.seconds, retry_after or 0.0)
        with self._lock:
            now = self._clock()
            self._not_before = max(self._not_before, now + delay)

    def wait(self) -> None:
        while True:
            with self._lock:
                now = self._clock()
                delay = self._not_before - now
            if delay <= 0:
                return
            self._sleep(delay)


# ---------------------------------------------------------------------------
# Network


def open_url(url: str, timeout: float):
    """Open ``url``; tests replace this helper with an in-memory response."""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    return urllib.request.urlopen(request, timeout=timeout)


def _response_status(response: object) -> int:
    status = getattr(response, "status", None)
    if status is None:
        getcode = getattr(response, "getcode", None)
        if callable(getcode):
            status = getcode()
    try:
        value = int(status)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return 200
    return value if value >= 100 else 200


def _remove(path: Path) -> None:
    try:
        path.unlink()
    except FileNotFoundError:
        pass
    except OSError:
        pass


def _close_quietly(response: object) -> None:
    close = getattr(response, "close", None)
    if callable(close):
        try:
            close()
        except Exception:
            pass


def _describe(error: BaseException) -> str:
    text = str(error).strip()
    return text or error.__class__.__name__


def _headers_value(headers: object, name: str) -> object | None:
    if headers is None:
        return None
    getter = getattr(headers, "get", None)
    if not callable(getter):
        return None
    value = getter(name)
    if value is None:
        value = getter(name.lower())
    return value


def _retry_after_seconds(headers: object) -> float | None:
    """Parse an HTTP ``Retry-After`` delay in seconds, or return ``None``."""
    value = _headers_value(headers, "Retry-After")
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        return max(0.0, float(text))
    except ValueError:
        pass
    try:
        when = parsedate_to_datetime(text)
    except (TypeError, ValueError, OverflowError):
        return None
    if when is None:
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return max(0.0, (when - datetime.now(timezone.utc)).total_seconds())


def _rate_limit_delay(attempt: int, retry_after: float | None) -> float:
    if retry_after is not None:
        return retry_after
    return min(RATE_LIMIT_BASE_DELAY * (2 ** (attempt - 1)), RATE_LIMIT_MAX_DELAY)


def _rate_limited_error(attempts: int) -> RateLimited:
    return RateLimited(f"HTTP 429 after {attempts} attempt(s)")


def resize_thumbnail(source: str | Path, destination: str | Path) -> None:
    """Generate a 640px thumbnail from ``source`` with macOS ``sips``."""
    target = Path(destination)
    target.parent.mkdir(parents=True, exist_ok=True)
    command = ["sips", "-Z", "640", str(source), "--out", str(target)]
    try:
        completed = subprocess.run(command, capture_output=True, check=False)
    except FileNotFoundError:
        raise ThumbnailError("sips is unavailable") from None
    except OSError as exc:
        raise ThumbnailError(f"cannot run sips: {_describe(exc)}") from None
    if completed.returncode != 0:
        detail = completed.stderr or b""
        if isinstance(detail, bytes):
            message = detail.decode("utf-8", "replace").strip()
        else:
            message = str(detail).strip()
        if message:
            raise ThumbnailError(f"sips exited {completed.returncode}: {message}")
        raise ThumbnailError(f"sips exited {completed.returncode}")
    if not target.is_file():
        raise ThumbnailError("sips produced no thumbnail")


def _local_thumbnail_metadata(path: str | Path) -> dict[str, object]:
    target = Path(path)
    image_format = image_probe.detect_format(target)
    dimensions = image_probe.image_dimensions(target)
    if not image_format or dimensions is None:
        raise ThumbnailError("generated thumbnail is not a readable image")
    try:
        size = target.stat().st_size
        digest = common.sha256_file(target)
    except OSError as exc:
        raise ThumbnailError(f"cannot read generated thumbnail: {_describe(exc)}") from None
    width, height = dimensions
    return {
        "width": width,
        "height": height,
        "bytes": size,
        "sha256": digest,
        "format": image_format,
    }


def download_candidate(
    url: str,
    destination: str | Path,
    *,
    timeout: float,
    retries: int,
    throttle: RequestThrottle | None = None,
    cooldown: RateLimitCooldown | None = None,
    publish: bool = True,
) -> dict[str, object]:
    """Download one candidate image into ``destination`` or raise.

    The body is written to a sibling ``.part`` file, validated with
    ``image_probe``, hashed, and only then moved into place.  A fallback status
    or an unreadable body raises :class:`CandidateUnavailable` (try the next
    label); transport errors are retried with bounded exponential backoff.

    HTTP 429 is handled separately: it never falls back to another candidate.
    Each retry gets the server's ``Retry-After`` or a 5..60 second exponential
    delay, for at least six attempts, before raising :class:`RateLimited`.
    With ``publish=False`` the validated part file is left for the caller to
    move into place after every image for the artwork has succeeded.
    """
    target = Path(destination)
    part = target.with_name(target.name + ".part")
    transient_attempts = 0
    rate_limit_attempts = 0
    rate_limit_budget = max(retries + 1, RATE_LIMIT_MIN_ATTEMPTS)
    last_error = "unknown error"
    completed = False
    try:
        while True:
            if cooldown is not None:
                cooldown.wait()
            if throttle is not None:
                throttle.wait()
            try:
                with open_url(url, timeout) as response:
                    status = _response_status(response)
                    if status == RATE_LIMIT_STATUS:
                        retry_after = _retry_after_seconds(
                            getattr(response, "headers", None)
                        )
                        if cooldown is not None:
                            cooldown.penalize(retry_after)
                        raise _RateLimitedResponse(retry_after)
                    if status in FALLBACK_STATUS:
                        raise CandidateUnavailable(f"HTTP {status}")
                    if status >= 400:
                        raise _TransientHTTP(f"HTTP {status}")
                    digest = hashlib.sha256()
                    size = 0
                    with part.open("wb") as handle:
                        while True:
                            chunk = response.read(CHUNK_SIZE)
                            if not chunk:
                                break
                            handle.write(chunk)
                            digest.update(chunk)
                            size += len(chunk)
                image_format = image_probe.detect_format(part)
                dimensions = image_probe.image_dimensions(part)
                if not image_format or dimensions is None:
                    raise CandidateUnavailable("response body is not a readable image")
                width, height = dimensions
                details: dict[str, object] = {
                    "width": width,
                    "height": height,
                    "bytes": size,
                    "sha256": digest.hexdigest(),
                    "format": image_format,
                }
                if publish:
                    os.replace(part, target)
                else:
                    details["part"] = str(part)
                completed = True
                return details
            except _RateLimitedResponse as exc:
                _remove(part)
                rate_limit_attempts += 1
                if rate_limit_attempts >= rate_limit_budget:
                    raise _rate_limited_error(rate_limit_attempts) from None
                time.sleep(_rate_limit_delay(rate_limit_attempts, exc.retry_after))
                continue
            except CandidateUnavailable:
                _remove(part)
                raise
            except urllib.error.HTTPError as exc:
                status = int(getattr(exc, "code", 0) or 0)
                if status == RATE_LIMIT_STATUS:
                    retry_after = _retry_after_seconds(
                        getattr(exc, "headers", None)
                    )
                    if cooldown is not None:
                        cooldown.penalize(retry_after)
                    _close_quietly(exc)
                    _remove(part)
                    rate_limit_attempts += 1
                    if rate_limit_attempts >= rate_limit_budget:
                        raise _rate_limited_error(rate_limit_attempts) from None
                    time.sleep(
                        _rate_limit_delay(rate_limit_attempts, retry_after)
                    )
                    continue
                _close_quietly(exc)
                _remove(part)
                if status in FALLBACK_STATUS:
                    raise CandidateUnavailable(f"HTTP {status}") from None
                last_error = f"HTTP {status}" if status else "HTTP error"
            except _TransientHTTP as exc:
                _remove(part)
                last_error = _describe(exc)
            except (urllib.error.URLError, http.client.HTTPException, OSError) as exc:
                _remove(part)
                last_error = _describe(exc)
            if transient_attempts >= retries:
                raise DownloadFailed(f"{last_error} after {transient_attempts + 1} attempt(s)")
            delay = min(BACKOFF_BASE * (2**transient_attempts), BACKOFF_MAX)
            transient_attempts += 1
            time.sleep(delay)
    finally:
        # No code path may leave a partial body behind, successful or not.
        if not completed:
            _remove(part)


# ---------------------------------------------------------------------------
# Candidate selection


def _https_urls(sizes: dict, labels: tuple[str, ...]) -> list[tuple[str, str]]:
    candidates: list[tuple[str, str]] = []
    for label in labels:
        url = sizes.get(label)
        if isinstance(url, str) and url.startswith(("http://", "https://")):
            candidates.append((label, url))
    return candidates


def highres_candidates(record: dict, tier: str) -> list[tuple[str, str]]:
    """Ordered ``(label, url)`` pairs available at ``tier`` for one artwork."""
    labels = common.TIER_PREFERENCE[tier]
    sizes = record.get("sizes")
    return _https_urls(sizes if isinstance(sizes, dict) else {}, labels)


def thumb_candidates(record: dict) -> list[tuple[str, str]]:
    sizes = record.get("sizes")
    return _https_urls(sizes if isinstance(sizes, dict) else {}, common.THUMB_PREFERENCE)


def _tier_rank(label: object, tier: str) -> int | None:
    if not isinstance(label, str):
        return None
    try:
        return common.TIER_PREFERENCE[tier].index(label)
    except ValueError:
        return None


def _tier_is_higher(candidate: object, existing: object, tier: str) -> bool:
    candidate_rank = _tier_rank(candidate, tier)
    existing_rank = _tier_rank(existing, tier)
    if candidate_rank is None or existing_rank is None:
        return False
    return candidate_rank < existing_rank


def _entry_needs_upgrade(
    entry: object, candidates: list[tuple[str, str]], tier: str
) -> bool:
    if not isinstance(entry, dict) or not candidates:
        return False
    return _tier_is_higher(candidates[0][0], entry.get("tier"), tier)


def _first_working(
    candidates: list[tuple[str, str]],
    destination: Path,
    *,
    timeout: float,
    retries: int,
    throttle: RequestThrottle | None = None,
    cooldown: RateLimitCooldown | None = None,
    publish: bool = True,
) -> dict[str, object]:
    reasons: list[str] = []
    for label, url in candidates:
        try:
            details = download_candidate(
                url,
                destination,
                timeout=timeout,
                retries=retries,
                throttle=throttle,
                cooldown=cooldown,
                publish=publish,
            )
        except (CandidateUnavailable, DownloadFailed) as exc:
            reasons.append(f"{label}: {_describe(exc)}")
            continue
        except RateLimited as exc:
            raise RateLimited(f"{label}: {_describe(exc)}") from None
        details["tier"] = label
        details["source_url"] = url
        return details
    if not reasons:
        raise ImageFetchError("no candidate URL")
    raise ImageFetchError("; ".join(reasons))


# ---------------------------------------------------------------------------
# Manifest


class ManifestStore:
    """Thread-safe manifest accumulator with atomic writes."""

    def __init__(self, path: str | Path, tier: str, artwork_ids: set[str]):
        self.path = Path(path)
        self.tier = tier
        self._artwork_ids = artwork_ids
        self._lock = threading.Lock()
        existing = common.read_json(self.path, default=None)
        if not isinstance(existing, dict):
            existing = None
        self._last_written = existing
        images = existing.get("images") if existing else None
        self._images: dict[str, dict] = {}
        if isinstance(images, dict):
            self._images = {
                str(key): value
                for key, value in images.items()
                if isinstance(value, dict)
            }
        self._failures: dict[str, str] = {}
        failures = existing.get("failures") if existing else None
        if isinstance(failures, list):
            for item in failures:
                if not isinstance(item, dict) or item.get("id") is None:
                    continue
                photo_id = str(item["id"])
                if photo_id in artwork_ids:
                    self._failures[photo_id] = str(item.get("error") or "unknown error")

    # -- reads ------------------------------------------------------------

    def entry(self, photo_id: str) -> dict | None:
        with self._lock:
            return self._images.get(photo_id)

    def totals(self) -> tuple[int, int]:
        with self._lock:
            return self._totals_locked()

    # -- writes -----------------------------------------------------------

    def record_success(self, photo_id: str, entry: dict) -> None:
        with self._lock:
            self._images[photo_id] = entry
            self._failures.pop(photo_id, None)
            self._write_locked()

    def record_failure(self, photo_id: str, error: str) -> None:
        with self._lock:
            self._failures[photo_id] = error or "unknown error"
            self._write_locked()

    def clear_failure(self, photo_id: str) -> None:
        with self._lock:
            if self._failures.pop(photo_id, None) is not None:
                self._write_locked()

    def flush(self) -> None:
        with self._lock:
            self._write_locked()

    # -- internals --------------------------------------------------------

    def _totals_locked(self) -> tuple[int, int]:
        highres_bytes = 0
        thumb_bytes = 0
        for entry in self._images.values():
            highres_bytes += _byte_count(entry.get("bytes"))
            thumb = entry.get("thumb")
            if isinstance(thumb, dict):
                thumb_bytes += _byte_count(thumb.get("bytes"))
        return highres_bytes, thumb_bytes

    def _complete_locked(self) -> bool:
        return self._artwork_ids.issubset(self._images) and not self._failures

    def _write_locked(self) -> None:
        highres_bytes, thumb_bytes = self._totals_locked()
        body = {
            "schema_version": SCHEMA_VERSION,
            "tier": self.tier,
            "count": len(self._images),
            "complete": self._complete_locked(),
            "totals": {
                "highres_bytes": highres_bytes,
                "thumb_bytes": thumb_bytes,
            },
            "images": {key: self._images[key] for key in sorted(self._images)},
            "failures": [
                {"id": key, "error": self._failures[key]}
                for key in sorted(self._failures)
            ],
        }
        generated_at = common.generated_at(self._last_written, body)
        payload = {"schema_version": SCHEMA_VERSION, "generated_at": generated_at}
        payload.update({key: value for key, value in body.items() if key != "schema_version"})
        common.write_json(self.path, payload)
        self._last_written = payload


def _byte_count(value: object) -> int:
    try:
        return int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return 0


# ---------------------------------------------------------------------------
# Verification and resumption


def _file_matches(meta: object, path: Path) -> bool:
    if not isinstance(meta, dict) or not path.is_file():
        return False
    try:
        size = path.stat().st_size
    except OSError:
        return False
    if size != meta.get("bytes"):
        return False
    dimensions = image_probe.image_dimensions(path)
    if dimensions is None:
        return False
    width = meta.get("width")
    height = meta.get("height")
    if isinstance(width, int) and isinstance(height, int) and dimensions != (width, height):
        return False
    return True


def entry_is_current(entry: object, highres_path: Path, thumb_path: Path) -> bool:
    if not isinstance(entry, dict):
        return False
    thumb = entry.get("thumb")
    return _file_matches(entry, highres_path) and _file_matches(thumb, thumb_path)


def verify_entry(
    photo_id: str, entry: object, highres_path: Path, thumb_path: Path
) -> list[str]:
    """Return human-readable problems for an existing manifest entry."""
    if not isinstance(entry, dict):
        return ["missing manifest entry"]
    problems: list[str] = []
    for kind, meta, path in (
        ("highres", entry, highres_path),
        ("thumb", entry.get("thumb"), thumb_path),
    ):
        if not isinstance(meta, dict):
            problems.append(f"{kind}: missing metadata")
            continue
        expected_file = common.image_rel_path(photo_id, kind)
        if meta.get("file") != expected_file:
            problems.append(f"{kind}: file field is {meta.get('file')!r}")
        if not path.is_file():
            problems.append(f"{kind}: missing file")
            continue
        try:
            size = path.stat().st_size
        except OSError as exc:
            problems.append(f"{kind}: cannot stat ({_describe(exc)})")
            continue
        if size != meta.get("bytes"):
            problems.append(f"{kind}: size {size} != {meta.get('bytes')}")
        try:
            digest = common.sha256_file(path)
        except OSError as exc:
            problems.append(f"{kind}: cannot hash ({_describe(exc)})")
            continue
        if digest != meta.get("sha256"):
            problems.append(f"{kind}: sha256 mismatch")
        image_format = image_probe.detect_format(path)
        if image_format != meta.get("format"):
            problems.append(f"{kind}: format {image_format} != {meta.get('format')}")
        dimensions = image_probe.image_dimensions(path)
        if dimensions is None:
            problems.append(f"{kind}: unreadable image header")
        elif dimensions != (meta.get("width"), meta.get("height")):
            problems.append(
                f"{kind}: dimensions {dimensions[0]}x{dimensions[1]} != "
                f"{meta.get('width')}x{meta.get('height')}"
            )
    return problems


# ---------------------------------------------------------------------------
# Work unit


def process_artwork(
    record: dict,
    *,
    args: argparse.Namespace,
    manifest: ManifestStore,
    highres_dir: Path,
    thumbs_dir: Path,
    throttle: RequestThrottle | None = None,
    cooldown: RateLimitCooldown | None = None,
) -> tuple[str, str]:
    photo_id = str(record.get("id") or "")
    if not photo_id:
        return "failed", "artwork has no id"
    thumb_mode = getattr(args, "thumb_mode", "remote")
    highres_path = highres_dir / f"{photo_id}{common.IMAGE_EXT}"
    thumb_path = thumbs_dir / f"{photo_id}{common.IMAGE_EXT}"
    high_candidates = highres_candidates(record, args.tier)
    resolved = getattr(args, "resolved_map", {}).get(photo_id)
    if isinstance(resolved, dict) and resolved.get("url"):
        resolved_url = str(resolved["url"])
        high_candidates = [
            (str(resolved.get("tier") or "resolved"), resolved_url)
        ] + [candidate for candidate in high_candidates if candidate[1] != resolved_url]
    thumb_candidates_list = (
        thumb_candidates(record) if thumb_mode == "remote" else []
    )

    entry = None if args.force else manifest.entry(photo_id)
    current = entry_is_current(entry, highres_path, thumb_path)
    upgrade_target = None
    if current:
        if not getattr(args, "upgrade", False) or not _entry_needs_upgrade(
            entry, high_candidates, args.tier
        ):
            manifest.clear_failure(photo_id)
            return "skipped", ""
        upgrade_target = entry

    if not high_candidates:
        message = "no high-res candidate URL"
        manifest.record_failure(photo_id, message)
        return "failed", message
    if thumb_mode == "remote" and not thumb_candidates_list:
        message = "no thumbnail candidate URL"
        manifest.record_failure(photo_id, message)
        return "failed", message

    high_part: Path | None = None
    thumb_part: Path | None = None
    try:
        high = _first_working(
            high_candidates,
            highres_path,
            timeout=args.timeout,
            retries=args.retries,
            throttle=throttle,
            cooldown=cooldown,
            publish=False,
        )
        high_part = Path(str(high.pop("part")))
    except (RateLimited, ImageFetchError) as exc:
        message = _describe(exc)
        manifest.record_failure(photo_id, message)
        return "failed", message

    if upgrade_target is not None and not _tier_is_higher(
        high["tier"], upgrade_target.get("tier"), args.tier
    ):
        _remove(high_part)
        manifest.clear_failure(photo_id)
        return "skipped", "no higher tier available"

    if thumb_mode == "remote":
        try:
            thumb = _first_working(
                thumb_candidates_list,
                thumb_path,
                timeout=args.timeout,
                retries=args.retries,
                throttle=throttle,
                cooldown=cooldown,
                publish=False,
            )
            thumb_part = Path(str(thumb.pop("part")))
        except (RateLimited, ImageFetchError) as exc:
            _remove(high_part)
            message = _describe(exc)
            manifest.record_failure(photo_id, message)
            return "failed", message
        try:
            os.replace(high_part, highres_path)
            os.replace(thumb_part, thumb_path)
        except OSError as exc:
            _remove(high_part)
            _remove(thumb_part)
            message = _describe(exc)
            manifest.record_failure(photo_id, message)
            return "failed", message
    else:
        try:
            os.replace(high_part, highres_path)
        except OSError as exc:
            _remove(high_part)
            message = _describe(exc)
            manifest.record_failure(photo_id, message)
            return "failed", message
        thumb_part = thumb_path.with_name(thumb_path.name + ".part")
        _remove(thumb_part)
        try:
            resize_thumbnail(highres_path, thumb_part)
            thumb = _local_thumbnail_metadata(thumb_part)
        except ThumbnailError as exc:
            _remove(thumb_part)
            message = f"local thumbnail: {_describe(exc)}"
            manifest.record_failure(photo_id, message)
            return "failed", message
        thumb["tier"] = "Local 640"
        thumb["source_url"] = high["source_url"]
        try:
            os.replace(thumb_part, thumb_path)
        except OSError as exc:
            _remove(thumb_part)
            message = _describe(exc)
            manifest.record_failure(photo_id, message)
            return "failed", message

    entry = {
        "file": common.image_rel_path(photo_id, "highres"),
        "width": high["width"],
        "height": high["height"],
        "bytes": high["bytes"],
        "sha256": high["sha256"],
        "format": high["format"],
        "tier": high["tier"],
        "source_url": high["source_url"],
        "thumb": {
            "file": common.image_rel_path(photo_id, "thumb"),
            "width": thumb["width"],
            "height": thumb["height"],
            "bytes": thumb["bytes"],
            "sha256": thumb["sha256"],
            "format": thumb["format"],
            "tier": thumb["tier"],
            "source_url": thumb["source_url"],
        },
    }
    manifest.record_success(photo_id, entry)
    return "downloaded", ""


# ---------------------------------------------------------------------------
# CLI


def _positive_int(value: str) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return number


def _non_negative_int(value: str) -> int:
    number = int(value)
    if number < 0:
        raise argparse.ArgumentTypeError("must be 0 or greater")
    return number


def _positive_float(value: str) -> float:
    number = float(value)
    if number <= 0:
        raise argparse.ArgumentTypeError("must be greater than 0")
    return number


def _non_negative_float(value: str) -> float:
    number = float(value)
    if number < 0:
        raise argparse.ArgumentTypeError("must be 0 or greater")
    return number


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Download high-resolution artwork images and thumbnails."
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=None,
        help="repository root used for default paths (default: this checkout)",
    )
    parser.add_argument("--artworks", type=Path, default=None)
    parser.add_argument("--manifest", type=Path, default=None)
    parser.add_argument("--highres-dir", type=Path, default=None)
    parser.add_argument("--thumbs-dir", type=Path, default=None)
    parser.add_argument(
        "--tier",
        choices=sorted(common.TIER_PREFERENCE),
        default="4k",
        help="high-resolution size policy (default: 4k)",
    )
    parser.add_argument(
        "--resolved",
        type=Path,
        default=None,
        help="data/flickr-downloads.json from resolve_flickr_downloads.py",
    )
    parser.add_argument("--workers", type=_positive_int, default=3)
    parser.add_argument("--timeout", type=_positive_float, default=60.0)
    parser.add_argument("--retries", type=_non_negative_int, default=4)
    parser.add_argument(
        "--min-interval",
        type=_non_negative_float,
        default=0.75,
        help="seconds between request starts, shared by all workers (default: 0.75)",
    )
    parser.add_argument(
        "--rate-limit-cooldown",
        type=_non_negative_float,
        default=300.0,
        help="shared 429 pause in seconds (default: 300)",
    )
    parser.add_argument(
        "--thumb-mode",
        choices=("remote", "local"),
        default="remote",
        help="download Flickr thumbs or generate them with sips (default: remote)",
    )
    parser.add_argument("--ids", default=None, help="comma-separated artwork ids")
    parser.add_argument("--limit", type=_non_negative_int, default=None)
    parser.add_argument("--force", action="store_true", help="re-download everything")
    parser.add_argument(
        "--upgrade",
        action="store_true",
        help="replace entries recorded at a lower tier than the policy allows",
    )
    parser.add_argument(
        "--verify",
        action="store_true",
        help="re-hash and re-probe existing files without downloading",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="print planned candidate URLs and exit without writing",
    )
    return parser


def _resolve_paths(args: argparse.Namespace) -> None:
    root = Path(args.root).expanduser().resolve() if args.root else common.REPO_ROOT
    args.artworks = args.artworks or root / "data" / "artworks.json"
    args.manifest = args.manifest or root / "data" / "image-manifest.json"
    args.highres_dir = args.highres_dir or root / "images" / "highres"
    args.thumbs_dir = args.thumbs_dir or root / "images" / "thumbs"


def _load_artworks(path: Path) -> list[dict]:
    try:
        payload = common.read_json(path)
    except (OSError, ValueError) as exc:
        raise SystemExit(f"error: cannot read {path}: {_describe(exc)}") from None
    if not isinstance(payload, dict) or not isinstance(payload.get("artworks"), list):
        raise SystemExit(f"error: {path} does not contain an artworks list")
    return [record for record in payload["artworks"] if isinstance(record, dict)]


def _select(artworks: list[dict], ids: str | None, limit: int | None) -> list[dict]:
    if ids is None:
        selected = list(artworks)
    else:
        by_id = {
            str(record["id"]): record
            for record in artworks
            if record.get("id") is not None
        }
        selected = []
        seen: set[str] = set()
        for raw in ids.split(","):
            photo_id = raw.strip()
            if not photo_id or photo_id in seen:
                continue
            seen.add(photo_id)
            record = by_id.get(photo_id)
            if record is None:
                print(f"warning: unknown artwork id {photo_id}")
                continue
            selected.append(record)
    if limit is not None:
        selected = selected[:limit]
    return selected


def _print_summary(downloaded: int, skipped: int, failed: int, totals: tuple[int, int]) -> None:
    highres_bytes, thumb_bytes = totals
    print(f"Downloaded: {downloaded}")
    print(f"Skipped: {skipped}")
    print(f"Failed: {failed}")
    print(f"Highres bytes: {highres_bytes}")
    print(f"Thumb bytes: {thumb_bytes}")


def _run_dry_run(args: argparse.Namespace, selected: list[dict]) -> int:
    for record in selected:
        photo_id = str(record.get("id") or "")
        print(f"{photo_id} highres")
        resolved = getattr(args, "resolved_map", {}).get(photo_id)
        if isinstance(resolved, dict) and resolved.get("url"):
            print(f"  resolved {resolved.get('tier')} {resolved.get('url')}")
        high = highres_candidates(record, args.tier)
        if high:
            for label, url in high:
                print(f"  {label} {url}")
        else:
            print("  (no candidate URL)")
        print(f"{photo_id} thumb")
        if getattr(args, "thumb_mode", "remote") == "local":
            print("  local sips -Z 640")
            continue
        thumbs = thumb_candidates(record)
        if thumbs:
            for label, url in thumbs:
                print(f"  {label} {url}")
        else:
            print("  (no candidate URL)")
    return 0


def _run_verify(args: argparse.Namespace, selected: list[dict], manifest: ManifestStore) -> int:
    failed = 0
    verified = 0
    for record in selected:
        photo_id = str(record.get("id") or "")
        if not photo_id:
            print("fail (missing id)")
            failed += 1
            continue
        highres_path = Path(args.highres_dir) / f"{photo_id}{common.IMAGE_EXT}"
        thumb_path = Path(args.thumbs_dir) / f"{photo_id}{common.IMAGE_EXT}"
        problems = verify_entry(
            photo_id, manifest.entry(photo_id), highres_path, thumb_path
        )
        if problems:
            failed += 1
            for problem in problems:
                print(f"MISMATCH {photo_id}: {problem}")
        else:
            verified += 1
    totals = manifest.totals()
    _print_summary(0, verified, failed, totals)
    return 1 if failed else 0


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    _resolve_paths(args)

    artworks = _load_artworks(Path(args.artworks))
    artwork_ids = {
        str(record["id"]) for record in artworks if record.get("id") is not None
    }
    args.resolved_map = {}
    if args.resolved:
        resolved_payload = common.read_json(Path(args.resolved), default={})
        downloads = (
            resolved_payload.get("downloads")
            if isinstance(resolved_payload, dict)
            else {}
        )
        if isinstance(downloads, dict):
            args.resolved_map = {
                str(key): value
                for key, value in downloads.items()
                if isinstance(value, dict)
            }
    selected = _select(artworks, args.ids, args.limit)

    if args.dry_run:
        return _run_dry_run(args, selected)

    manifest = ManifestStore(Path(args.manifest), args.tier, artwork_ids)
    if args.verify:
        return _run_verify(args, selected, manifest)

    highres_dir = Path(args.highres_dir)
    thumbs_dir = Path(args.thumbs_dir)
    highres_dir.mkdir(parents=True, exist_ok=True)
    thumbs_dir.mkdir(parents=True, exist_ok=True)

    downloaded = 0
    skipped = 0
    failed = 0
    total = len(selected)
    done = 0

    if selected:
        throttle = RequestThrottle(args.min_interval)
        cooldown = RateLimitCooldown(args.rate_limit_cooldown)
        pool = ThreadPoolExecutor(max_workers=args.workers)
        futures = {
            pool.submit(
                process_artwork,
                record,
                args=args,
                manifest=manifest,
                highres_dir=highres_dir,
                thumbs_dir=thumbs_dir,
                throttle=throttle,
                cooldown=cooldown,
            ): record
            for record in selected
        }
        try:
            for future in as_completed(futures):
                record = futures[future]
                photo_id = str(record.get("id") or "")
                done += 1
                try:
                    status, message = future.result()
                except Exception as exc:  # keep the remaining work going
                    status, message = "failed", _describe(exc)
                    try:
                        manifest.record_failure(photo_id, message)
                    except Exception:
                        pass
                if status == "downloaded":
                    downloaded += 1
                elif status == "skipped":
                    skipped += 1
                else:
                    failed += 1
                line = f"[{done}/{total}] {photo_id or '?'} {status}"
                if message:
                    line += f": {message}"
                print(line)
        finally:
            # Ctrl-C must not wait for every queued download before exiting.
            pool.shutdown(wait=True, cancel_futures=True)

    if not Path(args.manifest).exists():
        manifest.flush()

    _print_summary(downloaded, skipped, failed, manifest.totals())
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
