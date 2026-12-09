"""Tests for the resumable image fetch stage, with no real network access."""

from __future__ import annotations

import base64
import contextlib
import hashlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import common, fetch_images, image_probe  # noqa: E402

JPEG_B64 = (
    "/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAP//////////////////////////////////"
    "////////////////////////////////////////////////////2wBDAf//////////"
    "////////////////////////////////////////////////////////////////////"
    "////////wAARCAABAAEDASIAAhEBAxEB/8QAFQABAQAAAAAAAAAAAAAAAAAAAAX/xAAU"
    "EAEAAAAAAAAAAAAAAAAAAAAA/9oADAMBAAIQAxAAAAH/xAAUEAEAAAAAAAAAAAAAAAAA"
    "AAAA/9oACAEBAAEFAqf/xAAUEQEAAAAAAAAAAAAAAAAAAAAA/9oACAEDAQE/ASf/xAAU"
    "EQEAAAAAAAAAAAAAAAAAAAAA/9oACAECAQE/AV//xAAUEAEAAAAAAAAAAAAAAAAAAAAA"
    "/9oACAEBAAY/AQf/xAAUEAEAAAAAAAAAAAAAAAAAAAAA/9oACAEBAAE/IV//2gAMAwEA"
    "AgADAAAAEP/EABQRAQAAAAAAAAAAAAAAAAAAABD/2gAIAQMBAT8QH//EABQRAQAAAAAA"
    "AAAAAAAAAAAAABD/2gAIAQIBAT8QH//EABQQAQAAAAAAAAAAAAAAAAAAABD/2gAIAQEA"
    "AT8QH//Z"
)
JPEG = base64.b64decode(JPEG_B64)


class FakeResponse:
    def __init__(self, body: bytes = b"", status: int = 200, headers=None):
        self._body = body
        self._offset = 0
        self.status = status
        self.headers = headers or {}

    def read(self, size: int = -1) -> bytes:
        if size is None or size < 0:
            chunk = self._body[self._offset :]
            self._offset = len(self._body)
            return chunk
        chunk = self._body[self._offset : self._offset + size]
        self._offset += len(chunk)
        return chunk

    def getcode(self) -> int:
        return self.status

    def __enter__(self) -> "FakeResponse":
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()

    def close(self) -> None:
        pass


class BrokenResponse(FakeResponse):
    """Serves a few bytes, then drops the connection."""

    def read(self, size: int = -1) -> bytes:
        if self._offset == 0:
            self._offset = 8
            return b"\xff\xd8\xff" + b"partial"
        raise OSError("connection reset")


class FakeOpener:
    def __init__(self, routes: dict[str, object]):
        self.routes = routes
        self.calls: list[str] = []

    def __call__(self, url: str, timeout: float):
        self.calls.append(url)
        route = self.routes.get(url)
        if route is None:
            return FakeResponse(b"", 404)
        if isinstance(route, tuple):
            body, status, *extra = route
            headers = extra[0] if extra else None
            return FakeResponse(body, status, headers)
        if callable(route):
            return route()
        if isinstance(route, BaseException):
            raise route
        return FakeResponse(route)


def _write_artworks(root: Path, records: list[dict]) -> Path:
    data_dir = root / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    path = data_dir / "artworks.json"
    path.write_text(
        json.dumps({"count": len(records), "artworks": records}), encoding="utf-8"
    )
    return path


def _record(photo_id: str, sizes: dict[str, str]) -> dict:
    return {"id": photo_id, "title": f"Work {photo_id}", "sizes": sizes}


def _run(root: Path, opener: FakeOpener, extra: list[str] | None = None):
    argv = [
        "--root",
        str(root),
        "--workers",
        "1",
        "--retries",
        "0",
        "--min-interval",
        "0",
        "--rate-limit-cooldown",
        "0",
    ]
    argv.extend(extra or [])
    output = io.StringIO()
    with mock.patch.object(fetch_images, "open_url", opener):
        with contextlib.redirect_stdout(output):
            code = fetch_images.main(argv)
    return code, output.getvalue()


def _manifest(root: Path) -> dict:
    return json.loads((root / "data" / "image-manifest.json").read_text("utf-8"))


def _assert_no_parts(test: unittest.TestCase, root: Path) -> None:
    test.assertEqual(list(root.rglob("*.part")), [])


OLD_JPEG = JPEG + b"\x00" * 8
UPGRADE_JPEG = JPEG + b"\x00" * 24


def _existing_manifest(
    root: Path,
    photo_id: str,
    tier: str,
    *,
    high_bytes: bytes = OLD_JPEG,
    thumb_bytes: bytes = OLD_JPEG,
) -> dict:
    highres_path = root / "images" / "highres" / f"{photo_id}.jpg"
    thumb_path = root / "images" / "thumbs" / f"{photo_id}.jpg"
    highres_path.parent.mkdir(parents=True, exist_ok=True)
    thumb_path.parent.mkdir(parents=True, exist_ok=True)
    highres_path.write_bytes(high_bytes)
    thumb_path.write_bytes(thumb_bytes)
    entry = {
        "file": f"images/highres/{photo_id}.jpg",
        "width": 1,
        "height": 1,
        "bytes": len(high_bytes),
        "sha256": hashlib.sha256(high_bytes).hexdigest(),
        "format": "jpeg",
        "tier": tier,
        "source_url": f"https://example.test/old/{photo_id}.jpg",
        "thumb": {
            "file": f"images/thumbs/{photo_id}.jpg",
            "width": 1,
            "height": 1,
            "bytes": len(thumb_bytes),
            "sha256": hashlib.sha256(thumb_bytes).hexdigest(),
            "format": "jpeg",
            "tier": "Medium 640",
            "source_url": f"https://example.test/old/{photo_id}-thumb.jpg",
        },
    }
    payload = {
        "schema_version": "docxology-art.images.v1",
        "tier": "4k",
        "count": 1,
        "complete": True,
        "totals": {
            "highres_bytes": len(high_bytes),
            "thumb_bytes": len(thumb_bytes),
        },
        "images": {photo_id: entry},
        "failures": [],
    }
    data_dir = root / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / "image-manifest.json").write_text(
        json.dumps(payload), encoding="utf-8"
    )
    return entry


class CandidateTests(unittest.TestCase):
    def test_candidates_follow_tier_preference_and_skip_absent_labels(self):
        sizes = {
            "Square": "https://example.test/square.jpg",
            "Large 2048": "https://example.test/2048.jpg",
            "X-Large 6K": "https://example.test/6k.jpg",
            "X-Large 4K": "https://example.test/4k.jpg",
            "Medium 800": "https://example.test/800.jpg",
            "Medium 640": "https://example.test/640.jpg",
            "Not HTTP": "ftp://example.test/nope.jpg",
        }
        record = {"sizes": sizes}

        self.assertEqual(
            [label for label, _ in fetch_images.highres_candidates(record, "4k")],
            ["X-Large 4K", "Large 2048"],
        )
        self.assertEqual(
            [label for label, _ in fetch_images.highres_candidates(record, "6k")],
            ["X-Large 6K", "X-Large 4K", "Large 2048"],
        )
        self.assertEqual(
            [label for label, _ in fetch_images.thumb_candidates(record)],
            ["Medium 640", "Medium 800", "Square"],
        )

    def test_candidates_empty_without_sizes(self):
        self.assertEqual(fetch_images.highres_candidates({}, "4k"), [])
        self.assertEqual(fetch_images.thumb_candidates({"sizes": None}), [])


class FetchTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.root = Path(self.tempdir.name)

    def tearDown(self):
        self.tempdir.cleanup()

    def test_successful_download_writes_both_images_and_manifest(self):
        high_url = "https://example.test/high.jpg"
        thumb_url = "https://example.test/thumb.jpg"
        _write_artworks(
            self.root,
            [
                _record(
                    "1",
                    {"X-Large 4K": high_url, "Medium 640": thumb_url},
                )
            ],
        )
        opener = FakeOpener({high_url: JPEG, thumb_url: JPEG})

        code, output = _run(self.root, opener)

        self.assertEqual(code, 0)
        manifest = _manifest(self.root)
        self.assertEqual(manifest["schema_version"], "docxology-art.images.v1")
        self.assertEqual(manifest["tier"], "4k")
        self.assertEqual(manifest["count"], 1)
        self.assertTrue(manifest["complete"])
        self.assertEqual(manifest["failures"], [])
        self.assertEqual(
            manifest["totals"],
            {"highres_bytes": len(JPEG), "thumb_bytes": len(JPEG)},
        )

        entry = manifest["images"]["1"]
        self.assertEqual(entry["file"], "images/highres/1.jpg")
        self.assertEqual(entry["tier"], "X-Large 4K")
        self.assertEqual(entry["source_url"], high_url)
        self.assertEqual(entry["format"], "jpeg")
        self.assertEqual((entry["width"], entry["height"]), (1, 1))
        self.assertEqual(entry["bytes"], len(JPEG))
        self.assertEqual(entry["sha256"], hashlib.sha256(JPEG).hexdigest())

        thumb = entry["thumb"]
        self.assertEqual(thumb["file"], "images/thumbs/1.jpg")
        self.assertEqual(thumb["tier"], "Medium 640")
        self.assertEqual(thumb["source_url"], thumb_url)
        self.assertEqual(thumb["format"], "jpeg")
        self.assertEqual((thumb["width"], thumb["height"]), (1, 1))
        self.assertEqual(thumb["bytes"], len(JPEG))
        self.assertEqual(thumb["sha256"], hashlib.sha256(JPEG).hexdigest())

        self.assertEqual((self.root / "images/highres/1.jpg").read_bytes(), JPEG)
        self.assertEqual((self.root / "images/thumbs/1.jpg").read_bytes(), JPEG)
        self.assertEqual(opener.calls, [high_url, thumb_url])
        self.assertIn("Downloaded: 1", output)
        self.assertIn("Failed: 0", output)
        _assert_no_parts(self, self.root)

    def test_resolved_download_url_is_preferred(self):
        static_url = "https://example.test/4k.jpg"
        resolved_url = (
            "https://www.flickr.com/photo_download.gne?size=4k&id=9&secret=abc"
        )
        thumb_url = "https://example.test/thumb.jpg"
        _write_artworks(
            self.root,
            [
                _record(
                    "9",
                    {"X-Large 4K": static_url, "Medium 640": thumb_url},
                )
            ],
        )
        resolved_path = self.root / "data" / "flickr-downloads.json"
        resolved_path.write_text(
            json.dumps(
                {
                    "schema_version": "docxology-art.flickr-downloads.v1",
                    "downloads": {
                        "9": {
                            "tier": "X-Large 4K",
                            "size": "4k",
                            "url": resolved_url,
                        }
                    },
                }
            ),
            encoding="utf-8",
        )
        opener = FakeOpener(
            {
                resolved_url: JPEG,
                static_url: (b"", 410),
                thumb_url: JPEG,
            }
        )

        code, _ = _run(self.root, opener, ["--resolved", str(resolved_path)])

        self.assertEqual(code, 0)
        self.assertEqual(opener.calls, [resolved_url, thumb_url])
        entry = _manifest(self.root)["images"]["9"]
        self.assertEqual(entry["source_url"], resolved_url)
        self.assertEqual(entry["tier"], "X-Large 4K")

    def test_404_falls_back_to_next_highres_tier(self):
        first_url = "https://example.test/4k.jpg"
        second_url = "https://example.test/3k.jpg"
        thumb_url = "https://example.test/thumb.jpg"
        _write_artworks(
            self.root,
            [
                _record(
                    "2",
                    {
                        "X-Large 4K": first_url,
                        "X-Large 3K": second_url,
                        "Medium 640": thumb_url,
                    },
                )
            ],
        )
        opener = FakeOpener(
            {
                first_url: (b"", 404),
                second_url: JPEG,
                thumb_url: JPEG,
            }
        )

        code, _ = _run(self.root, opener)

        self.assertEqual(code, 0)
        self.assertEqual(opener.calls, [first_url, second_url, thumb_url])
        entry = _manifest(self.root)["images"]["2"]
        self.assertEqual(entry["source_url"], second_url)
        self.assertEqual(entry["tier"], "X-Large 3K")
        self.assertEqual(
            (self.root / "images/highres/2.jpg").read_bytes(), JPEG
        )

    def test_429_retries_same_url_and_does_not_fall_back(self):
        first_url = "https://example.test/4k.jpg"
        second_url = "https://example.test/3k.jpg"
        thumb_url = "https://example.test/thumb.jpg"
        _write_artworks(
            self.root,
            [
                _record(
                    "8",
                    {
                        "X-Large 4K": first_url,
                        "X-Large 3K": second_url,
                        "Medium 640": thumb_url,
                    },
                )
            ],
        )
        attempts = {"count": 0}

        def rate_limited_then_ok():
            attempts["count"] += 1
            if attempts["count"] < 3:
                return FakeResponse(b"", 429, {"Retry-After": "0"})
            return FakeResponse(JPEG)

        opener = FakeOpener(
            {
                first_url: rate_limited_then_ok,
                second_url: JPEG,
                thumb_url: JPEG,
            }
        )

        code, _ = _run(self.root, opener)

        self.assertEqual(code, 0)
        self.assertEqual(
            opener.calls, [first_url, first_url, first_url, thumb_url]
        )
        entry = _manifest(self.root)["images"]["8"]
        self.assertEqual(entry["tier"], "X-Large 4K")
        self.assertEqual(entry["source_url"], first_url)

    def test_exhausted_429_on_highres_keeps_existing_and_skips_fallback(self):
        first_url = "https://example.test/4k.jpg"
        second_url = "https://example.test/3k.jpg"
        thumb_url = "https://example.test/thumb.jpg"
        _write_artworks(
            self.root,
            [
                _record(
                    "9",
                    {
                        "X-Large 4K": first_url,
                        "X-Large 3K": second_url,
                        "Medium 640": thumb_url,
                    },
                )
            ],
        )
        _existing_manifest(self.root, "9", "Large")
        opener = FakeOpener(
            {
                first_url: (b"", 429, {"Retry-After": "0"}),
                second_url: JPEG,
                thumb_url: JPEG,
            }
        )

        code, _ = _run(self.root, opener, ["--upgrade"])

        self.assertEqual(code, 1)
        self.assertEqual(opener.calls, [first_url] * 6)
        self.assertEqual(
            (self.root / "images/highres/9.jpg").read_bytes(), OLD_JPEG
        )
        self.assertEqual(
            (self.root / "images/thumbs/9.jpg").read_bytes(), OLD_JPEG
        )
        manifest = _manifest(self.root)
        self.assertEqual(manifest["images"]["9"]["tier"], "Large")
        self.assertFalse(manifest["complete"])
        self.assertEqual(len(manifest["failures"]), 1)
        self.assertEqual(manifest["failures"][0]["id"], "9")
        self.assertIn("HTTP 429", manifest["failures"][0]["error"])
        _assert_no_parts(self, self.root)

    def test_exhausted_429_on_thumb_discards_staged_highres(self):
        high_url = "https://example.test/4k.jpg"
        thumb_url = "https://example.test/thumb.jpg"
        _write_artworks(
            self.root,
            [_record("10", {"X-Large 4K": high_url, "Medium 640": thumb_url})],
        )
        _existing_manifest(self.root, "10", "Large")
        opener = FakeOpener(
            {
                high_url: UPGRADE_JPEG,
                thumb_url: (b"", 429, {"Retry-After": "0"}),
            }
        )

        code, _ = _run(self.root, opener, ["--upgrade"])

        self.assertEqual(code, 1)
        self.assertEqual(opener.calls, [high_url] + [thumb_url] * 6)
        self.assertEqual(
            (self.root / "images/highres/10.jpg").read_bytes(), OLD_JPEG
        )
        self.assertEqual(
            (self.root / "images/thumbs/10.jpg").read_bytes(), OLD_JPEG
        )
        manifest = _manifest(self.root)
        self.assertEqual(manifest["images"]["10"]["tier"], "Large")
        self.assertEqual(manifest["failures"][0]["id"], "10")
        _assert_no_parts(self, self.root)

    def test_upgrade_replaces_lower_tier_entry(self):
        high_url = "https://example.test/4k.jpg"
        thumb_url = "https://example.test/thumb.jpg"
        _write_artworks(
            self.root,
            [_record("11", {"X-Large 4K": high_url, "Medium 640": thumb_url})],
        )
        _existing_manifest(self.root, "11", "Large")
        opener = FakeOpener({high_url: UPGRADE_JPEG, thumb_url: UPGRADE_JPEG})

        code, _ = _run(self.root, opener, ["--upgrade"])

        self.assertEqual(code, 0)
        self.assertEqual(opener.calls, [high_url, thumb_url])
        manifest = _manifest(self.root)
        entry = manifest["images"]["11"]
        self.assertEqual(entry["tier"], "X-Large 4K")
        self.assertEqual(entry["source_url"], high_url)
        self.assertEqual(entry["bytes"], len(UPGRADE_JPEG))
        self.assertEqual(entry["sha256"], hashlib.sha256(UPGRADE_JPEG).hexdigest())
        self.assertEqual(manifest["failures"], [])
        self.assertTrue(manifest["complete"])
        self.assertEqual(
            (self.root / "images/highres/11.jpg").read_bytes(), UPGRADE_JPEG
        )
        self.assertEqual(
            (self.root / "images/thumbs/11.jpg").read_bytes(), UPGRADE_JPEG
        )

    def test_lower_tier_entry_is_skipped_without_upgrade(self):
        high_url = "https://example.test/4k.jpg"
        thumb_url = "https://example.test/thumb.jpg"
        _write_artworks(
            self.root,
            [_record("12", {"X-Large 4K": high_url, "Medium 640": thumb_url})],
        )
        _existing_manifest(self.root, "12", "Large")
        opener = FakeOpener({})

        code, output = _run(self.root, opener)

        self.assertEqual(code, 0)
        self.assertEqual(opener.calls, [])
        self.assertIn("Skipped: 1", output)
        self.assertEqual(_manifest(self.root)["images"]["12"]["tier"], "Large")

    def test_local_thumb_mode_generates_without_thumb_request(self):
        high_url = "https://example.test/high.jpg"
        remote_thumb_url = "https://example.test/remote-thumb.jpg"
        _write_artworks(
            self.root,
            [
                _record(
                    "14",
                    {"X-Large 4K": high_url, "Medium 640": remote_thumb_url},
                )
            ],
        )
        opener = FakeOpener({high_url: JPEG})

        def fake_resize(source, destination):
            self.assertEqual(
                Path(source).resolve(),
                (self.root / "images/highres/14.jpg").resolve(),
            )
            self.assertTrue(Path(source).is_file())
            Path(destination).write_bytes(JPEG)

        with mock.patch.object(fetch_images, "resize_thumbnail", fake_resize):
            code, _ = _run(self.root, opener, ["--thumb-mode", "local"])

        self.assertEqual(code, 0)
        self.assertEqual(opener.calls, [high_url])
        manifest = _manifest(self.root)
        self.assertTrue(manifest["complete"])
        entry = manifest["images"]["14"]
        thumb = entry["thumb"]
        self.assertEqual(thumb["file"], "images/thumbs/14.jpg")
        self.assertEqual(thumb["tier"], "Local 640")
        self.assertEqual(thumb["source_url"], high_url)
        self.assertEqual(thumb["format"], "jpeg")
        self.assertEqual((thumb["width"], thumb["height"]), (1, 1))
        self.assertEqual(thumb["bytes"], len(JPEG))
        self.assertEqual(thumb["sha256"], hashlib.sha256(JPEG).hexdigest())
        self.assertEqual(
            (self.root / "images/thumbs/14.jpg").read_bytes(), JPEG
        )
        _assert_no_parts(self, self.root)

    def test_local_thumb_failure_records_clear_failure(self):
        high_url = "https://example.test/high.jpg"
        remote_thumb_url = "https://example.test/remote-thumb.jpg"
        _write_artworks(
            self.root,
            [
                _record(
                    "15",
                    {"X-Large 4K": high_url, "Medium 640": remote_thumb_url},
                )
            ],
        )
        opener = FakeOpener({high_url: JPEG})

        def failing_resize(source, destination):
            raise fetch_images.ThumbnailError("sips is unavailable")

        with mock.patch.object(
            fetch_images, "resize_thumbnail", failing_resize
        ):
            code, _ = _run(self.root, opener, ["--thumb-mode", "local"])

        self.assertEqual(code, 1)
        self.assertEqual(opener.calls, [high_url])
        manifest = _manifest(self.root)
        self.assertFalse(manifest["complete"])
        self.assertEqual(manifest["images"], {})
        self.assertEqual(manifest["failures"][0]["id"], "15")
        self.assertIn("sips is unavailable", manifest["failures"][0]["error"])
        self.assertTrue((self.root / "images/highres/15.jpg").is_file())
        self.assertFalse((self.root / "images/thumbs/15.jpg").exists())
        _assert_no_parts(self, self.root)

    def test_429_cooldown_blocks_following_request(self):
        clock = [0.0]
        sleeps: list[float] = []

        def now() -> float:
            return clock[0]

        def sleep(delay: float) -> None:
            sleeps.append(delay)
            clock[0] += delay

        cooldown = fetch_images.RateLimitCooldown(300, clock=now, sleep=sleep)
        cooldown.penalize(None)
        url = "https://example.test/after-cooldown.jpg"
        opener = FakeOpener({url: JPEG})
        destination = self.root / "cooldown.jpg"

        with mock.patch.object(fetch_images, "open_url", opener):
            details = fetch_images.download_candidate(
                url,
                destination,
                timeout=1,
                retries=0,
                cooldown=cooldown,
            )

        self.assertEqual(sleeps, [300.0])
        self.assertEqual(clock[0], 300.0)
        self.assertEqual(opener.calls, [url])
        self.assertEqual(destination.read_bytes(), JPEG)
        self.assertEqual(details["bytes"], len(JPEG))

    def test_429_penalizes_shared_cooldown(self):
        class RecordingCooldown:
            def __init__(self):
                self.penalties: list[float | None] = []
                self.waits = 0

            def wait(self):
                self.waits += 1

            def penalize(self, retry_after):
                self.penalties.append(retry_after)

        cooldown = RecordingCooldown()
        url = "https://example.test/rate-limited.jpg"
        opener = FakeOpener({url: (b"", 429, {"Retry-After": "0"})})
        destination = self.root / "rate-limited.jpg"

        with mock.patch.object(fetch_images, "open_url", opener):
            with self.assertRaises(fetch_images.RateLimited):
                fetch_images.download_candidate(
                    url,
                    destination,
                    timeout=1,
                    retries=0,
                    cooldown=cooldown,
                )

        self.assertEqual(len(cooldown.penalties), 6)
        self.assertEqual(cooldown.waits, 6)
        self.assertFalse(destination.exists())

    def test_request_throttle_spaces_request_starts(self):
        clock = [0.0]
        sleeps: list[float] = []

        def now() -> float:
            return clock[0]

        def sleep(delay: float) -> None:
            sleeps.append(delay)
            clock[0] += delay

        throttle = fetch_images.RequestThrottle(1.0, clock=now, sleep=sleep)
        throttle.wait()
        throttle.wait()
        throttle.wait()

        self.assertEqual(sleeps, [1.0, 1.0])
        self.assertEqual(clock[0], 2.0)

        unthrottled = fetch_images.RequestThrottle(0.0, clock=now, sleep=sleep)
        unthrottled.wait()
        unthrottled.wait()
        self.assertEqual(sleeps, [1.0, 1.0])

    def test_highres_and_thumb_share_one_throttle(self):
        high_url = "https://example.test/high.jpg"
        thumb_url = "https://example.test/thumb.jpg"
        _write_artworks(
            self.root,
            [_record("13", {"X-Large 4K": high_url, "Medium 640": thumb_url})],
        )
        opener = FakeOpener({high_url: JPEG, thumb_url: JPEG})

        with mock.patch.object(fetch_images.RequestThrottle, "wait") as wait:
            code, _ = _run(self.root, opener)

        self.assertEqual(code, 0)
        self.assertEqual(opener.calls, [high_url, thumb_url])
        self.assertEqual(wait.call_count, 2)

    def test_resume_skips_complete_manifest_entry_without_network(self):
        high_url = "https://example.test/high.jpg"
        thumb_url = "https://example.test/thumb.jpg"
        _write_artworks(
            self.root,
            [_record("3", {"X-Large 4K": high_url, "Medium 640": thumb_url})],
        )
        first_opener = FakeOpener({high_url: JPEG, thumb_url: JPEG})
        first_code, _ = _run(self.root, first_opener)
        self.assertEqual(first_code, 0)
        manifest_before = (self.root / "data/image-manifest.json").read_text("utf-8")

        second_opener = FakeOpener({})
        second_code, output = _run(self.root, second_opener)

        self.assertEqual(second_code, 0)
        self.assertEqual(second_opener.calls, [])
        self.assertIn("Downloaded: 0", output)
        self.assertIn("Skipped: 1", output)
        self.assertEqual(
            (self.root / "data/image-manifest.json").read_text("utf-8"),
            manifest_before,
        )

    def test_failed_artwork_is_recorded_and_has_no_partial_file(self):
        first_url = "https://example.test/4k.jpg"
        second_url = "https://example.test/3k.jpg"
        thumb_url = "https://example.test/thumb.jpg"
        _write_artworks(
            self.root,
            [
                _record(
                    "4",
                    {
                        "X-Large 4K": first_url,
                        "X-Large 3K": second_url,
                        "Medium 640": thumb_url,
                    },
                )
            ],
        )
        opener = FakeOpener(
            {
                first_url: (b"", 404),
                second_url: (b"", 404),
                thumb_url: (b"", 404),
            }
        )

        code, output = _run(self.root, opener)

        self.assertEqual(code, 1)
        manifest = _manifest(self.root)
        self.assertFalse(manifest["complete"])
        self.assertEqual(manifest["images"], {})
        self.assertEqual(len(manifest["failures"]), 1)
        self.assertEqual(manifest["failures"][0]["id"], "4")
        self.assertIn("HTTP 404", manifest["failures"][0]["error"])
        self.assertIn("Failed: 1", output)
        self.assertFalse((self.root / "images/highres/4.jpg").exists())
        self.assertFalse((self.root / "images/thumbs/4.jpg").exists())
        _assert_no_parts(self, self.root)

    def test_dropped_connection_cleans_up_part_before_failure(self):
        high_url = "https://example.test/broken.jpg"
        thumb_url = "https://example.test/thumb.jpg"
        _write_artworks(
            self.root,
            [_record("5", {"X-Large 4K": high_url, "Medium 640": thumb_url})],
        )
        opener = FakeOpener({high_url: BrokenResponse, thumb_url: JPEG})

        code, _ = _run(self.root, opener)

        self.assertEqual(code, 1)
        self.assertFalse((self.root / "images/highres/5.jpg").exists())
        self.assertFalse((self.root / "images/thumbs/5.jpg").exists())
        self.assertEqual(opener.calls, [high_url])
        failures = _manifest(self.root)["failures"]
        self.assertEqual(failures[0]["id"], "5")
        self.assertIn("connection reset", failures[0]["error"])
        _assert_no_parts(self, self.root)

    def test_invalid_body_falls_back_and_leaves_no_part_or_final(self):
        bad_url = "https://example.test/html.jpg"
        thumb_url = "https://example.test/thumb.jpg"
        _write_artworks(
            self.root,
            [_record("6", {"X-Large 4K": bad_url, "Medium 640": thumb_url})],
        )
        opener = FakeOpener(
            {bad_url: b"<html>not an image</html>", thumb_url: JPEG}
        )

        code, _ = _run(self.root, opener)

        self.assertEqual(code, 1)
        self.assertFalse((self.root / "images/highres/6.jpg").exists())
        self.assertEqual(opener.calls, [bad_url])
        self.assertFalse(_manifest(self.root)["complete"])
        _assert_no_parts(self, self.root)

    def test_new_success_removes_prior_failure(self):
        high_url = "https://example.test/high.jpg"
        thumb_url = "https://example.test/thumb.jpg"
        _write_artworks(
            self.root,
            [_record("7", {"X-Large 4K": high_url, "Medium 640": thumb_url})],
        )
        data_dir = self.root / "data"
        data_dir.mkdir(parents=True, exist_ok=True)
        (data_dir / "image-manifest.json").write_text(
            json.dumps(
                {
                    "schema_version": "docxology-art.images.v1",
                    "tier": "4k",
                    "count": 0,
                    "complete": False,
                    "totals": {"highres_bytes": 0, "thumb_bytes": 0},
                    "images": {},
                    "failures": [{"id": "7", "error": "HTTP 404"}],
                }
            ),
            encoding="utf-8",
        )
        opener = FakeOpener({high_url: JPEG, thumb_url: JPEG})

        code, _ = _run(self.root, opener)

        self.assertEqual(code, 0)
        manifest = _manifest(self.root)
        self.assertEqual(manifest["failures"], [])
        self.assertIn("7", manifest["images"])
        self.assertTrue(manifest["complete"])


class FixtureTests(unittest.TestCase):
    def test_embedded_jpeg_is_readable(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "fixture.jpg"
            path.write_bytes(JPEG)
            self.assertEqual(image_probe.detect_format(path), "jpeg")
            self.assertEqual(image_probe.image_dimensions(path), (1, 1))
            self.assertEqual(common.sha256_file(path), hashlib.sha256(JPEG).hexdigest())


if __name__ == "__main__":
    unittest.main()
