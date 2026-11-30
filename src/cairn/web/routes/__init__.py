"""Every route handler the app serves, gathered in one list."""

from cairn.web.routes import account, admin, auth, projects, system, tasks

ROUTES = [
    *system.ROUTES,
    *auth.ROUTES,
    *admin.ROUTES,
    *account.ROUTES,
    *projects.ROUTES,
    *tasks.ROUTES,
]
