import React, { useState, useMemo } from 'react';
import { Clock, Search, GitCommit, GitPullRequest, AlertOctagon, FileText, Server } from 'lucide-react';
export interface TimelineEvent {
  id: string;
  event_type: string;
  description: string;
  timestamp: string;
  properties?: Record<string, any>;
}

interface TimelineViewProps {
  events: TimelineEvent[];
  loading?: boolean;
}

export const TimelineView: React.FC<TimelineViewProps> = ({ events, loading = false }) => {
  const [filterType, setFilterType] = useState<string>('all');
  const [searchQuery, setSearchQuery] = useState<string>('');

  const eventTypeMeta: Record<string, { color: string; label: string; icon: React.ReactNode }> = {
    commit: {
      color: 'var(--accent-orange)',
      label: 'Commit',
      icon: <GitCommit size={14} style={{ color: 'var(--accent-orange)' }} />,
    },
    pr_merged: {
      color: '#e9a3ff',
      label: 'Pull Request',
      icon: <GitPullRequest size={14} style={{ color: '#e9a3ff' }} />,
    },
    incident: {
      color: 'var(--accent-red)',
      label: 'Incident',
      icon: <AlertOctagon size={14} style={{ color: 'var(--accent-red)' }} />,
    },
    adr: {
      color: 'var(--accent-green)',
      label: 'ADR Document',
      icon: <FileText size={14} style={{ color: 'var(--accent-green)' }} />,
    },
    deployment: {
      color: 'var(--accent-blue)',
      label: 'Deployment',
      icon: <Server size={14} style={{ color: 'var(--accent-blue)' }} />,
    },
    stage_deploy: {
      color: 'var(--accent-blue)',
      label: 'Stage Deploy',
      icon: <Server size={14} style={{ color: 'var(--accent-blue)' }} />,
    },
  };

  const getEventMeta = (type: string) => {
    return eventTypeMeta[type] || {
      color: 'var(--accent-cyan)',
      label: type,
      icon: <Clock size={14} style={{ color: 'var(--accent-cyan)' }} />,
    };
  };

  // Filter & Search computation
  const filteredEvents = useMemo(() => {
    return events.filter(event => {
      // 1. Filter by event type group
      if (filterType !== 'all') {
        if (filterType === 'commits' && event.event_type !== 'commit') return false;
        if (filterType === 'prs' && event.event_type !== 'pr_merged') return false;
        if (filterType === 'incidents' && event.event_type !== 'incident') return false;
        if (filterType === 'adrs' && event.event_type !== 'adr') return false;
        if (filterType === 'deployments' && !event.event_type.includes('deploy')) return false;
      }

      // 2. Filter by search text
      if (searchQuery.trim() !== '') {
        const query = searchQuery.toLowerCase();
        const desc = event.description.toLowerCase();
        const evId = event.id.toLowerCase();
        const props = event.properties ? JSON.stringify(event.properties).toLowerCase() : '';
        return desc.includes(query) || evId.includes(query) || props.includes(query);
      }

      return true;
    });
  }, [events, filterType, searchQuery]);

  const formatDate = (isoStr: string) => {
    try {
      const date = new Date(isoStr);
      if (isNaN(date.getTime())) return isoStr;
      return date.toLocaleDateString(undefined, {
        month: 'short',
        day: 'numeric',
        year: 'numeric',
        hour: '2-digit',
        minute: '2-digit',
      });
    } catch {
      return isoStr;
    }
  };

  return (
    <div className="panel-card glass-panel">
      <div className="panel-header" style={{ borderBottom: 'none', paddingBottom: 0 }}>
        <h3 className="panel-title">
          <Clock size={16} style={{ color: 'var(--accent-purple)' }} />
          Unified Engineering Timeline
        </h3>
        
        {/* Type filters */}
        <div style={{ display: 'flex', gap: '4px', flexWrap: 'wrap' }}>
          {['all', 'commits', 'prs', 'adrs', 'incidents', 'deployments'].map(type => (
            <button
              key={type}
              className={filterType === type ? 'btn-primary' : 'btn-secondary'}
              style={{ padding: '4px 10px', fontSize: '11px', textTransform: 'capitalize' }}
              onClick={() => setFilterType(type)}
            >
              {type}
            </button>
          ))}
        </div>
      </div>

      <div style={{ padding: '0 20px 10px 20px', marginTop: '12px' }}>
        {/* Search filter bar */}
        <div className="input-group" style={{ margin: 0 }}>
          <div style={{ position: 'relative', width: '100%' }}>
            <Search size={14} style={{ position: 'absolute', left: '12px', top: '12px', color: 'var(--text-muted)' }} />
            <input
              type="text"
              placeholder="Search timeline events (authors, commit shas, files)..."
              className="text-input"
              style={{ paddingLeft: '34px', width: '100%' }}
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
            />
          </div>
        </div>
      </div>

      <div className="panel-body" style={{ paddingTop: 0 }}>
        {loading ? (
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', height: '120px', gap: '8px' }}>
            <div className="pulsing-dot" />
            <span style={{ color: 'var(--text-secondary)' }}>Loading event stream...</span>
          </div>
        ) : filteredEvents.length === 0 ? (
          <div style={{ textAlign: 'center', padding: '40px 0', color: 'var(--text-muted)', fontSize: '13px' }}>
            No engineering timeline events match search criteria
          </div>
        ) : (
          <div className="timeline-list">
            {filteredEvents.map(event => {
              const meta = getEventMeta(event.event_type);
              const props = event.properties || {};

              return (
                <div key={event.id} className="timeline-item">
                  <div className="timeline-dot" style={{ backgroundColor: meta.color }} />
                  <div className="timeline-card">
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '6px' }}>
                      <div style={{ display: 'flex', alignItems: 'center', gap: '6px', fontSize: '11px', fontWeight: 'bold' }}>
                        {meta.icon}
                        <span style={{ color: meta.color }}>{meta.label}</span>
                        {props.sha && (
                          <span style={{ fontFamily: 'var(--font-mono)', color: 'var(--text-muted)' }}>
                            [{props.sha.substring(0, 7)}]
                          </span>
                        )}
                        {props.number && (
                          <span style={{ color: 'var(--text-muted)' }}>
                            #{props.number}
                          </span>
                        )}
                      </div>
                      <span style={{ fontSize: '11px', color: 'var(--text-muted)' }}>
                        {formatDate(event.timestamp)}
                      </span>
                    </div>

                    <div style={{ fontSize: '13px', lineHeight: '1.4', fontWeight: 500, color: 'var(--text-primary)' }}>
                      {event.description}
                    </div>

                    {/* Metadata Detail Row */}
                    {(props.author_name || props.created_by || props.path) && (
                      <div style={{ display: 'flex', flexWrap: 'wrap', gap: '12px', marginTop: '6px', fontSize: '11px', color: 'var(--text-muted)' }}>
                        {(props.author_name || props.created_by) && (
                          <div>
                            Author:{' '}
                            <span style={{ color: 'var(--text-secondary)', fontWeight: 600 }}>
                              {props.author_name || props.created_by}
                            </span>
                          </div>
                        )}
                        {props.path && (
                          <div style={{ wordBreak: 'break-all' }}>
                            File:{' '}
                            <span style={{ color: 'var(--text-secondary)', fontFamily: 'var(--font-mono)' }}>
                              {props.path}
                            </span>
                          </div>
                        )}
                        {props.state && (
                          <div>
                            State:{' '}
                            <span className={`badge ${props.state === 'closed' || props.state === 'merged' ? 'badge-green' : 'badge-orange'}`} style={{ fontSize: '9px', padding: '1px 5px' }}>
                              {props.state}
                            </span>
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
};
