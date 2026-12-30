# NEE 2.0 — Viva Questions & Answers

1. **What is Network Evolution Engine (NEE)?**
   An offline-first evolutionary optimization and autonomous decision-support platform for resilient, cost-efficient **network topology design** (deciding which links exist and what capacities they carry).
2. **How is NEE different from RIP or OSPF?**
   RIP and OSPF are routing protocols that compute forwarding paths over a *fixed* graph. NEE modifies the *graph itself* (adding redundant bypass links, rewiring, upgrading/right-sizing capacity) to eliminate structural single points of failure and physical bottlenecks.
3. **Why is topology optimization useful when mesh topologies exist?**
   A full mesh requires $n(n-1)/2$ links and is rarely affordable. Partial meshes balance cost against resilience, and NEE discovers *where* adding or upgrading links yields the highest improvement within a fixed budget.
4. **Is the traffic simulator packet-level?**
   No. It is a deterministic steady-state capacity-enforced graph-flow model with bounded M/M/1-inspired congestion delay estimates. Packet-level TCP dynamics and BGP/OSPF convergence timers are explicitly outside scope (WSL2 Mininet is optional).
5. **What makes NEE genuinely AI-powered rather than just a script?**
   NEE combines: (a) evolutionary computation (Genetic Algorithm), (b) domain-aware heuristic search (Greedy), (c) a 17-state autonomous `AgentOrchestrator` with diagnosis, planning, strategy selection, adaptive retries, and independent validation, (d) offline deterministic **case-based historical learning** (`paired_cases_v1`), and (e) an offline-first **natural-language intent parser** with optional safe LLM adapter.
6. **Is the historical policy a trained neural network?**
   No. It is an auditable, deterministic case-based retrieval and paired-comparison policy (`paired_cases_v1`). It never trains a black-box model or sends data externally.
7. **How are hard constraints guaranteed?**
   Hard constraints (structure, connectivity, min bandwidth, unrounded min delivery ratio, frozen original `max_budget`) are separated from the 5 soft objectives and re-verified by an independent `ResultValidator` before any recommendation or report export is approved.
8. **How is the computational budget kept fair?**
   One budget unit equals exactly one call to `FitnessEngine.evaluate` (baseline, uncached candidates, and reserved final validation). Cache hits do not consume budget and are tracked separately.
9. **Does NEE require paid API keys or internet access?**
   No. Default `NEE_LLM_PROVIDER=none` is 100% offline. Optional `local` / `openai_compatible` adapters are strictly opt-in and guarded against prompt injection and SSRF.
10. **How is deployment secured?**
    Local academic mode binds to loopback by default. Authenticated mode (`NEE_DEPLOYMENT_MODE=authenticated`) fails closed without an admin bootstrap, uses Argon2id password hashing, SHA-256 DB-backed expiring/revocable sessions (`HttpOnly`, `SameSite=Lax`), RBAC (`admin`/`operator`/`viewer`), rate limiting, body-size limits, and security headers.
