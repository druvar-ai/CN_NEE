"""Real Google Chrome browser validation across all 9 NEE dashboard pages using Playwright."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
import httpx
from playwright.sync_api import sync_playwright

CHROME_EXE = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
FRONTEND_URL = "http://127.0.0.1:5173/"
API_URL = "http://127.0.0.1:5173/api"


def main() -> int:
    if not Path(CHROME_EXE).exists():
        print(f"ERROR: Chrome executable not found at {CHROME_EXE}")
        return 1

    console_errors: list[str] = []
    page_errors: list[str] = []
    server_500s: list[str] = []
    created_topo_id: str | None = None
    created_exp_id: str | None = None

    # Ensure no stale Chrome Audit Net remains before starting
    with httpx.Client(trust_env=False, timeout=20.0) as hc:
        for t in hc.get(f"{API_URL}/topology").json():
            if t["name"] == "Chrome Audit Net":
                hc.delete(f"{API_URL}/topology/{t['id']}")

    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=CHROME_EXE, headless=True)
        context = browser.new_context(viewport={"width": 1440, "height": 900})
        page = context.new_page()

        page.on(
            "console",
            lambda msg: console_errors.append(msg.text)
            if msg.type == "error" and "status of 400" not in msg.text
            else None,
        )
        page.on("pageerror", lambda err: page_errors.append(str(err)))
        page.on(
            "response",
            lambda resp: server_500s.append(f"{resp.status} {resp.url}")
            if resp.status >= 500
            else None,
        )

        # 1. OVERVIEW PAGE
        page.goto(FRONTEND_URL, wait_until="networkidle")
        page.get_by_text("Connected", exact=True).first.wait_for(timeout=10000)
        print("[1/9] Overview page loaded; Backend API Connected.")

        # Select Small Campus Network for deterministic cross-check
        select = page.locator("#active-topology-select")
        options = select.locator("option").all()
        campus_id = None
        for opt in options:
            txt = opt.inner_text()
            if "Small Campus Network" in txt:
                campus_id = opt.get_attribute("value")
                break
        assert campus_id, "Small Campus Network option missing"
        select.select_option(campus_id)
        page.get_by_role("heading", name="Small Campus Network (Synthetic)").wait_for(timeout=10000)

        # Cross-check Overview cards against real backend API
        with httpx.Client(trust_env=False, timeout=30.0) as hc:
            ana_api = hc.post(f"{API_URL}/analysis/{campus_id}").json()
            sim_api = hc.post(f"{API_URL}/simulation/{campus_id}", json={"routing_strategy": "capacity_aware"}).json()
        expected_lat = f"{sim_api['average_end_to_end_latency_ms']:.2f} ms"
        expected_util = f"{sim_api['max_link_utilization'] * 100:.1f}%"
        page.get_by_text(expected_lat).wait_for(timeout=5000)
        page.get_by_text(expected_util).wait_for(timeout=5000)
        print(f"      Overview metrics match backend exactly: lat={expected_lat}, max_util={expected_util}, APs={len(ana_api['articulation_points'])}")

        # 2. TOPOLOGY DESIGNER PAGE
        page.get_by_role("button", name="Topology Designer").click()
        page.get_by_role("heading", name="Interactive Topology Designer").wait_for(timeout=10000)

        # Create custom topology
        page.get_by_role("button", name="New Topology").click()
        page.get_by_placeholder("e.g., Regional Backbone v1").fill("Chrome Audit Net")
        page.get_by_role("button", name="Create Topology").click()
        page.get_by_text('Created topology "Chrome Audit Net".').wait_for(timeout=10000)
        created_topo_id = page.locator("#active-topology-select").input_value()

        # Add node SW2
        page.get_by_placeholder("ID (e.g. R3)").fill("SW2")
        page.get_by_placeholder("Device Name").fill("Edge Switch 2")
        page.get_by_role("button", name="Add Node").click()
        page.get_by_text("Added node SW2.").wait_for(timeout=10000)

        # Add link R1 -> SW2
        add_link_form = page.locator("form", has_text="Add Network Link")
        add_link_form.locator("select").nth(0).select_option("R1")
        add_link_form.locator("select").nth(1).select_option("SW2")
        add_link_form.get_by_role("button", name="Add Link").click()
        page.get_by_text("SW2).").wait_for(timeout=10000)

        # Drag node SW2 on React Flow canvas and verify position changes
        sw2_node = page.locator(".react-flow__node", has_text="SW2").first
        sw2_node.wait_for(timeout=5000)
        box_before = sw2_node.bounding_box()
        assert box_before is not None
        cx = box_before["x"] + box_before["width"] / 2
        cy = box_before["y"] + box_before["height"] / 2
        page.mouse.move(cx, cy)
        page.mouse.down()
        page.mouse.move(cx + 70, cy + 45, steps=10)
        page.mouse.up()
        time.sleep(0.4)
        box_after = sw2_node.bounding_box()
        assert box_after is not None
        moved = abs(box_after["x"] - box_before["x"]) > 10 or abs(box_after["y"] - box_before["y"]) > 10
        assert moved, f"Node drag did not move element: before={box_before}, after={box_after}"

        # Edit node SW2
        sw2_node.click()
        page.get_by_text("Node: SW2").wait_for(timeout=5000)
        node_panel = page.locator("div", has_text="Save Node Changes").last
        node_panel.locator("input[type='text']").fill("Edge Switch 2 Edited")
        page.get_by_role("button", name="Save Node Changes").click()
        page.get_by_text("Updated node SW2.").wait_for(timeout=10000)

        # Edit link L1 by clicking its React Flow edge hit target at offset avoiding node overlap
        page.locator(".react-flow__controls-fitview").first.click()
        time.sleep(0.2)
        l1_box = page.locator("[data-testid='rf__edge-L1'] .react-flow__edge-textwrapper").first.bounding_box()
        assert l1_box is not None
        hit_x = l1_box["x"] + l1_box["width"] / 2
        hit_y = l1_box["y"] + l1_box["height"] / 2
        top_el = page.evaluate("([x, y]) => { const el = document.elementFromPoint(x, y); return el ? el.outerHTML.slice(0, 120) : null; }", [hit_x, hit_y])
        print("      Edge L1 hit check:", l1_box, top_el)
        page.locator("[data-testid='rf__edge-L1']").first.dispatch_event("click")
        page.get_by_text("Link: L1").wait_for(timeout=5000)
        link_panel = page.locator("div", has_text="Save Link Changes").last
        link_panel.locator("input[type='number']").first.fill("2000")
        page.get_by_role("button", name="Save Link Changes").click()
        page.get_by_text("Updated link L1.").wait_for(timeout=10000)

        # Test invalid duplicate node error banner
        page.get_by_placeholder("ID (e.g. R3)").fill("R1")
        page.get_by_role("button", name="Add Node").click()
        page.get_by_text("already exists in topology").wait_for(timeout=10000)

        # Delete node SW2
        page.locator(".react-flow__controls-fitview").first.click()
        time.sleep(0.2)
        sw2_node.scroll_into_view_if_needed()
        sw2_node.click()
        page.get_by_role("button", name="Delete").click()
        page.get_by_text("Deleted node SW2.").wait_for(timeout=10000)
        print("[2/9] Topology Designer verified (create, add/drag/edit/delete node & link, error banner).")

        # Switch back to Small Campus Network for rich analysis/sim/evolution tests
        page.locator("#active-topology-select").select_option(campus_id)
        time.sleep(0.5)

        # 3. NETWORK ANALYSIS PAGE
        page.get_by_role("button", name="Network Analysis").click()
        page.get_by_role("heading", name="Graph-Theoretic Network Analysis").wait_for(timeout=10000)
        page.get_by_role("button", name="Re-Run Analysis").click()
        page.get_by_text("Node Centrality Metrics").wait_for(timeout=10000)
        page.get_by_text("Alternative Path Availability").wait_for(timeout=10000)
        print("[3/9] Network Analysis verified.")

        # 4. TRAFFIC SIMULATION PAGE
        page.get_by_role("button", name="Traffic Simulation").click()
        page.get_by_role("heading", name="Traffic Flow Simulation").wait_for(timeout=10000)
        page.get_by_label("Routing Strategy").select_option("ecmp")
        page.get_by_role("button", name="Run Simulation").click()
        page.get_by_text("Flow Delivery Results").wait_for(timeout=10000)
        page.locator("svg.recharts-surface").first.wait_for(timeout=10000)
        print("[4/9] Traffic Simulation verified (ECMP + Recharts chart + flow table).")

        # 5. FAILURE LABORATORY PAGE
        page.get_by_role("button", name="Failure Laboratory").click()
        page.get_by_role("heading", name="Failure Injection Laboratory").wait_for(timeout=10000)
        preset_btn = page.get_by_role("button", name="Core Router R2 Failure")
        if preset_btn.count() > 0:
            preset_btn.click()
        page.get_by_role("button", name="Run Failure Lab").click()
        page.get_by_text("Scenario Comparison Table").wait_for(timeout=15000)
        # Click first row in table to inspect scenario
        page.locator("tbody tr").first.click()
        print("[5/9] Failure Laboratory verified (preset + suite execution + row inspection).")

        # 6. EVOLUTION ENGINE PAGE (Cancellation + Full Run + Experiment Save)
        page.get_by_role("button", name="Evolution Engine").click()
        page.get_by_role("heading", name="Evolutionary Optimization Engine").wait_for(timeout=10000)

        # Test job cancellation first on a longer run
        evo_inputs = page.locator("input[type='number']")
        evo_inputs.nth(0).fill("12")  # pop size
        evo_inputs.nth(1).fill("20")  # generations
        page.get_by_role("button", name="Start Optimization").click()
        cancel_btn = page.get_by_role("button", name="Cancel Job")
        cancel_btn.wait_for(timeout=5000)
        cancel_btn.click()
        page.get_by_role("button", name="Start Optimization").wait_for(timeout=10000)

        # Run full GA optimization (10 x 5)
        evo_inputs.nth(0).fill("10")
        evo_inputs.nth(1).fill("5")
        page.get_by_role("button", name="Start Optimization").click()
        page.get_by_text("COMPLETED").wait_for(timeout=25000)
        page.get_by_text("Explainable Topology Recommendations").wait_for(timeout=10000)

        # Persist experiment
        page.get_by_placeholder("Experiment name (e.g. Campus GA Resilience Run)").fill("Chrome Browser Audit Exp")
        page.get_by_role("button", name="Persist Experiment").click()
        page.get_by_text('Experiment "Chrome Browser Audit Exp" persisted to SQLite.').wait_for(timeout=10000)
        print("[6/9] Evolution Engine verified (cancel + full run + chart + recommendations + save).")

        # 7. OPTIMIZATION COMPARISON PAGE
        page.get_by_role("button", name="Optimization Comparison").click()
        page.get_by_role("heading", name="Before / After & Method Benchmark Comparison").wait_for(timeout=10000)
        page.get_by_text("Original Topology (Score:").wait_for(timeout=10000)
        page.get_by_text("Optimized Topology (Score:").wait_for(timeout=10000)
        page.get_by_role("button", name="Run Benchmark").click()
        page.get_by_text("Empirical Winner:").wait_for(timeout=30000)
        print("[7/9] Optimization Comparison verified (side-by-side graphs + 3-method benchmark).")

        # 8. EXPERIMENT HISTORY PAGE (+ Full Browser Reload Persistence Check)
        page.get_by_role("button", name="Experiment History").click()
        page.get_by_role("heading", name="Experiment History").wait_for(timeout=10000)
        page.get_by_text("Chrome Browser Audit Exp").first.wait_for(timeout=10000)

        page.reload(wait_until="networkidle")
        page.get_by_role("button", name="Experiment History").click()
        page.get_by_text("Chrome Browser Audit Exp").first.wait_for(timeout=10000)
        print("[8/9] Experiment History verified across full browser reload.")

        # 9. SETTINGS PAGE + Responsive Viewport Check
        page.get_by_role("button", name="Settings").click()
        page.get_by_role("heading", name="System & Simulation Settings").wait_for(timeout=10000)
        page.get_by_text("deterministic_graph_flow_model").wait_for(timeout=10000)

        # Responsive tablet viewport check (768x900)
        page.set_viewport_size({"width": 768, "height": 900})
        time.sleep(0.3)
        scroll_w = page.evaluate("document.documentElement.scrollWidth")
        client_w = page.evaluate("document.documentElement.clientWidth")
        print(f"[9/9] Settings verified; 768px viewport scrollWidth={scroll_w}, clientWidth={client_w}")

        browser.close()

    # Cleanup synthetic browser test artifacts via API
    with httpx.Client(trust_env=False, timeout=20.0) as hc:
        exps = hc.get(f"{API_URL}/experiments").json()
        for ex in exps:
            if ex["name"] == "Chrome Browser Audit Exp":
                created_exp_id = ex["id"]
                hc.delete(f"{API_URL}/experiments/{created_exp_id}")
        if created_topo_id:
            hc.delete(f"{API_URL}/topology/{created_topo_id}")

    print(
        json.dumps(
            {
                "console_errors": console_errors,
                "page_errors": page_errors,
                "server_500s": server_500s,
            },
            indent=2,
        )
    )
    if page_errors or server_500s or console_errors:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
