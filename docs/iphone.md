# Checking Cairn on an iPhone

The browser smoke runs every step in Chromium and in WebKit, Safari's engine, at an iPhone's size
with touch (`tests/browser/smoke.py --engine webkit`). What it can't do is hold a phone: add Cairn
to the home screen, open it there, or feel a finger choose between scrolling and dragging. This is
that check, for a person with an iPhone, after a release or a change to the phone layout. It
takes about five minutes.

You need an iPhone with Safari, a Cairn site served over HTTPS (an installed web app needs it),
and an account on it with a project you can edit, holding more tasks than fit on the screen.
Each step says what you should see; anything else is worth a report.

## Install

1. **Open the site in Safari and sign in.** The sign-in fields don't zoom the page when you tap
   them.
2. **Add to Home Screen.** Tap Share, then *Add to Home Screen*. The icon is the site's cairn on
   its colour, not a screenshot of the page, and the name under it is the site's name
   (`CAIRN_SITE_NAME`, see [Deploying Cairn](deploy.md)). Tap *Add*.
3. **Open it from the home screen.** It opens without Safari's address bar and toolbar, as its
   own app in the app switcher.
4. **Sign in once inside the app.** An installed web app on iOS keeps its own cookies, apart from
   Safari's, so it asks you to sign in even though Safari is signed in. After that it stays
   signed in when you close and reopen it.

## Around the app

5. **The edges.** The top bar sits below the notch or the Dynamic Island, and the quick-add button
   above the home indicator; nothing is cut off or hidden under either, upright or turned.
6. **The way back.** With no browser around it, every screen carries its own way back: open the
   drawer from the mark in the top bar, go to a project, open a task (it opens as a full sheet),
   and return to the list with the sheet's back control.
7. **Typing.** Tap a task's title or the quick-add field. The keyboard opens without zooming the
   page, and the field you are typing in stays in view above it.

## Touch

8. **Drag a row by its grip.** In a list, put your finger on a row's grip (the six dots at the
   row's right) and move it down a few rows. The row lifts at once and follows your finger; let
   go, and it stays where you dropped it, after a reload too.
9. **A long press on the grip** shows no callout (no copy or look-up menu) and selects no text.
10. **Swipe the list.** Swipe up anywhere on a row but its grip: the list scrolls, and no row
    lifts or moves.

## Offline

11. **Airplane mode.** Turn it on, then open a project from the drawer: Cairn shows its offline
    page (the cairn and "You're offline"), styled, not Safari's error. Turn airplane mode off and
    tap *Try again*: the project opens.

Where the smoke stands in for these: step 10 checks the manifest, the home-screen icon (a 180 px
PNG), the service worker and the offline page in both engines; step 25 drags a row by touch and
swipes a list. Neither can see the installed app itself, the notch, the keyboard or a real finger.
