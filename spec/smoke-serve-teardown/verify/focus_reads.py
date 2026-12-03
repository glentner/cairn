"""The focus checks in tests/browser/ wait; the one-shot focus reads left are the kept ones.

    uv run python -I spec/smoke-serve-teardown/verify/focus_reads.py

Reads the index (`git show :path`), so stage before running. Prints each problem and exits 1
when any of these holds, else prints `ok focus_reads` with the counts it saw:

- a string in `tests/browser/*.py` mentions `activeElement` outside the kept sites: the body of
  `focused()` in palette.py, the `document.activeElement.blur()` action, and the `before` and
  `after` reads in redraw.py;
- `focused(...)` is called other than as `assert not focused(...)`;
- a `:focus` selector appears anywhere but in a locator handed straight to `expect(...)` and
  checked with `.to_have_count(1)`, with no `timeout`;
- `to_be_focused` is called with a `timeout`, or on anything but `expect(...)`;
- `expect.set_options(...)` is called, which could set every wait's timeout at once;
- a waiting focus check this cycle names, found by its message, is missing.

Footprint: one Python process and one `git` per file; under a second.
"""

from __future__ import annotations

import ast
import subprocess
import sys

# The waiting checks that replace the one-shot reads, by file, by the message each carries.
EXPECTED = {
    "tests/browser/palette.py": [
        "the box isn't focused",
        "focus didn't return to the quick-add field",
        "focus didn't return to the row's checkbox",
        "the box isn't focused after All results",
    ],
    "tests/browser/step10.py": [
        "focus left the open drawer",
        "quick-add didn't focus an add-task field",
        "focus not back on the menu button",
    ],
    "tests/browser/redraw.py": ["focus didn't follow the renamed row"],
}
KEPT_BLUR = "document.activeElement.blur()"


def text_of(node: ast.AST) -> str:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(text_of(part) for part in node.values)
    return ""


def parents_of(tree: ast.AST) -> dict[ast.AST, ast.AST]:
    return {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}


def enclosing(node, parents, kind):
    while node in parents:
        node = parents[node]
        if isinstance(node, kind):
            return node
    return None


def is_expect(node) -> bool:
    return isinstance(node, ast.Call) and getattr(node.func, "id", None) == "expect"


def matcher_of(expect_call, parents):
    """The `.name(...)` call made on `expect(...)`, as (name, call), or (None, None)."""
    attribute = parents.get(expect_call)
    if isinstance(attribute, ast.Attribute) and attribute.value is expect_call:
        call = parents.get(attribute)
        if isinstance(call, ast.Call) and call.func is attribute:
            return attribute.attr, call
    return None, None


def has_timeout(call: ast.Call) -> bool:
    return any(keyword.arg == "timeout" for keyword in call.keywords)


def check(path: str, source: str, problems: list[str]) -> list[str]:
    """Problems in one file; returns the messages of the waiting focus checks found."""
    tree = ast.parse(source)
    parents = parents_of(tree)
    found: list[str] = []

    def say(node, why):
        problems.append(f"{path}:{node.lineno}: {why}")

    for node in ast.walk(tree):
        # Strings: a whole f-string is judged once, at its JoinedStr.
        if isinstance(node, ast.JoinedStr) or (
            isinstance(node, ast.Constant)
            and isinstance(node.value, str)
            and not isinstance(parents.get(node), ast.JoinedStr)
        ):
            text = text_of(node)
            if "activeElement" in text:
                function = enclosing(node, parents, ast.FunctionDef)
                assign = enclosing(node, parents, ast.Assign)
                kept = (
                    text == KEPT_BLUR
                    or (path.endswith("palette.py") and function and function.name == "focused")
                    or (
                        path.endswith("redraw.py")
                        and assign is not None
                        and [getattr(t, "id", None) for t in assign.targets]
                        in (["before"], ["after"])
                    )
                )
                if not kept:
                    say(node, f"a one-shot activeElement read: {text!r}")
            if ":focus" in text:
                locator = parents.get(node)
                ok = (
                    isinstance(locator, ast.Call)
                    and isinstance(locator.func, ast.Attribute)
                    and locator.func.attr == "locator"
                    and is_expect(parents.get(locator))
                    and parents[locator].args[:1] == [locator]
                )
                if ok:
                    name, call = matcher_of(parents[locator], parents)
                    ok = (
                        name == "to_have_count"
                        and [text_of(a) or getattr(a, "value", None) for a in call.args] == [1]
                        and not has_timeout(call)
                    )
                if not ok:
                    say(node, f"a :focus selector outside expect(...).to_have_count(1): {text!r}")
        if isinstance(node, ast.Call) and getattr(node.func, "id", None) == "focused":
            negated = parents.get(node)
            if not (
                isinstance(negated, ast.UnaryOp)
                and isinstance(negated.op, ast.Not)
                and isinstance(parents.get(negated), ast.Assert)
            ):
                say(node, "focused() used other than as `assert not focused(...)`")
        if isinstance(node, ast.Attribute) and node.attr == "set_options":
            say(node, "expect.set_options(...): a global expect timeout can undo every wait")
        if isinstance(node, ast.Attribute) and node.attr == "to_be_focused":
            call = parents.get(node)
            if not is_expect(node.value) or (isinstance(call, ast.Call) and has_timeout(call)):
                say(node, "to_be_focused without expect(...), or with a timeout")
        if is_expect(node) and len(node.args) == 2:
            name, _ = matcher_of(node, parents)
            target = node.args[0]
            called = isinstance(target, ast.Call) and target.args
            selector = text_of(target.args[0]) if called else ""
            if name == "to_be_focused" or (name == "to_have_count" and ":focus" in selector):
                found.append(text_of(node.args[1]))
    return found


def main() -> int:
    files = subprocess.run(
        ["git", "ls-files", "tests/browser/*.py"], capture_output=True, text=True, check=True
    ).stdout.split()
    assert files, "no files under tests/browser/ in the index"
    problems: list[str] = []
    counts = {}
    for path in files:
        source = subprocess.run(
            ["git", "show", f":{path}"], capture_output=True, text=True, check=True
        ).stdout
        found = check(path, source, problems)
        counts[path] = len(found)
        for message in EXPECTED.get(path, []):
            if not any(message in each for each in found):
                problems.append(f"{path}: no waiting focus check says {message!r}")
    for problem in problems:
        print(problem)
    if problems:
        print(f"FAIL focus_reads: {len(problems)} problems")
        return 1
    shown = ", ".join(f"{p.rsplit('/', 1)[-1]} {n}" for p, n in counts.items() if n)
    print(f"ok focus_reads: waiting focus checks {shown}")
    return 0


sys.exit(main())
