"""Check that fixed English worker-facing text never uses verdict words (rule 7, #40)."""

from __future__ import annotations

import ast
from pathlib import Path
import re
import unittest

REPO = Path(__file__).resolve().parents[1]
ENGINE_WARNINGS = REPO / "engine" / "warnings.py"
API_DIR = REPO / "api"
COPY_TS = REPO / "web" / "src" / "copy.ts"

# Same word list as receipt/test_summary.py (rule 7 in docs/product-rules.md).
VERDICT_WORDS = re.compile(r"\b(?:legal|illegal|safe|unsafe|scam|fraud)\b", re.IGNORECASE)
URL_RE = re.compile(r"https?://\S+|www\.\S+", re.IGNORECASE)

# Exact full sentences allowed to contain verdict words, each with a one-line reason.
ALLOWED_SENTENCES: dict[str, str] = {
    "No signs found does not mean this job is genuine or safe.": (
        "Disclaims safety instead of calling a job safe (rule 8)."
    ),
    "SameDeal shows differences between two documents. It is not legal advice.": (
        "States that SameDeal is not legal advice rather than judging the contract (rule 7)."
    ),
    "These are places to ask for help. SameDeal cannot say that a contract is safe or legal.": (
        "Explicitly states SameDeal cannot judge a contract as safe or legal (rules 7 and 8)."
    ),
}

# Non-worker-facing files in api/ (tests, live probe script, hand-labelled eval fixture).
SKIP_API_FILES = frozenset({"live_smoke.py", "passport_cases.py"})

_IGNORED_DICT_KEYS = frozenset({"url", "title", "code", "id", "key", "indicator", "fact", "model"})
_REGEX_CALLS = frozenset({"compile", "match", "fullmatch", "search", "findall", "finditer", "sub", "subn", "split"})


def _line_has_violation(text: str) -> bool:
    stripped = text.strip()
    if not stripped or stripped in ALLOWED_SENTENCES:
        return False
    cleaned = URL_RE.sub("", stripped)
    return VERDICT_WORDS.search(cleaned) is not None


def _is_docstring(node: ast.AST, parents: dict[ast.AST, ast.AST]) -> bool:
    expr = parents.get(node)
    if not isinstance(expr, ast.Expr):
        return False
    owner = parents.get(expr)
    return (
        isinstance(owner, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
        and owner.body
        and owner.body[0] is expr
    )


def _is_in_annotation(node: ast.AST, parents: dict[ast.AST, ast.AST]) -> bool:
    cur: ast.AST | None = node
    while cur is not None:
        parent = parents.get(cur)
        if isinstance(parent, ast.AnnAssign) and parent.annotation is cur:
            return True
        if isinstance(parent, ast.arg) and parent.annotation is cur:
            return True
        if isinstance(parent, (ast.FunctionDef, ast.AsyncFunctionDef)) and parent.returns is cur:
            return True
        cur = parent
    return False


def _is_in_regex_arg(node: ast.AST, parents: dict[ast.AST, ast.AST]) -> bool:
    cur: ast.AST | None = node
    while cur is not None:
        parent = parents.get(cur)
        if isinstance(parent, ast.Call) and parent.args and parent.args[0] is cur:
            func = parent.func
            func_name = func.attr if isinstance(func, ast.Attribute) else (func.id if isinstance(func, ast.Name) else "")
            if func_name in _REGEX_CALLS:
                return True
        if not isinstance(parent, (ast.JoinedStr, ast.BinOp, ast.FormattedValue)):
            return False
        cur = parent
    return False


def _is_ignored_python_string(node: ast.AST, parents: dict[ast.AST, ast.AST]) -> bool:
    if _is_docstring(node, parents) or _is_in_annotation(node, parents) or _is_in_regex_arg(node, parents):
        return True
    parent = parents.get(node)
    if isinstance(parent, ast.Dict):
        # Ignore dict keys (code names).
        if node in parent.keys:
            return True
        # Ignore values under metadata keys (links, source titles, codes).
        for key, value in zip(parent.keys, parent.values):
            if value is node and isinstance(key, ast.Constant) and key.value in _IGNORED_DICT_KEYS:
                return True
    if isinstance(parent, ast.Call):
        func = parent.func
        func_name = func.attr if isinstance(func, ast.Attribute) else (func.id if isinstance(func, ast.Name) else "")
        if func_name == "CheckError" and parent.args and parent.args[0] is node:
            return True
        if func_name in {"getenv", "get"} and isinstance(func, ast.Attribute) and parent.args and parent.args[0] is node:
            if isinstance(func.value, ast.Attribute) and func.value.attr == "environ":
                return True
    if isinstance(parent, ast.Subscript) and isinstance(parent.value, ast.Attribute) and parent.value.attr == "environ":
        return True
    return False


def find_violations_in_python(source: str, filename: str) -> list[tuple[int, str]]:
    """Return (lineno, text) violations in non-code string literals of a Python file."""
    tree = ast.parse(source, filename=filename)
    parents: dict[ast.AST, ast.AST] = {}
    for parent in ast.walk(tree):
        for child in ast.iter_child_nodes(parent):
            parents[child] = parent

    violations: list[tuple[int, str]] = []
    seen_joined: set[ast.AST] = set()

    for node in ast.walk(tree):
        if isinstance(node, ast.JoinedStr):
            if _is_ignored_python_string(node, parents):
                continue
            parts = [v.value if isinstance(v, ast.Constant) and isinstance(v.value, str) else " " for v in node.values]
            for v in node.values:
                if isinstance(v, ast.Constant):
                    seen_joined.add(v)
            text = "".join(parts)
            if _line_has_violation(text):
                violations.append((node.lineno, text))
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            if node in seen_joined or _is_ignored_python_string(node, parents):
                continue
            # Also skip constant fragments inside an ignored JoinedStr (e.g. regex f-strings).
            parent = parents.get(node)
            if isinstance(parent, ast.JoinedStr) and _is_ignored_python_string(parent, parents):
                continue
            if _line_has_violation(node.value):
                violations.append((node.lineno, node.value))
    return violations


def _extract_ts_en_block(source: str) -> tuple[str, int]:
    """Extract the body of `const en = { ... };` and its 1-based starting line number."""
    match = re.search(r"\bconst\s+en\s*(?::[^=]+)?=\s*\{", source)
    if not match:
        raise AssertionError("Could not find `const en = {` in copy.ts")
    start = match.end() - 1
    start_line = source.count("\n", 0, start) + 1
    depth = 0
    i = start
    n = len(source)
    while i < n:
        ch = source[i]
        nxt = source[i : i + 2]
        if nxt == "//":
            nl = source.find("\n", i)
            i = n if nl == -1 else nl + 1
            continue
        if nxt == "/*":
            end_c = source.find("*/", i + 2)
            i = n if end_c == -1 else end_c + 2
            continue
        if ch in ("'", '"'):
            quote = ch
            i += 1
            while i < n:
                if source[i] == "\\":
                    i += 2
                    continue
                if source[i] == quote:
                    i += 1
                    break
                i += 1
            continue
        if ch == "`":
            i += 1
            expr_depth = 0
            while i < n:
                if source[i] == "\\":
                    i += 2
                    continue
                if expr_depth == 0 and source[i] == "`":
                    i += 1
                    break
                if source[i : i + 2] == "${":
                    expr_depth += 1
                    i += 2
                    continue
                if expr_depth > 0 and source[i] == "{":
                    expr_depth += 1
                elif expr_depth > 0 and source[i] == "}":
                    expr_depth -= 1
                i += 1
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return source[start : i + 1], start_line
        i += 1
    raise AssertionError("Unclosed `const en = {` block in copy.ts")


def _extract_ts_strings(block: str, start_line: int) -> list[tuple[int, str]]:
    """Extract string and template literal text values from a JS/TS object literal, ignoring comments and keys."""
    results: list[tuple[int, str]] = []
    i = 0
    n = len(block)
    line = start_line
    while i < n:
        ch = block[i]
        nxt = block[i : i + 2]
        if nxt == "//":
            while i < n and block[i] != "\n":
                i += 1
            continue
        if nxt == "/*":
            end_c = block.find("*/", i + 2)
            chunk = block[i:] if end_c == -1 else block[i : end_c + 2]
            line += chunk.count("\n")
            i = n if end_c == -1 else end_c + 2
            continue
        if ch in ("'", '"'):
            quote = ch
            lit_line = line
            i += 1
            buf: list[str] = []
            while i < n:
                if block[i] == "\\" and i + 1 < n:
                    buf.append(block[i + 1])
                    if block[i + 1] == "\n":
                        line += 1
                    i += 2
                    continue
                if block[i] == quote:
                    i += 1
                    break
                if block[i] == "\n":
                    line += 1
                buf.append(block[i])
                i += 1
            # Skip quoted object property keys like `"free housing": ...`.
            j = i
            while j < n and block[j] in " \t":
                j += 1
            if j < n and block[j] == ":":
                continue
            results.append((lit_line, "".join(buf)))
            continue
        if ch == "`":
            lit_line = line
            i += 1
            buf = []
            expr_depth = 0
            while i < n:
                if block[i] == "\\" and i + 1 < n:
                    if expr_depth == 0:
                        buf.append(block[i + 1])
                    if block[i + 1] == "\n":
                        line += 1
                    i += 2
                    continue
                if expr_depth == 0 and block[i] == "`":
                    i += 1
                    break
                if block[i : i + 2] == "${":
                    if expr_depth == 0:
                        buf.append(" ")
                    expr_depth += 1
                    i += 2
                    continue
                if expr_depth > 0:
                    if block[i] == "{":
                        expr_depth += 1
                    elif block[i] == "}":
                        expr_depth -= 1
                    if block[i] == "\n":
                        line += 1
                    i += 1
                    continue
                if block[i] == "\n":
                    line += 1
                buf.append(block[i])
                i += 1
            results.append((lit_line, "".join(buf)))
            continue
        if ch == "\n":
            line += 1
        i += 1
    return results


def find_violations_in_copy_ts(source: str) -> list[tuple[int, str]]:
    """Return (lineno, text) violations in English strings of `web/src/copy.ts`."""
    block, start_line = _extract_ts_en_block(source)
    return [(lineno, text) for lineno, text in _extract_ts_strings(block, start_line) if _line_has_violation(text)]


class WordingRuleTests(unittest.TestCase):
    def test_engine_warnings_uses_no_verdict_words(self) -> None:
        violations = find_violations_in_python(ENGINE_WARNINGS.read_text(encoding="utf-8"), str(ENGINE_WARNINGS))
        self.assertEqual(violations, [], f"Verdict words in engine/warnings.py: {violations}")

    def test_api_uses_no_verdict_words(self) -> None:
        all_violations: list[tuple[str, int, str]] = []
        for path in sorted(API_DIR.glob("*.py")):
            if path.name.startswith("test_") or path.name in SKIP_API_FILES:
                continue
            for lineno, text in find_violations_in_python(path.read_text(encoding="utf-8"), str(path)):
                all_violations.append((f"api/{path.name}", lineno, text))
        self.assertEqual(all_violations, [], f"Verdict words in api/: {all_violations}")

    def test_web_copy_ts_english_uses_no_verdict_words(self) -> None:
        violations = find_violations_in_copy_ts(COPY_TS.read_text(encoding="utf-8"))
        self.assertEqual(violations, [], f"Verdict words in web/src/copy.ts: {violations}")

    def test_self_check_catches_bad_sentence_in_engine_warnings(self) -> None:
        mutated = ENGINE_WARNINGS.read_text(encoding="utf-8") + '\nBAD_NOTE = "This contract is safe to sign."\n'
        self.assertTrue(find_violations_in_python(mutated, "engine/warnings.py"))

    def test_self_check_catches_bad_sentence_in_api(self) -> None:
        src = 'MSG = "This recruiter looks like a scam."\n'
        self.assertTrue(find_violations_in_python(src, "api/example.py"))
        fstr = 'def msg(name: str) -> str:\n    return f"This offer is illegal for {name}."\n'
        self.assertTrue(find_violations_in_python(fstr, "api/example.py"))
        single_word = 'LABEL = "Unsafe"\n'
        self.assertTrue(find_violations_in_python(single_word, "api/example.py"))
        name_field = 'CONTACT = {"name": "Safe agency"}\n'
        self.assertTrue(find_violations_in_python(name_field, "api/example.py"))

    def test_self_check_catches_bad_sentence_in_copy_ts(self) -> None:
        source = COPY_TS.read_text(encoding="utf-8")
        mutated = source.replace(
            'loadError: "Something went wrong. Go back and try again.",',
            'loadError: "This job is safe and legal.",',
            1,
        )
        self.assertNotEqual(mutated, source)
        self.assertTrue(find_violations_in_copy_ts(mutated))
        mutated_tpl = source.replace(
            'page: (n: number) => `Page ${n}`,',
            'page: (n: number) => `Page ${n} looks like a fraud.`,',
            1,
        )
        self.assertNotEqual(mutated_tpl, source)
        self.assertTrue(find_violations_in_copy_ts(mutated_tpl))

    def test_ignores_code_names_comments_links_and_source_titles(self) -> None:
        py_src = '''"""Docstring mentioning scam, fraud, legal, and safe."""
import re
_PAT = re.compile(r"\\b(?:illegal|safe|scam)\\b")
_FPAT = re.compile(rf"\\b(?:unsafe|fraud)\\b")
SOURCE = {
    "title": "Is it legal or safe? report title",
    "url": "https://example.org/scam-fraud-legal-safe",
    "code": "safe_fallback",
}
SAFE_NOTICE = "No signs found does not mean this job is genuine or safe."
'''
        self.assertEqual(find_violations_in_python(py_src, "api/example.py"), [])

        # Appending a bad sentence onto an allowed sentence must still fail.
        sneaky = 'NOTE = "No signs found does not mean this job is genuine or safe. This contract is safe."\n'
        self.assertTrue(find_violations_in_python(sneaky, "api/example.py"))

        ts_src = """const en = {
  // comment mentioning scam, fraud, legal, illegal, safe, unsafe
  /* block comment: safe scam fraud */
  notLegal: "https://example.org/legal-safe-scam",
  "safe": "Plain label.",
  ok: "These are places to ask for help. SameDeal cannot say that a contract is safe or legal.",
};"""
        self.assertEqual(find_violations_in_copy_ts(ts_src), [])


if __name__ == "__main__":
    unittest.main()
