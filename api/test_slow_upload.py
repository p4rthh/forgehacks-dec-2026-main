"""An upload that trickles in is given up on (#19)."""

import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from api import check_server, upload_folder
from api.limits import Limits
from api.upload_folder import PREFIX, UploadFolder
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

    def test_bytes_now_and_then_after_a_fast_start_are_not_enough(self) -> None:
        size = 2_000_000
        head = (f"POST /api/checks HTTP/1.1\r\nHost: x\r\nContent-Type: {MULTIPART}\r\n"
                f"Content-Length: {size}\r\n\r\n").encode()
        # Most of it at once: the average rate alone would now allow about three more minutes.
        with patch.object(check_server, "UPLOAD_GRACE_SECONDS", 1), \
                patch.object(check_server, "UPLOAD_STALL_WINDOW_SECONDS", 1):
            with running(configured_readers(fake=True)) as server:
                with socket.create_connection(("127.0.0.1", server.server_port), timeout=10) as caller:
                    caller.sendall(head + b"a" * (size - 500_000))
                    started = time.monotonic()
                    reply = b""
                    caller.settimeout(0.2)
                    while not reply and time.monotonic() - started < 10:
                        try:
                            caller.sendall(b"a")
                            reply = caller.recv(4096)
                        except TimeoutError:
                            continue
        self.assertIn(b" 504 ", reply.split(b"\r\n")[0])

    def test_a_steady_slow_upload_is_let_through_the_windows(self) -> None:
        body = b"a" * 40_000  # not a form: it is refused for that once it has all arrived
        head = (f"POST /api/checks HTTP/1.1\r\nHost: x\r\nContent-Type: {MULTIPART}\r\n"
                f"Content-Length: {len(body)}\r\n\r\n").encode()
        with patch.object(check_server, "UPLOAD_GRACE_SECONDS", 1), \
                patch.object(check_server, "UPLOAD_STALL_WINDOW_SECONDS", 1):
            with running(configured_readers(fake=True)) as server:
                with socket.create_connection(("127.0.0.1", server.server_port), timeout=10) as caller:
                    caller.sendall(head)
                    for at in range(0, len(body), 4_000):  # about 13 KiB a second for three seconds
                        caller.sendall(body[at:at + 4_000])
                        time.sleep(0.3)
                    reply = caller.recv(4096)
        self.assertIn(b" 400 ", reply.split(b"\r\n")[0])

    def test_one_address_holds_less_when_a_proxy_header_tells_visitors_apart(self) -> None:
        readers = configured_readers(fake=True)
        with running(readers) as server:
            self.assertEqual(server.upload_budget.per_visitor, server.limits.upload_bytes // 2)
        with running(readers, limits=Limits(client_ip_header="x-forwarded-for")) as server:
            self.assertEqual(server.upload_budget.per_visitor, check_server.MAX_BODY_BYTES)


KILLED = """
import os, sys
from api.upload_folder import UploadFolder
folder = UploadFolder(sys.argv[1])
(folder.path / "samedeal-x").mkdir()
(folder.path / "samedeal-x" / "upload.png").write_bytes(b"invented")
print(folder.path, flush=True)
os._exit(1)  # as if killed: nothing is cleaned up
"""


class LeftBehindTests(unittest.TestCase):
    def test_the_next_start_clears_a_killed_services_upload_and_nothing_else(self) -> None:
        with tempfile.TemporaryDirectory() as base:
            done = subprocess.run(
                [sys.executable, "-c", KILLED, base], capture_output=True, text=True, timeout=60,
                cwd=Path(__file__).resolve().parent.parent,
            )
            left = Path(done.stdout.strip())
            self.assertTrue((left / "samedeal-x" / "upload.png").is_file(), done.stderr)
            foreign = Path(base) / (PREFIX + "not-ours")  # no lock of ours in it
            foreign.mkdir()
            (foreign / "keep.txt").write_text("keep")
            other = Path(base) / "somebody-else"
            other.mkdir()
            running_one = UploadFolder(base)
            second = UploadFolder(base)
            try:
                self.assertFalse(left.exists())
                self.assertTrue((foreign / "keep.txt").is_file())
                self.assertTrue(other.is_dir())
                self.assertTrue(running_one.path.is_dir(), "a running service's folder was removed")
            finally:
                second.close()
                running_one.close()
            self.assertFalse(running_one.path.exists())

    def test_a_link_with_the_folder_name_is_not_followed(self) -> None:
        with tempfile.TemporaryDirectory() as base, tempfile.TemporaryDirectory() as elsewhere:
            (Path(elsewhere) / upload_folder.LOCK_NAME).write_bytes(b"")
            (Path(elsewhere) / "keep.txt").write_text("keep")
            try:
                (Path(base) / (PREFIX + "link")).symlink_to(elsewhere, target_is_directory=True)
            except OSError as error:
                self.skipTest(f"links cannot be made here: {error}")
            upload_folder.clear_left_behind(base)
            self.assertTrue((Path(elsewhere) / "keep.txt").is_file())
            self.assertTrue((Path(elsewhere) / upload_folder.LOCK_NAME).is_file())

    @unittest.skipIf(os.name == "nt", "Windows cannot delete an open lock file")
    def test_a_folder_is_removed_only_while_its_lock_is_held(self) -> None:
        # A service starting at the same moment must not take a folder that is about to go.
        with tempfile.TemporaryDirectory() as base:
            left = Path(base) / (PREFIX + "left")
            left.mkdir()
            (left / upload_folder.LOCK_NAME).write_bytes(b"")
            (left / "samedeal-x").mkdir()
            taken_meanwhile = []
            remove = shutil.rmtree

            def while_removing(folder, **options):
                with (left / upload_folder.LOCK_NAME).open("r+b") as other:
                    taken_meanwhile.append(upload_folder._lock(other))
                remove(folder, **options)

            with patch.object(upload_folder.shutil, "rmtree", while_removing):
                upload_folder.clear_left_behind(base)
            self.assertEqual(taken_meanwhile, [False])
            self.assertFalse(left.exists())


if __name__ == "__main__":
    unittest.main()
