import React, { useState, useEffect, useCallback } from 'react';
import { GraphView } from './components/GraphView';
import type { GraphNode, GraphEdge } from './components/GraphView';
import { TimelineView } from './components/TimelineView';
import type { TimelineEvent } from './components/TimelineView';
import { ExplainableAnswer } from './components/ExplainableAnswer';
import { 
  Sparkles, 
  Terminal, 
  Play, 
  HelpCircle, 
  RefreshCw, 
  Database, 
  TrendingUp,
  Trash2
} from 'lucide-react';

const API_BASE = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000';

function App() {
  // Global States
  const [nodes, setNodes] = useState<GraphNode[]>([]);
  const [edges, setEdges] = useState<GraphEdge[]>([]);
  const [timelineEvents, setTimelineEvents] = useState<TimelineEvent[]>([]);
  const [telemetry, setTelemetry] = useState<{
    node_count: number;
    edge_count: number;
    recall: number;
    precision: number;
    latency_ms: number;
  } | null>(null);

  // loading states
  const [loadingTimeline, setLoadingTimeline] = useState(false);
  const [ingesting, setIngesting] = useState(false);
  const [workspacePath, setWorkspacePath] = useState('');
  const [clearing, setClearing] = useState(false);

  // query states
  const [query, setQuery] = useState('');
  const [streamEnabled, setStreamEnabled] = useState(true);
  const [queryLoading, setQueryLoading] = useState(false);
  const [queryResponse, setQueryResponse] = useState<any | null>(null);
  const [streamProgress, setStreamProgress] = useState<any[]>([]);

  // counterfactual simulation states
  const [cfTarget, setCfTarget] = useState('');
  const [cfAction, setCfAction] = useState('remove');
  const [cfReplacement, setCfReplacement] = useState('');
  const [cfLoading, setCfLoading] = useState(false);
  const [cfResponse, setCfResponse] = useState<any | null>(null);

  // Graph highlights
  const [highlightedNodes, setHighlightedNodes] = useState<string[]>([]);
  const [highlightedEdges, setHighlightedEdges] = useState<Array<{ source_id: string; target_id: string }>>([]);

  // 1. Fetch data from backend API
  const fetchGraph = useCallback(async () => {
    try {
      const res = await fetch(`${API_BASE}/api/graph`);
      if (!res.ok) throw new Error('Graph fetch failed');
      const data = await res.json();
      setNodes(data.nodes || []);
      setEdges(data.edges || []);
    } catch (err) {
      console.error('Error fetching graph:', err);
    }
  }, []);

  const fetchTimeline = useCallback(async () => {
    setLoadingTimeline(true);
    try {
      const res = await fetch(`${API_BASE}/api/timeline?limit=100`);
      if (!res.ok) throw new Error('Timeline fetch failed');
      const data = await res.json();
      setTimelineEvents(data || []);
    } catch (err) {
      console.error('Error fetching timeline:', err);
    } finally {
      setLoadingTimeline(false);
    }
  }, []);

  const fetchTelemetry = useCallback(async () => {
    try {
      const res = await fetch(`${API_BASE}/api/evaluation`);
      if (!res.ok) throw new Error('Telemetry fetch failed');
      const data = await res.json();
      setTelemetry(data);
    } catch (err) {
      console.error('Error fetching telemetry:', err);
    }
  }, []);

  // Initial load
  useEffect(() => {
    fetchGraph();
    fetchTimeline();
    fetchTelemetry();
  }, [fetchGraph, fetchTimeline, fetchTelemetry]);

  // Ingestion trigger handler
  const handleIngest = async () => {
    setIngesting(true);
    try {
      const res = await fetch(`${API_BASE}/api/ingest`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ path: workspacePath.trim() || null })
      });
      if (!res.ok) throw new Error('Ingestion trigger failed');
      await res.json();
      
      // Poll database telemetry every 2 seconds for a total of 25 iterations (50 seconds)
      // to update the graph progressively as nodes are inserted in the background.
      let count = 0;
      const interval = setInterval(async () => {
        await fetchGraph();
        await fetchTimeline();
        await fetchTelemetry();
        count++;
        if (count >= 25) {
          clearInterval(interval);
          setIngesting(false);
        }
      }, 2000);
    } catch (err) {
      console.error('Error during ingestion:', err);
      setIngesting(false);
    }
  };

  // Clear database handler
  const handleClearGraph = async () => {
    if (!window.confirm("Are you sure you want to clear all graph nodes, edges, and embeddings? This cannot be undone.")) return;
    setClearing(true);
    try {
      const res = await fetch(`${API_BASE}/api/graph/clear`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' }
      });
      if (!res.ok) throw new Error('Graph clear failed');
      await res.json();
      
      fetchGraph();
      fetchTimeline();
      fetchTelemetry();
    } catch (err) {
      console.error('Error clearing graph:', err);
    } finally {
      setClearing(false);
    }
  };

  // Submit reasoning query handler
  const handleQuerySubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!query.trim()) return;

    setQueryLoading(true);
    setQueryResponse(null);
    setCfResponse(null);
    setStreamProgress([]);
    setHighlightedNodes([]);
    setHighlightedEdges([]);

    try {
      if (streamEnabled) {
        // Run as NDJSON stream
        const response = await fetch(`${API_BASE}/api/query`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ query, stream: true }),
        });

        if (!response.body) throw new Error('Readable stream not supported');
        const reader = response.body.getReader();
        const decoder = new TextDecoder();
        let buffer = '';

        while (true) {
          const { done, value } = await reader.read();
          if (done) break;

          buffer += decoder.decode(value, { stream: true });
          const lines = buffer.split('\n');
          
          // Process completed lines, keep remainder in buffer
          for (let i = 0; i < lines.length - 1; i++) {
            const line = lines[i].trim();
            if (!line) continue;

            try {
              const event = JSON.parse(line);
              
              if (event.status === 'completed') {
                setQueryResponse(event.response);
              } else if (event.status === 'error') {
                throw new Error(event.message || 'Stream processing failure');
              } else {
                setStreamProgress(prev => [...prev, event]);
              }
            } catch (err) {
              console.error('Error parsing line:', err);
            }
          }
          buffer = lines[lines.length - 1];
        }
      } else {
        // Run standard sync query
        const res = await fetch(`${API_BASE}/api/query`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ query, stream: false }),
        });
        if (!res.ok) throw new Error('Query execution failed');
        const data = await res.json();
        setQueryResponse(data);
      }
    } catch (err: any) {
      console.error('Query execution error:', err);
      setStreamProgress(prev => [...prev, { status: 'error', message: err.message || 'Unknown error occurred' }]);
    } finally {
      setQueryLoading(false);
    }
  };

  // Submit counterfactual handler
  const handleCounterfactualSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!cfTarget.trim()) return;

    setCfLoading(true);
    setQueryResponse(null);
    setCfResponse(null);
    setHighlightedNodes([]);
    setHighlightedEdges([]);

    try {
      const res = await fetch(`${API_BASE}/api/counterfactual`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          target: cfTarget,
          action: cfAction,
          replacement: cfReplacement || null
        })
      });

      if (!res.ok) throw new Error('Simulation failed');
      const data = await res.json();
      setCfResponse(data);

      // Pre-highlight impacted nodes in the graph view
      if (Array.isArray(data.impacted_entities)) {
        setHighlightedNodes(data.impacted_entities);
      }
    } catch (err) {
      console.error('Simulation error:', err);
    } finally {
      setCfLoading(false);
    }
  };

  // Interactive highlighting from ExplainableAnswer
  const handleHighlightPath = (nodeIds: string[]) => {
    setHighlightedNodes(nodeIds);

    // Form connection lines between consecutive highlight items to show path chains
    const pathEdges: Array<{ source_id: string; target_id: string }> = [];
    for (let i = 0; i < nodeIds.length - 1; i++) {
      pathEdges.push({ source_id: nodeIds[i], target_id: nodeIds[i+1] });
    }
    setHighlightedEdges(pathEdges);
  };

  // Focus node search
  const handleNodeSelect = (nodeId: string) => {
    // Fill query or counterfactual target with selected node ID
    setCfTarget(nodeId);
  };

  const handleNodeDoubleClick = async (nodeId: string) => {
    // Fetch neighbors and trigger highlight focus
    try {
      const res = await fetch(`${API_BASE}/api/graph/neighbors/${encodeURIComponent(nodeId)}`);
      if (res.ok) {
        const neighbors = await res.json();
        const neighborIds = neighbors.map((n: any) => n.id);
        setHighlightedNodes([nodeId, ...neighborIds]);
        
        // Build edge paths connecting center to neighbors
        const neighborEdges = neighborIds.map((id: string) => ({
          source_id: nodeId,
          target_id: id
        }));
        setHighlightedEdges(neighborEdges);
      }
    } catch (err) {
      console.error('Error fetching neighbors on double click:', err);
    }
  };

  return (
    <div className="dashboard-container">
      
      {/* 1. Header Navigation & Telemetry Stats */}
      <header className="header-bar glass-panel">
        <div className="brand-section">
          <h1 className="brand-logo">
            <Sparkles size={24} style={{ color: 'var(--accent-cyan)' }} />
            Engineering Intelligence Platform
          </h1>
          <span className="brand-tag">v0.1.0</span>
        </div>

        <div className="telemetry-section">
          {telemetry && (
            <>
              <div className="telemetry-item">
                <span className="telemetry-label">Precision Index</span>
                <span className="telemetry-value" style={{ color: 'var(--accent-green)' }}>
                  {(telemetry.precision * 100).toFixed(0)}%
                </span>
              </div>
              <div className="telemetry-item">
                <span className="telemetry-label">Context Recall</span>
                <span className="telemetry-value" style={{ color: 'var(--accent-cyan)' }}>
                  {(telemetry.recall * 100).toFixed(0)}%
                </span>
              </div>
              <div className="telemetry-item">
                <span className="telemetry-label">Knowledge Size</span>
                <span className="telemetry-value">
                  {telemetry.node_count} nodes / {telemetry.edge_count} edges
                </span>
              </div>
            </>
          )}

          <input 
            type="text"
            placeholder="Custom Workspace Path (optional)"
            className="workspace-path-input"
            value={workspacePath}
            onChange={(e) => setWorkspacePath(e.target.value)}
            style={{
              background: 'rgba(7, 9, 14, 0.6)',
              border: '1px solid var(--card-border)',
              color: 'var(--text-primary)',
              padding: '8px 14px',
              borderRadius: '8px',
              fontSize: '12px',
              width: '280px',
              outline: 'none',
              transition: 'border-color 0.2s',
            }}
          />

          <button 
            className="ingest-btn" 
            onClick={handleIngest} 
            disabled={ingesting}
          >
            <RefreshCw size={14} className={ingesting ? 'animate-spin' : ''} />
            {ingesting ? 'Syncing...' : 'Sync Workspace'}
          </button>

          <button 
            className="clear-btn" 
            onClick={handleClearGraph} 
            disabled={clearing || ingesting}
            style={{
              background: 'rgba(239, 68, 68, 0.1)',
              border: '1px solid var(--accent-red)',
              color: 'var(--accent-red)',
              padding: '8px 14px',
              borderRadius: '8px',
              fontSize: '13px',
              fontWeight: 600,
              cursor: 'pointer',
              display: 'flex',
              alignItems: 'center',
              gap: '6px',
              transition: 'all 0.2s ease',
            }}
          >
            <Trash2 size={14} />
            {clearing ? 'Clearing...' : 'Clear Graph'}
          </button>
        </div>
      </header>

      {/* 2. Left Column: Reasoning Panel & Counterfactuals */}
      <aside className="sidebar-panel">
        
        {/* Reasoning Query Box */}
        <div className="panel-card glass-panel" style={{ minHeight: '380px' }}>
          <div className="panel-header">
            <h3 className="panel-title">
              <Terminal size={16} style={{ color: 'var(--accent-cyan)' }} />
              Engineering Query Engine
            </h3>
            <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
              <span style={{ fontSize: '11px', color: 'var(--text-secondary)' }}>Stream Steps</span>
              <input
                type="checkbox"
                checked={streamEnabled}
                onChange={(e) => setStreamEnabled(e.target.checked)}
                style={{ cursor: 'pointer' }}
              />
            </div>
          </div>
          
          <div className="panel-body" style={{ display: 'flex', flexDirection: 'column' }}>
            <form onSubmit={handleQuerySubmit} className="input-group">
              <input
                type="text"
                placeholder="Ask e.g. Why are we using Redis here?"
                className="text-input"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                disabled={queryLoading}
              />
              <button 
                type="submit" 
                className="btn-primary"
                disabled={queryLoading}
              >
                <Play size={12} fill="currentColor" />
                Query
              </button>
            </form>

            <div style={{ flexGrow: 1, overflowY: 'auto' }}>
              {queryLoading && (
                <div style={{ display: 'flex', flexDirection: 'column', gap: '8px', marginBottom: '16px' }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '8px', fontSize: '13px', color: 'var(--accent-cyan)' }}>
                    <div className="pulsing-dot" />
                    <span>Executing reasoning steps...</span>
                  </div>
                  
                  {/* Streaming progress list */}
                  <div style={{ background: 'rgba(0,0,0,0.2)', borderRadius: '8px', padding: '10px', display: 'flex', flexDirection: 'column', gap: '4px' }}>
                    {streamProgress.map((evt, idx) => (
                      <div key={idx} style={{ fontSize: '11px', fontFamily: 'var(--font-mono)', color: 'var(--text-secondary)' }}>
                        &gt; {evt.status === 'planning' ? 'Planning search strategy...' : 
                              evt.status === 'executing' ? 'Generating execution nodes...' : 
                              evt.status === 'step_executed' ? `Executed step: ${evt.action}` : 
                              evt.status === 'reasoning' ? 'Synthesizing evidence context...' : 
                              evt.status === 'error' ? `Error: ${evt.message}` : JSON.stringify(evt)}
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* Explainable Answer result */}
              <ExplainableAnswer
                answerData={queryResponse}
                counterfactualData={cfResponse}
                onHighlightPath={handleHighlightPath}
              />
            </div>
          </div>
        </div>

        {/* Counterfactual Simulator Box */}
        <div className="panel-card glass-panel" style={{ minHeight: '260px' }}>
          <div className="panel-header">
            <h3 className="panel-title">
              <Database size={16} style={{ color: 'var(--accent-orange)' }} />
              Counterfactual impact Simulator
            </h3>
          </div>
          
          <div className="panel-body">
            <form onSubmit={handleCounterfactualSubmit} style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
              <div style={{ display: 'flex', gap: '10px' }}>
                <div style={{ flex: 1 }}>
                  <label style={{ display: 'block', fontSize: '11px', color: 'var(--text-muted)', marginBottom: '4px' }}>Target Component ID</label>
                  <input
                    type="text"
                    placeholder="e.g. AuthService"
                    className="text-input"
                    style={{ width: '100%' }}
                    value={cfTarget}
                    onChange={(e) => setCfTarget(e.target.value)}
                    required
                  />
                </div>
                <div>
                  <label style={{ display: 'block', fontSize: '11px', color: 'var(--text-muted)', marginBottom: '4px' }}>Action</label>
                  <select
                    className="text-input"
                    style={{ minWidth: '100px', background: 'rgba(0,0,0,0.5)', height: '40px' }}
                    value={cfAction}
                    onChange={(e) => setCfAction(e.target.value)}
                  >
                    <option value="remove">Remove</option>
                    <option value="replace">Replace</option>
                    <option value="refactor">Refactor</option>
                  </select>
                </div>
              </div>

              {cfAction === 'replace' && (
                <div>
                  <label style={{ display: 'block', fontSize: '11px', color: 'var(--text-muted)', marginBottom: '4px' }}>Replacement Component ID</label>
                  <input
                    type="text"
                    placeholder="e.g. JWTAuthService"
                    className="text-input"
                    style={{ width: '100%' }}
                    value={cfReplacement}
                    onChange={(e) => setCfReplacement(e.target.value)}
                    required
                  />
                </div>
              )}

              <button
                type="submit"
                className="btn-primary"
                style={{ width: '100%', justifyContent: 'center', background: 'linear-gradient(135deg, var(--accent-orange), var(--accent-red))' }}
                disabled={cfLoading}
              >
                <TrendingUp size={14} />
                {cfLoading ? 'Simulating Blast Radius...' : 'Run Impact Simulation'}
              </button>
            </form>

            <div style={{ fontSize: '11px', color: 'var(--text-muted)', marginTop: '8px', display: 'flex', alignItems: 'center', gap: '6px' }}>
              <HelpCircle size={12} />
              <span>Double-click any node in the graph to auto-select as target</span>
            </div>
          </div>
        </div>

      </aside>

      {/* 3. Right Column: Graph Visualizer (top) & Timeline (bottom) */}
      <main className="main-panel">
        
        {/* SVG Force-directed Link Graph component */}
        <GraphView
          nodes={nodes}
          edges={edges}
          highlightedNodes={highlightedNodes}
          highlightedEdges={highlightedEdges}
          onNodeSelect={handleNodeSelect}
          onNodeDoubleClick={handleNodeDoubleClick}
        />

        {/* Timeline Events component */}
        <TimelineView
          events={timelineEvents}
          loading={loadingTimeline}
        />

      </main>

    </div>
  );
}

export default App;
