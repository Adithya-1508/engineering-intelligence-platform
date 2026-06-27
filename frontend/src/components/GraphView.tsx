import React, { useState, useEffect, useRef, useMemo } from 'react';
import { Share2, ZoomIn, ZoomOut, RotateCcw, AlertTriangle } from 'lucide-react';

export interface GraphNode {
  id: string;
  type: string;
  properties?: Record<string, any>;
}

export interface GraphEdge {
  source_id: string;
  target_id: string;
  type: string;
  confidence?: number;
}

interface PhysicsNode {
  id: string;
  type: string;
  label: string;
  x: number;
  y: number;
  vx: number;
  vy: number;
  properties?: Record<string, any>;
}

interface GraphViewProps {
  nodes: GraphNode[];
  edges: GraphEdge[];
  highlightedNodes?: string[]; // IDs of nodes to highlight
  highlightedEdges?: Array<{ source_id: string; target_id: string }>; // Edge connections to highlight
  onNodeSelect?: (nodeId: string) => void;
  onNodeDoubleClick?: (nodeId: string) => void;
}

export const GraphView: React.FC<GraphViewProps> = ({
  nodes,
  edges,
  highlightedNodes = [],
  highlightedEdges = [],
  onNodeSelect,
  onNodeDoubleClick,
}) => {
  const svgRef = useRef<SVGSVGElement>(null);
  const containerRef = useRef<HTMLDivElement>(null);

  // Viewport transform: Zoom & Pan
  const [transform, setTransform] = useState({ x: 0, y: 0, zoom: 1 });
  const [isPanning, setIsPanning] = useState(false);
  const [panStart, setPanStart] = useState({ x: 0, y: 0 });
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);

  // Physics simulation state stored in ref to prevent React re-render loops
  const simulationRef = useRef<{
    physicsNodes: PhysicsNode[];
    physicsEdges: GraphEdge[];
    draggedNodeId: string | null;
  }>({
    physicsNodes: [],
    physicsEdges: [],
    draggedNodeId: null,
  });

  // Track coordinates locally in React state to trigger SVG redraw
  const [nodePositions, setNodePositions] = useState<Record<string, { x: number; y: number }>>({});

  // Color mapping by Node Type
  const nodeColors: Record<string, string> = {
    repository: '#3b82f6', // blue
    file: '#9ca3af',       // gray
    commit: '#f59e0b',     // orange
    developer: '#bd00ff',  // purple
    issue: '#ef4444',      // red
    pull_request: '#f43f5e', // rose
    class_def: '#06b6d4',  // cyan
    function_def: '#00f2fe', // neon cyan
    document: '#10b981',   // green
    memory_node: '#84cc16', // lime
    timeline_event: '#ec4899', // pink
  };

  const getLabel = (node: GraphNode): string => {
    if (!node.properties) return node.id;
    const props = node.properties;
    return props.name || props.username || props.title || props.path || node.id;
  };

  // Sync incoming nodes/edges with simulationRef
  useEffect(() => {
    const width = containerRef.current?.clientWidth || 800;
    const height = containerRef.current?.clientHeight || 500;
    const currentNodes = simulationRef.current.physicsNodes;
    const nodeMap = new Map(currentNodes.map(n => [n.id, n]));

    const newPhysicsNodes: PhysicsNode[] = nodes.map((node, idx) => {
      const existing = nodeMap.get(node.id);
      if (existing) {
        return {
          ...existing,
          type: node.type,
          label: getLabel(node),
          properties: node.properties
        };
      }
      
      // Radial layout for initial positions to avoid overlaps
      const angle = (idx / (nodes.length || 1)) * 2 * Math.PI;
      const radius = Math.min(width, height) * 0.3 * Math.sqrt(Math.random() + 0.5);
      
      return {
        id: node.id,
        type: node.type,
        label: getLabel(node),
        x: (width / 2) + Math.cos(angle) * radius,
        y: (height / 2) + Math.sin(angle) * radius,
        vx: 0,
        vy: 0,
        properties: node.properties,
      };
    });

    simulationRef.current = {
      physicsNodes: newPhysicsNodes,
      physicsEdges: [...edges],
      draggedNodeId: simulationRef.current.draggedNodeId,
    };
  }, [nodes, edges]);

  // Run the force-directed layout simulation loop
  useEffect(() => {
    let animationFrameId: number;
    let ticks = 0;

    const tick = () => {
      const { physicsNodes, physicsEdges, draggedNodeId } = simulationRef.current;
      if (physicsNodes.length === 0) {
        animationFrameId = requestAnimationFrame(tick);
        return;
      }

      const width = containerRef.current?.clientWidth || 800;
      const height = containerRef.current?.clientHeight || 500;
      const centerX = width / 2;
      const centerY = height / 2;

      // Parameters
      const repelStrength = 180;
      const springStrength = 0.04;
      const linkDistance = 90;
      const gravity = 0.008;
      const damping = 0.85;

      // 1. Repel nodes from each other
      for (let i = 0; i < physicsNodes.length; i++) {
        const nodeA = physicsNodes[i];
        for (let j = i + 1; j < physicsNodes.length; j++) {
          const nodeB = physicsNodes[j];
          const dx = nodeB.x - nodeA.x;
          const dy = nodeB.y - nodeA.y;
          const distSq = dx * dx + dy * dy || 1;
          const dist = Math.sqrt(distSq);
          
          if (dist < 350) {
            const force = repelStrength / (distSq + 10);
            const fx = force * (dx / dist);
            const fy = force * (dy / dist);

            if (nodeA.id !== draggedNodeId) {
              nodeA.vx -= fx;
              nodeA.vy -= fy;
            }
            if (nodeB.id !== draggedNodeId) {
              nodeB.vx += fx;
              nodeB.vy += fy;
            }
          }
        }
      }

      // 2. Attract connected nodes along links
      const nodeLookup = new Map(physicsNodes.map(n => [n.id, n]));
      for (const edge of physicsEdges) {
        const source = nodeLookup.get(edge.source_id);
        const target = nodeLookup.get(edge.target_id);
        
        if (source && target) {
          const dx = target.x - source.x;
          const dy = target.y - source.y;
          const dist = Math.sqrt(dx * dx + dy * dy) || 1;
          const force = (dist - linkDistance) * springStrength;
          const fx = force * (dx / dist);
          const fy = force * (dy / dist);

          if (source.id !== draggedNodeId) {
            source.vx += fx;
            source.vy += fy;
          }
          if (target.id !== draggedNodeId) {
            target.vx -= fx;
            target.vy -= fy;
          }
        }
      }

      // 3. Gravity pulling toward center, update positions
      const positions: Record<string, { x: number; y: number }> = {};
      for (const node of physicsNodes) {
        if (node.id !== draggedNodeId) {
          const dx = centerX - node.x;
          const dy = centerY - node.y;
          node.vx += dx * gravity;
          node.vy += dy * gravity;

          node.x += node.vx;
          node.y += node.vy;
          node.vx *= damping;
          node.vy *= damping;
        }
        
        positions[node.id] = { x: node.x, y: node.y };
      }

      setNodePositions(positions);
      ticks++;

      // Continue running the loop to support interaction & inertia
      animationFrameId = requestAnimationFrame(tick);
    };

    animationFrameId = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(animationFrameId);
  }, []);

  // Zooming helper
  const handleZoom = (factor: number) => {
    setTransform(prev => ({
      ...prev,
      zoom: Math.max(0.15, Math.min(4, prev.zoom * factor)),
    }));
  };

  const handleReset = () => {
    setTransform({ x: 0, y: 0, zoom: 1 });
    setSelectedNodeId(null);
  };

  // Dragging support for panning the canvas
  const handleMouseDown = (e: React.MouseEvent<SVGSVGElement>) => {
    // If we click on the SVG background (or not on a node)
    const target = e.target as SVGElement;
    if (target.tagName === 'svg' || target.id === 'background') {
      setIsPanning(true);
      setPanStart({ x: e.clientX - transform.x, y: e.clientY - transform.y });
    }
  };

  const handleMouseMove = (e: React.MouseEvent<SVGSVGElement>) => {
    const { draggedNodeId, physicsNodes } = simulationRef.current;
    
    if (isPanning) {
      setTransform(prev => ({
        ...prev,
        x: e.clientX - panStart.x,
        y: e.clientY - panStart.y,
      }));
    } else if (draggedNodeId) {
      // Find node and update its position relative to SVG transform
      const rect = svgRef.current?.getBoundingClientRect();
      if (rect) {
        // Translate client coords back to SVG coordinate space
        const mouseXInSvg = (e.clientX - rect.left - transform.x) / transform.zoom;
        const mouseYInSvg = (e.clientY - rect.top - transform.y) / transform.zoom;
        
        const node = physicsNodes.find(n => n.id === draggedNodeId);
        if (node) {
          node.x = mouseXInSvg;
          node.y = mouseYInSvg;
          node.vx = 0;
          node.vy = 0;
          
          // Force state update to refresh coordinates instantly
          setNodePositions(prev => ({
            ...prev,
            [node.id]: { x: mouseXInSvg, y: mouseYInSvg }
          }));
        }
      }
    }
  };

  const handleMouseUp = () => {
    setIsPanning(false);
    simulationRef.current.draggedNodeId = null;
  };

  // Node Drag Handlers
  const handleNodeMouseDown = (e: React.MouseEvent, nodeId: string) => {
    e.stopPropagation();
    simulationRef.current.draggedNodeId = nodeId;
    setSelectedNodeId(nodeId);
    if (onNodeSelect) {
      onNodeSelect(nodeId);
    }
  };

  // Highlighting structures
  const highlightNodeSet = useMemo(() => new Set(highlightedNodes), [highlightedNodes]);
  const highlightEdgeSet = useMemo(() => {
    const set = new Set<string>();
    highlightedEdges.forEach(edge => {
      set.add(`${edge.source_id}->${edge.target_id}`);
      set.add(`${edge.target_id}->${edge.source_id}`); // Undirected lookup safety
    });
    return set;
  }, [highlightedEdges]);

  // Selected node details to display overlay
  const selectedNode = useMemo(() => {
    if (!selectedNodeId) return null;
    return nodes.find(n => n.id === selectedNodeId) || null;
  }, [selectedNodeId, nodes]);

  return (
    <div className="panel-card glass-panel" ref={containerRef} style={{ position: 'relative' }}>
      <div className="panel-header">
        <h3 className="panel-title">
          <Share2 size={16} className="text-cyan-400" style={{ color: 'var(--accent-cyan)' }} />
          Knowledge Graph Explorer
        </h3>
        <div style={{ display: 'flex', gap: '6px' }}>
          <button className="btn-secondary" style={{ padding: '6px' }} onClick={() => handleZoom(1.2)} title="Zoom In">
            <ZoomIn size={14} />
          </button>
          <button className="btn-secondary" style={{ padding: '6px' }} onClick={() => handleZoom(0.85)} title="Zoom Out">
            <ZoomOut size={14} />
          </button>
          <button className="btn-secondary" style={{ padding: '6px' }} onClick={handleReset} title="Recenter">
            <RotateCcw size={14} />
          </button>
        </div>
      </div>
      
      <div style={{ flexGrow: 1, position: 'relative', overflow: 'hidden', background: 'rgba(0,0,0,0.15)' }}>
        {nodes.length === 0 ? (
          <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', height: '100%', color: 'var(--text-muted)', gap: '8px' }}>
            <AlertTriangle size={32} />
            <span>No nodes indexed in repository</span>
          </div>
        ) : (
          <svg
            ref={svgRef}
            width="100%"
            height="100%"
            style={{ cursor: isPanning ? 'grabbing' : 'grab' }}
            onMouseDown={handleMouseDown}
            onMouseMove={handleMouseMove}
            onMouseUp={handleMouseUp}
            onMouseLeave={handleMouseUp}
          >
            {/* Background click catcher */}
            <rect id="background" width="100%" height="100%" fill="transparent" />

            {/* Transform Group */}
            <g transform={`translate(${transform.x}, ${transform.y}) scale(${transform.zoom})`}>
              
              {/* Edges/Links */}
              {edges.map((edge, idx) => {
                const posS = nodePositions[edge.source_id];
                const posT = nodePositions[edge.target_id];
                if (!posS || !posT) return null;

                const isHighlighted = highlightEdgeSet.has(`${edge.source_id}->${edge.target_id}`);

                return (
                  <g key={`edge-${idx}`}>
                    <line
                      x1={posS.x}
                      y1={posS.y}
                      x2={posT.x}
                      y2={posT.y}
                      stroke={isHighlighted ? 'var(--accent-cyan)' : 'var(--card-border)'}
                      strokeWidth={isHighlighted ? 3 : 1}
                      strokeOpacity={isHighlighted ? 0.9 : 0.25}
                      className={isHighlighted ? 'graph-link-highlight' : 'graph-link'}
                      strokeDasharray={isHighlighted ? '5,5' : undefined}
                    />
                  </g>
                );
              })}

              {/* Nodes */}
              {simulationRef.current.physicsNodes.map(node => {
                const pos = nodePositions[node.id];
                if (!pos) return null;

                const color = nodeColors[node.type] || '#fff';
                const isSelected = selectedNodeId === node.id;
                const isHighlighted = highlightNodeSet.has(node.id);
                
                let radius = 10;
                if (node.type === 'repository') radius = 16;
                else if (node.type === 'file' || node.type === 'developer') radius = 12;
                else if (node.type === 'class_def' || node.type === 'function_def') radius = 9;

                return (
                  <g
                    key={node.id}
                    transform={`translate(${pos.x}, ${pos.y})`}
                    style={{ cursor: 'pointer' }}
                    onMouseDown={(e) => handleNodeMouseDown(e, node.id)}
                    onDoubleClick={() => onNodeDoubleClick && onNodeDoubleClick(node.id)}
                  >
                    {/* Shadow / Pulse ring under node */}
                    {(isHighlighted || isSelected) && (
                      <circle
                        r={radius + 6}
                        fill="transparent"
                        stroke={isHighlighted ? 'var(--accent-cyan)' : 'var(--accent-purple)'}
                        strokeWidth={2}
                        strokeOpacity={0.6}
                        style={{
                          transformOrigin: 'center',
                          animation: 'pulse-glow 2s infinite ease-in-out'
                        }}
                      />
                    )}

                    <circle
                      r={radius}
                      fill={color}
                      stroke={isSelected ? '#ffffff' : 'rgba(255, 255, 255, 0.2)'}
                      strokeWidth={isSelected ? 2 : 1}
                      className="graph-node"
                      style={{ color }}
                    />
                    
                    {/* Text Label (Only show if close zoom or hovered/selected) */}
                    {(transform.zoom > 0.6 || isSelected || isHighlighted) && (
                      <text
                        dy={radius + 14}
                        textAnchor="middle"
                        fill="var(--text-primary)"
                        fontSize={isSelected ? 12 : 10}
                        fontWeight={isSelected || isHighlighted ? 'bold' : 'normal'}
                        style={{
                          pointerEvents: 'none',
                          textShadow: '0 1px 4px rgba(0,0,0,0.8)'
                        }}
                      >
                        {node.label.length > 20 ? node.label.substring(0, 18) + '...' : node.label}
                      </text>
                    )}
                  </g>
                );
              })}
            </g>
          </svg>
        )}

        {/* Selected Node Details Overlay Card */}
        {selectedNode && (
          <div
            className="glass-panel"
            style={{
              position: 'absolute',
              bottom: '12px',
              left: '12px',
              width: '260px',
              padding: '12px 14px',
              fontSize: '12px',
              pointerEvents: 'auto',
              background: 'rgba(7, 9, 14, 0.85)',
              zIndex: 10
            }}
          >
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: '8px' }}>
              <span className={`badge badge-${
                selectedNode.type === 'incident' ? 'red' :
                selectedNode.type === 'adr' ? 'green' :
                selectedNode.type === 'developer' ? 'purple' :
                selectedNode.type === 'repository' ? 'blue' : 'cyan'
              }`}>{selectedNode.type}</span>
              <button
                style={{ background: 'none', border: 'none', color: 'var(--text-muted)', cursor: 'pointer', fontSize: '14px', padding: 0 }}
                onClick={() => setSelectedNodeId(null)}
              >
                &times;
              </button>
            </div>
            <div style={{ fontWeight: 'bold', marginBottom: '4px', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }} title={selectedNode.id}>
              {getLabel(selectedNode)}
            </div>
            <div style={{ color: 'var(--text-secondary)', fontSize: '11px', maxHeight: '100px', overflowY: 'auto' }}>
              {selectedNode.properties && Object.entries(selectedNode.properties).map(([k, v]) => (
                <div key={k} style={{ display: 'flex', justifyContent: 'space-between', margin: '2px 0' }}>
                  <span style={{ color: 'var(--text-muted)' }}>{k}:</span>
                  <span style={{ textAlign: 'right', wordBreak: 'break-all' }}>
                    {typeof v === 'object' ? JSON.stringify(v) : String(v)}
                  </span>
                </div>
              ))}
              <div style={{ marginTop: '8px', borderTop: '1px solid rgba(255,255,255,0.05)', paddingTop: '6px', color: 'var(--text-muted)' }}>
                ID: <span style={{ fontFamily: 'var(--font-mono)', fontSize: '10px' }}>{selectedNode.id}</span>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
