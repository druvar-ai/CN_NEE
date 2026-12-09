"""Capture verified high-resolution screenshots of the running NEE dashboard."""

from __future__ import annotations

import sys
import time
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
SHOTS_DIR = ROOT / "docs" / "screenshots"
CHROME_EXE = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
URL = "http://127.0.0.1:5173/"


def main() -> int:
    SHOTS_DIR.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=CHROME_EXE, headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.goto(URL, wait_until="networkidle")
        page.get_by_text("Connected", exact=True).first.wait_for(timeout=10000)

        # Select Small Campus Network for clear visual demonstration
        select = page.locator("#active-topology-select")
        for opt in select.locator("option").all():
            if "Small Campus Network" in opt.inner_text():
                select.select_option(opt.get_attribute("value"))
                break
        page.get_by_role("heading", name="Small Campus Network (Synthetic)").wait_for(timeout=10000)
        time.sleep(0.6)
        page.screenshot(path=str(SHOTS_DIR / "overview.png"), full_page=False)

        # Analysis page
        page.get_by_role("button", name="Network Analysis").click()
        page.get_by_text("Node Centrality Metrics").wait_for(timeout=10000)
        time.sleep(0.5)
        page.screenshot(path=str(SHOTS_DIR / "analysis.png"), full_page=False)

        # Simulation page
        page.get_by_role("button", name="Traffic Simulation").click()
        page.get_by_text("Flow Delivery Results").wait_for(timeout=10000)
        time.sleep(0.5)
        page.screenshot(path=str(SHOTS_DIR / "simulation.png"), full_page=False)

        # Evolution Engine page — run a quick 10x8 GA optimization so charts & recommendations render
        page.get_by_role("button", name="Evolution Engine").click()
        page.get_by_role("heading", name="Evolutionary Optimization Engine").wait_for(timeout=10000)
        inputs = page.locator("input[type='number']")
        inputs.nth(0).fill("10")
        inputs.nth(1).fill("8")
        page.get_by_role("button", name="Start Optimization").click()
        # Wait for new job to transition into running/pending (Cancel Job visible) and then complete
        page.get_by_role("button", name="Cancel Job").wait_for(timeout=10000)
        page.get_by_role("button", name="Start Optimization").wait_for(timeout=30000)
        page.get_by_text("Explainable Topology Recommendations").wait_for(timeout=10000)
        time.sleep(0.6)
        page.screenshot(path=str(SHOTS_DIR / "evolution.png"), full_page=False)

        # Comparison page — side-by-side Before/After + benchmark
        page.get_by_role("button", name="Optimization Comparison").click()
        page.get_by_role("heading", name="Before / After & Method Benchmark Comparison").wait_for(timeout=15000)
        page.get_by_text("Original Topology (Score:").wait_for(timeout=15000)
        time.sleep(0.6)
        page.screenshot(path=str(SHOTS_DIR / "comparison.png"), full_page=False)

        browser.close()
    print(f"Captured screenshots in {SHOTS_DIR}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
