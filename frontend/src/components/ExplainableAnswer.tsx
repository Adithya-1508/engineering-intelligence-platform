import React, { useState } from 'react';
import { ShieldCheck, Layers, FileText, ArrowRight, CheckCircle2, ChevronRight, ChevronDown } from 'lucide-react';
interface ExecutionStep {
  step_id: string;
  action: string;
  description: string;
  parameters?: Record<string, any>;
}

interface ExecutionPlan {
  steps: ExecutionStep[];
  query_class: string;
}

interface ReasoningResponse {
  query_class: string;
  execution_plan: ExecutionPlan;
  collected_evidence: Record<string, { step: ExecutionStep; result: any }>;
  reasoning_summary: string;
  final_answer: string;
}

interface CounterfactualAnalysis {
  impacted_entities: string[];
  blast_radius_level: string;
  predicted_consequences: string[];
  potential_regressions: string[];
  mitigation_recommendations: string[];
}

interface ExplainableAnswerProps {
  answerData?: ReasoningResponse | null;
  counterfactualData?: CounterfactualAnalysis | null;
  onHighlightPath?: (nodes: string[]) => void;
}

// Simple regex-based Markdown renderer component
const MiniMarkdown: React.FC<{ content: string }> = ({ content }) => {
  const formatText = (text: string) => {
    // Escape HTML tags to prevent XSS
    let html = text
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;');

    // Code blocks: ```code```
    html = html.replace(/```([\s\S]*?)```/g, (_, code) => {
      return `<pre class="markdown-code-block"><code>${code.trim()}</code></pre>`;
    });

    // Inline code: `code`
    html = html.replace(/`([^`]+)`/g, '<code class="markdown-inline-code">$1</code>');

    // Bold: **text**
    html = html.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');

    // Headers: ###, ##, #
    html = html.replace(/^### (.*$)/gim, '<h4 class="markdown-h4">$1</h4>');
    html = html.replace(/^## (.*$)/gim, '<h3 class="markdown-h3">$1</h3>');
    html = html.replace(/^# (.*$)/gim, '<h2 class="markdown-h2">$1</h2>');

    // Bullet points
    html = html.replace(/^\s*-\s+(.*$)/gim, '<li class="markdown-li">$1</li>');
    html = html.replace(/(<li class="markdown-li">.*<\/li>)/s, '<ul class="markdown-ul">$1</ul>');

    // Newlines
    html = html.replace(/\n/g, '<br />');

    return <div dangerouslySetInnerHTML={{ __html: html }} />;
  };

  return <div className="markdown-body-render">{formatText(content)}</div>;
};

export const ExplainableAnswer: React.FC<ExplainableAnswerProps> = ({
  answerData,
  counterfactualData,
  onHighlightPath,
}) => {
  const [showSteps, setShowSteps] = useState(false);
  const [showEvidence, setShowEvidence] = useState(false);

  // Compute confidence score based on amount of gathered evidence and query class
  const computedConfidence = React.useMemo(() => {
    if (counterfactualData) return 90; // Simulation confidence
    if (!answerData) return 0;
    
    let baseScore = 75;
    const evidenceCount = Object.keys(answerData.collected_evidence || {}).length;
    
    // Add points for more execution steps / evidence
    baseScore += Math.min(20, evidenceCount * 5);
    
    // Slight boost for structured query classes
    if (['structural', 'architectural', 'failure'].includes(answerData.query_class)) {
      baseScore += 5;
    }
    
    return Math.min(99, baseScore);
  }, [answerData, counterfactualData]);

  // Aggregate all nodes/files found in evidence to highlight them in the graph
  const handleHighlightEvidencePaths = () => {
    if (!onHighlightPath) return;

    const pathNodes: string[] = [];

    // Extract node IDs from evidence
    if (answerData) {
      Object.values(answerData.collected_evidence).forEach(({ result }) => {
        if (result && Array.isArray(result.neighbors)) {
          result.neighbors.forEach((n: any) => pathNodes.push(n.id));
        }
        if (result && Array.isArray(result.events)) {
          result.events.forEach((e: any) => {
            if (e.id) pathNodes.push(e.id);
            if (e.properties?.source_id) pathNodes.push(e.properties.source_id);
          });
        }
        if (result && Array.isArray(result.adrs)) {
          result.adrs.forEach((adr: any) => pathNodes.push(adr.id));
        }
        if (result && Array.isArray(result.incidents)) {
          result.incidents.forEach((inc: any) => pathNodes.push(inc.id));
        }
        if (result && Array.isArray(result.owners)) {
          result.owners.forEach((o: any) => pathNodes.push(o.id));
        }
      });
    }

    if (counterfactualData) {
      counterfactualData.impacted_entities.forEach(id => pathNodes.push(id));
    }

    if (pathNodes.length > 0) {
      onHighlightPath([...new Set(pathNodes)]);
    }
  };

  if (!answerData && !counterfactualData) {
    return (
      <div style={{ textAlign: 'center', color: 'var(--text-muted)', padding: '30px 10px', fontSize: '13px' }}>
        Awaiting query submission to display structured explanation...
      </div>
    );
  }

  return (
    <div className="explainable-answer-container">
      
      {/* 1. Header with Confidence & Query Class */}
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', background: 'rgba(255,255,255,0.02)', padding: '10px 16px', borderRadius: '12px', border: '1px solid var(--card-border)' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
          <ShieldCheck size={18} style={{ color: computedConfidence > 85 ? 'var(--accent-green)' : 'var(--accent-orange)' }} />
          <span style={{ fontSize: '12px', color: 'var(--text-secondary)' }}>
            Confidence Index:{' '}
            <strong style={{ color: computedConfidence > 85 ? 'var(--accent-green)' : 'var(--accent-orange)' }}>
              {computedConfidence}%
            </strong>
          </span>
        </div>
        
        <div style={{ display: 'flex', gap: '6px' }}>
          <span className="badge badge-purple" style={{ textTransform: 'capitalize', fontSize: '10px' }}>
            {answerData ? answerData.query_class : 'Counterfactual Simulation'}
          </span>
          {(onHighlightPath) && (
            <button
              onClick={handleHighlightEvidencePaths}
              className="btn-secondary"
              style={{ fontSize: '10px', padding: '2px 8px', borderRadius: '6px' }}
            >
              Highlight Graph
            </button>
          )}
        </div>
      </div>

      {/* 2. Main Response Area */}
      <div style={{ background: 'rgba(0,0,0,0.12)', padding: '16px', borderRadius: '12px', border: '1px solid rgba(255,255,255,0.03)' }}>
        {answerData && (
          <div style={{ fontSize: '14px', lineHeight: '1.6' }}>
            <MiniMarkdown content={answerData.final_answer} />
          </div>
        )}

        {/* Counterfactual Custom Layout */}
        {counterfactualData && (
          <div>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '16px' }}>
              <h4 style={{ margin: 0, fontSize: '15px', color: 'var(--text-primary)' }}>What-If Simulation Results</h4>
              <span className={`badge ${
                counterfactualData.blast_radius_level === 'High' ? 'badge-red' :
                counterfactualData.blast_radius_level === 'Medium' ? 'badge-orange' : 'badge-green'
              }`}>
                Blast Radius: {counterfactualData.blast_radius_level}
              </span>
            </div>

            {/* Impacted Nodes */}
            <div style={{ marginBottom: '16px' }}>
              <div style={{ fontSize: '11px', color: 'var(--text-muted)', textTransform: 'uppercase', marginBottom: '6px' }}>
                Downstream Impacted Components ({counterfactualData.impacted_entities.length})
              </div>
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: '6px' }}>
                {counterfactualData.impacted_entities.map(id => (
                  <span key={id} className="badge badge-cyan" style={{ fontSize: '10px', fontFamily: 'var(--font-mono)' }}>
                    {id.split('/').pop()}
                  </span>
                ))}
              </div>
            </div>

            {/* Predicted Consequences */}
            <div style={{ marginBottom: '16px' }}>
              <div style={{ fontSize: '11px', color: 'var(--text-muted)', textTransform: 'uppercase', marginBottom: '6px' }}>
                Structural Consequences
              </div>
              <ul style={{ margin: 0, paddingLeft: '18px', fontSize: '13px', color: 'var(--text-secondary)' }}>
                {counterfactualData.predicted_consequences.map((c, i) => (
                  <li key={i} style={{ margin: '4px 0' }}>{c}</li>
                ))}
              </ul>
            </div>

            {/* Potential Regressions */}
            {counterfactualData.potential_regressions.length > 0 && (
              <div style={{ marginBottom: '16px', borderLeft: '3px solid var(--accent-red)', paddingLeft: '12px' }}>
                <div style={{ fontSize: '11px', color: 'var(--accent-red)', textTransform: 'uppercase', marginBottom: '6px', fontWeight: 'bold' }}>
                  Potential Regressions & Failures
                </div>
                <ul style={{ margin: 0, paddingLeft: '18px', fontSize: '13px', color: 'var(--text-secondary)' }}>
                  {counterfactualData.potential_regressions.map((r, i) => (
                    <li key={i} style={{ margin: '4px 0' }}>{r}</li>
                  ))}
                </ul>
              </div>
            )}

            {/* Mitigation Recommendations */}
            {counterfactualData.mitigation_recommendations.length > 0 && (
              <div style={{ borderLeft: '3px solid var(--accent-green)', paddingLeft: '12px' }}>
                <div style={{ fontSize: '11px', color: 'var(--accent-green)', textTransform: 'uppercase', marginBottom: '6px', fontWeight: 'bold' }}>
                  Mitigation Checklist
                </div>
                <ul style={{ margin: 0, paddingLeft: '18px', fontSize: '13px', color: 'var(--text-secondary)' }}>
                  {counterfactualData.mitigation_recommendations.map((m, i) => (
                    <li key={i} style={{ margin: '4px 0' }}>{m}</li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        )}
      </div>

      {/* 3. Chain of Thought Reasoning breakdown */}
      {answerData?.reasoning_summary && (
        <div style={{ borderLeft: '2px solid var(--accent-cyan)', paddingLeft: '14px' }}>
          <div style={{ fontSize: '11px', color: 'var(--accent-cyan)', fontWeight: 'bold', textTransform: 'uppercase', marginBottom: '4px' }}>
            Chain of Thought Reasoning
          </div>
          <div style={{ fontSize: '13px', color: 'var(--text-secondary)', fontStyle: 'italic', lineHeight: '1.5' }}>
            {answerData.reasoning_summary}
          </div>
        </div>
      )}

      {/* 4. Execution Plan Steps Accordion */}
      {answerData?.execution_plan && (
        <div style={{ border: '1px solid var(--card-border)', borderRadius: '12px', overflow: 'hidden' }}>
          <button
            onClick={() => setShowSteps(!showSteps)}
            style={{ width: '100%', padding: '10px 16px', background: 'rgba(255,255,255,0.01)', border: 'none', color: 'var(--text-secondary)', display: 'flex', justifyContent: 'space-between', alignItems: 'center', cursor: 'pointer', fontSize: '12px' }}
          >
            <span style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
              <Layers size={14} />
              Deterministic Execution Plan ({answerData.execution_plan.steps.length} Steps)
            </span>
            {showSteps ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
          </button>
          
          {showSteps && (
            <div style={{ padding: '12px 16px', borderTop: '1px solid var(--card-border)', background: 'rgba(0,0,0,0.1)' }}>
              <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
                {answerData.execution_plan.steps.map((step, idx) => (
                  <div key={step.step_id} style={{ display: 'flex', gap: '10px', fontSize: '12px' }}>
                    <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center' }}>
                      <CheckCircle2 size={14} style={{ color: 'var(--accent-green)', marginTop: '2px' }} />
                      {idx < answerData.execution_plan.steps.length - 1 && (
                        <div style={{ width: '1px', flexGrow: 1, borderLeft: '1px dashed var(--text-muted)', margin: '4px 0' }} />
                      )}
                    </div>
                    <div>
                      <div style={{ fontWeight: 'bold', color: 'var(--text-primary)' }}>
                        Step {idx + 1}: {step.action}
                      </div>
                      <div style={{ color: 'var(--text-muted)', fontSize: '11px' }}>{step.description}</div>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {/* 5. Gained Evidence Details Accordion */}
      {answerData?.collected_evidence && (
        <div style={{ border: '1px solid var(--card-border)', borderRadius: '12px', overflow: 'hidden' }}>
          <button
            onClick={() => setShowEvidence(!showEvidence)}
            style={{ width: '100%', padding: '10px 16px', background: 'rgba(255,255,255,0.01)', border: 'none', color: 'var(--text-secondary)', display: 'flex', justifyContent: 'space-between', alignItems: 'center', cursor: 'pointer', fontSize: '12px' }}
          >
            <span style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
              <FileText size={14} />
              Traversed Evidence Sources ({Object.keys(answerData.collected_evidence).length} Records)
            </span>
            {showEvidence ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
          </button>
          
          {showEvidence && (
            <div style={{ padding: '12px 16px', borderTop: '1px solid var(--card-border)', background: 'rgba(0,0,0,0.1)' }}>
              <div className="evidence-grid">
                {Object.entries(answerData.collected_evidence).map(([stepId, { step, result }]) => {
                  let info = 'No data retrieved';
                  if (result) {
                    if (Array.isArray(result.neighbors)) info = `${result.neighbors.length} neighbors`;
                    else if (Array.isArray(result.events)) info = `${result.events.length} timeline events`;
                    else if (Array.isArray(result.adrs)) info = `${result.adrs.length} ADRs`;
                    else if (Array.isArray(result.incidents)) info = `${result.incidents.length} incidents`;
                    else if (Array.isArray(result.owners)) info = `${result.owners.length} owners`;
                    else if (result.impacted_entities) info = `${result.impacted_entities.length} impacted`;
                    else info = 'Query success';
                  }

                  return (
                    <div key={stepId} className="evidence-card">
                      <div style={{ fontWeight: 'bold', color: 'var(--text-primary)', display: 'flex', justifyContent: 'space-between' }}>
                        <span>{step.action}</span>
                        <span style={{ fontSize: '9px', color: 'var(--accent-cyan)' }}>{stepId}</span>
                      </div>
                      <div style={{ color: 'var(--text-muted)', fontSize: '10px', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                        {step.description}
                      </div>
                      <div style={{ display: 'flex', alignItems: 'center', gap: '4px', marginTop: '4px', color: 'var(--accent-green)', fontWeight: 600 }}>
                        <ArrowRight size={10} />
                        <span>{info}</span>
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          )}
        </div>
      )}

      {/* Styled Markdown classes definition */}
      <style>{`
        .markdown-body-render {
          color: var(--text-primary);
        }
        .markdown-h2 {
          font-size: 18px;
          margin-top: 14px;
          margin-bottom: 8px;
          color: var(--accent-cyan);
          border-bottom: 1px solid rgba(255,255,255,0.05);
          padding-bottom: 4px;
        }
        .markdown-h3 {
          font-size: 15px;
          margin-top: 12px;
          margin-bottom: 6px;
          color: var(--text-primary);
        }
        .markdown-h4 {
          font-size: 13px;
          margin-top: 10px;
          margin-bottom: 4px;
          color: var(--text-secondary);
        }
        .markdown-ul {
          margin: 6px 0;
          padding-left: 20px;
        }
        .markdown-li {
          margin: 3px 0;
          color: var(--text-secondary);
        }
        .markdown-inline-code {
          font-family: var(--font-mono);
          background: rgba(255,255,255,0.06);
          padding: 2px 5px;
          border-radius: 4px;
          font-size: 12px;
          color: var(--accent-cyan);
        }
        .markdown-code-block {
          font-family: var(--font-mono);
          background: rgba(0,0,0,0.4);
          padding: 10px;
          border-radius: 8px;
          font-size: 11px;
          overflow-x: auto;
          border: 1px solid var(--card-border);
          margin: 10px 0;
        }
      `}</style>
    </div>
  );
};
