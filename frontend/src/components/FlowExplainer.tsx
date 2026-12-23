import { useState } from 'react'
import {
  AlertTriangle,
  Brain,
  Calculator,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Clock,
  Eye,
  FileSearch,
  Highlighter,
  Layers,
  ShieldCheck,
  SkipForward,
  Sparkles,
} from 'lucide-react'
import type { AskResponse, FlowStep } from '../types'

interface FlowExplainerProps {
  response: AskResponse
  defaultExpanded?: boolean
  compact?: boolean
}

function StepIcon({ id, status }: { id: string; status: FlowStep['status'] }) {
  if (status === 'warning') return <AlertTriangle size={15} className="step-icon warn" />
  if (status === 'skipped') return <SkipForward size={15} className="step-icon skip" />
  switch (id) {
    case 'query_understanding':
      return <FileSearch size={15} className="step-icon ok" />
    case 'image_ocr':
      return <Eye size={15} className="step-icon ok" />
    case 'retrieval_generation':
      return <Layers size={15} className="step-icon ok" />
    case 'calculations':
      return <Calculator size={15} className="step-icon accent" />
    case 'verification':
      return <ShieldCheck size={15} className="step-icon ok" />
    case 'highlights':
      return <Highlighter size={15} className="step-icon ok" />
    default:
      return <CheckCircle2 size={15} className="step-icon ok" />
  }
}

export function FlowExplainer({ response, defaultExpanded = false, compact = false }: FlowExplainerProps) {
  const [expanded, setExpanded] = useState(defaultExpanded)
  const [showThink, setShowThink] = useState(false)
  const [openStep, setOpenStep] = useState<string | null>(
    response.calculations.length > 0 ? 'calculations' : null,
  )

  const { pipeline_flow, calculations, reasoning, think_trace } = response
  const steps = pipeline_flow?.steps || []

  const toggleStep = (id: string) => {
    setOpenStep((prev) => (prev === id ? null : id))
  }

  return (
    <div className={`flow-card ${compact ? 'compact' : ''}`}>
      <button
        type="button"
        className="flow-header"
        onClick={() => setExpanded((v) => !v)}
        aria-expanded={expanded}
      >
        <div className="flow-header-left">
          <span className="flow-badge-icon">
            <Sparkles size={14} />
          </span>
          <span className="flow-title">Flow &amp; Calculations</span>
          <span className="flow-pill">
            {steps.length} stages
          </span>
          {calculations.length > 0 && (
            <span className="flow-pill accent">
              <Calculator size={11} />
              {calculations.length} calc{calculations.length > 1 ? 's' : ''}
            </span>
          )}
          <span className="flow-time">
            <Clock size={11} />
            {(pipeline_flow.total_ms / 1000).toFixed(2)}s
          </span>
        </div>
        <span className="flow-chevron">
          {expanded ? <ChevronDown size={16} /> : <ChevronRight size={16} />}
        </span>
      </button>

      {expanded && (
        <div className="flow-body">
          {/* Highlighted Calculations Box */}
          {calculations.length > 0 && (
            <div className="calc-box">
              <div className="calc-box-header">
                <Calculator size={14} />
                <span>Calculation Breakdown</span>
              </div>
              <div className="calc-list">
                {calculations.map((calc, idx) => (
                  <div key={idx} className={`calc-item ${calc.type}`}>
                    <span className="calc-index">{idx + 1}</span>
                    <div className="calc-content">
                      <span className="calc-label">{calc.label}</span>
                      <code className="calc-detail">{calc.detail}</code>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* LLM Reasoning */}
          {reasoning && (
            <div className="reasoning-box">
              <div className="reasoning-box-header">
                <Brain size={14} />
                <span>Reasoning Summary</span>
              </div>
              <p className="reasoning-text">{reasoning}</p>
            </div>
          )}

          {/* Vertical Pipeline Timeline */}
          <div className="timeline">
            {steps.map((step, index) => {
              const isOpen = openStep === step.id
              return (
                <div key={step.id} className={`timeline-step ${step.status}`}>
                  <div className="timeline-rail">
                    <div className="timeline-node">
                      <StepIcon id={step.id} status={step.status} />
                    </div>
                    {index < steps.length - 1 && <div className="timeline-line" />}
                  </div>

                  <div className="timeline-content">
                    <button
                      type="button"
                      className="timeline-row"
                      onClick={() => toggleStep(step.id)}
                    >
                      <div className="timeline-row-main">
                        <span className="timeline-step-title">{step.title}</span>
                        {typeof step.duration_ms === 'number' && (
                          <span className="timeline-ms">{step.duration_ms.toFixed(0)} ms</span>
                        )}
                      </div>
                      <p className="timeline-summary">{step.summary}</p>
                    </button>

                    {isOpen && (
                      <div className="timeline-details">
                        <StepDetails step={step} />
                      </div>
                    )}
                  </div>
                </div>
              )
            })}
          </div>

          {/* Optional <think> trace */}
          {think_trace && (
            <div className="think-box">
              <button
                type="button"
                className="think-toggle"
                onClick={() => setShowThink((v) => !v)}
              >
                {showThink ? <ChevronDown size={13} /> : <ChevronRight size={13} />}
                <span>Model internal reasoning trace</span>
              </button>
              {showThink && <pre className="think-pre">{think_trace}</pre>}
            </div>
          )}
        </div>
      )}
    </div>
  )
}

function StepDetails({ step }: { step: FlowStep }) {
  const d = step.details || {}

  if (step.id === 'query_understanding') {
    const subQueries = (d.sub_queries as string[]) || []
    const periods = (d.periods as string[]) || []
    const tables = (d.table_refs as string[]) || []
    const charts = (d.chart_refs as string[]) || []
    return (
      <div className="detail-grid">
        <div className="detail-row">
          <span className="detail-key">Multi-part query</span>
          <span className="detail-val">{d.is_multi_part ? 'Yes (decomposed)' : 'No (single query)'}</span>
        </div>
        {d.document_id ? (
          <div className="detail-row">
            <span className="detail-key">Document filter</span>
            <code className="detail-code">{String(d.document_id)}</code>
          </div>
        ) : null}
        {periods.length > 0 && (
          <div className="detail-row">
            <span className="detail-key">Periods detected</span>
            <span className="detail-chips">
              {periods.map((p) => (
                <span key={p} className="mini-chip">{p}</span>
              ))}
            </span>
          </div>
        )}
        {tables.length > 0 && (
          <div className="detail-row">
            <span className="detail-key">Table refs</span>
            <span className="detail-chips">
              {tables.map((t) => (
                <span key={t} className="mini-chip">Table {t}</span>
              ))}
            </span>
          </div>
        )}
        {charts.length > 0 && (
          <div className="detail-row">
            <span className="detail-key">Chart refs</span>
            <span className="detail-chips">
              {charts.map((c) => (
                <span key={c} className="mini-chip">Chart {c}</span>
              ))}
            </span>
          </div>
        )}
        {subQueries.length > 1 && (
          <div className="detail-sub">
            <span className="detail-key">Sub-queries sent to hybrid search</span>
            <ul>
              {subQueries.map((sq, i) => (
                <li key={i}>{sq}</li>
              ))}
            </ul>
          </div>
        )}
      </div>
    )
  }

  if (step.id === 'verification') {
    const v = (d.verification as Record<string, unknown>) || {}
    const conflicts = (d.conflicts as Array<Record<string, unknown>>) || []
    const unsupportedNums = (v.unsupported_numbers as string[]) || []
    const unsupportedUnits = (v.unsupported_units as string[]) || []
    const invalidCits = (v.invalid_citations as number[]) || []
    return (
      <div className="detail-grid">
        <div className="detail-row">
          <span className="detail-key">Verified</span>
          <span className={`detail-badge ${v.verified ? 'ok' : 'warn'}`}>
            {v.verified ? 'Passed grounding checks' : String(v.reason || 'Flagged')}
          </span>
        </div>
        {unsupportedNums.length > 0 && (
          <div className="detail-row">
            <span className="detail-key">Unsupported numbers</span>
            <span className="detail-chips">
              {unsupportedNums.map((n, i) => (
                <span key={i} className="mini-chip warn">{n}</span>
              ))}
            </span>
          </div>
        )}
        {unsupportedUnits.length > 0 && (
          <div className="detail-row">
            <span className="detail-key">Unsupported units</span>
            <span className="detail-chips">
              {unsupportedUnits.map((u, i) => (
                <span key={i} className="mini-chip warn">{u}</span>
              ))}
            </span>
          </div>
        )}
        {invalidCits.length > 0 && (
          <div className="detail-row">
            <span className="detail-key">Invalid citations</span>
            <span className="detail-val">{invalidCits.map((c) => `[${c}]`).join(', ')}</span>
          </div>
        )}
        {conflicts.length > 0 && (
          <div className="detail-sub">
            <span className="detail-key">Potential cross-document conflicts</span>
            <ul>
              {conflicts.map((c, i) => (
                <li key={i}>
                  {String(c.period)}: {((c.documents as string[]) || []).join(' vs ')} ({String(c.distinct_values_count)} distinct values)
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>
    )
  }

  return (
    <pre className="detail-json">
      {JSON.stringify(d, null, 2)}
    </pre>
  )
}
