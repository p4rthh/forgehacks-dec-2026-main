"""Nothing from a document reaches the server's error output (#19)."""

from contextlib import redirect_stderr
import io
import unittest

from api.reading_service import configured_readers
from api.test_check_server import running


class ServerLogTests(unittest.TestCase):
    def test_an_unhandled_error_logs_its_type_and_nothing_else(self) -> None:
        output = io.StringIO()
        with running(configured_readers(fake=True)) as server, redirect_stderr(output):
            try:
                try:
                    raise ValueError("INVENTED-DOCUMENT-TEXT quoted by a reader")
                except ValueError:
                    raise ConnectionResetError("INVENTED-CALLER-DETAIL")  # the reply failed too
            except ConnectionResetError:
                server.handle_error(None, ("127.0.0.1", 1))
        self.assertEqual(output.getvalue(), "request failed: ConnectionResetError\n")


if __name__ == "__main__":
    unittest.main()
