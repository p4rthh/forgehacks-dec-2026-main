"""Where an upload touches the disk: one folder for each running service.

The service deletes an upload as soon as it is read. A killed process cannot, so
the next start clears what it left. A folder is removed only when it carries this
module's name and its lock can be taken, which shows its owner is gone.
"""

from __future__ import annotations

from contextlib import suppress
import os
from pathlib import Path
import shutil
from tempfile import gettempdir, mkdtemp
from typing import BinaryIO

PREFIX = "samedeal-uploads-"
LOCK_NAME = "owner.lock"


def _lock(handle: BinaryIO) -> bool:
    """Take the lock without waiting. The system drops it when its process ends, however it ends."""
    try:
        if os.name == "nt":
            import msvcrt

            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return False
    return True


def clear_left_behind(base: str) -> None:
    """Remove the folders of services that are no longer running."""
    for folder in Path(base).glob(PREFIX + "*"):
        lock = folder / LOCK_NAME
        with suppress(OSError):  # another user's, or already gone
            # A link or a Windows junction leads elsewhere: nothing behind it is ours to empty.
            if folder.resolve() != Path(base).resolve() / folder.name or not lock.is_file():
                continue
            # In a shared /tmp another user's folder could be swapped under our feet.
            if os.name != "nt" and folder.lstat().st_uid != os.geteuid():
                continue
            with lock.open("r+b") as handle:
                if not _lock(handle):
                    continue  # its service is running
                _empty(folder)
                if os.name != "nt":
                    lock.unlink()  # while held, so its owner to be sees it is gone
            # Windows cannot delete an open file. Should a service have taken the folder
            # by now, its open lock stops both of these and it loses nothing.
            if os.name == "nt":
                lock.unlink()
            folder.rmdir()


def _empty(folder: Path) -> None:
    """Delete everything but the lock. A failure leaves the lock, so a later start tries again."""
    for entry in folder.iterdir():
        if entry.name == LOCK_NAME:
            continue
        if entry.is_dir() and not entry.is_symlink():
            shutil.rmtree(entry)
        else:
            entry.unlink()


class UploadFolder:
    """This service's own folder, held until `close`."""

    def __init__(self, base: str | None = None) -> None:
        base = base or gettempdir()
        clear_left_behind(base)
        while True:
            self.path = Path(mkdtemp(prefix=PREFIX, dir=base))
            self._handle = (self.path / LOCK_NAME).open("w+b")
            # Another service starting at this moment may have taken it for a dead one's.
            if _lock(self._handle) and (self.path / LOCK_NAME).is_file():
                return
            self._handle.close()

    def close(self) -> None:
        self._handle.close()
        shutil.rmtree(self.path, ignore_errors=True)
