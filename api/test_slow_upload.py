"""An upload that trickles in is given up on (#19)."""

import socket
import time
import unittest
from unittest.mock import patch

from api import check_server
from api.reading_service import configured_readers
from api.test_check_server import MULTIPART, running


class SlowUploadTests(unittest.TestCase):
    def test_a_trickling_upload_is_answered_with_timeout(self) -> None:
        head = (f"POST /api/checks HTTP/1.1\r\nHost: x\r\nContent-Type: {MULTIPART}\r\n"
                "Content-Length: 100000\r\n\r\n").encode()
        with patch.object(check_server, "UPLOAD_GRACE_SECONDS", 1):
            with running(configured_readers(fake=True)) as server:
                with socket.create_connection(("127.0.0.1", server.server_port), timeout=10) as caller:
                    caller.sendall(head)
                    started = time.monotonic()
                    reply = b""
                    caller.settimeout(0.1)
                    while not reply and time.monotonic() - started < 8:
                        try:
                            caller.sendall(b"a")  # never idle for long, never finished
                            reply = caller.recv(4096)
                        except TimeoutError:
                            continue
        self.assertIn(b" 504 ", reply.split(b"\r\n")[0])
        self.assertLess(time.monotonic() - started, 8)


if __name__ == "__main__":
    unittest.main()
