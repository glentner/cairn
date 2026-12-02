"""Gate: the row goldens, and the harness that grades them, changed only by what subtask rows add.

Footprint: one Python process, stdlib only, under 50 MB; `git` children run one at a time.
Run from the worktree root: `uv run python -I spec/subtask-rows/verify/goldens.py [--expanded]`.

It reads staged or committed state only, never the working copy: the tree it grades is
`GATE_HEAD`, a revision, or by default the index (stage before it runs). The base is
`GATE_BASE`, or else `git merge-base HEAD origin/main`, so it is squash-safe and survives a
rebase. Either way the base must be an ancestor of both HEAD and origin/main and hold the
cycles this one builds on (the goldens, list-sort's store, section-groups' lanes): a base
before them, or the branch's own head, is refused, never graded.

Checks, each printing `ok <label>` or `FAIL <label>: why`:

- `base`: the base is acceptable, as above (its SHA is printed).
- `frozen`: `src/cairn/db/editing.py`, `tests/golden/rows/rights.json`, every `conftest.py`,
  `pytest.ini`, `tox.ini` and `setup.cfg`, pytest's settings in `pyproject.toml`, and every
  My Tasks and team golden the base has (`mine*`, `team*`, `*-mine.*`) are byte-identical to
  the base.
- `kept`: every golden the base has is still there.
- `same-rows`: every other golden the base has parses to the same tree as the base's once this
  cycle's three additions are taken back out. Each must sit in its one place, in its one shape:
  every `.task-row`'s second element is its lead cell (an empty `span.task-row__lead`, or a
  `button.task-row__lead.task-row__chev` holding only its icon); `.list__head`'s second element
  is an empty `span.list__lead`; a `div.task-branch` (id `branch-N`, `data-task-id` N) holds
  exactly row N. A lead cell anywhere else, an expanded block (`task-kids`) in a golden that
  existed before, or any other difference fails.
- `harness`: every top-level definition of the base's `tests/test_row_html.py` is unchanged,
  except `CASES`, which keeps every base entry as it was and may only add; every top-level
  definition of `tests/test_row_rights.py` is unchanged, except `ROW`, which must be exactly
  `("components/task_row.html", "components/task_branch.html")`, and `is_the_panes`, whose
  `not on(ROW)` must read `not any(on(name) for name in ROW)` and nothing else.
- `reach`: no other test file added or changed since the base imports either module whole,
  sets anything on them, patches with them, or mentions `CAIRN_GOLDEN`, `sys.modules` or
  `importlib`; no `conftest.py`, `pytest.ini`, `tox.ini` or `setup.cfg` anywhere changes (in
  `frozen`).
- `expanded` (with `--expanded`): at least one golden draws an expanded parent.
"""

from __future__ import annotations

import ast
import os
import re
import subprocess
import sys
from html.parser import HTMLParser

GOLDEN = "tests/golden/rows"
HTML = "tests/test_row_html.py"
RIGHTS = "tests/test_row_rights.py"
FROZEN_FILES = ("src/cairn/db/editing.py", f"{GOLDEN}/rights.json", "tests/conftest.py")
FROZEN_GOLDEN = re.compile(r"^(mine|team)[.-]|-mine\.")
NEEDS = (  # what the base must hold: the goldens, list-sort's store, section-groups' lanes
    f"{GOLDEN}/rights.json",
    "src/cairn/db/views.py",
    "src/cairn/web/templates/components/lane_value.html",
)
ROW_AFTER = ("components/task_row.html", "components/task_branch.html")
REACH = re.compile(
    r"CAIRN_GOLDEN|sys\.modules|importlib|(test_row_html|test_row_rights)\.\w+\s*=(?!=)"
    r"|setattr\([^)]*(test_row_html|test_row_rights|row_html|row_rights)"
)
HARNESSES = {"tests.test_row_html", "tests.test_row_rights"}
SETTINGS = re.compile(r"(^|/)(conftest\.py|pytest\.ini|tox\.ini|setup\.cfg)$")
VOID = {
    "area",
    "base",
    "br",
    "col",
    "embed",
    "hr",
    "img",
    "input",
    "link",
    "meta",
    "source",
    "track",
    "wbr",
}


def git(*args: str, ok: bool = False) -> str:
    done = subprocess.run(["git", *args], capture_output=True, text=True)
    if done.returncode != 0 and not ok:
        raise RuntimeError(f"git {' '.join(args)}: {done.stderr.strip()}")
    return done.stdout if done.returncode == 0 else ""


def show(rev: str, path: str) -> str | None:
    done = subprocess.run(["git", "show", f"{rev}:{path}"], capture_output=True, text=True)
    return done.stdout if done.returncode == 0 else None


def listing(rev: str, folder: str) -> set[str]:
    """Paths under `folder` at `rev`; "" is the index."""
    if rev == "":
        out = git("ls-files", "--", folder)
    else:
        out = git("ls-tree", "-r", "--name-only", rev, "--", folder, ok=True)
    return {line for line in out.splitlines() if line}


def goldens(rev: str) -> set[str]:
    return {p.rsplit("/", 1)[1] for p in listing(rev, GOLDEN)}


def pytest_settings(text: str | None) -> str:
    found = re.findall(r"(?ms)^\[tool\.pytest[^\n]*\n.*?(?=^\[|\Z)", text or "")
    return "".join(found)


class Node:
    def __init__(self, tag: str, attrs: dict[str, str]) -> None:
        self.tag = tag
        self.attrs = attrs
        self.children: list[Node | str] = []

    def classes(self) -> set[str]:
        return set(self.attrs.get("class", "").split())

    def elements(self) -> list[Node]:
        return [c for c in self.children if isinstance(c, Node)]


class Tree(HTMLParser):
    """A small DOM: enough to take elements out, then compare."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = Node("#root", {})
        self.stack = [self.root]

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        node = Node(tag, {k: v or "" for k, v in attrs})
        self.stack[-1].children.append(node)
        if tag not in VOID:
            self.stack.append(node)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.stack[-1].children.append(Node(tag, {k: v or "" for k, v in attrs}))

    def handle_endtag(self, tag: str) -> None:
        for depth in range(len(self.stack) - 1, 0, -1):
            if self.stack[depth].tag == tag:
                del self.stack[depth:]
                return
        raise ValueError(f"stray </{tag}>")

    def handle_data(self, data: str) -> None:
        text = " ".join(data.split())
        if text:
            self.stack[-1].children.append(text)

    def handle_comment(self, data: str) -> None:
        self.stack[-1].children.append(f"<!--{data}-->")

    def handle_decl(self, decl: str) -> None:
        self.stack[-1].children.append(f"<!{decl}>")


def parse(html: str) -> Node:
    tree = Tree()
    tree.feed(html)
    tree.close()
    return tree.root


ADDED = {"task-row__lead", "task-row__chev", "list__lead", "task-branch"}


def lead_ok(cell: Node) -> bool:
    attrs = set(cell.attrs)
    if cell.classes() == {"task-row__lead"}:
        return cell.tag == "span" and attrs <= {"class", "aria-hidden"} and not cell.children
    if cell.classes() == {"task-row__lead", "task-row__chev"}:
        allowed = {"class", "type", "id", "title", "name", "value"}
        named = all(k in allowed or k.startswith(("hx-", "aria-", "data-")) for k in attrs)
        icon = all(isinstance(c, Node) and c.tag == "svg" for c in cell.children)
        return cell.tag == "button" and named and icon
    return False


def branch_ok(branch: Node) -> bool:
    task = branch.attrs.get("data-task-id", "")
    kids = branch.elements()
    return (
        branch.tag == "div"
        and branch.classes() == {"task-branch"}
        and set(branch.attrs) <= {"class", "id", "data-task-id", "hx-swap-oob"}
        and branch.attrs.get("id", f"branch-{task}") == f"branch-{task}"
        and len(branch.children) == 1
        and len(kids) == 1
        and "task-row" in kids[0].classes()
        and kids[0].attrs.get("data-task-id") == task
    )


def take_back(node: Node, problems: list[str]) -> None:
    """Remove this cycle's additions, in their one place and shape, from a tree drawn after
    it, in place. Anything else that looks like an addition is a problem."""
    if "task-row" in node.classes():
        cells = node.elements()
        if len(cells) < 2 or not lead_ok(cells[1]):
            problems.append(f"row {node.attrs.get('id')} has no lead cell second")
        else:
            node.children.remove(cells[1])
    if "list__head" in node.classes():
        cells = node.elements()
        lead = cells[1] if len(cells) > 1 else None
        if lead is None or lead.classes() != {"list__lead"} or lead.children:
            problems.append("the head has no lead cell second")
        elif set(lead.attrs) <= {"class", "aria-hidden"} and lead.tag == "span":
            node.children.remove(lead)
        else:
            problems.append("the head's lead cell has another shape")
    kept: list[Node | str] = []
    for child in node.children:
        if isinstance(child, str):
            kept.append(child)
            continue
        take_back(child, problems)
        if "task-branch" in child.classes():
            if not branch_ok(child):
                problems.append(f"branch of another shape {child.attrs}")
                kept.append(child)
                continue
            row = child.elements()[0]
            oob = child.attrs.get("hx-swap-oob")
            if oob is not None and "hx-swap-oob" not in row.attrs:
                row.attrs["hx-swap-oob"] = oob
            kept.append(row)
            continue
        if child.classes() & ADDED:
            problems.append(f"{sorted(child.classes() & ADDED)} out of place")
        kept.append(child)
    node.children = kept


def text(node: Node | str) -> str:
    if isinstance(node, str):
        return node
    inner = "".join(text(c) for c in node.children)
    if node.tag == "#root":
        return inner
    attrs = "".join(f" {k}={v!r}" for k, v in sorted(node.attrs.items()))
    end = "" if node.tag in VOID else f"</{node.tag}>"
    return f"<{node.tag}{attrs}>{inner}{end}\n"


def first_difference(a: str, b: str) -> str:
    left, right = a.splitlines(), b.splitlines()
    for at, (x, y) in enumerate(zip(left, right, strict=False)):
        if x != y:
            return f"line {at + 1}: base {x[:160]!r} / now {y[:160]!r}"
    return f"lengths differ: base {len(left)} lines, now {len(right)}"


def definitions(source: str) -> dict[str, ast.AST]:
    """Every top-level name a module defines or imports, with the statement that does it."""
    found: dict[str, ast.AST] = {}
    for node in ast.parse(source).body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            found[node.name] = node
        elif isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for target in targets:
                for name in ast.walk(target):
                    if isinstance(name, ast.Name):
                        found[name.id] = node
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                found[alias.asname or alias.name] = node
    return found


def dump(node: ast.AST | None) -> str:
    return ast.dump(node) if node is not None else "<missing>"


def cases(node: ast.AST | None) -> list[str]:
    if isinstance(node, ast.Assign) and isinstance(node.value, ast.Tuple):
        return [ast.dump(e) for e in node.value.elts]
    return []


def harness(base: str, head: str) -> list[str]:
    problems: list[str] = []
    old, new = definitions(show(base, HTML) or ""), definitions(show(head, HTML) or "")
    for name, node in old.items():
        if name == "CASES":
            missing = [c for c in cases(node) if c not in cases(new.get(name))]
            if missing or not cases(node):
                problems.append(f"{HTML} CASES lost {len(missing)} base entries")
        elif dump(node) != dump(new.get(name)):
            problems.append(f"{HTML} {name} changed")
    old_text = show(base, RIGHTS) or ""
    old, new = definitions(old_text), definitions(show(head, RIGHTS) or "")
    for name, node in old.items():
        if name == "ROW":
            value = new.get(name)
            ok = isinstance(value, ast.Assign) and ast.literal_eval(value.value) == ROW_AFTER
            if not ok:
                problems.append(f"{RIGHTS} ROW is not {ROW_AFTER}")
        elif name == "is_the_panes":
            source = ast.get_source_segment(old_text, node) or ""
            if "not on(ROW)" not in source:
                problems.append(f"{RIGHTS} base is_the_panes has no `not on(ROW)`")
                continue
            want = source.replace("not on(ROW)", "not any(on(name) for name in ROW)")
            if dump(ast.parse(want).body[0]) != dump(new.get(name)):
                problems.append(f"{RIGHTS} is_the_panes changed beyond its ROW test")
        elif dump(node) != dump(new.get(name)):
            problems.append(f"{RIGHTS} {name} changed")
    return problems


def reach(base: str, head: str) -> list[str]:
    problems = []
    for path in sorted(listing(head, "tests")):
        if path in (HTML, RIGHTS) or not path.endswith(".py"):
            continue
        now = show(head, path) or ""
        if now == show(base, path):
            continue
        for node in ast.walk(ast.parse(now)):
            whole = isinstance(node, ast.Import) and any(a.name in HARNESSES for a in node.names)
            whole |= isinstance(node, ast.ImportFrom) and any(
                f"{node.module}.{a.name}" in HARNESSES for a in node.names
            )
            if whole:
                problems.append(f"{path}: imports a golden harness module whole")
        for line in now.splitlines():
            if REACH.search(line):
                problems.append(f"{path}: {line.strip()[:120]}")
    return problems


def base_problems(base: str) -> list[str]:
    problems = []
    for side in ("HEAD", "origin/main"):
        if subprocess.run(["git", "merge-base", "--is-ancestor", base, side]).returncode != 0:
            problems.append(f"not an ancestor of {side}")
    problems += [f"has no {path}" for path in NEEDS if show(base, path) is None]
    return problems


def main(argv: list[str]) -> int:
    head = os.environ.get("GATE_HEAD", "")  # "" is the index: `git show :path`
    base = os.environ.get("GATE_BASE") or git("merge-base", "HEAD", "origin/main").strip()
    base = git("rev-parse", base).strip()
    failed = 0

    def report(label: str, problems: list[str]) -> None:
        nonlocal failed
        if problems:
            failed += 1
            print(f"FAIL {label}: " + "; ".join(problems[:8]))
        else:
            print(f"ok {label}")

    problems = base_problems(base)
    report(f"base {base[:12]}", problems)
    if problems:
        return 1

    before, after = goldens(base), goldens(head)
    frozen = [*FROZEN_FILES, *(f"{GOLDEN}/{n}" for n in sorted(before) if FROZEN_GOLDEN.search(n))]
    changed = [p for p in frozen if show(base, p) != show(head, p)]
    every = {p for p in listing(base, ".") | listing(head, ".") if SETTINGS.search(p)}
    changed += [p for p in sorted(every) if show(base, p) != show(head, p)]
    if pytest_settings(show(base, "pyproject.toml")) != pytest_settings(
        show(head, "pyproject.toml")
    ):
        changed.append("pyproject.toml [tool.pytest]")
    report("frozen", changed)
    report("kept", sorted(before - after))

    problems = []
    for name in sorted(before & after):
        if not name.endswith(".html") or FROZEN_GOLDEN.search(name):
            continue
        was = parse(show(base, f"{GOLDEN}/{name}") or "")
        now = parse(show(head, f"{GOLDEN}/{name}") or "")
        wrong: list[str] = []
        take_back(now, wrong)
        if wrong:
            problems.append(f"{name}: {wrong[0][:160]}")
        elif text(was) != text(now):
            problems.append(f"{name}: {first_difference(text(was), text(now))}")
    report("same-rows", problems)
    report("harness", harness(base, head))
    report("reach", reach(base, head))

    if "--expanded" in argv:
        drawn = [n for n in after if 'class="task-kids"' in (show(head, f"{GOLDEN}/{n}") or "")]
        report("expanded", [] if drawn else ["no golden draws an expanded parent"])
    return 1 if failed else 0


if __name__ == "__main__":
    status = main(sys.argv[1:])
    sys.exit(status)
