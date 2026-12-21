"""Open and draw one uploaded PDF, then exit. The check service runs this with a time limit.

Usage: python -m api.pdf_check <promise|contract> < upload.pdf
"""

import json
import sys

from api.check_server import CheckError, _pdf_page_issues, _validate_pdf


def main() -> None:
    contents = sys.stdin.buffer.read()
    try:
        _validate_pdf(contents)
        result = {"issues": _pdf_page_issues(contents, document=sys.argv[1])}
    except CheckError as exc:
        result = {"error": exc.code, "status": int(exc.status)}
    # ASCII on the way out, so the console encoding cannot break it.
    json.dump(result, sys.stdout, allow_nan=False)


if __name__ == "__main__":
    main()
