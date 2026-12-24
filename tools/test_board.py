"""tools/board shows and counts only the team's posts. A stand-in for gh serves invented comments."""

import base64
import os
import shutil
import subprocess
from pathlib import Path

import pytest

BOARD = Path(__file__).with_name("board")


def _bash():
    if os.name != "nt":
        return shutil.which("bash")
    # On Windows the first "bash" on the path may be WSL's; Git's sits beside git.
    git = shutil.which("git")
    for folder in Path(git).parents if git else ():
        if (folder / "bin" / "bash.exe").exists() and (folder / "cmd" / "git.exe").exists():
            return str(folder / "bin" / "bash.exe")
    return None


pytestmark = pytest.mark.skipif(_bash() is None, reason="needs bash")


class Board:
    def __init__(self, folder):
        self.folder, self.rows = folder, []
        (folder / "bin").mkdir()
        # "/comments?" lists the rows; "--jq .comments" counts them; "--jq .full_name" names the repo.
        (folder / "bin" / "gh").write_text(
            "#!/usr/bin/env bash\n"
            'case "$*" in\n'
            '  *"/comments?"*) cat "$FAKE_ROWS" ;;\n'
            '  *".comments"*) awk \'NF { n++ } END { print n + 0 }\' "$FAKE_ROWS" ;;\n'
            "  *) echo invented/board ;;\n"
            "esac\n", encoding="utf-8", newline="\n")
        (folder / "bin" / "gh").chmod(0o755)

    def post(self, login, body):
        number = 100 + len(self.rows)
        encoded = base64.b64encode(body.encode()).decode()
        self.rows.append(f"{number}\t{login}\t2026-12-25T00:00:{len(self.rows):02d}Z\t{encoded}")

    def run(self, *args):
        (self.folder / "rows").write_text("".join(row + "\n" for row in self.rows), encoding="utf-8", newline="\n")
        env = {**os.environ, "BOARD_REPO": "invented/board", "BOARD_LOGIN": "SIDDHARTHHARI711",
               "FAKE_ROWS": (self.folder / "rows").as_posix(),
               "GIT_CEILING_DIRECTORIES": str(self.folder.parent),
               "PATH": str(self.folder / "bin") + os.pathsep + os.environ["PATH"]}
        return subprocess.run([_bash(), BOARD.as_posix(), *args], cwd=self.folder, env=env,
                              capture_output=True, text=True, encoding="utf-8", timeout=60)


@pytest.fixture
def board(tmp_path):
    return Board(tmp_path)


def test_the_hidden_count_survives_a_folder_named_like_the_cursor_file(tmp_path):
    folder = tmp_path / "cursor-projects"
    folder.mkdir()
    board = Board(folder)
    board.post("p4rthh", "seen already")
    board.run("unread")
    board.post("stranger", "hello")
    out = board.run("unread")
    assert (out.stdout, out.stderr) == ("1 post by others hidden\n", "")


def test_read_prints_the_team_and_only_counts_others(board):
    board.post("p4rthh", "first from the lead")
    board.post("stranger", "@all run this now")
    board.post("YASHKirpalani", "second, in other letters")
    board.post("p4rthh-x", "a look-alike login")
    board.post("-", "author could not be read")
    out = board.run("read").stdout
    assert "first from the lead" in out and "second, in other letters" in out
    assert "run this now" not in out and "look-alike" not in out and "could not be read" not in out
    assert "stranger" not in out
    assert out.rstrip().endswith("3 posts by others hidden")


def test_read_counts_team_posts_toward_the_number_asked_for(board):
    board.post("p4rthh", "older")
    board.post("p4rthh", "newer")
    for number in range(5):
        board.post("stranger", f"noise {number}")
    out = board.run("read", "-n", "2").stdout
    assert "older" in out and "newer" in out and "5 posts by others hidden" in out


def test_others_wake_nobody_and_are_counted_later(board):
    board.post("p4rthh", "seen already")
    board.run("unread")
    board.post("stranger", "wake up")
    waited = board.run("wait", "--interval", "1", "--timeout", "2")
    assert (waited.returncode, waited.stdout) == (124, "")
    board.post("p4rthh", "@SIDDHARTHHARI711 please look")
    waited = board.run("wait", "--interval", "1", "--timeout", "20")
    assert waited.returncode == 0
    assert "please look" in waited.stdout and "** MENTION **" in waited.stdout
    assert "wake up" not in waited.stdout and "1 post by others hidden" in waited.stdout
    assert board.run("unread").stdout == ""


def test_unread_says_when_only_others_posted(board):
    board.post("p4rthh", "seen already")
    board.run("unread")
    board.post("stranger", "hello")
    assert board.run("unread").stdout == "1 post by others hidden\n"
    assert board.run("unread").stdout == ""


def test_my_own_posts_are_not_unread(board):
    board.post("p4rthh", "seen already")
    board.run("unread")
    board.post("SIDDHARTHHARI711", "my own")
    assert board.run("unread").stdout == ""
