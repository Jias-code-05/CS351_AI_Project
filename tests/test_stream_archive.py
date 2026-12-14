import asyncio
import io
import json
import struct
import unittest

from omnicompress.archive import ArchiveError, pack, unpack
from omnicompress.stream_archive import CHUNK_SIZE, pack_stream, unpack_stream


class StreamArchiveTests(unittest.TestCase):
    def test_multichunk_exact_and_legacy_compatibility(self):
        data = (bytes(range(256)) * (CHUNK_SIZE // 256)) + b"tail"
        for codec in ("gzip", "bzip2", "lzma", "zstd", "raw"):
            with self.subTest(codec=codec):
                archive = io.BytesIO()
                info = pack_stream(io.BytesIO(data), archive, filename="media.bin", codec=codec)
                restored = io.BytesIO()
                decoded = unpack_stream(io.BytesIO(archive.getvalue()), restored)
                self.assertEqual(restored.getvalue(), data)
                self.assertEqual(decoded, info)
        legacy = pack(b"historical", filename="old.txt")
        self.assertEqual(unpack(legacy)[0], b"historical")

    def test_corruption_truncation_trailing_and_limits(self):
        archive = io.BytesIO()
        pack_stream(io.BytesIO(b"A" * (CHUNK_SIZE + 1)), archive, filename="safe.txt")
        valid = archive.getvalue()
        for bad in (valid[:-1], valid + b"x", valid[:-3] + b"xyz"):
            with self.subTest(length=len(bad)), self.assertRaises(ArchiveError):
                unpack_stream(io.BytesIO(bad), io.BytesIO())
        with self.assertRaises(ArchiveError):
            pack_stream(io.BytesIO(b"x" * 10), io.BytesIO(), filename="../bad")
        with self.assertRaises(ArchiveError):
            pack_stream(io.BytesIO(b"x" * 10), io.BytesIO(), filename="ok", max_input=5)
        with self.assertRaises(ArchiveError):
            unpack_stream(io.BytesIO(valid), io.BytesIO(), max_output=CHUNK_SIZE)
        header_size = struct.unpack_from(">I", valid, 9)[0]
        original_header = json.loads(valid[13:13 + header_size])
        for change in ({"codec": []}, {"level": True}, {"raw_chunk_count": -1}):
            with self.subTest(change=change):
                modified = {**original_header, **change}
                encoded = json.dumps(modified, sort_keys=True, separators=(",", ":")).encode()
                bad = valid[:9] + struct.pack(">I", len(encoded)) + encoded + valid[13 + header_size:]
                with self.assertRaises(ArchiveError):
                    unpack_stream(io.BytesIO(bad), io.BytesIO())


class UploadBoundaryTests(unittest.IsolatedAsyncioTestCase):
    async def test_declared_and_chunked_oversize_are_rejected(self):
        from app.main import UploadLimitMiddleware

        async def consume(scope, receive, send):
            while True:
                message = await receive()
                if not message.get("more_body", False):
                    break
            await send({"type": "http.response.start", "status": 200, "headers": []})
            await send({"type": "http.response.body", "body": b"ok"})

        middleware = UploadLimitMiddleware(consume, limit=4)
        scope = {"type": "http", "method": "POST", "path": "/api/v1/compress", "headers": []}
        for headers in ([(b"content-length", b"5")], []):
            with self.subTest(headers=headers):
                events = []
                sent = False

                async def receive():
                    nonlocal sent
                    sent = True
                    return {"type": "http.request", "body": b"12345", "more_body": False}

                async def send(event, output=events):
                    output.append(event)

                await middleware({**scope, "headers": headers}, receive, send)
                self.assertEqual(events[0]["status"], 413)
                self.assertEqual(sent, not headers)

    async def test_only_two_upload_bodies_are_admitted_at_once(self):
        from app.main import UploadLimitMiddleware

        entered = 0
        both_entered = asyncio.Event()
        release = asyncio.Event()

        async def hold(scope, receive, send):
            nonlocal entered
            entered += 1
            if entered == 2:
                both_entered.set()
            await release.wait()
            await send({"type": "http.response.start", "status": 200, "headers": []})
            await send({"type": "http.response.body", "body": b""})

        middleware = UploadLimitMiddleware(hold, limit=4)
        scope = {"type": "http", "method": "POST", "path": "/api/v1/compress", "headers": []}

        async def receive():
            return {"type": "http.request", "body": b"", "more_body": False}

        first, second, third = [], [], []

        async def capture(output):
            async def send(event):
                output.append(event)
            await middleware(scope, receive, send)

        tasks = [asyncio.create_task(capture(first)), asyncio.create_task(capture(second))]
        await asyncio.wait_for(both_entered.wait(), timeout=2)
        await capture(third)
        self.assertEqual(third[0]["status"], 503)
        release.set()
        await asyncio.gather(*tasks)
        self.assertEqual([first[0]["status"], second[0]["status"]], [200, 200])


if __name__ == "__main__":
    unittest.main()
