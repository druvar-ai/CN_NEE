import { Suspense, lazy, useCallback, useEffect, useState } from 'react';
import { Sidebar } from './components/Sidebar';

const OverviewPage = lazy(() =>
  import('./pages/OverviewPage').then((m) => ({ default: m.OverviewPage }))
);
const CopilotPage = lazy(() =>
  import('./pages/CopilotPage').then((m) => ({ default: m.CopilotPage }))
);
const DesignerPage = lazy(() =>
  import('./pages/DesignerPage').then((m) => ({ default: m.DesignerPage }))
);
const AnalysisPage = lazy(() =>
  import('./pages/AnalysisPage').then((m) => ({ default: m.AnalysisPage }))
);
const SimulationPage = lazy(() =>
  import('./pages/SimulationPage').then((m) => ({ default: m.SimulationPage }))
);
const FailureLabPage = lazy(() =>
  import('./pages/FailureLabPage').then((m) => ({ default: m.FailureLabPage }))
);
const EvolutionPage = lazy(() =>
  import('./pages/EvolutionPage').then((m) => ({ default: m.EvolutionPage }))
);
const ComparisonPage = lazy(() =>
  import('./pages/ComparisonPage').then((m) => ({ default: m.ComparisonPage }))
);
const HistoryPage = lazy(() =>
  import('./pages/HistoryPage').then((m) => ({ default: m.HistoryPage }))
);
const SettingsPage = lazy(() =>
  import('./pages/SettingsPage').then((m) => ({ default: m.SettingsPage }))
);
import { api } from './services/api';
import type {
  Experiment,
  HealthStatus,
  NavPage,
  NetworkAnalysisReport,
  OptimizationJob,
  SimulationResult,
  Topology,
  TopologySummary,
} from './types/network';

export function App() {
  const [activePage, setActivePage] = useState<NavPage>('overview');
  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [backendHealthy, setBackendHealthy] = useState<boolean | null>(null);

  const [topologies, setTopologies] = useState<TopologySummary[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [topology, setTopology] = useState<Topology | null>(null);

  const [analysis, setAnalysis] = useState<NetworkAnalysisReport | null>(null);
  const [analysisLoading, setAnalysisLoading] = useState(false);
  const [simulation, setSimulation] = useState<SimulationResult | null>(null);
  const [latestJob, setLatestJob] = useState<OptimizationJob | null>(null);
  const [experiments, setExperiments] = useState<Experiment[]>([]);

  const loadTopologyDetails = useCallback(async (id: string) => {
    const topo = await api.getTopology(id);
    setTopology(topo);
    setAnalysisLoading(true);
    try {
      const [rep, sim] = await Promise.all([
        api.analyzeTopology(id),
        api.runSimulation(id, { routing_strategy: 'capacity_aware', random_seed: 42 }),
      ]);
      setAnalysis(rep);
      setSimulation(sim);
    } finally {
      setAnalysisLoading(false);
    }
  }, []);

  const refreshExperiments = useCallback(async () => {
    try {
      const list = await api.listExperiments();
      setExperiments(list);
    } catch {
      // ignore if backend offline
    }
  }, []);

  const refreshAll = useCallback(
    async (preferId?: string) => {
      try {
        const h = await api.getHealth();
        setHealth(h);
        setBackendHealthy(true);
      } catch {
        setBackendHealthy(false);
        return;
      }

      const [list, exps, jobs] = await Promise.all([
        api.listTopologies(),
        api.listExperiments(),
        api.listOptimizationJobs(),
      ]);
      setTopologies(list);
      setExperiments(exps);

      const targetId = preferId || selectedId || list[0]?.id || null;
      if (targetId) {
        setSelectedId(targetId);
        await loadTopologyDetails(targetId);
        const matchingJob = jobs.find((j) => j.topology_id === targetId) || null;
        setLatestJob(matchingJob);
      } else {
        setTopology(null);
      }
    },
    [selectedId, loadTopologyDetails]
  );

  useEffect(() => {
    refreshAll();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleSelectTopology = async (id: string) => {
    setSelectedId(id);
    await loadTopologyDetails(id);
    try {
      const jobs = await api.listOptimizationJobs();
      setLatestJob(jobs.find((j) => j.topology_id === id) || null);
    } catch {
      setLatestJob(null);
    }
  };

  const handleRefreshSelectedTopology = async (newId?: string) => {
    const list = await api.listTopologies();
    setTopologies(list);
    const id = newId || selectedId || list[0]?.id;
    if (id) {
      setSelectedId(id);
      await loadTopologyDetails(id);
    }
  };

  return (
    <div className="flex h-screen overflow-hidden bg-navy-950 text-slate-100">
      <Sidebar
        activePage={activePage}
        onNavigate={setActivePage}
        topologies={topologies}
        selectedTopologyId={selectedId}
        onSelectTopology={handleSelectTopology}
        backendHealthy={backendHealthy}
      />

      <main className="flex-1 overflow-y-auto bg-gradient-to-br from-navy-950 via-navy-900 to-navy-950 p-6">
        <div className="mx-auto max-w-7xl">
          <Suspense
            fallback={
              <div className="rounded-xl border border-navy-700/80 bg-navy-850 p-6 text-xs text-slate-400">
                Loading view...
              </div>
            }
          >
            {activePage === 'overview' && (
              <OverviewPage
                topology={topology}
                topologies={topologies}
                analysis={analysis}
                simulation={simulation}
                latestJob={latestJob}
                onSelectTopology={handleSelectTopology}
                onNavigate={setActivePage}
              />
            )}
            {activePage === 'copilot' && <CopilotPage topology={topology} />}
            {activePage === 'designer' && (
              <DesignerPage
                topology={topology}
                onRefreshTopology={handleRefreshSelectedTopology}
              />
            )}
            {activePage === 'analysis' && (
              <AnalysisPage
                topology={topology}
                analysis={analysis}
                loading={analysisLoading}
                onRunAnalysis={async () => {
                  if (selectedId) {
                    setAnalysisLoading(true);
                    try {
                      setAnalysis(await api.analyzeTopology(selectedId));
                    } finally {
                      setAnalysisLoading(false);
                    }
                  }
                }}
              />
            )}
            {activePage === 'simulation' && (
              <SimulationPage
                topology={topology}
                simulation={simulation}
                onSimulationComplete={setSimulation}
                onRefreshTopology={() => handleRefreshSelectedTopology()}
              />
            )}
            {activePage === 'failures' && <FailureLabPage topology={topology} />}
            {activePage === 'evolution' && (
              <EvolutionPage
                topology={topology}
                activeJob={latestJob}
                onJobUpdated={setLatestJob}
                onRefreshExperiments={refreshExperiments}
              />
            )}
            {activePage === 'comparison' && (
              <ComparisonPage key={topology?.id} topology={topology} latestJob={latestJob} />
            )}
            {activePage === 'history' && (
              <HistoryPage
                experiments={experiments}
                onRefreshExperiments={refreshExperiments}
              />
            )}
            {activePage === 'settings' && (
              <SettingsPage health={health} onRefreshAll={() => refreshAll()} />
            )}
          </Suspense>
        </div>
      </main>
    </div>
  );
}

export default App;
