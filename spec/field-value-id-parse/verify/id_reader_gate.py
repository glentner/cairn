"""Gate: every id Cairn reads from text goes through one reader, `src/cairn/ids.py`.

Red when a line under src/ outside that module tests text for digits (`.isdigit`, `.isdecimal`,
`.isnumeric`, called or passed) or turns something into an integer (`int(…)`, `int` passed as a
converter, `int.from_bytes`, `json.loads`, `literal_eval`, `round`, `math.floor`/`ceil`/`trunc`,
and a template's `|int`), unless the line is on the list
below, each with the reason it is not request text. The list is keyed by file and line text,
not line number, and counts repeats, so a new copy of a listed line is still red. A listed line
that no longer exists is reported, not red.

Reads the index (`git cat-file --batch`), never the working copy: stage new files first.
`--self-test` plants lines that read an id some other way into the real tree's text and
requires each to turn the gate red, and the real tree's verdict to be unchanged by the
harmless ones.

Footprint: one python process and one git process, a few MB. The log is kept at
.local/field-value-id-parse/id-reader-gate.log under the repo root (git-ignored).
"""

# ruff: noqa: E501  (the list holds source lines verbatim)
from __future__ import annotations

import os
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

READER = "src/cairn/ids.py"
DIGIT = re.compile(r"\.is(?:digit|decimal|numeric)\b")
INTEGER = re.compile(
    r"\bint\s*\("  # int(x), int (x)
    r"|[(,=]\s*int\s*(?:[,)]|$)"  # map(int, …), key=int, convert(x, int), to_int = int
    r"|\bint\.|\bjson\.loads\b|\bliteral_eval\b"  # int.from_bytes, int.__new__, parsers
    r"|\bround\s*\(|\bmath\.(?:floor|ceil|trunc)\b"  # a float made whole
)
JINJA_INT = re.compile(r"\|\s*int\b")  # a template's `|int` filter

# (file, line text): why it is not an id read from request text.
ALLOWED: list[tuple[str, str, str]] = [
    (
        "src/cairn/auth/doors.py",
        'return "".join(ch for ch in text if ch.isdigit())',
        "a door code's digits, compared as text; never an id",
    ),
    ("src/cairn/auth/sessions.py", "user = users.get(db.read, int(token.sub))", "a signed token"),
    ("src/cairn/auth/sessions.py", "return token, int(life.total_seconds())", "a duration"),
    ("src/cairn/backup.py", "return int(match[1]) if match else None", "a backup's own file name"),
    ("src/cairn/backup.py", "(sql.now(), int(not error), error, run_id),", "a bool"),
    ("src/cairn/backup.py", "(sql.now(), int(ok), size, error, run_id),", "a bool"),
    (
        "src/cairn/bucket.py",
        'found[item.findtext("{*}Key", "")] = int(item.findtext("{*}Size", "0"))',
        "the bucket's listing",
    ),
    (
        "src/cairn/cli/serve.py",
        'interface.add_argument("--port", type=int, default=None)',
        "the command line",
    ),
    ("src/cairn/config.py", "port=int(config.server.port),", "configuration"),
    ("src/cairn/config.py", "backup_keep=int(config.backup.keep),", "configuration"),
    ("src/cairn/config.py", "door_days=int(config.door.days),", "configuration"),
    ("src/cairn/config.py", "door_tries=int(config.door.tries),", "configuration"),
    ("src/cairn/config.py", "return int(match[1]) * _UNIT[match[2]]", "configuration"),
    ("src/cairn/config.py", "if not match or int(match[1]) <= 0:", "configuration"),
    ("src/cairn/config.py", "return int(match[1]) * _BYTES[match[2]]", "configuration"),
    ("src/cairn/db/activity.py", "int(who.via_api),", "a bool"),
    ("src/cairn/db/activity.py", "int(who.via_api),", "a bool"),
    (
        "src/cairn/db/attachments.py",
        "def strays(conn: sqlite3.Connection, store: files.Store) -> list[tuple[str, int, str]]:",
        "a type",
    ),
    ("src/cairn/db/attachments.py", "found: Iterable[tuple[str, int, str]] = (),", "a type"),
    ("src/cairn/db/doors.py", "int(is_admin),", "a bool"),
    (
        "src/cairn/db/editing.py",
        "number `int()` makes of it, and one it can't make is never editable; none costs nothing.",
        "a docstring",
    ),
    ("src/cairn/db/editing.py", "ids.add(int(target))", "targets Cairn's own rows name"),
    (
        "src/cairn/db/editing.py",
        'params = {"ids": json.dumps(ids), "me": user.id, "admin": int(user.is_admin)}',
        "a bool",
    ),
    (
        "src/cairn/db/editing.py",
        'params = {"me": user.id, "admin": int(user.is_admin), "target": target}',
        "a bool",
    ),
    (
        "src/cairn/db/fields.py",
        'return cls(row["id"], row["name"], row["type"], json.loads(row["settings"] or "{}"))',
        "stored settings",
    ),
    ("src/cairn/db/fields.py", 'return int(self.settings.get("precision", 0))', "stored settings"),
    (
        "src/cairn/db/fields.py",
        "return math.ceil(sum(8.5 if c.isupper() or c.isdigit() else 7.2 for c in label))",
        "a label's width",
    ),
    (
        "src/cairn/db/migrate.py",
        "found.append(Migration(int(match[1]), entry.name, entry.read_text()))",
        "a migration's file name",
    ),
    (
        "src/cairn/db/ordering.py",
        'return int(self.key[6:]) if self.key.startswith("field:") else None',
        "a sort key already matched against the list's own keys",
    ),
    (
        "src/cairn/db/projects.py",
        "(name.strip(), owner_id, visibility, colour, icon.strip(), int(is_inbox)),",
        "a bool",
    ),
    ("src/cairn/db/search.py", '"done": int(tier.done),', "a bool"),
    (
        "src/cairn/db/tasks.py",
        'return conn.execute(LIST_QUERY, {"project": project_id, "completed": int(completed)}).fetchall()',
        "a bool",
    ),
    ("src/cairn/db/tasks.py", '"completed": int(completed),', "a bool"),
    ("src/cairn/db/users.py", "int(is_admin),", "a bool"),
    (
        "src/cairn/db/users.py",
        'conn.execute("UPDATE user SET is_admin = ? WHERE id = ?", (int(is_admin), user_id))',
        "a bool",
    ),
    ("src/cairn/db/users.py", "(int(disabled), user_id),", "a bool"),
    (
        "src/cairn/db/views.py",
        'values={r["key"]: json.loads(r["value"]) for r in rows},',
        "stored view settings",
    ),
    (
        "src/cairn/db/views.py",
        "return frozenset(e for e in stored if isinstance(e, int) and not isinstance(e, bool))",
        "a type test",
    ),
    (
        "src/cairn/db/views.py",
        'return json.loads(row["value"]) if row else None',
        "stored view settings",
    ),
    (
        "src/cairn/db/views.py",
        'entries = [e for e in (json.loads(row["value"]) if row else []) if e != entry]',
        "stored view settings",
    ),
    ("src/cairn/db/views.py", "if isinstance(entry, int):", "a type test"),
    (
        "src/cairn/db/views.py",
        "ids = sorted({e for e in entries if isinstance(e, int) and not isinstance(e, bool)})",
        "a type test",
    ),
    ("src/cairn/web/api/search.py", "packed, type=tuple[int, str, str, int, int]", "a type"),
    (
        "src/cairn/web/api/write.py",
        "if number and fld.type not in WORDS and (isinstance(value, int) or fld.type not in WHOLE):",
        "a type test",
    ),
    ("src/cairn/web/filters.py", 'return f"{int(seconds // 60)} min ago"', "a duration"),
    ("src/cairn/web/filters.py", 'return f"{int(seconds // 3600)} h ago"', "a duration"),
    (
        "src/cairn/web/history.py",
        'row, json.loads(row["before"]), json.loads(row["after"]), names, by_id',
        "the activity log",
    ),
    (
        "src/cairn/web/history.py",
        'completes = row["field"] == "completed" and bool(json.loads(row["before"]))',
        "the activity log",
    ),
    (
        "src/cairn/web/history.py",
        'fld = shown.get(int(field.removeprefix("field:")))',
        "the activity log",
    ),
    (
        "src/cairn/web/history.py",
        'field, value = row["field"], json.loads(row["before"])',
        "the activity log",
    ),
    (
        "src/cairn/web/history.py",
        'fld = fields.get(conn, int(field.removeprefix("field:")))',
        "the activity log",
    ),
    (
        "src/cairn/web/templates/admin/system.html",
        '{% if interval %}Every {{ (interval / 3600) | round(1) | replace(".0", "") }} h{% else %}Scheduled backups are off{% endif %},',
        "the backup interval, from configuration",
    ),
    ("src/cairn/web/routes/auth.py", "door = doors.get(db.read, int(token.sub))", "a signed token"),
    (
        "src/cairn/web/routes/projects.py",
        "stack: list[tuple[sqlite3.Row, int, bool]] = [(task, 0, False)]",
        "a type",
    ),
]

LOG = Path(".local/field-value-id-parse/id-reader-gate.log")


def index_files() -> dict[str, list[str]]:
    """Every tracked .py and .html file under src/, as the index holds it."""
    names = subprocess.run(
        ["git", "ls-files", "--", "src/*.py", "src/*.html"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.split()
    batch = subprocess.run(
        ["git", "cat-file", "--batch"],
        input="".join(f":{name}\n" for name in names),
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    files: dict[str, list[str]] = {}
    for name in names:
        header, _, batch = batch.partition("\n")
        size = int(header.split()[2])
        body, batch = batch[:size], batch[size + 1 :]
        files[name] = body.splitlines()
    return files


def verdict(files: dict[str, list[str]]) -> tuple[list[str], list[str]]:
    """(lines that read a number some other way, listed lines that are gone)."""
    found: list[tuple[str, int, str]] = []
    for name, lines in files.items():
        if name == READER:
            continue
        for number, line in enumerate(lines, 1):
            template = name.endswith(".html")
            if DIGIT.search(line) or INTEGER.search(line) or (template and JINJA_INT.search(line)):
                found.append((name, number, line.strip()))
    room = Counter((name, text) for name, text, _ in ALLOWED)
    red = []
    for name, number, text in found:
        if room[(name, text)] > 0:
            room[(name, text)] -= 1
        else:
            red.append(f"{name}:{number}: {text}")
    gone = [f"{name}: {text}" for (name, text), left in room.items() for _ in range(left)]
    return red, gone


PLANTS = {
    "isdigit then int": "src/cairn/web/routes/tasks.py|n = int(value) if value.isdigit() else None",
    "isdecimal": "src/cairn/web/routes/teams.py|ok = value.isdecimal()",
    "isnumeric unbound": "src/cairn/web/routes/projects.py|ok = str.isnumeric(value)",
    "isdigit passed": "src/cairn/db/tasks.py|digits = ''.join(filter(str.isdigit, value))",
    "regex then int": "src/cairn/db/grouping.py|field_id = int(re.fullmatch(r'\\d+', text)[0])",
    "int in a try": "src/cairn/web/routes/views.py|    n = int(section)",
    "int with a space": "src/cairn/web/routes/views.py|n = int (section)",
    "map int": "src/cairn/web/routes/tasks.py|ids = list(map(int, values))",
    "key int": "src/cairn/web/routes/tasks.py|ids = sorted(values, key=int)",
    "int as converter": "src/cairn/web/mcp.py|number = msgspec.convert(value, int)",
    "int bound to a name": "src/cairn/web/mcp.py|to_int = int",
    "json loads": "src/cairn/web/routes/tasks.py|blocker = json.loads(data['blocker'])",
    "literal eval": "src/cairn/web/routes/tasks.py|blocker = ast.literal_eval(data['blocker'])",
    "from bytes": "src/cairn/web/routes/tasks.py|n = int.from_bytes(raw)",
    "a copy of a listed line": "src/cairn/db/editing.py|ids.add(int(target))",
    "a new module": "src/cairn/web/routes/new.py|team = int(form['team'])",
    "round of a float": "src/cairn/web/routes/tasks.py|n = round(float(value))",
    "math trunc": "src/cairn/web/routes/tasks.py|n = math.trunc(float(value))",
    "int dunder": "src/cairn/web/routes/tasks.py|n = int.__new__(int, value)",
    "template filter": "src/cairn/web/templates/tasks/pane.html|{% set p = request.query.p|int %}",
}
HARMLESS = {
    "the reader itself": f"{READER}|number = int(digits)",
    "a type": "src/cairn/web/routes/tasks.py|def pick(value: str | None) -> int | None:",
    "a word holding int": "src/cairn/web/routes/tasks.py|points = sprint(value) + mint()",
    "a union type": "src/cairn/web/routes/tasks.py|def pick(value: str | int) -> None:",
}


def self_test(files: dict[str, list[str]]) -> list[str]:
    base_red, _ = verdict(files)
    problems = []
    for label, plant in PLANTS.items():
        name, line = plant.split("|", 1)
        planted = {**files, name: [*files.get(name, []), line]}
        red, _ = verdict(planted)
        if len(red) != len(base_red) + 1:
            problems.append(f"plant not caught: {label}")
    for label, plant in HARMLESS.items():
        name, line = plant.split("|", 1)
        planted = {**files, name: [*files.get(name, []), line]}
        red, _ = verdict(planted)
        if len(red) != len(base_red):
            problems.append(f"harmless line turned red: {label}")
    return problems


def main() -> int:
    top = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"], check=True, capture_output=True, text=True
    ).stdout.strip()
    os.chdir(top)
    files = index_files()
    out: list[str] = []
    if "--self-test" in sys.argv:
        problems = self_test(files)
        out += [f"red id-reader self-test: {p}" for p in problems]
        out.append("ok  id-reader self-test" if not problems else "")
        status = 1 if problems else 0
    else:
        red, gone = verdict(files)
        out += [f"red id-reader: {line}" for line in red]
        out += [f"note id-reader: listed line gone: {line}" for line in gone]
        out.append("ok  id-reader" if not red else f"red id-reader: {len(red)} line(s) above")
        status = 1 if red else 0
    text = "\n".join(line for line in out if line)
    print(text)
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("a") as log:
        log.write(text + "\n")
    return status


if __name__ == "__main__":
    sys.exit(main())
