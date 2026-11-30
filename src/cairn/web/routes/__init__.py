"""Every route handler the app serves, gathered in one list."""

from cairn.web.routes import system

ROUTES = [
    *system.ROUTES,
]
