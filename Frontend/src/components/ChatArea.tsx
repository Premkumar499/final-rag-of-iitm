import React, { useEffect, useRef } from 'react';
import {
  ArrowUp,
  Clock,
  Moon,
  PanelLeftOpen,
  PanelRightOpen,
  Paperclip,
  Sparkles,
  Sun,
  X,
} from 'lucide-react';
import { Attachment, Citation, Message, Modality } from '../types';
import { ALL_MODALITIES, MODALITY_META, ModalityBadge } from './ModalityBadge';
import { STARTER_PROMPTS } from '../data/mockData';
import { detectModality, formatBytes } from '../services/ragApi';

interface ChatAreaProps {
  title: string;
  messages: Message[];
  isLoading: boolean;
  activeSourceCount: number;
  demoMode: boolean;
  activeModalities: Modality[];
  onToggleModality: (m: Modality) => void;
  draft: string;
  onDraftChange: (v: string) => void;
  attachments: Attachment[];
  onAddAttachments: (items: Attachment[]) => void;
  onRemoveAttachment: (id: string) => void;
  onSend: (promptOverride?: string) => void;
  activeCitationId: string | null;
  onSelectCitation: (citation: Citation) => void;
  theme: 'dark' | 'light';
  onToggleTheme: () => void;
  showSidebarBtn: boolean;
  onOpenSidebar: () => void;
  inspectorOpen: boolean;
  onToggleInspector: () => void;
}

export function ChatArea({
  title,
  messages,
  isLoading,
  activeSourceCount,
  demoMode,
  activeModalities,
  onToggleModality,
  draft,
  onDraftChange,
  attachments,
  onAddAttachments,
  onRemoveAttachment,
  onSend,
  activeCitationId,
  onSelectCitation,
  theme,
  onToggleTheme,
  showSidebarBtn,
  onOpenSidebar,
  inspectorOpen,
  onToggleInspector,
}: ChatAreaProps) {
  const endRef = useRef<HTMLDivElement>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages.length, isLoading]);

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      if (draft.trim() || attachments.length > 0) {
        onSend();
      }
    }
  };

  const handleAttach = (files: FileList) => {
    const next: Attachment[] = Array.from(files).map((file) => {
      const modality = detectModality(file.name);
      return {
        id: `att-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
        name: file.name,
        modality,
        size: formatBytes(file.size),
        previewUrl: modality === 'image' ? URL.createObjectURL(file) : undefined,
      };
    });
    onAddAttachments(next);
  };

  const renderInlineText = (text: string, citations: Citation[] = []) => {
    const parts = text.split(/(\[\d+\]|\*\*[^*]+\*\*|`[^`]+`|\*[^*]+\*)/g);
    return parts.map((part, i) => {
      const citeMatch = part.match(/^\[(\d+)\]$/);
      if (citeMatch) {
        const num = Number(citeMatch[1]);
        const target = citations.find((c) => c.index === num);
        if (target) {
          return (
            <button
              key={i}
              className={`cite-chip ${activeCitationId === target.id ? 'cite-chip--active' : ''}`}
              onClick={() => onSelectCitation(target)}
              title={`${target.sourceName} (${target.locator})`}
            >
              {num}
            </button>
          );
        }
      }
      if (part.startsWith('**') && part.endsWith('**')) {
        return <strong key={i}>{part.slice(2, -2)}</strong>;
      }
      if (part.startsWith('`') && part.endsWith('`')) {
        return (
          <code key={i} className="msg__code">
            {part.slice(1, -1)}
          </code>
        );
      }
      if (part.startsWith('*') && part.endsWith('*') && part.length > 2) {
        return <em key={i}>{part.slice(1, -1)}</em>;
      }
      return <React.Fragment key={i}>{part}</React.Fragment>;
    });
  };

  return (
    <main className="chat-stage">
      <header className="topbar">
        <div className="topbar__left">
          {showSidebarBtn && (
            <button className="icon-btn" onClick={onOpenSidebar} title="Open sidebar">
              <PanelLeftOpen size={17} />
            </button>
          )}
          <div className="topbar__title">{title}</div>
          <span className="topbar__pill">
            {activeSourceCount} source{activeSourceCount === 1 ? '' : 's'} scoped
          </span>
          <span className={`topbar__pill ${demoMode ? '' : 'topbar__pill--live'}`}>
            {demoMode ? 'Demo Mode' : 'Live API'}
          </span>
        </div>

        <div className="topbar__right">
          <button
            className="icon-btn"
            onClick={onToggleTheme}
            title={`Switch to ${theme === 'dark' ? 'light' : 'dark'} theme`}
          >
            {theme === 'dark' ? <Sun size={16} /> : <Moon size={16} />}
          </button>
          <button
            className={`icon-btn ${inspectorOpen ? 'icon-btn--active' : ''}`}
            onClick={onToggleInspector}
            title="Toggle Evidence & Settings inspector"
          >
            <PanelRightOpen size={17} />
          </button>
        </div>
      </header>

      <div className="messages-wrap">
        <div className="messages-inner">
          {messages.length === 0 && !isLoading ? (
            <div className="welcome">
              <div className="welcome__badge">
                <Sparkles size={13} />
                <span>Cross-Modal Retrieval Studio</span>
              </div>
              <h1 className="welcome__title">Ask across docs, images, tables & audio</h1>
              <p className="welcome__sub">
                Select sources from the Knowledge Base, filter modalities below, and inspect every
                grounded citation with similarity scores and region previews.
              </p>

              <div className="starter-grid">
                {STARTER_PROMPTS.map((item) => (
                  <button
                    key={item.title}
                    className="starter-card"
                    onClick={() => onSend(item.prompt)}
                  >
                    <div className="starter-card__top">
                      <span>{item.title}</span>
                      <ModalityBadge modality={item.modality} compact />
                    </div>
                    <div className="starter-card__prompt">{item.prompt}</div>
                  </button>
                ))}
              </div>
            </div>
          ) : (
            <>
              {messages.map((msg) => (
                <div key={msg.id} className={`msg msg--${msg.role}`}>
                  {msg.role === 'assistant' && (
                    <div className="msg__avatar">
                      <Sparkles size={15} />
                    </div>
                  )}

                  <div className="msg__content-wrap">
                    {msg.attachments && msg.attachments.length > 0 && (
                      <div className="msg__attachments">
                        {msg.attachments.map((att) => (
                          <span key={att.id} className="attachment-chip">
                            <ModalityBadge modality={att.modality} compact />
                            <span>{att.name}</span>
                          </span>
                        ))}
                      </div>
                    )}

                    <div className="msg__bubble">
                      {msg.content.split('\n\n').map((para, idx) => (
                        <p key={idx} className="msg__paragraph">
                          {renderInlineText(para, msg.citations)}
                        </p>
                      ))}

                      {msg.citations && msg.citations.length > 0 && (
                        <div className="citation-strip">
                          {msg.citations.map((cit) => (
                            <button
                              key={cit.id}
                              className={`citation-pill ${activeCitationId === cit.id ? 'citation-pill--active' : ''}`}
                              onClick={() => onSelectCitation(cit)}
                            >
                              <span className="citation-pill__num">[{cit.index}]</span>
                              <ModalityBadge modality={cit.modality} compact />
                              <span>{cit.locator}</span>
                            </button>
                          ))}
                        </div>
                      )}
                    </div>

                    <div className="msg__meta" style={{ justifyContent: msg.role === 'user' ? 'flex-end' : 'flex-start' }}>
                      <span>{msg.timestamp}</span>
                      {msg.latencyMs && (
                        <span style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}>
                          <Clock size={11} />
                          {msg.latencyMs} ms
                        </span>
                      )}
                      {msg.modalitiesUsed && msg.modalitiesUsed.length > 0 && (
                        <span>
                          {msg.modalitiesUsed.map((m) => m.toUpperCase()).join(' · ')}
                        </span>
                      )}
                    </div>
                  </div>
                </div>
              ))}

              {isLoading && (
                <div className="msg msg--assistant">
                  <div className="msg__avatar">
                    <Sparkles size={15} />
                  </div>
                  <div className="thinking-bar">
                    <div className="dots">
                      <span />
                      <span />
                      <span />
                    </div>
                    <span>Retrieving & reranking cross-modal chunks...</span>
                  </div>
                </div>
              )}
            </>
          )}
          <div ref={endRef} />
        </div>
      </div>

      <div className="composer-dock">
        <div className="composer-inner">
          <div className="modality-filters">
            <span className="filter-label">Modalities:</span>
            {ALL_MODALITIES.map((m) => {
              const active = activeModalities.includes(m);
              const Icon = MODALITY_META[m].icon;
              return (
                <button
                  key={m}
                  className={`filter-pill ${active ? 'filter-pill--active' : ''}`}
                  onClick={() => onToggleModality(m)}
                >
                  <Icon size={12} />
                  <span>{MODALITY_META[m].label}</span>
                </button>
              );
            })}
          </div>

          <div className="composer-box">
            {attachments.length > 0 && (
              <div className="composer-attachments">
                {attachments.map((att) => (
                  <div key={att.id} className="composer-attach-item">
                    {att.previewUrl ? (
                      <img src={att.previewUrl} alt={att.name} className="composer-attach-thumb" />
                    ) : (
                      <ModalityBadge modality={att.modality} compact />
                    )}
                    <span>{att.name}</span>
                    <button
                      className="composer-attach-remove"
                      onClick={() => onRemoveAttachment(att.id)}
                      title="Remove attachment"
                    >
                      <X size={13} />
                    </button>
                  </div>
                ))}
              </div>
            )}

            <div className="composer-row">
              <textarea
                ref={textareaRef}
                className="composer-input"
                rows={1}
                placeholder="Ask a question across your indexed documents, images, tables, or audio..."
                value={draft}
                onChange={(e) => {
                  onDraftChange(e.target.value);
                  e.target.style.height = 'auto';
                  e.target.style.height = `${Math.min(e.target.scrollHeight, 160)}px`;
                }}
                onKeyDown={handleKeyDown}
              />

              <div className="composer-actions">
                <button
                  className="icon-btn"
                  onClick={() => fileRef.current?.click()}
                  title="Attach image or file to query"
                >
                  <Paperclip size={17} />
                </button>
                <input
                  ref={fileRef}
                  type="file"
                  multiple
                  hidden
                  onChange={(e) => {
                    if (e.target.files && e.target.files.length > 0) {
                      handleAttach(e.target.files);
                      e.target.value = '';
                    }
                  }}
                />
                <button
                  className="send-btn"
                  disabled={isLoading || (!draft.trim() && attachments.length === 0)}
                  onClick={() => onSend()}
                  title="Send query (Enter)"
                >
                  <ArrowUp size={17} />
                </button>
              </div>
            </div>
          </div>

          <div className="composer-hint">
            <span>Enter to send · Shift + Enter for newline</span>
            <span>Click any [1] badge to inspect source evidence</span>
          </div>
        </div>
      </div>
    </main>
  );
}
