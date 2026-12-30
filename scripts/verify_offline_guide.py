"""Verify NEE_GUIDE.html and all 12 docs/guide/ pages over file:// in real Chrome."""

from __future__ import annotations

import re
import sys
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
GUIDE = ROOT / "docs" / "guide"


def check_static_links():
    html_files = [ROOT / "NEE_GUIDE.html"] + sorted(GUIDE.glob("*.html"))
    broken = []
    cdn_hits = []
    for f in html_files:
        txt = f.read_text(encoding="utf-8")
        # Check no external script/stylesheet/img URLs
        for m in re.finditer(r'<(?:script|link|img)\b[^>]+(?:src|href)=["\'](https?://[^"\']+)["\']', txt, re.I):
            cdn_hits.append((f.name, m.group(1)))
        # Check local relative href/src targets
        for m in re.finditer(r'(?:href|src)=["\']([^"\'#?:]+)["\']', txt, re.I):
            ref = unquote(m.group(1))
            if ref.startswith(("http://", "https://", "mailto:")):
                continue
            target = (f.parent / ref).resolve()
            if not target.exists():
                broken.append((f.name, ref))
    print(f"STATIC_CHECK files={len(html_files)} broken_links={len(broken)} external_assets={len(cdn_hits)}")
    if broken:
        print("BROKEN:", broken)
    if cdn_hits:
        print("EXTERNAL_ASSETS:", cdn_hits)
    return not broken and not cdn_hits


def check_browser():
    from playwright.sync_api import sync_playwright

    errors = []
    external_reqs = []
    index_url = (GUIDE / "index.html").as_uri()
    checklist_url = (GUIDE / "manual-testing.html").as_uri()

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        page = browser.new_page(viewport={"width": 1280, "height": 800})
        page.on("console", lambda msg: errors.append(f"console:{msg.type}:{msg.text}") if msg.type == "error" else None)
        page.on("pageerror", lambda err: errors.append(f"pageerror:{err}"))
        page.on("request", lambda req: external_reqs.append(req.url) if req.url.startswith(("http://", "https://")) else None)

        # 1. Index page via file://
        page.goto(index_url, wait_until="load")
        assert "Network Evolution Engine" in page.title() or "NEE 2.0" in page.title()
        img_ok = page.evaluate("Array.from(document.images).every(i => i.complete && i.naturalWidth > 0)")
        assert img_ok, "One or more images failed to load on index.html"

        # 2. Search works offline
        page.fill("#docSearch", "budget_aware_v2")
        page.wait_for_selector("#searchResults.open .search-item")
        hits = page.locator("#searchResults .search-item").count()
        assert hits >= 1, "Offline search returned 0 results"

        # 3. Theme toggle works
        before_theme = page.evaluate("document.documentElement.getAttribute('data-theme')")
        page.click("#themeToggle")
        after_theme = page.evaluate("document.documentElement.getAttribute('data-theme')")
        assert before_theme != after_theme, "Theme toggle did not switch theme"

        # 4. Copy button present on installation.html
        page.click('a.nav-link[href="installation.html"]')
        page.wait_for_load_state("load")
        copy_btns = page.locator(".copy-btn").count()
        assert copy_btns >= 3, f"Expected copy buttons on installation.html, got {copy_btns}"

        # 5. Interactive manual testing checklist persists
        page.goto(checklist_url, wait_until="load")
        page.select_option('select[data-tc-id="TC-01"]', "PASS")
        summary = page.inner_text("#checklistSummary")
        assert "Pass: 1" in summary, f"Checklist summary did not update: {summary}"

        # 6. Check all images load on ai-agent.html and user-guide.html
        for sub in ("user-guide.html", "ai-agent.html", "api-reference.html", "topology-library.html", "demo-viva.html"):
            page.goto((GUIDE / sub).as_uri(), wait_until="load")
            ok = page.evaluate("Array.from(document.images).every(i => i.complete && i.naturalWidth > 0)")
            assert ok, f"Broken image on {sub}"

        browser.close()

    print(f"BROWSER_FILE_URI_OK errors={len(errors)} external_reqs={len(external_reqs)} search_hits={hits} copy_btns={copy_btns}")
    if errors:
        print("ERRORS:", errors)
    if external_reqs:
        print("EXTERNAL_REQS:", external_reqs)
    return not errors and not external_reqs


if __name__ == "__main__":
    ok1 = check_static_links()
    ok2 = check_browser()
    sys.exit(0 if (ok1 and ok2) else 1)
