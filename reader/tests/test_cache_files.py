"""A saved reading is reused only while the code that made it is unchanged."""

from pathlib import Path

from api.reading_service import _READER_CACHE_FILES

REPO = Path(__file__).resolve().parents[2]
# The command line tool and the package marker take no part in a reading.
NOT_PART_OF_A_READING = {"__init__.py", "cli.py"}


def test_every_reader_module_is_in_the_cache_key():
    modules = {f"reader/{path.name}" for path in (REPO / "reader").glob("*.py")
               if path.name not in NOT_PART_OF_A_READING}
    assert modules - set(_READER_CACHE_FILES) == set()
