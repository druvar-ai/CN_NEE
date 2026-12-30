"""Playwright acceptance tests against a private server and disposable SQLite database."""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
from contextlib import contextmanager
import sys
import time
from pathlib import Path
import httpx
from playwright.sync_api import expect, sync_playwright

CHROME_EXE = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
ROOT = Path(__file__).resolve().parents[1]


def serve(directory: Path) -> None:
    import threading
    import uvicorn
    from fastapi.staticfiles import StaticFiles

    sys.path.insert(0, str(ROOT / "backend"))
    os.environ.update(
        NEE_DATABASE_URL=f"sqlite:///{directory.as_posix()}/acceptance.db",
        NEE_MAX_CONCURRENT_JOBS="1",
        NEE_LOG_LEVEL="WARNING",
    )
    from app.main import app

    web = os.environ.get("NEE_BROWSER_DIST", ROOT / "frontend" / "dist")
    app.mount("/", StaticFiles(directory=web, html=True))
    config = uvicorn.Config(app, host="127.0.0.1", port=0, log_level="warning")
    sock = config.bind_socket()
    (directory / "port").write_text(str(sock.getsockname()[1]))
    # Simulate abrupt worker interruption, including Windows venv launchers.
    def stop_on_parent_exit():
        sys.stdin.buffer.read()
        os._exit(0)

    threading.Thread(target=stop_on_parent_exit, daemon=True).start()
    uvicorn.Server(config).run(sockets=[sock])


@contextmanager
def private_server(directory: Path):
    port = directory / "port"
    port.unlink(missing_ok=True)
    process = subprocess.Popen([sys.executable, "-B", __file__, "--serve", str(directory)], stdin=subprocess.PIPE)
    try:
        for _ in range(200):
            if process.poll() is not None:
                raise RuntimeError("Test server stopped unexpectedly")
            if port.exists() and port.read_text():
                url = f"http://127.0.0.1:{int(port.read_text())}"
                try:
                    if httpx.get(url + "/api/health", trust_env=False, timeout=1).is_success:
                        break
                except httpx.TransportError:
                    pass
            time.sleep(0.1)
        else:
            raise TimeoutError("Test server failed to start")
        yield url
    finally:
        process.stdin.close()
        process.wait(timeout=15)


def exercise(url: str) -> str:
    FRONTEND_URL = url + "/"
    API_URL = url + "/api"
    console_errors: list[str] = []
    page_errors: list[str] = []
    http_errors: list[tuple[int, str]] = []
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=CHROME_EXE if Path(CHROME_EXE).exists() else None, headless=True)
        print("Browser version", browser.version)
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
            lambda resp: http_errors.append((resp.status, resp.url))
            if resp.status >= 400
            else None,
        )

        # 1. OVERVIEW PAGE
        page.goto(FRONTEND_URL, wait_until="networkidle")
        page.get_by_text("Connected", exact=True).first.wait_for(timeout=10000)
        print("[1/10] Overview page loaded; Backend API Connected.")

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
        print("[2/10] Topology Designer verified (create, add/drag/edit/delete node & link, error banner).")

        # Switch back to Small Campus Network for rich analysis/sim/evolution tests
        page.locator("#active-topology-select").select_option(campus_id)
        time.sleep(0.5)

        with page.expect_download() as downloaded:
            page.get_by_role("button", name="Export JSON").click()
        payload = json.loads(downloaded.value.path().read_text(encoding="utf-8"))
        assert len(payload["nodes"]) == 8
        payload["name"] = "Browser Round Trip"
        page.get_by_role("button", name="Import JSON").click()
        page.get_by_placeholder('{"name":"Imported Net","nodes":[...],"links":[...]}').fill(json.dumps(payload))
        page.get_by_role("button", name="Import Topology").click()
        page.get_by_text('Imported topology "Browser Round Trip".').wait_for()
        imported = page.request.get(f"{API_URL}/topology/{select.input_value()}/export").json()
        for field in ("nodes", "links", "demands"):
            assert imported[field] == payload[field], field
        payload["name"] = "Impossible Demand"
        payload["demands"][0]["bandwidth_mbps"] = 10000000
        page.get_by_role("button", name="Import JSON").click()
        page.get_by_placeholder('{"name":"Imported Net","nodes":[...],"links":[...]}').fill(json.dumps(payload))
        page.get_by_role("button", name="Import Topology").click()
        page.get_by_text('Imported topology "Impossible Demand".').wait_for()
        impossible_id = select.locator("option", has_text="Impossible Demand").get_attribute("value")
        select.select_option(campus_id)

        # 3. NETWORK ANALYSIS PAGE
        page.get_by_role("button", name="Network Analysis").click()
        page.get_by_role("heading", name="Graph-Theoretic Network Analysis").wait_for(timeout=10000)
        page.get_by_role("button", name="Re-Run Analysis").click()
        page.get_by_text("Node Centrality Metrics").wait_for(timeout=10000)
        page.get_by_text("Alternative Path Availability").wait_for(timeout=10000)
        print("[3/10] Network Analysis verified.")

        # 4. TRAFFIC SIMULATION PAGE
        page.get_by_role("button", name="Traffic Simulation").click()
        page.get_by_role("heading", name="Traffic Flow Simulation").wait_for(timeout=10000)
        for strategy in ("capacity_aware", "shortest_latency", "ecmp"):
            page.get_by_label("Routing Strategy").select_option(strategy)
            with page.expect_response(lambda r: r.url.endswith(f"/simulation/{campus_id}")) as response:
                page.get_by_role("button", name="Run Simulation").click()
            assert response.value.ok and response.value.request.post_data_json["routing_strategy"] == strategy
        page.get_by_text("Flow Delivery Results").wait_for(timeout=10000)
        page.locator("svg.recharts-surface").first.wait_for(timeout=10000)
        print("[4/10] All three routing strategies, chart and flow table verified.")

        # 5. FAILURE LABORATORY PAGE
        page.get_by_role("button", name="Failure Laboratory").click()
        page.get_by_role("heading", name="Failure Injection Laboratory").wait_for(timeout=10000)
        preset_btn = page.get_by_role("button", name="Core Router R2 Failure")
        def inject(kind):
            with page.expect_response(lambda r: r.url.endswith("/failures")) as response:
                page.get_by_role("button", name="Run Failure Lab").click()
            results = response.value.json()["results"]
            assert results[0]["scenario_type"] == kind and len(results) == 10

        preset_btn.click()
        inject("single_node")
        nodes = page.get_by_text("Fail Nodes (click to toggle)").locator("..").get_by_role("button")
        links = page.get_by_text("Fail Links (click to toggle)").locator("..").get_by_role("button")
        page.get_by_role("button", name="R2", exact=True).click()
        nodes.nth(0).click()
        nodes.nth(1).click()
        inject("multi_node")
        nodes.nth(0).click()
        nodes.nth(1).click()
        links.nth(0).click()
        inject("single_link")
        links.nth(1).click()
        inject("multi_link")
        links.nth(0).click()
        links.nth(1).click()
        for label, value, reset, kind in [
            ("Bandwidth Factor", "0.5", "1", "bandwidth_reduction"),
            ("Traffic Surge Multiplier", "2", "1", "traffic_surge"),
            ("Added Latency", "20", "0", "latency_increase"),
        ]:
            page.get_by_label(label).fill(value)
            inject(kind)
            page.get_by_label(label).fill(reset)
        nodes.first.click()
        page.get_by_label("Traffic Surge Multiplier").fill("2")
        inject("combined")
        page.get_by_text("Scenario Comparison Table").wait_for(timeout=15000)
        # Click first row in table to inspect scenario
        page.locator("tbody tr").first.click()
        print("[5/10] Eight injection types, systematic sweep and row inspection verified.")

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
        page.get_by_text("CANCELLED", exact=True).wait_for()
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
        print("[6/10] Evolution Engine verified (cancel + full run + chart + recommendations + save).")

        # 7. OPTIMIZATION COMPARISON PAGE
        page.get_by_role("button", name="Optimization Comparison").click()
        page.get_by_role("heading", name="Before / After & Method Benchmark Comparison").wait_for(timeout=10000)
        page.get_by_text("Original Topology (Score:").wait_for(timeout=10000)
        page.get_by_text("Optimized Topology (Score:").wait_for(timeout=10000)
        page.get_by_role("button", name="Run Benchmark").click()
        page.get_by_role("button", name="Cancel Benchmark").click()
        page.get_by_text("Status: CANCELLED").wait_for()
        page.get_by_role("button", name="Run Benchmark").click()
        page.get_by_text("Empirical Winner:").wait_for(timeout=30000)
        select.select_option(impossible_id)
        expect(page.get_by_text("Empirical Winner:")).to_have_count(0)
        page.get_by_label("Budget", exact=True).fill("25")
        page.get_by_label("Repeats").fill("1")
        page.get_by_role("button", name="Run Benchmark").click()
        page.get_by_text("No feasible method found").wait_for()
        expect(page.get_by_text("Empirical Winner:")).to_have_count(0)
        print("[7/10] Comparison graphs, cancellation, winner and all-infeasible results verified.")

        # 8. EXPERIMENT HISTORY PAGE (+ Full Browser Reload Persistence Check)
        page.get_by_role("button", name="Experiment History").click()
        page.get_by_role("heading", name="Experiment History").wait_for(timeout=10000)
        page.get_by_text("Chrome Browser Audit Exp").first.wait_for(timeout=10000)

        page.reload(wait_until="networkidle")
        page.get_by_role("button", name="Experiment History").click()
        page.get_by_text("Chrome Browser Audit Exp").first.wait_for(timeout=10000)
        print("[8/10] Experiment History verified across full browser reload.")

        # 9. SETTINGS PAGE + Responsive Viewport Check
        page.get_by_role("button", name="Settings").click()
        page.get_by_role("heading", name="System & Simulation Settings").wait_for(timeout=10000)
        page.get_by_text("deterministic_graph_flow_model").wait_for(timeout=10000)

        # Responsive tablet viewport check (768x900)
        page.set_viewport_size({"width": 768, "height": 900})
        time.sleep(0.3)
        scroll_w = page.evaluate("document.documentElement.scrollWidth")
        client_w = page.evaluate("document.documentElement.clientWidth")
        print(f"[9/10] Settings verified; 768px viewport scrollWidth={scroll_w}, clientWidth={client_w}")

        assert scroll_w <= client_w
        page.set_viewport_size({"width": 1440, "height": 900})
        select.select_option(campus_id)
        interrupted = exercise_agent(page, API_URL)
        browser.close()



    # Only the deliberately duplicated node should trigger an HTTP error.
    assert len(http_errors) == 1 and http_errors[0][0] == 400 and http_errors[0][1].endswith("/nodes"), http_errors
    assert not (page_errors or console_errors), (page_errors, console_errors)
    return interrupted


def exercise_agent(page, api):
    def click(name):
        page.get_by_role("button", name=name, exact=True).click()

    def start():
        with page.expect_response(lambda r: r.url.endswith("/agent/runs") and r.request.method == "POST") as resp:
            click("Run AI Optimization")
        assert resp.value.status == 202
        return resp.value.json()["id"]

    def report_for(run_id):
        wait_status(run_id, {"COMPLETED", "NO_FEASIBLE_SOLUTION_FOUND"})
        page.get_by_text("JSON Report").wait_for(timeout=60000)
        with page.expect_download(timeout=60000) as download:
            click("JSON Report")
        report = json.loads(download.value.path().read_text(encoding="utf-8"))
        assert report["run_id"] == run_id
        with page.expect_download(timeout=60000) as download:
            page.get_by_text("Markdown Report").click()
        markdown = download.value.path().read_text(encoding="utf-8")
        assert "NEE Autonomous Optimization Report" in markdown
        assert report["budget_summary"]["total_used"] <= report["budget_summary"]["total_authorized"]
        return report, markdown

    def wait_status(run_id, statuses):
        for _ in range(600):
            resp = page.request.get(f"{api}/agent/runs/{run_id}")
            if resp.ok:
                run = resp.json()
                if run.get("status") in statuses:
                    return run
            page.wait_for_timeout(100)
        raise AssertionError(run)

    click("AI Optimization Copilot")
    page.get_by_text("(8N / 9L)").wait_for()
    first = start()
    page.get_by_text("Validated Feasible Recommendation").wait_for()
    report, _ = report_for(first)
    assert report["validation"]["passed"]
    assert len(report["attempts"]) >= 2
    select = page.locator("#active-topology-select")
    dc_id = select.locator("option", has_text="Data-Center").first.get_attribute("value")
    select.select_option(dc_id)
    page.get_by_text("(14N / 15L)").wait_for()
    click("Open")
    page.get_by_text("Original network Small Campus", exact=False).wait_for()
    graphs = page.locator(".react-flow")
    for index, size in enumerate([14, 8, 8]):
        expect(graphs.nth(index).locator(".react-flow__node")).to_have_count(size)

    # Collect paired controls through the same UI as the user. All data is disposable.
    campus_id = select.locator("option", has_text="Small Campus").first.get_attribute("value")
    select.select_option(campus_id)
    page.get_by_text("(8N / 9L)").wait_for()
    method = page.get_by_label("Search method")
    use_history = page.get_by_label("Use local experiment history")
    page.get_by_label("Max Attempts").fill("1")
    page.get_by_label("Eval Budget").fill("90")
    control_ids = set()
    for seed in ("41", "42"):
        page.get_by_label("Random Seed").fill(seed)
        for choice in ("greedy", "genetic_algorithm"):
            method.select_option(choice)
            expect(use_history).to_be_disabled()
            control_ids.add(start())
            page.get_by_text("JSON Report").wait_for(timeout=60000)
            page.get_by_text("Method locked", exact=True).wait_for()
    method.select_option("auto")
    page.get_by_label("Random Seed").fill("44")
    learned_id = start()
    page.get_by_text("History applied", exact=True).wait_for(timeout=60000)
    page.get_by_text("JSON Report").wait_for(timeout=60000)
    page.get_by_text("Inspect 4 comparable runs").click()
    for rid in control_ids:
        expect(page.get_by_title(rid)).to_be_visible()
    learned, markdown = report_for(learned_id)
    evidence = learned["execution_plan"]["history"]
    assert evidence["heuristic_method"] == "genetic_algorithm"
    assert learned["attempts"][0]["method"] == "greedy"
    assert evidence["pair_count"] == 2 and evidence["evidence_digest"] in markdown
    assert set(learned["reproducibility"]["history_run_ids"]) == control_ids
    use_history.uncheck()
    disabled_id = start()
    page.get_by_text("JSON Report").wait_for(timeout=60000)
    disabled, _ = report_for(disabled_id)
    assert disabled["execution_plan"]["history"]["mode"] == "disabled"
    assert disabled["attempts"][0]["method"] == "genetic_algorithm"
    assert disabled["effective_config"]["constraints"] == learned["effective_config"]["constraints"]
    print("Phase 4 paired controls, method change, reports and opt-out verified.")
    use_history.check()
    page.get_by_label("Max Attempts").fill("3")
    page.get_by_label("Eval Budget").fill("60")
    for seed in ("41", "42", "43"):
        page.get_by_label("Random Seed").fill(seed)
        retry_id = start()
        page.get_by_text("JSON Report").wait_for(timeout=60000)
    retry, _ = report_for(retry_id)
    assert retry["execution_plan"]["attempt_allocations"] == [26, 16, 16]
    expect(page.get_by_role("region", name="Local experiment evidence")).to_contain_text("26/16/16")
    print("Phase 4 automatic retry allocation verified.")
    select.select_option(dc_id)
    page.get_by_text("(14N / 15L)").wait_for()
    preset = page.get_by_label("Goal Preset")
    options = preset.locator("option").evaluate_all("nodes => nodes.map(n => n.value)")
    assert len(options) == 7
    page.get_by_label("Eval Budget").fill("35")
    page.get_by_label("Max Attempts").fill("2")
    for goal in options:
        if goal == "balanced":
            continue
        preset.select_option(goal)
        if goal == "custom":
            page.get_by_label("Budget Multiplier").fill("1")
            page.get_by_label("Min Delivery").fill("1")
            page.get_by_label("Random Seed").fill("7")
            page.get_by_label("Require 2-edge-connected topology").check()
        run_id = start()
        wait_status(run_id, {"COMPLETED", "NO_FEASIBLE_SOLUTION_FOUND"})
        page.get_by_text("JSON Report").wait_for(timeout=60000)
        report, markdown = report_for(run_id)
        assert report["goal_preset"] == goal
        if goal == "custom" or not report["validation"]["passed"]:
            page.get_by_text("No Feasible Solution Found Within Hard Constraints").wait_for()
            assert not report["recommendations"] and "No topology modifications recommended" in markdown
            assert graphs.count() == 1
        if goal == "custom":
            page.get_by_label("Require 2-edge-connected topology").uncheck()

    preset.select_option("balanced")
    page.get_by_label("Eval Budget").fill("2000")
    active = start()
    wait_status(active, {"OPTIMIZING"})
    click("Cancel Run")
    wait_status(active, {"CANCELLED"})
    page.get_by_role("button", name="Run AI Optimization").wait_for()

    # One worker is configured for this test server. Hold it during queued cancellation.
    holder = page.request.post(f"{api}/agent/runs", data={
        "topology_id": dc_id, "evaluation_budget": 2000, "max_attempts": 1
    }).json()["id"]
    wait_status(holder, {"OPTIMIZING"})
    queued = start()
    wait_status(queued, {"PENDING"})
    assert queued in page.request.get(api + "/optimization/executor/status").json()["queued_job_ids"]
    click("Cancel Run")
    wait_status(queued, {"CANCELLED"})
    wait_status(holder, {"OPTIMIZING"})
    print("[10/10] Copilot presets, reports, feasibility, snapshot history and both cancellation paths verified.")
    return holder


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="nee-browser-") as temp:
        with private_server(Path(temp)) as url:
            interrupted = exercise(url)
        if interrupted:
            with private_server(Path(temp)) as url:
                run = httpx.get(f"{url}/api/agent/runs/{interrupted}", trust_env=False).json()
                assert run["status"] == "FAILED" and "restart" in run["termination_reason"]
                print("Verified interrupted job recovery after restart.")


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--serve":
        serve(Path(sys.argv[2]))
    else:
        main()
