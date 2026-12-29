import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { CopilotPage } from '../pages/CopilotPage';
import type { Topology } from '../types/network';

const mockTopology: Topology = {
  id: 'topo-1',
  name: 'Test Campus Network',
  description: 'Unit test topology',
  is_directed: false,
  is_synthetic: true,
  metadata_json: {},
  created_at: new Date().toISOString(),
  updated_at: new Date().toISOString(),
  nodes: [
    {
      node_id: 'R1',
      name: 'Router 1',
      device_type: 'Router',
      processing_capacity_mbps: 10000,
      status: 'active',
      location: '',
      cost: 1000,
      x: 0,
      y: 0,
      metadata_json: {},
    },
    {
      node_id: 'S1',
      name: 'Switch 1',
      device_type: 'Switch',
      processing_capacity_mbps: 10000,
      status: 'active',
      location: '',
      cost: 500,
      x: 200,
      y: 0,
      metadata_json: {},
    },
  ],
  links: [
    {
      link_id: 'L1',
      source: 'R1',
      target: 'S1',
      bandwidth_mbps: 1000,
      latency_ms: 2,
      cost: 300,
      reliability: 0.999,
      status: 'active',
    },
  ],
  demands: [],
  failure_scenarios: [],
};

describe('AI Optimization Copilot Page', () => {
  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  it('separates the history toggle from an explicit method lock', async () => {
    const requests: Record<string, unknown>[] = [];
    vi.stubGlobal('fetch', vi.fn(async (_url: string, init?: RequestInit) => {
      if (init?.method === 'POST') {
        requests.push(JSON.parse(String(init.body)));
        return new Response(JSON.stringify({ detail: 'Stopped after configuration' }), { status: 400 });
      }
      return new Response('[]', { status: 200 });
    }));
    render(<CopilotPage topology={mockTopology} />);
    const history = screen.getByLabelText('Use local experiment history');
    expect(history).toBeChecked();
    fireEvent.change(screen.getByLabelText('Search method'), { target: { value: 'greedy' } });
    expect(history).toBeDisabled();
    fireEvent.click(screen.getByRole('button', { name: 'Run AI Optimization' }));
    await screen.findByText('Stopped after configuration');
    expect(requests[0]).toMatchObject({ use_history: false, auto_select_strategy: false, preferred_method: 'greedy' });
    fireEvent.change(screen.getByLabelText('Search method'), { target: { value: 'auto' } });
    expect(history).toBeEnabled();
    fireEvent.click(history);
    fireEvent.click(screen.getByRole('button', { name: 'Run AI Optimization' }));
    await screen.findByText('Stopped after configuration');
    expect(requests[1]).toMatchObject({ use_history: false, auto_select_strategy: true });
    expect(requests[1].constraints).toEqual(requests[0].constraints);
  });

  it('renders single-command agent controls, presets, and history', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (url: string) => {
        if (url.includes('/agent/presets')) {
          return new Response(
            JSON.stringify([
              {
                id: 'balanced',
                label: 'Balanced Optimization',
                description: 'Balanced preset',
                weights: {
                  performance: 0.25,
                  resilience: 0.25,
                  reliability: 0.2,
                  bandwidth_efficiency: 0.15,
                  cost_efficiency: 0.15,
                },
                default_budget_multiplier: 1.6,
                default_min_delivery_ratio: 0.95,
              },
            ]),
            { status: 200, headers: { 'Content-Type': 'application/json' } }
          );
        }
        if (url.includes('/agent/runs')) {
          return new Response(JSON.stringify([]), {
            status: 200,
            headers: { 'Content-Type': 'application/json' },
          });
        }
        return new Response(JSON.stringify({}), { status: 200 });
      })
    );

    render(<CopilotPage topology={mockTopology} />);
    await waitFor(() => {
      expect(screen.getByText('AI Optimization Copilot')).toBeInTheDocument();
      expect(screen.getByRole('button', { name: /Run AI Optimization/i })).toBeInTheDocument();
      expect(screen.getByText(/No agent runs recorded yet/i)).toBeInTheDocument();
    });
  });
});
