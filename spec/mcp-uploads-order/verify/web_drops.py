"""The web's task drop (`POST /t/{id}/move`) must leave the same rows on two trees.

A seeded random walk of drops (good, stale, crossed, self, other sections, no section, another
project, a non-editor, missing ids, and runs into one gap until it renumbers) is posted through
the app in process; then every drop's status and the final `task_home` and `position` activity
rows are printed as JSON lines. The first line names the `cairn` package the run imported, so a
run shows which tree it read; the comparison skips it. A subtask is never the dropped task: its
drop is refused on purpose now, pinned in `tests/test_task_place_tools.py`.

Run by `web_drops.sh` (its header has the run line), once per tree. A precondition goes to
stderr: how many times the walk renumbered a section (it must be more than zero).
"""

from __future__ import annotations

import json
import logging
import random
import sys
import tempfile
from pathlib import Path
from typing import Any

from cmdkit.config import Configuration, Namespace
from litestar.testing import TestClient

import cairn
from cairn.auth.passwords import hash_password
from cairn.config import DEFAULTS, Settings
from cairn.db import projects, sections, tasks, users
from cairn.web import create_app

BASE = "http://127.0.0.1:8000"
STEPS = int(sys.argv[1]) if len(sys.argv) > 1 else 600
SEED = int(sys.argv[2]) if len(sys.argv) > 2 else 20261204


def main() -> None:
    logging.disable(logging.CRITICAL)
    print(json.dumps({"cairn": str(Path(cairn.__file__).parent)}))
    with tempfile.TemporaryDirectory() as tmp:
        layer = {"mode": "development", "data": str(Path(tmp) / "data"),
                 "backup": {"interval": "0", "keep": 5}}  # fmt: skip
        settings = Settings.build(
            Configuration(default=Namespace(DEFAULTS), probe=Namespace(layer))
        )
        with TestClient(app=create_app(settings), base_url=BASE) as client:
            run(client)


def sign_in(client: TestClient, username: str) -> tuple[TestClient, dict[str, str]]:
    web = TestClient(app=client.app, base_url=BASE)
    web.get("/login")
    csrf = {"x-csrftoken": web.cookies["cairn_csrf"], "hx-request": "true"}
    web.post("/login", data={"login": username, "password": "probe-pass"},
             headers={"x-csrftoken": csrf["x-csrftoken"]}, follow_redirects=False)  # fmt: skip
    return web, csrf


def run(client: TestClient) -> None:
    db = client.app.state.db
    renumbered: list[int] = []
    original = tasks._renumber

    def counted(*args: Any, **kwargs: Any) -> None:
        renumbered.append(1)
        original(*args, **kwargs)

    tasks._renumber = counted  # a precondition: the walk reaches a renumber (stderr)
    with db.write() as conn:
        made = {}
        for name in ("ada", "bo"):
            made[name] = users.create(conn, username=name, display_name=name.title(),
                                      email=f"{name}@example.org", is_admin=False,
                                      password_hash=hash_password("probe-pass"))  # fmt: skip
        ada = made["ada"]
        alpha = projects.create(conn, name="Alpha", owner_id=ada, visibility="public",
                                colour="mint")  # fmt: skip
        beta = projects.create(conn, name="Beta", owner_id=ada, visibility="public",
                               colour="sky")  # fmt: skip
        one, two, three = (sections.create(conn, alpha, n) for n in ("One", "Two", "Three"))
        uno = sections.create(conn, beta, "Uno")
        ids: list[int] = []
        places = [one, one, one, one, two, two, None, None, three, one]
        for i, section in enumerate(places):
            ids.append(tasks.create(conn, title=f"T{i}", created_by=ada, project_id=alpha,
                                    section_id=section))  # fmt: skip
        for i in range(3):
            ids.append(tasks.create(conn, title=f"B{i}", created_by=ada, project_id=beta,
                                    section_id=uno))  # fmt: skip
        tasks.add_home(conn, ids[0], beta, uno)
        tasks.add_home(conn, ids[4], beta, None)
        sub = tasks.create(conn, title="Sub", created_by=ada, parent_id=ids[1])
    rng = random.Random(SEED)
    sessions = {"ada": sign_in(client, "ada"), "bo": sign_in(client, "bo")}
    sections_of = {alpha: [None, one, two, three], beta: [None, uno]}
    candidates = [*ids, sub, 999999]
    statuses: list[Any] = []
    for step in range(STEPS):
        who = "bo" if rng.random() < 0.05 else "ada"
        task = rng.choice(ids)
        project = rng.choice([alpha, alpha, alpha, beta, 999999] if rng.random() < 0.1
                             else [alpha, alpha, alpha, beta])  # fmt: skip
        section = rng.choice(sections_of.get(project, [None]) + ([uno] if rng.random() < 0.05
                                                                 else []))  # fmt: skip
        if step % 97 < 45:  # a run of drops into one gap, halving it until it renumbers
            k = step % 97
            task, project, section = ids[k % 4], alpha, one
            above, below = str(ids[8]), str(ids[9] if k == 0 else ids[(k - 1) % 4])
            with db.write() as conn:  # put the two gap ends side by side in One first
                if step % 97 == 0:
                    tasks.move(conn, ids[8], project_id=alpha, section_id=one, above=None,
                               below=None)  # fmt: skip
                    tasks.move_to_end(conn, ids[9], project_id=alpha, section_id=one)
        else:
            above = str(rng.choice(candidates)) if rng.random() < 0.7 else ""
            below = str(rng.choice(candidates)) if rng.random() < 0.7 else ""
        web, headers = sessions[who]
        data = {"project": str(project), "section": "" if section is None else str(section),
                "above": above, "below": below}  # fmt: skip
        answer = web.post(f"/t/{task}/move", data=data, headers=headers)
        statuses.append([step, who, task, data, answer.status_code])
    homes = db.read.execute(
        "SELECT task_id, project_id, section_id, position FROM task_home"
        " ORDER BY project_id, task_id"
    ).fetchall()
    log = db.read.execute(
        "SELECT actor_id, via_api, target_kind, target_id, field, before, after, project_id"
        " FROM activity WHERE field = 'position' ORDER BY id"
    ).fetchall()
    print(f"renumbered {len(renumbered)} times", file=sys.stderr)
    for line in statuses:
        print(json.dumps(line))
    for row in homes:
        print(json.dumps(["home", *tuple(row)]))
    for row in log:
        print(json.dumps(["activity", *tuple(row)]))


if __name__ == "__main__":
    main()
