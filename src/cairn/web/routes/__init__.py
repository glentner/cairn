"""Every route handler the app serves, gathered in one list."""

from cairn.web.routes import account, admin, auth, fields, mine, projects, system, tasks, teams

ROUTES = [
    *system.ROUTES,
    *auth.ROUTES,
    *admin.ROUTES,
    *teams.ROUTES,
    *account.ROUTES,
    *mine.ROUTES,
    *projects.ROUTES,
    *tasks.ROUTES,
    *fields.ROUTES,
]
