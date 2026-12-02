"""Every route handler the app serves, gathered in one list. The upload routes
(`attachments.UPLOADS`) are mounted apart, in a router with the upload cap as its body limit
(`create_app`)."""

from cairn.web.routes import (
    account,
    admin,
    attachments,
    auth,
    fields,
    mine,
    palette,
    people,
    projects,
    system,
    tasks,
    teams,
    views,
)

ROUTES = [
    *system.ROUTES,
    *auth.ROUTES,
    *admin.ROUTES,
    *teams.ROUTES,
    *people.ROUTES,
    *palette.ROUTES,
    *account.ROUTES,
    *mine.ROUTES,
    *projects.ROUTES,
    *tasks.ROUTES,
    *fields.ROUTES,
    *attachments.ROUTES,
    *views.ROUTES,
]
