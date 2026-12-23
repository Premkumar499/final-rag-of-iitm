import { FileText, Highlighter, Maximize2, Workflow, X } from 'lucide-react'
import type { AskResponse, HighlightedPage } from '../types'
import { FlowExplainer } from './FlowExplainer'

export type EvidenceTab = 'highlights' | 'citations' | 'flow'

interface EvidencePanelProps {
  response: AskResponse | null
  activeTab: EvidenceTab
  onTabChange: (tab: EvidenceTab) => void
  focusedRank: number | null
  onZoomImage: (page: HighlightedPage) => void
  isOpen: boolean
  onClose: () => void
}

export function EvidencePanel({
  response,
  activeTab,
  onTabChange,
  focusedRank,
  onZoomImage,
  isOpen,
  onClose,
}: EvidencePanelProps) {
  if (!isOpen) return null

  const pages = response?.highlighted_pages || []
  const citations = response?.citations || []
  const selectedCount = citations.filter((c) => c.selected).length

  return (
    <aside className="evidence-panel">
      <div className="evidence-header">
        <div className="evidence-tabs" role="tablist">
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === 'highlights'}
            className={`ev-tab ${activeTab === 'highlights' ? 'active' : ''}`}
            onClick={() => onTabChange('highlights')}
          >
            <Highlighter size={14} />
            <span>Highlights</span>
            {pages.length > 0 && <span className="ev-count">{pages.length}</span>}
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === 'citations'}
            className={`ev-tab ${activeTab === 'citations' ? 'active' : ''}`}
            onClick={() => onTabChange('citations')}
          >
            <FileText size={14} />
            <span>Sources</span>
            {citations.length > 0 && <span className="ev-count">{selectedCount}/{citations.length}</span>}
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === 'flow'}
            className={`ev-tab ${activeTab === 'flow' ? 'active' : ''}`}
            onClick={() => onTabChange('flow')}
          >
            <Workflow size={14} />
            <span>Flow</span>
          </button>
        </div>
        <button type="button" className="icon-btn" onClick={onClose} title="Close evidence panel">
          <X size={16} />
        </button>
      </div>

      <div className="evidence-body">
        {!response ? (
          <div className="evidence-empty">
            <Highlighter size={28} />
            <h4>No evidence selected yet</h4>
            <p>
              Ask a question to inspect highlighted PDF source pages, retrieved citations, and the step-by-step calculation flow.
            </p>
          </div>
        ) : activeTab === 'highlights' ? (
          pages.length === 0 ? (
            <div className="evidence-empty">
              <Highlighter size={26} />
              <h4>No matching source region</h4>
              <p>No bounding-box source region was selected to highlight for this response.</p>
            </div>
          ) : (
            <div className="highlights-list">
              {pages.map((page, idx) => {
                const isFocused = focusedRank !== null && page.ranks.includes(focusedRank)
                return (
                  <div key={`${page.document_id}-${page.pdf_page}-${idx}`} className={`highlight-card ${isFocused ? 'focused' : ''}`}>
                    <div className="highlight-img-wrap" onClick={() => onZoomImage(page)}>
                      <img src={page.image_data_url} alt={page.caption} />
                      <button
                        type="button"
                        className="zoom-fab"
                        onClick={(e) => {
                          e.stopPropagation()
                          onZoomImage(page)
                        }}
                        title="Expand image"
                      >
                        <Maximize2 size={14} />
                      </button>
                    </div>
                    <div className="highlight-meta">
                      <div className="highlight-ranks">
                        {page.ranks.map((r) => (
                          <span key={r} className="rank-badge selected">[{r}]</span>
                        ))}
                        <span className="page-pill">p.{page.pdf_page}</span>
                        <span className="bbox-pill">{page.bbox_count} region{page.bbox_count > 1 ? 's' : ''}</span>
                      </div>
                      <p className="highlight-caption" title={page.caption}>
                        {page.document_id} · {page.evidence_ids.join(', ')}
                      </p>
                    </div>
                  </div>
                )
              })}
            </div>
          )
        ) : activeTab === 'citations' ? (
          <div className="citations-list">
            {citations.map((cit) => {
              const isFocused = focusedRank === cit.rank
              return (
                <div
                  key={cit.chunk_id}
                  className={`citation-card ${cit.selected ? 'selected' : ''} ${isFocused ? 'focused' : ''}`}
                >
                  <div className="citation-top">
                    <span className={`rank-badge ${cit.selected ? 'selected' : ''}`}>[{cit.rank}]</span>
                    <span className="citation-doc">{cit.document_id}</span>
                    <span className="page-pill">p.{cit.pdf_page}</span>
                    {cit.selected && <span className="used-pill">Used</span>}
                  </div>
                  {cit.snippet && <p className="citation-snippet">{cit.snippet}</p>}
                  <div className="citation-footer">
                    <code>{cit.evidence_id || cit.chunk_id}</code>
                    {cit.has_bbox && <span className="bbox-indicator">Has highlight region</span>}
                  </div>
                </div>
              )
            })}
          </div>
        ) : (
          <FlowExplainer response={response} defaultExpanded={true} compact={true} />
        )}
      </div>
    </aside>
  )
}
