"""Gate for project-dialog-spacing: where the project dialog's labels sit, measured in Chromium.

    uv run python -I spec/project-dialog-spacing/verify/dialog_layout.py [--shots DIR]

Seeds a throwaway data directory (tests/browser/step10.seed: made-up people), serves Cairn from
this tree on 127.0.0.1:8911, and in light and dark, at desktop (1440 x 960) and phone (step10's
iPhone) widths, opens the new-project dialog and a project's settings dialog and checks:

  label   "Who can see it" ends above the switch's pill, and the fieldset that holds the label
          paints no background of its own (so no pill runs up behind it);
  colour  the gap from the Emoji/Name boxes down to "Colour" equals the gap from the swatches
          down to "Who can see it", and is more than zero;
  theme   Settings' theme switch renders pixel-identical with this tree's stylesheet and with the
          base's (the base's cairn.css served in its place by route), and its template is the
          base's; picking "Dark", then "System", saves and checks each;
  team    on Admin -> Teams, the gap from the Name/Description row down to the new-team form's
          "Colour" equals the gap between Name and Description, and is more than zero.

Each check prints `ok <check> <case>` or `FAIL <check> <case>: <measurements>`, with its
measurements either way; the exit status is 1 if any failed. The base is
${GATE_BASE:-$(git merge-base HEAD origin/main)}. Footprint: one cairn server and one headless
Chromium, about 400 MB, for about 20 s.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))  # run with -I: the repo root, never the script's directory

from playwright.sync_api import Page, expect, sync_playwright  # noqa: E402

from tests.browser import step10  # noqa: E402

PORT = 8911
DESK = {"width": 1440, "height": 960}
CSS = "src/cairn/web/static/css/cairn.css"
THEME_TEMPLATE = "src/cairn/web/templates/account/theme_form.html"

MEASURE = """() => {
  const card = document.querySelector('#dialog .project-settings');
  const rect = (el) => {
    const r = el.getBoundingClientRect();
    return {top: r.top, bottom: r.bottom};
  };
  const vis = card.querySelector('input[name=visibility]').closest('fieldset');
  const legend = vis.querySelector('legend');
  const pill = card.querySelector('input[name=visibility]').closest('label').parentElement;
  const colour = card.querySelector('input[name=colour]').closest('fieldset');
  const name = card.querySelector('.project-form__name');
  return {
    legend: rect(legend), pill: rect(pill),
    pillIsFieldset: pill === vis,
    pillBackground: getComputedStyle(pill).backgroundColor,
    fieldsetBackground: getComputedStyle(vis).backgroundColor,
    colourLegend: rect(colour.querySelector('legend')), name: rect(name),
    colourFieldset: rect(colour),
  };
}"""

TEAM = """() => {
  const form = document.querySelector('form.team-form');
  const r = (sel) => form.querySelector(sel).getBoundingClientRect();
  const [name, about] = [r('.team-form__row .field'), r('.team-form__row .field + .field')];
  const wrapped = about.top >= name.bottom;
  return {colour: r('fieldset legend').top - r('.team-form__row').bottom,
          fields: wrapped ? about.top - name.bottom : about.left - name.right};
}"""

# The dialog's opening animation done (the loading cairn loops forever, so finite ones only).
SETTLED = """Promise.all(document.getAnimations()
  .filter((a) => a.effect && a.effect.getComputedTiming().endTime !== Infinity)
  .map((a) => a.finished.catch(() => null)))"""
TRANSPARENT = "rgba(0, 0, 0, 0)"
failures: list[str] = []


def report(check: str, case: str, passed: bool, detail: str) -> None:
    print(f"{'ok' if passed else 'FAIL'} {check} {case}: {detail}", flush=True)
    if not passed:
        failures.append(f"{check} {case}")


def base_commit() -> str:
    if os.environ.get("GATE_BASE"):
        return os.environ["GATE_BASE"]
    return git("merge-base", "HEAD", "origin/main").strip()


def git(*args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(ROOT), *args], check=True, capture_output=True, text=True
    ).stdout


def open_dialog(page: Page, url: str) -> None:
    page.evaluate("(url) => htmx.ajax('GET', url, {target: '#dialog', swap: 'innerHTML'})", url)
    expect(page.locator("#dialog .project-settings")).to_be_visible()
    page.evaluate(SETTLED)


def check_dialog(page: Page, case: str, shots: Path | None) -> None:
    m = page.evaluate(MEASURE)
    # Preconditions: the pill is painted, and the rects are real boxes.
    assert m["pillBackground"] != TRANSPARENT, f"{case}: the switch paints no pill: {m}"
    assert m["legend"]["bottom"] > m["legend"]["top"], f"{case}: empty legend box: {m}"
    clear = m["legend"]["bottom"] <= m["pill"]["top"] and m["fieldsetBackground"] == TRANSPARENT
    report(
        "label",
        case,
        clear,
        f"legend {m['legend']['top']:.1f}-{m['legend']['bottom']:.1f}, "
        f"pill top {m['pill']['top']:.1f} (pill is the fieldset: {m['pillIsFieldset']}), "
        f"fieldset background {m['fieldsetBackground']}",
    )
    colour_gap = m["colourLegend"]["top"] - m["name"]["bottom"]
    vis_gap = m["legend"]["top"] - m["colourFieldset"]["bottom"]
    report(
        "colour",
        case,
        colour_gap > 0 and abs(colour_gap - vis_gap) < 0.5,
        f"gap above Colour {colour_gap:.1f}px, above Who can see it {vis_gap:.1f}px",
    )
    if shots:
        page.locator("#dialog .dialog__card").screenshot(path=str(shots / f"{case}.png"))


def theme_switch(page: Page, case: str, base_css: str) -> None:
    switch = page.locator("#theme-form fieldset")
    page.goto("/settings")
    expect(switch).to_be_visible()
    mine = switch.screenshot(animations="disabled")
    page.route(
        "**/static/css/cairn.css*",
        lambda route: route.fulfill(status=200, content_type="text/css", body=base_css),
    )
    page.goto("/settings")
    expect(switch).to_be_visible()
    theirs = switch.screenshot(animations="disabled")
    page.unroute("**/static/css/cairn.css*")
    report("theme", case, mine == theirs, f"{len(mine)} and {len(theirs)} bytes, base's CSS")


def team_form(page: Page, case: str) -> None:
    page.goto("/admin/teams")
    m = page.evaluate(TEAM)
    passed = m["colour"] > 0 and abs(m["colour"] - m["fields"]) < 0.5
    report("team", case, passed, f"above Colour {m['colour']:.1f}px, fields {m['fields']:.1f}px")


def pick_theme(page: Page, value: str) -> None:
    with page.expect_response("**/settings/theme"):
        page.locator(f"#theme-form label:has(input[value={value}])").click()
    expect(page.locator(f"#theme-form input[value={value}]")).to_be_checked()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--shots", type=Path, default=None, help="save each dialog here")
    args = parser.parse_args()
    if args.shots:
        args.shots.mkdir(parents=True, exist_ok=True)
    base = base_commit()
    base_css = git("show", f"{base}:{CSS}")
    template_same = git("diff", base, "--", THEME_TEMPLATE) == ""
    report("theme", "template", template_same, f"{THEME_TEMPLATE} against {base[:9]}")
    os.chdir(ROOT)
    with tempfile.TemporaryDirectory(prefix="dialog-layout-") as scratch:
        data = Path(scratch) / "data"
        made = step10.seed(data)
        with step10.serve(data, PORT) as url, sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            for scheme in ("light", "dark"):
                for width in ("desk", "phone"):
                    options = {"color_scheme": scheme, "service_workers": "block"}
                    if width == "desk":
                        context = browser.new_context(base_url=url, viewport=DESK, **options)
                    else:
                        context = step10.phone(browser, url, **options)
                    page = context.new_page()
                    step10.sign_in(page, "ada")
                    for dialog, path in (
                        ("new", "/projects/new"),
                        ("settings", f"/p/{made.workshop}/edit"),
                    ):
                        open_dialog(page, path)
                        check_dialog(page, f"{dialog}-{scheme}-{width}", args.shots)
                        page.keyboard.press("Escape")
                    theme_switch(page, f"{scheme}-{width}", base_css)
                    pick_theme(page, "dark")
                    pick_theme(page, "system")  # back, so the next case gets its own scheme
                    team_form(page, f"{scheme}-{width}")
                    context.close()
            browser.close()
    print(f"dialog_layout: {'FAILED ' + ', '.join(failures) if failures else 'all ok'}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
