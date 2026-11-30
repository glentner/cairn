"""Every route handler the app serves, gathered in one list."""

from cairn.web.routes import account, admin, auth, system

ROUTES = [
    *system.ROUTES,
    *auth.ROUTES,
    *admin.ROUTES,
    *account.ROUTES,
]
