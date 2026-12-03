"""`cairn fixtures`: fill a development database with a made-up committee to click around in.

Everyone in it is invented, with `example.org` addresses: four people (one an admin), two
teams, public projects with sections and custom fields of every type, a private one, tasks
with dates, assignees, teams and people, a few waiting on others (one a milestone), and a
comment or two. Every
person gets the same password, printed at the end. It refuses outside development mode, and on
a database that already has people unless `--force`.
"""

from __future__ import annotations

import secrets
import sqlite3
from contextlib import closing
from dataclasses import dataclass, field
from datetime import date, timedelta

from cmdkit.app import Application
from cmdkit.cli import Interface

from cairn.auth import passwords
from cairn.config import ConfigError, settings
from cairn.db import (
    Database,
    activity,
    comments,
    dependencies,
    fields,
    projects,
    sections,
    tasks,
    teams,
    users,
)
from cairn.db.migrate import open_and_migrate

USAGE = "usage: cairn fixtures [-h] [--force] [--password TEXT]"
HELP = f"""\
{USAGE}

Fill the database in CAIRN_DATA with a made-up committee: people, teams, public and
private projects, tasks (a few waiting on others, one a milestone), custom fields of every
type and a few comments. Development mode only (CAIRN_MODE=development). Prints who can
sign in, and their password.

options:
  --force          Add the fixtures even though the database already has people.
  --password TEXT  The password everyone gets (default: a fresh random one).
  -h, --help       Show this message and exit.\
"""

# The people: (username, display name, admin). Emails are <username>@example.org.
PEOPLE = (
    ("wren", "Wren Calder", True),
    ("tomas", "Tomas Brightwater", False),
    ("ines", "Ines Halloway", False),
    ("kofi", "Kofi Marlowe", False),
)


class FixtureError(Exception):
    """A database the fixtures shouldn't, or can't, go into."""


@dataclass
class Made:
    """What `fill` made, by name, for whoever wants to point at it."""

    people: dict[str, int] = field(default_factory=dict)
    teams: dict[str, int] = field(default_factory=dict)
    projects: dict[str, int] = field(default_factory=dict)
    tasks: dict[str, int] = field(default_factory=dict)
    fields: dict[str, int] = field(default_factory=dict)


def fill(conn: sqlite3.Connection, password_hash: str, today: date | None = None) -> Made:
    """Write the committee in one transaction (the caller's `db.write()`). Dates fall in the
    weeks around `today`, so the lists always have something overdue, soon and later."""
    today = today or date.today()

    def day(offset: int) -> str:
        return (today + timedelta(days=offset)).isoformat()

    made = Made()
    for username, name, admin in PEOPLE:
        if users.by_email(conn, f"{username}@example.org") or users.username_taken(conn, username):
            raise FixtureError(f"{username} is already here; the fixtures were loaded before")
        made.people[username] = users.create(
            conn,
            username=username,
            display_name=name,
            email=f"{username}@example.org",
            password_hash=password_hash,
            is_admin=admin,
        )
    p = made.people
    wren = p["wren"]

    program = teams.create(
        conn, name="Program committee", colour="lilac", description="Papers, talks, the schedule"
    )
    local = teams.create(
        conn, name="Local arrangements", colour="mint", description="The venue, food and signs"
    )
    for team_id, members in ((program, ("tomas", "ines")), (local, ("ines", "kofi"))):
        for username in members:
            teams.add_member(conn, team_id, p[username])
    made.teams = {"program": program, "local": local}

    symposium = projects.create(
        conn,
        name="Harbor Lights Symposium",
        owner_id=wren,
        visibility="public",
        colour="sky",
        icon="🗼",
    )
    sponsors = projects.create(
        conn, name="Sponsorship", owner_id=wren, visibility="public", colour="butter", icon="🤝"
    )
    notes = projects.create(
        conn, name="Chair's notes", owner_id=wren, visibility="private", colour="slate"
    )
    projects.add_editor(conn, symposium, added_by=wren, team_id=program)
    projects.add_editor(conn, sponsors, added_by=wren, user_id=p["kofi"])
    made.projects = {"symposium": symposium, "sponsors": sponsors, "notes": notes}

    s = {
        name: sections.create(conn, project, name)
        for project, name in (
            (symposium, "Program"),
            (symposium, "Venue"),
            (symposium, "Outreach"),
            (sponsors, "Prospects"),
            (sponsors, "Confirmed"),
            (notes, "Someday"),
        )
    }

    # (key, title, project, section, changes): dates in days from today.
    plan = (
        ("call", "Draft the call for papers", symposium, "Program",
         {"team_id": program, "start_date": day(-10), "due_date": day(-2)}),
        ("reviewers", "Recruit twelve reviewers", symposium, "Program",
         {"team_id": program, "due_date": day(5)}),
        ("keynote", "Invite the keynote speaker", symposium, "Program",
         {"assignee_id": p["tomas"], "due_date": day(9), "due_time": "15:00"}),
        ("schedule", "Build the session schedule", symposium, "Program", {"due_date": day(30)}),
        ("hall", "Book the lecture hall", symposium, "Venue",
         {"team_id": local, "assignee_id": p["kofi"], "due_date": day(3)}),
        ("coffee", "Order coffee and pastries", symposium, "Venue", {"team_id": local}),
        ("signs", "Print wayfinding signs", symposium, "Venue", {"due_date": day(21)}),
        ("poster", "Design the poster", symposium, "Outreach", {"assignee_id": p["ines"]}),
        ("list", "Announce on the mailing list", symposium, "Outreach", {"due_date": day(1)}),
        ("prospects", "List twenty possible sponsors", sponsors, "Prospects",
         {"assignee_id": p["kofi"], "due_date": day(7)}),
        ("tiers", "Write the sponsor tiers", sponsors, "Prospects", {}),
        ("thanks", "Thank the first sponsor", sponsors, "Confirmed", {"due_date": day(-1)}),
        ("budget", "Sketch next year's budget", notes, "Someday", {}),
        ("successor", "Ask who chairs next year", notes, None, {"due_date": day(60)}),
    )  # fmt: skip
    for key, title, project, section, changes in plan:
        task_id = tasks.create(
            conn,
            title=title,
            created_by=wren,
            project_id=project,
            section_id=s[section] if section else None,
        )
        activity.task(
            conn, activity.Actor(wren), task_id, "created", None, True, project_id=project
        )
        if changes:
            tasks.update(conn, task_id, changes)
        made.tasks[key] = task_id
    t = made.tasks
    tasks.set_done(conn, t["thanks"], True)
    # One task in two projects (B7), and people involved and interested (B10).
    tasks.add_home(conn, t["hall"], sponsors, s["Confirmed"])
    tasks.set_person(conn, t["call"], p["ines"], "involved")
    tasks.set_person(conn, t["call"], p["kofi"], "interested")
    tasks.set_person(conn, t["hall"], p["tomas"], "interested")
    subtask = tasks.create(
        conn, title="Confirm the projector", created_by=wren, parent_id=t["hall"]
    )
    made.tasks["projector"] = subtask

    # One field of every type, shown in the symposium's list; two in the sponsors'.
    def make_field(key: str, name: str, type_: str, *options: tuple[str, str], **settings):
        field_id = fields.create(conn, name=name, type=type_, created_by=wren, settings=settings)
        option_ids = [fields.add_option(conn, field_id, label, c) for label, c in options]
        made.fields[key] = field_id
        return fields.get(conn, field_id), option_ids

    stage, (draft, review, final) = make_field(
        "stage", "Stage", "single_select", ("Draft", "sky"), ("Review", "butter"), ("Final", "mint")
    )
    tags, (urgent, money, _) = make_field(
        "tags",
        "Tags",
        "multi_select",
        ("Urgent", "coral"),
        ("Money", "sand"),
        ("Ask Wren", "lilac"),
    )
    budget, _ = make_field("budget", "Budget", "number", precision=0, unit="$")
    room, _ = make_field("room", "Room", "text")
    decide, _ = make_field("decide", "Decide by", "date")
    meet, _ = make_field("meet", "Meeting", "datetime")
    owner, _ = make_field("owner", "Reviewer", "person")
    for_team, _ = make_field("for_team", "Reviewed by", "team")
    for f in (stage, tags, budget, room, decide, meet, owner, for_team):
        fields.add_column(conn, symposium, f.id)
    for f in (stage, budget):
        fields.add_column(conn, sponsors, f.id)
    for task_key, fld, raw in (
        ("call", stage, str(review)),
        ("call", tags, f"{urgent}"),
        ("call", owner, str(p["ines"])),
        ("call", for_team, str(program)),
        ("call", decide, day(-3)),
        ("keynote", stage, str(draft)),
        ("keynote", meet, f"{day(4)}T10:30"),
        ("hall", stage, str(final)),
        ("hall", tags, f"{urgent},{money}"),
        ("hall", budget, "4200"),
        ("hall", room, "Lighthouse Hall, room 2"),
        ("coffee", budget, "650"),
        ("prospects", stage, str(draft)),
    ):
        fields.set_value(conn, t[task_key], fld, raw)

    for task_key, author, body in (
        ("call", "ines", "I put a first draft in the shared folder. **Deadline** still open."),
        ("call", "wren", "Thanks! Let's settle the deadline at Thursday's meeting."),
        ("hall", "kofi", "The hall holds 180; the overflow room another 40."),
    ):
        comments.add(conn, t[task_key], p[author], body)
    return made


def waits(conn: sqlite3.Connection, made: Made) -> None:
    """Have a few of the committee's tasks wait on others (the schedule on its reviewers and
    its keynote, the coffee and the signs on the hall), and make the schedule a milestone, in
    the caller's write. Apart from `fill`, which also fills databases from before task
    dependencies and milestones."""
    t, wren = made.tasks, activity.Actor(made.people["wren"])
    for waiting, blocker in (
        ("schedule", "reviewers"),
        ("schedule", "keynote"),
        ("coffee", "hall"),
        ("signs", "hall"),
    ):
        dependencies.add(conn, wren, t[waiting], t[blocker])
    before = tasks.get(conn, t["schedule"])
    activity.task_edits(conn, wren, before, tasks.update(conn, t["schedule"], {"milestone": True}))


class Fixtures(Application):
    interface = Interface("cairn fixtures", USAGE, HELP)
    ALLOW_NOARGS = True

    force: bool = False
    password: str | None = None
    interface.add_argument("--force", action="store_true")
    interface.add_argument("--password", default=None)

    def run(self) -> None:
        config = settings()
        if not config.development:
            raise ConfigError("fixtures go only into a development database (CAIRN_MODE)")
        password = self.password or "-".join(secrets.token_hex(3) for _ in range(3))
        if len(password) < passwords.MIN_LENGTH:
            raise ConfigError(f"a password needs at least {passwords.MIN_LENGTH} characters")
        hashed = passwords.hash_password(password)  # slow, so outside the write
        with closing(Database(config.database)) as db:
            open_and_migrate(db, config.backups)
            if users.count(db.read) and not self.force:
                raise FixtureError(
                    f"{config.database} already has people; --force adds the fixtures anyway"
                )
            with db.write() as conn:
                made = fill(conn, hashed)
                waits(conn, made)
        print(f"filled {config.database} with a made-up committee:")
        for username, name, admin in PEOPLE:
            role = "admin" if admin else "member"
            print(f"  {username:<8} {username}@example.org  {name} ({role})")
        print(f"password for each: {password}")
        print(f"{len(made.projects)} projects, {len(made.tasks)} tasks, {len(made.fields)} fields")
