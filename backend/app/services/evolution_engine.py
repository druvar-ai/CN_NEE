"""Evolutionary Optimization Engine (Genetic Algorithm) + Random & Greedy Baselines."""

from __future__ import annotations

import logging
import math
import random
import statistics
import time
from typing import Callable, Dict, List, Optional, Tuple
import networkx as nx

from app.schemas.optimization import (
    BenchmarkComparisonReport,
    BenchmarkComparisonRequest,
    GenerationHistoryPoint,
    MethodBenchmarkSummary,
    OptimizationConstraints,
    OptimizationMethod,
    OptimizationRequest,
)
from app.schemas.simulation import FailureScenarioSpec, RoutingStrategy
from app.services.failure_engine import FailureEngine
from app.services.fitness_engine import EvaluationOutcome, FitnessEngine
from app.services.network_analyzer import NetworkAnalyzer
from app.services.recommendation_engine import RecommendationEngine
from app.services.topology_manager import InMemoryLink, InMemoryTopology

logger = logging.getLogger(__name__)

CAPACITY_TIERS_MBPS = [100.0, 250.0, 500.0, 1000.0, 2500.0, 5000.0, 10000.0]


class OptimizationCancelledError(Exception):
    """Raised when an active optimization job is cancelled by the user."""


class TopologyMutator:
    """Provides valid, seeded topology mutation and crossover operators."""

    @staticmethod
    def _estimate_link_properties(
        topo: InMemoryTopology, u: str, v: str, bandwidth_mbps: float
    ) -> Tuple[float, float, float]:
        nu = topo.nodes[u]
        nv = topo.nodes[v]
        dist = math.hypot(nu.x - nv.x, nu.y - nv.y)
        existing_lats = [l.latency_ms for l in topo.links.values()]
        median_lat = statistics.median(existing_lats) if existing_lats else 4.0
        # Derive latency proportionally from layout distance or median link latency
        latency = max(1.0, round(0.015 * dist, 2)) if dist > 5.0 else round(median_lat, 2)
        latency = min(latency, max(median_lat * 2.5, 25.0))
        cost = round(150.0 + 0.55 * bandwidth_mbps + 15.0 * latency, 2)
        reliability = 0.999
        return latency, cost, reliability

    @staticmethod
    def _next_link_id(topo: InMemoryTopology, u: str, v: str) -> str:
        base = f"L_{u}_{v}"
        if base not in topo.links:
            return base
        idx = 2
        while f"{base}_{idx}" in topo.links:
            idx += 1
        return f"{base}_{idx}"

    @classmethod
    def mutate_add_link(
        cls,
        topo: InMemoryTopology,
        rng: random.Random,
        prefer_redundancy: bool = False,
        min_bw: float = 100.0,
    ) -> Optional[InMemoryTopology]:
        node_ids = sorted(topo.nodes.keys())
        if len(node_ids) < 2:
            return None
        existing = topo.existing_edge_keys()
        missing_pairs: List[Tuple[str, str]] = []
        for i, u in enumerate(node_ids):
            for v in node_ids[i + 1 :]:
                if topo.edge_key(u, v) not in existing:
                    missing_pairs.append((u, v))
                    if topo.is_directed and topo.edge_key(v, u) not in existing:
                        missing_pairs.append((v, u))

        if not missing_pairs:
            return None

        ug = topo.to_networkx(active_only=True)
        if not topo.is_directed:
            pass
        else:
            ug = ug.to_undirected()

        chosen_pair: Tuple[str, str]
        if prefer_redundancy and ug.number_of_nodes() >= 3:
            aps = set(nx.articulation_points(ug))
            bridges = list(nx.bridges(ug))
            priority_pairs: List[Tuple[str, str]] = []
            # Favor pairs bridging articulation point neighbors or low-degree nodes
            low_deg = {n for n in ug.nodes() if ug.degree(n) <= 2}
            for u, v in missing_pairs:
                if u in aps or v in aps or u in low_deg or v in low_deg:
                    priority_pairs.append((u, v))
                elif any(u in b or v in b for b in bridges):
                    priority_pairs.append((u, v))
            chosen_pair = rng.choice(priority_pairs) if priority_pairs else rng.choice(missing_pairs)
        else:
            chosen_pair = rng.choice(missing_pairs)

        u, v = chosen_pair
        valid_tiers = [t for t in CAPACITY_TIERS_MBPS if t >= min_bw] or [min_bw]
        existing_bws = [l.bandwidth_mbps for l in topo.links.values()]
        med_bw = statistics.median(existing_bws) if existing_bws else 1000.0
        near_tiers = [t for t in valid_tiers if t <= med_bw * 2.0] or valid_tiers[:2]
        bw = rng.choice(near_tiers)

        cloned = topo.clone()
        lat, cost, rel = cls._estimate_link_properties(cloned, u, v, bw)
        lid = cls._next_link_id(cloned, u, v)
        cloned.links[lid] = InMemoryLink(
            link_id=lid,
            source=u,
            target=v,
            bandwidth_mbps=bw,
            latency_ms=lat,
            cost=cost,
            reliability=rel,
            status="active",
        )
        return cloned

    @classmethod
    def mutate_remove_link(cls, topo: InMemoryTopology, rng: random.Random) -> Optional[InMemoryTopology]:
        if len(topo.links) <= len(topo.nodes) - 1:
            return None
        g = topo.to_networkx(active_only=True)
        ug = g.to_undirected() if topo.is_directed else g
        bridges = {tuple(sorted((u, v))) for u, v in nx.bridges(ug)} if ug.number_of_edges() > 0 else set()

        removable = [
            lid
            for lid, lk in topo.links.items()
            if tuple(sorted((lk.source, lk.target))) not in bridges
        ]
        if not removable:
            return None
        chosen = rng.choice(removable)
        cloned = topo.clone()
        del cloned.links[chosen]
        return cloned

    @classmethod
    def mutate_rewire_link(
        cls, topo: InMemoryTopology, rng: random.Random, min_bw: float = 100.0
    ) -> Optional[InMemoryTopology]:
        removed = cls.mutate_remove_link(topo, rng)
        if removed is None:
            return None
        return cls.mutate_add_link(removed, rng, prefer_redundancy=True, min_bw=min_bw)

    @classmethod
    def mutate_capacity(
        cls,
        topo: InMemoryTopology,
        rng: random.Random,
        increase: bool = True,
        min_bw: float = 100.0,
        target_link_ids: Optional[List[str]] = None,
    ) -> Optional[InMemoryTopology]:
        if not topo.links:
            return None
        pool = [lid for lid in (target_link_ids or list(topo.links.keys())) if lid in topo.links]
        if not pool:
            pool = list(topo.links.keys())
        lid = rng.choice(pool)
        cloned = topo.clone()
        lk = cloned.links[lid]
        old_bw = lk.bandwidth_mbps

        if increase:
            higher = [t for t in CAPACITY_TIERS_MBPS if t > old_bw + 1e-6]
            new_bw = higher[0] if higher else min(old_bw * 1.5, 20000.0)
        else:
            lower = [t for t in CAPACITY_TIERS_MBPS if min_bw <= t < old_bw - 1e-6]
            if not lower:
                return None
            new_bw = lower[-1]

        # Symmetric affine cost pricing: fixed latency/port base + linear bandwidth pricing
        # Avoids upward hysteresis drift when links are upgraded then downgraded.
        fixed_base = 120.0 + 12.0 * lk.latency_ms
        unit_bw_cost = max(0.35, (lk.cost - fixed_base) / max(old_bw, 1.0)) if lk.cost > fixed_base else 0.55
        lk.bandwidth_mbps = new_bw
        lk.cost = round(max(50.0, fixed_base + unit_bw_cost * new_bw), 2)
        return cloned

    MUTATION_OPERATORS: Tuple[Tuple[str, float], ...] = (
        ("add_link", 0.22),
        ("add_redundancy", 0.25),
        ("increase_capacity", 0.22),
        ("decrease_capacity", 0.11),
        ("rewire_link", 0.12),
        ("remove_link", 0.08),
    )

    @classmethod
    def select_mutation_order(cls, rng: random.Random, k: int = 4) -> List[str]:
        """Select ``k`` mutation operators while preserving exact operator-to-weight mapping."""
        ops = [name for name, _ in cls.MUTATION_OPERATORS]
        weights = [w for _, w in cls.MUTATION_OPERATORS]
        return rng.choices(ops, weights=weights, k=k)

    @classmethod
    def mutate_random(
        cls,
        topo: InMemoryTopology,
        rng: random.Random,
        constraints: OptimizationConstraints,
        preferred_upgrade_links: Optional[List[str]] = None,
    ) -> InMemoryTopology:
        for op in cls.select_mutation_order(rng, k=4):
            cand: Optional[InMemoryTopology] = None
            if op == "add_link":
                cand = cls.mutate_add_link(topo, rng, prefer_redundancy=False, min_bw=constraints.min_link_bandwidth_mbps)
            elif op == "add_redundancy":
                cand = cls.mutate_add_link(topo, rng, prefer_redundancy=True, min_bw=constraints.min_link_bandwidth_mbps)
            elif op == "increase_capacity":
                cand = cls.mutate_capacity(
                    topo, rng, increase=True, min_bw=constraints.min_link_bandwidth_mbps, target_link_ids=preferred_upgrade_links
                )
            elif op == "decrease_capacity":
                cand = cls.mutate_capacity(topo, rng, increase=False, min_bw=constraints.min_link_bandwidth_mbps)
            elif op == "rewire_link":
                cand = cls.mutate_rewire_link(topo, rng, min_bw=constraints.min_link_bandwidth_mbps)
            elif op == "remove_link":
                cand = cls.mutate_remove_link(topo, rng)
            if cand is not None:
                return cand
        return topo.clone()

    @classmethod
    def crossover(
        cls,
        parent_a: InMemoryTopology,
        parent_b: InMemoryTopology,
        rng: random.Random,
    ) -> InMemoryTopology:
        """Edge-set crossover with connectivity repair."""
        child = parent_a.clone()
        a_edges = {child.edge_key(l.source, l.target): l for l in parent_a.links.values()}
        b_edges = {child.edge_key(l.source, l.target): l for l in parent_b.links.values()}

        child.links.clear()
        all_keys = sorted(set(a_edges.keys()) | set(b_edges.keys()))
        for key in all_keys:
            in_a = key in a_edges
            in_b = key in b_edges
            if in_a and in_b:
                chosen = a_edges[key] if rng.random() < 0.5 else b_edges[key]
                child.links[chosen.link_id] = InMemoryLink(**chosen.__dict__)
            else:
                # Keep non-shared edge with 50% probability
                if rng.random() < 0.5:
                    chosen = a_edges[key] if in_a else b_edges[key]
                    lid = chosen.link_id if chosen.link_id not in child.links else cls._next_link_id(
                        child, chosen.source, chosen.target
                    )
                    child.links[lid] = InMemoryLink(
                        link_id=lid,
                        source=chosen.source,
                        target=chosen.target,
                        bandwidth_mbps=chosen.bandwidth_mbps,
                        latency_ms=chosen.latency_ms,
                        cost=chosen.cost,
                        reliability=chosen.reliability,
                        status=chosen.status,
                    )

        # Repair connectivity if child became disconnected by re-adding missing parent edges
        g = child.to_networkx(active_only=True)
        ug = g.to_undirected() if child.is_directed else g
        if ug.number_of_nodes() > 1 and not nx.is_connected(ug):
            pool = [a_edges[k] for k in all_keys if k in a_edges] + [
                b_edges[k] for k in all_keys if k in b_edges and k not in a_edges
            ]
            for lk in pool:
                if nx.is_connected(ug):
                    break
                if not nx.has_path(ug, lk.source, lk.target):
                    lid = lk.link_id if lk.link_id not in child.links else cls._next_link_id(
                        child, lk.source, lk.target
                    )
                    child.links[lid] = InMemoryLink(
                        link_id=lid,
                        source=lk.source,
                        target=lk.target,
                        bandwidth_mbps=lk.bandwidth_mbps,
                        latency_ms=lk.latency_ms,
                        cost=lk.cost,
                        reliability=lk.reliability,
                        status=lk.status,
                    )
                    ug.add_edge(lk.source, lk.target)
        return child


class EvolutionEngine:
    """Runs Genetic Algorithm, Random Search, and Greedy Optimization on topologies."""

    @staticmethod
    def _topology_signature(topo: InMemoryTopology) -> Tuple:
        links_sig = tuple(
            sorted(
                (
                    topo.edge_key(l.source, l.target),
                    # Failure scenarios address link IDs, and cost is a hard constraint.
                    l.link_id,
                    l.bandwidth_mbps,
                    l.latency_ms,
                    l.cost,
                    l.reliability,
                    l.status,
                )
                for l in topo.links.values()
            )
        )
        return links_sig

    @classmethod
    def _prepare_failure_suite(
        cls, topo: InMemoryTopology, req: OptimizationRequest
    ) -> List[FailureScenarioSpec]:
        if req.failure_scenarios:
            return list(req.failure_scenarios)
        return FailureEngine.build_systematic_single_link_scenarios(topo, req.max_failure_scenarios)

    @classmethod
    def run_optimization(
        cls,
        initial_topo: InMemoryTopology,
        req: OptimizationRequest,
        progress_cb: Optional[Callable[[int, int, List[GenerationHistoryPoint]], None]] = None,
        cancel_check: Optional[Callable[[], bool]] = None,
        max_evaluations: Optional[int] = None,
        checkpoint_targets: Optional[List[int]] = None,
        reference: Optional[Tuple[float, float]] = None,
        check_deadline: Optional[Callable[[], None]] = None,
        on_evaluation: Optional[Callable[[], None]] = None,
    ) -> dict:
        start_time = time.perf_counter()
        failure_suite = cls._prepare_failure_suite(initial_topo, req)
        if max_evaluations is not None and max_evaluations < 1:
            raise ValueError("Evaluation budget must be positive")
        # Reference latency is taken from the first simulation when no external
        # reference is supplied. Warm starts retain the original cost and latency.
        baseline_cost, baseline_lat = reference or (initial_topo.total_cost(), None)
        eval_counter = {"count": 0, "cache_hits": 0}
        limit = max_evaluations if max_evaluations is not None else req.population_size * req.generations

        def evaluate(cand: InMemoryTopology) -> EvaluationOutcome:
            if check_deadline:
                check_deadline()
            if eval_counter["count"] >= limit:
                raise RuntimeError("Fitness evaluation limit reached")
            if on_evaluation:
                on_evaluation()
            eval_counter["count"] += 1
            return FitnessEngine.evaluate(
                topo=cand,
                baseline_cost=baseline_cost,
                baseline_latency_ms=baseline_lat,
                weights=req.weights,
                constraints=req.constraints,
                failure_scenarios=failure_suite,
                routing_strategy=req.routing_strategy,
                random_seed=req.random_seed,
                check_deadline=check_deadline,
            )

        initial_eval = evaluate(initial_topo.clone())
        if baseline_lat is None:
            baseline_lat = initial_eval.simulation.average_end_to_end_latency_ms or 10.0

        cache: Dict[Tuple, EvaluationOutcome] = {
            cls._topology_signature(initial_topo): initial_eval
        }
        targets = sorted(set(checkpoint_targets or []))
        checkpoint_records: Dict[int, dict] = {}
        best_tracker: Dict[str, Optional[EvaluationOutcome]] = {
            "overall": initial_eval,
            "feasible": initial_eval if initial_eval.scores.feasible else None,
        }

        def _snapshot_checkpoint(cp: int) -> None:
            bf = best_tracker["feasible"]
            bo = best_tracker["overall"]
            assert bo is not None
            rep = bf if bf is not None else bo
            checkpoint_records[cp] = {
                "checkpoint": cp,
                "actual_evaluations": eval_counter["count"],
                "feasible_found": bf is not None,
                "best_feasible_fitness": bf.scores.weighted_fitness if bf is not None else None,
                "best_overall_fitness": bo.scores.weighted_fitness,
                "elapsed_seconds": round(time.perf_counter() - start_time, 4),
                "constraint_violations": [] if bf is not None else list(bo.scores.constraint_violations),
                "performance_score": rep.scores.performance_score,
                "resilience_score": rep.scores.resilience_score,
                "reliability_score": rep.scores.reliability_score,
                "bandwidth_efficiency_score": rep.scores.bandwidth_efficiency_score,
                "cost_efficiency_score": rep.scores.cost_efficiency_score,
                "total_cost": rep.total_cost,
            }

        for cp in targets:
            if eval_counter["count"] >= cp and cp not in checkpoint_records:
                _snapshot_checkpoint(cp)

        def evaluate_cached(cand: InMemoryTopology) -> EvaluationOutcome:
            if check_deadline:
                check_deadline()
            sig = cls._topology_signature(cand)
            if sig in cache:
                eval_counter["cache_hits"] += 1
                return cache[sig]
            out = evaluate(cand)
            cache[sig] = out
            if cls._rank_key(out) > cls._rank_key(best_tracker["overall"]):  # type: ignore[arg-type]
                best_tracker["overall"] = out
            if out.scores.feasible:
                if (
                    best_tracker["feasible"] is None
                    or out.scores.weighted_fitness > best_tracker["feasible"].scores.weighted_fitness
                ):
                    best_tracker["feasible"] = out
            for cp in targets:
                if eval_counter["count"] >= cp and cp not in checkpoint_records:
                    _snapshot_checkpoint(cp)
            return out

        rng = random.Random(req.random_seed)
        diversity_stats: Dict[str, float] = {"unique_candidates": 1.0, "cache_hits": 0.0}

        if req.method == OptimizationMethod.GENETIC_ALGORITHM:
            best_eval, history = cls._run_ga(
                initial_topo=initial_topo,
                initial_eval=initial_eval,
                req=req,
                rng=rng,
                evaluate_cached=evaluate_cached,
                eval_counter=eval_counter,
                progress_cb=progress_cb,
                cancel_check=cancel_check,
                max_evaluations=max_evaluations,
                diversity_stats=diversity_stats,
            )
        elif req.method == OptimizationMethod.RANDOM_SEARCH:
            budget = max_evaluations if max_evaluations is not None else (req.population_size * req.generations)
            best_eval, history = cls._run_random_search(
                initial_topo=initial_topo,
                initial_eval=initial_eval,
                budget=budget,
                checkpoints=req.generations,
                constraints=req.constraints,
                rng=rng,
                evaluate_cached=evaluate_cached,
                eval_counter=eval_counter,
                progress_cb=progress_cb,
                cancel_check=cancel_check,
            )
        else:
            budget = max_evaluations if max_evaluations is not None else (req.population_size * req.generations)
            best_eval, history = cls._run_greedy(
                initial_topo=initial_topo,
                initial_eval=initial_eval,
                budget=budget,
                checkpoints=max(req.generations, budget),
                constraints=req.constraints,
                rng=rng,
                evaluate_cached=evaluate_cached,
                eval_counter=eval_counter,
                progress_cb=progress_cb,
                cancel_check=cancel_check,
            )

        # Carry forward best-so-far state for any checkpoints reached after convergence (e.g., Greedy local opt)
        for cp in targets:
            if cp not in checkpoint_records:
                _snapshot_checkpoint(cp)

        if check_deadline:
            check_deadline()
        initial_eval.analysis = NetworkAnalyzer.analyze(initial_eval.topology, include_heavy_metrics=True)
        best_eval.analysis = NetworkAnalyzer.analyze(best_eval.topology, include_heavy_metrics=True)
        recommendations = RecommendationEngine.generate(initial_eval, best_eval) if best_eval.scores.feasible else []

        return {
            "initial_eval": initial_eval,
            "best_eval": best_eval,
            "history": history,
            "recommendations": recommendations,
            "evaluated_candidates": eval_counter["count"],
            "cache_hits": eval_counter["cache_hits"],
            "diversity_stats": diversity_stats,
            "checkpoints": [checkpoint_records[cp] for cp in targets],
            "runtime_seconds": round(time.perf_counter() - start_time, 4),
        }

    @classmethod
    def _rank_key(cls, outcome: EvaluationOutcome) -> Tuple[int, float]:
        # Feasible candidates strictly outrank infeasible ones
        return (1 if outcome.scores.feasible else 0, outcome.scores.weighted_fitness)

    @classmethod
    def _run_ga(
        cls,
        initial_topo: InMemoryTopology,
        initial_eval: EvaluationOutcome,
        req: OptimizationRequest,
        rng: random.Random,
        evaluate_cached: Callable[[InMemoryTopology], EvaluationOutcome],
        eval_counter: Dict[str, int],
        progress_cb: Optional[Callable[[int, int, List[GenerationHistoryPoint]], None]],
        cancel_check: Optional[Callable[[], bool]],
        max_evaluations: Optional[int] = None,
        diversity_stats: Optional[Dict[str, float]] = None,
    ) -> Tuple[EvaluationOutcome, List[GenerationHistoryPoint]]:
        pop_size = req.population_size
        evaluation_limit = max_evaluations if max_evaluations is not None else pop_size * req.generations
        population: List[EvaluationOutcome] = [initial_eval]
        preferred_links = list(initial_eval.simulation.overloaded_links) + list(
            initial_eval.simulation.elevated_links
        )

        # Initialize diverse population
        for idx in range(pop_size - 1):
            if eval_counter["count"] >= evaluation_limit:
                break
            if cancel_check and cancel_check():
                raise OptimizationCancelledError("Optimization cancelled during initialization.")
            cand = initial_topo.clone()
            num_muts = 1 if idx < pop_size // 2 else 2
            for _ in range(num_muts):
                cand = TopologyMutator.mutate_random(cand, rng, req.constraints, preferred_links)
            population.append(evaluate_cached(cand))

        population.sort(key=cls._rank_key, reverse=True)
        best_eval = population[0]
        history: List[GenerationHistoryPoint] = []
        stagnation_count = 0

        max_gens = max(req.generations, max_evaluations or 0) if max_evaluations is not None else req.generations
        for gen in range(1, max_gens + 1):
            if eval_counter["count"] >= evaluation_limit:
                break
            if cancel_check and cancel_check():
                raise OptimizationCancelledError(f"Optimization cancelled at generation {gen}.")

            # Elitism: preserve strongest feasible (or highest-ranked) candidates
            elite_n = min(req.elite_count, len(population))
            next_pop: List[EvaluationOutcome] = population[:elite_n]
            attempts = 0
            max_gen_attempts = pop_size * 6

            while len(next_pop) < pop_size and attempts < max_gen_attempts:
                attempts += 1
                if eval_counter["count"] >= evaluation_limit:
                    break
                if cancel_check and cancel_check():
                    raise OptimizationCancelledError(f"Optimization cancelled at generation {gen}.")

                # Tournament selection
                t_size = min(req.tournament_size, len(population))
                p1 = max(rng.sample(population, t_size), key=cls._rank_key)
                p2 = max(rng.sample(population, t_size), key=cls._rank_key)

                did_crossover = False
                if rng.random() < req.crossover_rate:
                    child_topo = TopologyMutator.crossover(p1.topology, p2.topology, rng)
                    did_crossover = True
                else:
                    child_topo = p1.topology.clone()

                if rng.random() < req.mutation_rate or not did_crossover:
                    p_links = list(p1.simulation.overloaded_links) + list(p1.simulation.elevated_links)
                    child_topo = TopologyMutator.mutate_random(child_topo, rng, req.constraints, p_links)

                next_pop.append(evaluate_cached(child_topo))

            next_pop.sort(key=cls._rank_key, reverse=True)
            population = next_pop

            if cls._rank_key(population[0]) > cls._rank_key(best_eval):
                best_eval = population[0]
                stagnation_count = 0
            else:
                stagnation_count += 1

            # Record post-generation statistics
            fitnesses = [o.scores.weighted_fitness for o in population]
            feasible_cnt = sum(1 for o in population if o.scores.feasible)
            point = GenerationHistoryPoint(
                generation=gen,
                best_fitness=best_eval.scores.weighted_fitness,
                average_fitness=round(sum(fitnesses) / len(fitnesses), 4),
                feasible_ratio=round(feasible_cnt / len(population), 4),
                best_cost=best_eval.total_cost,
                best_latency_ms=best_eval.simulation.average_end_to_end_latency_ms,
                best_resilience_score=best_eval.scores.resilience_score,
                evaluated_candidates=eval_counter["count"],
            )
            history.append(point)
            if progress_cb:
                effective_total = max(req.generations, gen) if max_evaluations is not None else req.generations
                progress_cb(gen, effective_total, history)

            # Termination checks (when max_evaluations is not forcing full budget consumption)
            if (
                req.target_fitness is not None
                and best_eval.scores.feasible
                and best_eval.scores.weighted_fitness >= req.target_fitness
            ):
                break
            if max_evaluations is None and stagnation_count >= req.stagnation_limit:
                break

        if diversity_stats is not None:
            unique_sigs = len({cls._topology_signature(o.topology) for o in population})
            diversity_stats["unique_in_final_pop"] = float(unique_sigs)
            diversity_stats["final_pop_size"] = float(len(population))
            diversity_stats["diversity_ratio"] = round(unique_sigs / max(len(population), 1), 4)

        return best_eval, history

    @classmethod
    def _run_random_search(
        cls,
        initial_topo: InMemoryTopology,
        initial_eval: EvaluationOutcome,
        budget: int,
        checkpoints: int,
        constraints: OptimizationConstraints,
        rng: random.Random,
        evaluate_cached: Callable[[InMemoryTopology], EvaluationOutcome],
        eval_counter: Dict[str, int],
        progress_cb: Optional[Callable[[int, int, List[GenerationHistoryPoint]], None]],
        cancel_check: Optional[Callable[[], bool]],
    ) -> Tuple[EvaluationOutcome, List[GenerationHistoryPoint]]:
        best_eval = initial_eval
        history: List[GenerationHistoryPoint] = []
        batch_size = max(1, budget // max(checkpoints, 1))
        step = 0
        recent_scores: List[float] = [initial_eval.scores.weighted_fitness]
        feasible_hits = 1 if initial_eval.scores.feasible else 0
        total_seen = 1

        attempts = 0
        max_attempts = budget * 12
        while eval_counter["count"] < budget and attempts < max_attempts:
            attempts += 1
            if cancel_check and cancel_check():
                raise OptimizationCancelledError("Random search cancelled.")
            cand = initial_topo.clone()
            for _ in range(rng.randint(1, 3)):
                cand = TopologyMutator.mutate_random(cand, rng, constraints)
            ev = evaluate_cached(cand)
            total_seen += 1
            recent_scores.append(ev.scores.weighted_fitness)
            if ev.scores.feasible:
                feasible_hits += 1
            if cls._rank_key(ev) > cls._rank_key(best_eval):
                best_eval = ev

            if total_seen % batch_size == 0 or eval_counter["count"] >= budget:
                step = min(checkpoints, step + 1)
                history.append(
                    GenerationHistoryPoint(
                        generation=step,
                        best_fitness=best_eval.scores.weighted_fitness,
                        average_fitness=round(sum(recent_scores[-batch_size:]) / len(recent_scores[-batch_size:]), 4),
                        feasible_ratio=round(feasible_hits / total_seen, 4),
                        best_cost=best_eval.total_cost,
                        best_latency_ms=best_eval.simulation.average_end_to_end_latency_ms,
                        best_resilience_score=best_eval.scores.resilience_score,
                        evaluated_candidates=eval_counter["count"],
                    )
                )
                if progress_cb:
                    progress_cb(step, checkpoints, history)

        return best_eval, history

    @classmethod
    def _run_greedy(
        cls,
        initial_topo: InMemoryTopology,
        initial_eval: EvaluationOutcome,
        budget: int,
        checkpoints: int,
        constraints: OptimizationConstraints,
        rng: random.Random,
        evaluate_cached: Callable[[InMemoryTopology], EvaluationOutcome],
        eval_counter: Dict[str, int],
        progress_cb: Optional[Callable[[int, int, List[GenerationHistoryPoint]], None]],
        cancel_check: Optional[Callable[[], bool]],
    ) -> Tuple[EvaluationOutcome, List[GenerationHistoryPoint]]:
        current = initial_eval
        best_eval = initial_eval
        history: List[GenerationHistoryPoint] = []
        step = 0

        while eval_counter["count"] < budget and step < checkpoints:
            if cancel_check and cancel_check():
                raise OptimizationCancelledError("Greedy optimization cancelled.")
            step += 1
            neighbors: List[InMemoryTopology] = []

            # Generate structured greedy neighborhood around current topology
            # 1. Add redundancy links around articulation points / bridges
            for _ in range(4):
                c = TopologyMutator.mutate_add_link(
                    current.topology, rng, prefer_redundancy=True, min_bw=constraints.min_link_bandwidth_mbps
                )
                if c is not None:
                    neighbors.append(c)

            # 2. Upgrade highest-utilization links
            sorted_links = sorted(
                current.simulation.link_results, key=lambda l: l.utilization, reverse=True
            )
            for lr in sorted_links[:3]:
                c = TopologyMutator.mutate_capacity(
                    current.topology,
                    rng,
                    increase=True,
                    min_bw=constraints.min_link_bandwidth_mbps,
                    target_link_ids=[lr.link_id],
                )
                if c is not None:
                    neighbors.append(c)

            # 3. Downgrade or remove lowest-utilization links
            for lr in sorted_links[-2:]:
                c = TopologyMutator.mutate_capacity(
                    current.topology,
                    rng,
                    increase=False,
                    min_bw=constraints.min_link_bandwidth_mbps,
                    target_link_ids=[lr.link_id],
                )
                if c is not None:
                    neighbors.append(c)
            rem = TopologyMutator.mutate_remove_link(current.topology, rng)
            if rem is not None:
                neighbors.append(rem)

            step_evals: List[EvaluationOutcome] = []
            for nb in neighbors:
                if eval_counter["count"] >= budget:
                    break
                step_evals.append(evaluate_cached(nb))

            if not step_evals:
                break

            step_evals.sort(key=cls._rank_key, reverse=True)
            top_nb = step_evals[0]
            improved = cls._rank_key(top_nb) > cls._rank_key(current)
            if improved:
                current = top_nb
            if cls._rank_key(current) > cls._rank_key(best_eval):
                best_eval = current

            feasible_cnt = sum(1 for e in step_evals if e.scores.feasible)
            history.append(
                GenerationHistoryPoint(
                    generation=step,
                    best_fitness=best_eval.scores.weighted_fitness,
                    average_fitness=round(sum(e.scores.weighted_fitness for e in step_evals) / len(step_evals), 4),
                    feasible_ratio=round(feasible_cnt / len(step_evals), 4),
                    best_cost=best_eval.total_cost,
                    best_latency_ms=best_eval.simulation.average_end_to_end_latency_ms,
                    best_resilience_score=best_eval.scores.resilience_score,
                    evaluated_candidates=eval_counter["count"],
                )
            )
            if progress_cb:
                progress_cb(step, checkpoints, history)

            # Stop only when local neighborhood produces no further improvement
            if not improved:
                break

        return best_eval, history

    @classmethod
    def run_benchmark_comparison(
        cls,
        initial_topo: InMemoryTopology,
        req: BenchmarkComparisonRequest,
        progress_cb: Optional[Callable[[int, int, str], None]] = None,
        cancel_check: Optional[Callable[[], bool]] = None,
    ) -> BenchmarkComparisonReport:
        """Compare Random Search, Greedy Optimization, and Genetic Algorithm on equal budgets."""
        # Choose balanced pop_size & generations matching evaluation_budget
        gens = max(4, min(20, int(math.sqrt(req.evaluation_budget))))
        pop_size = max(6, req.evaluation_budget // gens)

        methods_order = [
            OptimizationMethod.RANDOM_SEARCH,
            OptimizationMethod.GREEDY,
            OptimizationMethod.GENETIC_ALGORITHM,
        ]
        summaries: List[MethodBenchmarkSummary] = []
        eligible: Dict[str, Tuple[float, float]] = {}
        initial_score = 0.0
        total_trials = len(methods_order) * req.repeats
        completed_trials = 0

        for method in methods_order:
            trial_scores: List[float] = []
            feasible_scores: List[float] = []
            trial_runtimes: List[float] = []
            trial_evals: List[int] = []
            feasible_runs = 0
            best_trial_outcome: Optional[EvaluationOutcome] = None

            for r in range(req.repeats):
                if cancel_check and cancel_check():
                    raise OptimizationCancelledError(
                        f"Benchmark comparison cancelled before {method.value} trial {r + 1}."
                    )
                opt_req = OptimizationRequest(
                    topology_id=req.topology_id,
                    method=method,
                    population_size=pop_size,
                    generations=gens,
                    random_seed=(req.base_seed + r * 101) % (2**31),
                    failure_scenarios=req.failure_scenarios,
                    max_failure_scenarios=req.max_failure_scenarios,
                    routing_strategy=req.routing_strategy,
                    weights=req.weights,
                    constraints=req.constraints,
                )
                out = cls.run_optimization(
                    initial_topo,
                    opt_req,
                    cancel_check=cancel_check,
                    max_evaluations=req.evaluation_budget,
                )
                initial_score = out["initial_eval"].scores.weighted_fitness
                best_ev: EvaluationOutcome = out["best_eval"]
                trial_scores.append(best_ev.scores.weighted_fitness)
                trial_runtimes.append(out["runtime_seconds"])
                trial_evals.append(out["evaluated_candidates"])
                if best_ev.scores.feasible:
                    feasible_runs += 1
                    feasible_scores.append(best_ev.scores.weighted_fitness)
                if best_trial_outcome is None or cls._rank_key(best_ev) > cls._rank_key(best_trial_outcome):
                    best_trial_outcome = best_ev
                completed_trials += 1
                if progress_cb:
                    progress_cb(
                        completed_trials,
                        total_trials,
                        f"Completed {method.value} run {r + 1}/{req.repeats}",
                    )

            assert best_trial_outcome is not None
            if feasible_scores:
                eligible[method.value] = (statistics.median(feasible_scores), max(feasible_scores))
            summaries.append(
                MethodBenchmarkSummary(
                    method=method.value,
                    runs=req.repeats,
                    best_score=round(max(trial_scores), 4),
                    median_score=round(statistics.median(trial_scores), 4),
                    mean_score=round(sum(trial_scores) / len(trial_scores), 4),
                    runtime_seconds=round(sum(trial_runtimes) / len(trial_runtimes), 3),
                    evaluations_per_run=round(sum(trial_evals) / len(trial_evals)),
                    feasible_runs=feasible_runs,
                    constraint_violations=best_trial_outcome.scores.constraint_violations,
                    normal_delivery_ratio=best_trial_outcome.simulation.delivery_ratio,
                    normal_avg_latency_ms=best_trial_outcome.simulation.average_end_to_end_latency_ms,
                    worst_case_delivery_ratio=best_trial_outcome.worst_case_delivery_ratio,
                    final_cost=best_trial_outcome.total_cost,
                    trial_evaluations=trial_evals,
                    trial_scores=[round(s, 4) for s in trial_scores],
                )
            )

        winner = max(eligible, key=eligible.__getitem__) if eligible else "NO_FEASIBLE_METHOD_FOUND"

        return BenchmarkComparisonReport(
            topology_id=initial_topo.topology_id,
            topology_name=initial_topo.name,
            evaluation_budget=req.evaluation_budget,
            repeats=req.repeats,
            initial_score=round(initial_score, 4),
            winner_method=winner,
            methods=summaries,
            notes=(
                f"All methods evaluated under identical constraints, failure scenarios, and {req.evaluation_budget} "
                f"fitness calls maximum per run across {req.repeats} seed(s). Summary scores include all trials. Ranking uses feasible median then best feasible score."
            ),
        )
