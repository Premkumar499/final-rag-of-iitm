import React from 'react';
import { FileSearch, SlidersHorizontal, X } from 'lucide-react';
import { Citation, KnowledgeSource, RetrievalConfig } from '../types';
import { ModalityBadge } from './ModalityBadge';

interface InspectorPanelProps {
  tab: 'evidence' | 'settings';
  onTabChange: (tab: 'evidence' | 'settings') => void;
  citation: Citation | null;
  sourcePreview: KnowledgeSource | null;
  config: RetrievalConfig;
  onConfigChange: (next: RetrievalConfig) => void;
  onClose: () => void;
}

const WAVE_BARS = [24, 52, 76, 40, 88, 62, 34, 94, 70, 48, 82, 30, 66, 90, 44, 58, 72, 28, 60, 42];

export function InspectorPanel({
  tab,
  onTabChange,
  citation,
  sourcePreview,
  config,
  onConfigChange,
  onClose,
}: InspectorPanelProps) {
  const renderHighlighted = (text: string, terms: string[]) => {
    if (!terms.length) return text;
    const escaped = terms.map((t) => t.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'));
    const regex = new RegExp(`(${escaped.join('|')})`, 'gi');
    return text.split(regex).map((part, idx) =>
      terms.some((t) => t.toLowerCase() === part.toLowerCase()) ? (
        <mark key={idx} className="highlight-mark">
          {part}
        </mark>
      ) : (
        <React.Fragment key={idx}>{part}</React.Fragment>
      )
    );
  };

  return (
    <aside className="inspector">
      <div className="inspector__tabs">
        <button
          className={`tab-btn ${tab === 'evidence' ? 'tab-btn--active' : ''}`}
          onClick={() => onTabChange('evidence')}
        >
          <FileSearch size={14} />
          <span>Evidence</span>
        </button>
        <button
          className={`tab-btn ${tab === 'settings' ? 'tab-btn--active' : ''}`}
          onClick={() => onTabChange('settings')}
        >
          <SlidersHorizontal size={14} />
          <span>Settings</span>
        </button>
        <button className="icon-btn" onClick={onClose} title="Close inspector">
          <X size={15} />
        </button>
      </div>

      <div className="inspector__body">
        {tab === 'evidence' ? (
          citation ? (
            <div className="evidence-card">
              <div className="evidence-card__head">
                <div className="evidence-card__row">
                  <ModalityBadge modality={citation.modality} />
                  <span>{citation.locator}</span>
                </div>
                <div className="evidence-card__title">
                  [{citation.index}] {citation.sourceName}
                </div>
                <div>
                  <div className="evidence-card__row">
                    <span>Similarity score</span>
                    <span className="setting-val">{Math.round(citation.score * 100)}%</span>
                  </div>
                  <div className="score-bar">
                    <div
                      className="score-bar__fill"
                      style={{ width: `${Math.round(citation.score * 100)}%` }}
                    />
                  </div>
                </div>
              </div>

              <div className="evidence-card__body">
                <div>{renderHighlighted(citation.excerpt, citation.highlightTerms)}</div>

                {citation.tablePreview && (
                  <div className="mini-table-wrap">
                    <table className="mini-table">
                      <thead>
                        <tr>
                          {citation.tablePreview.headers.map((h) => (
                            <th key={h}>{h}</th>
                          ))}
                        </tr>
                      </thead>
                      <tbody>
                        {citation.tablePreview.rows.map((row, ri) => (
                          <tr key={ri}>
                            {row.map((cell, ci) => (
                              <td key={ci}>{cell}</td>
                            ))}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}

                {citation.imageRegion && (
                  <>
                    <div className="region-preview">
                      <div
                        className="region-box"
                        style={{
                          left: `${citation.imageRegion.x}%`,
                          top: `${citation.imageRegion.y}%`,
                          width: `${citation.imageRegion.w}%`,
                          height: `${citation.imageRegion.h}%`,
                        }}
                      >
                        <span className="region-box__tag">{citation.imageRegion.label}</span>
                      </div>
                    </div>
                    <div className="region-caption">{citation.imageRegion.caption}</div>
                  </>
                )}

                {(citation.modality === 'audio' || citation.modality === 'video') && (
                  <div className="waveform" title={`Transcript clip: ${citation.locator}`}>
                    {WAVE_BARS.map((h, i) => (
                      <div key={i} className="wave-bar" style={{ height: `${h}%` }} />
                    ))}
                  </div>
                )}
              </div>
            </div>
          ) : sourcePreview ? (
            <div className="evidence-card">
              <div className="evidence-card__head">
                <div className="evidence-card__row">
                  <ModalityBadge modality={sourcePreview.modality} />
                  <span>{sourcePreview.size}</span>
                </div>
                <div className="evidence-card__title">{sourcePreview.name}</div>
                <div className="evidence-card__row">
                  <span>{sourcePreview.chunks} indexed chunks</span>
                  <span>Added {sourcePreview.addedAt}</span>
                </div>
              </div>
              <div className="evidence-card__body">
                {sourcePreview.previewUrl && (
                  <img
                    src={sourcePreview.previewUrl}
                    alt={sourcePreview.name}
                    style={{
                      width: '100%',
                      borderRadius: 8,
                      marginBottom: 12,
                      border: '1px solid var(--border)',
                    }}
                  />
                )}
                <div>{sourcePreview.summary}</div>
              </div>
            </div>
          ) : (
            <div className="evidence-empty">
              Click any inline citation badge like <strong>[1]</strong> or select a file from the
              Knowledge Base to inspect retrieved evidence here.
            </div>
          )
        ) : (
          <>
            <div className="toggle-row">
              <span>Demo Mode (Mock RAG)</span>
              <button
                className={`switch ${config.demoMode ? 'switch--on' : ''}`}
                onClick={() => onConfigChange({ ...config, demoMode: !config.demoMode })}
                aria-label="Toggle Demo Mode"
              >
                <span className="switch__knob" />
              </button>
            </div>

            <div className="setting-group">
              <div className="setting-label">
                <span>Retrieval Strategy</span>
              </div>
              <div className="segmented">
                {(['hybrid', 'vector', 'keyword'] as const).map((mode) => (
                  <button
                    key={mode}
                    className={config.mode === mode ? 'active' : ''}
                    onClick={() => onConfigChange({ ...config, mode })}
                  >
                    {mode.charAt(0).toUpperCase() + mode.slice(1)}
                  </button>
                ))}
              </div>
            </div>

            <div className="setting-group">
              <div className="setting-label">
                <span>Top-K Chunks</span>
                <span className="setting-val">{config.topK}</span>
              </div>
              <input
                type="range"
                min={1}
                max={12}
                value={config.topK}
                className="setting-range"
                onChange={(e) => onConfigChange({ ...config, topK: Number(e.target.value) })}
              />
            </div>

            <div className="setting-group">
              <div className="setting-label">
                <span>Min Similarity Score</span>
                <span className="setting-val">{config.minScore.toFixed(2)}</span>
              </div>
              <input
                type="range"
                min={0.3}
                max={0.95}
                step={0.05}
                value={config.minScore}
                className="setting-range"
                onChange={(e) => onConfigChange({ ...config, minScore: Number(e.target.value) })}
              />
            </div>

            <div className="toggle-row">
              <span>Cross-Encoder Reranker</span>
              <button
                className={`switch ${config.reranker ? 'switch--on' : ''}`}
                onClick={() => onConfigChange({ ...config, reranker: !config.reranker })}
                aria-label="Toggle Reranker"
              >
                <span className="switch__knob" />
              </button>
            </div>

            <div className="setting-group">
              <label className="setting-label">Embedding Model</label>
              <select
                className="setting-select"
                value={config.embeddingModel}
                onChange={(e) => onConfigChange({ ...config, embeddingModel: e.target.value })}
              >
                <option value="clip-vit-l-14 + bge-m3">CLIP ViT-L/14 + BGE-M3</option>
                <option value="colpali-v1.2">ColPali v1.2 (Visual Docs)</option>
                <option value="text-embedding-3-large + gemini-mm">
                  OpenAI 3-Large + Vision
                </option>
              </select>
            </div>

            <div className="setting-group">
              <label className="setting-label">Backend API Base URL</label>
              <input
                className="setting-input"
                value={config.apiBaseUrl}
                onChange={(e) => onConfigChange({ ...config, apiBaseUrl: e.target.value })}
                placeholder="http://localhost:8000"
              />
            </div>

            <div className="endpoint-note">
              When Demo Mode is off, queries POST to <code>/api/query</code> with{' '}
              <code>query</code>, <code>source_ids</code>, <code>modalities</code>,{' '}
              <code>top_k</code>, <code>min_score</code>, <code>mode</code>, and{' '}
              <code>reranker</code>.
            </div>
          </>
        )}
      </div>
    </aside>
  );
}
