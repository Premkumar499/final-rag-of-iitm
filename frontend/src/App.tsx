import { useEffect, useRef, useState } from 'react'
import {
  AlertCircle,
  BookOpen,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  ImagePlus,
  Loader2,
  Menu,
  MessageSquarePlus,
  PanelRightOpen,
  Send,
  ShieldAlert,
  ShieldCheck,
  SlidersHorizontal,
  Sparkles,
  Trash2,
  X,
} from 'lucide-react'
import { askQuestion, checkHealth } from './api'
import { EvidencePanel, type EvidenceTab } from './components/EvidencePanel'
import { FlowExplainer } from './components/FlowExplainer'
import { MarkdownAnswer } from './components/MarkdownAnswer'
import type {
  AskResponse,
  ChatMessage,
  Conversation,
  HealthResponse,
  HighlightedPage,
} from './types'

const STORAGE_KEY = 'multimodal-rag-conversations-v1'

const SAMPLE_QUESTIONS = [
  'According to Chart IV.13 of the Economic Survey 2024-25, what was the all-India tomato production in 2023-24?',
  'Compare the revenue deficit and fiscal deficit mentioned in Kerala Budget in Brief 2026-27 and show the difference.',
  'What is the combined total of the key allocations mentioned in the CAG Sikkim State Finances 2024-25 report?',
  'Summarize the major findings of CAG Report 32 on unexplained transactions.',
]

function loadConversations(): Conversation[] {
  try {
    const raw = localStorage.getItem(STORAGE_KEY)
    if (!raw) return []
    const parsed = JSON.parse(raw)
    return Array.isArray(parsed) ? parsed : []
  } catch {
    return []
  }
}

function makeConversation(): Conversation {
  return {
    id: crypto.randomUUID(),
    title: 'New conversation',
    createdAt: new Date().toISOString(),
    messages: [],
  }
}

function formatTime(iso: string): string {
  try {
    return new Date(iso).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
  } catch {
    return ''
  }
}

export default function App() {
  const [conversations, setConversations] = useState<Conversation[]>(() => {
    const saved = loadConversations()
    return saved.length > 0 ? saved : [makeConversation()]
  })
  const [activeId, setActiveId] = useState<string>(() => conversations[0]?.id || '')
  const [topK, setTopK] = useState<number>(10)
  const [query, setQuery] = useState<string>('')
  const [imageFile, setImageFile] = useState<File | null>(null)
  const [imagePreviewUrl, setImagePreviewUrl] = useState<string | null>(null)
  const [isLoading, setIsLoading] = useState<boolean>(false)
  const [sidebarOpen, setSidebarOpen] = useState<boolean>(true)
  const [evidenceOpen, setEvidenceOpen] = useState<boolean>(true)
  const [evidenceTab, setEvidenceTab] = useState<EvidenceTab>('highlights')
  const [activeResponse, setActiveResponse] = useState<AskResponse | null>(null)
  const [focusedRank, setFocusedRank] = useState<number | null>(null)
  const [zoomedPage, setZoomedPage] = useState<HighlightedPage | null>(null)
  const [health, setHealth] = useState<HealthResponse | null>(null)
  const [healthError, setHealthError] = useState<string | null>(null)
  const [ocrOpenIds, setOcrOpenIds] = useState<Record<string, boolean>>({})

  const fileInputRef = useRef<HTMLInputElement | null>(null)
  const chatEndRef = useRef<HTMLDivElement | null>(null)
  const textareaRef = useRef<HTMLTextAreaElement | null>(null)

  const activeConv = conversations.find((c) => c.id === activeId) || conversations[0]

  useEffect(() => {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(conversations))
    } catch {
      // ignore storage quota errors
    }
  }, [conversations])

  useEffect(() => {
    let cancelled = false
    checkHealth()
      .then((res) => {
        if (!cancelled) {
          setHealth(res)
          setHealthError(null)
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setHealth(null)
          setHealthError(err instanceof Error ? err.message : 'Backend unreachable')
        }
      })
    return () => {
      cancelled = true
    }
  }, [])

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [activeConv?.messages.length, isLoading])

  useEffect(() => {
    // Select latest assistant response in evidence panel when switching conversations
    const msgs = activeConv?.messages || []
    for (let i = msgs.length - 1; i >= 0; i--) {
      if (msgs[i].role === 'assistant' && msgs[i].response) {
        setActiveResponse(msgs[i].response!)
        setFocusedRank(null)
        return
      }
    }
    setActiveResponse(null)
    setFocusedRank(null)
  }, [activeId])

  const handleImagePick = (file: File | null) => {
    if (imagePreviewUrl) {
      URL.revokeObjectURL(imagePreviewUrl)
    }
    if (!file) {
      setImageFile(null)
      setImagePreviewUrl(null)
      return
    }
    setImageFile(file)
    setImagePreviewUrl(URL.createObjectURL(file))
  }

  const handleNewChat = () => {
    const conv = makeConversation()
    setConversations((prev) => [conv, ...prev])
    setActiveId(conv.id)
    setActiveResponse(null)
    setFocusedRank(null)
  }

  const handleDeleteChat = (id: string) => {
    setConversations((prev) => {
      const next = prev.filter((c) => c.id !== id)
      if (next.length === 0) {
        const fresh = makeConversation()
        setActiveId(fresh.id)
        return [fresh]
      }
      if (id === activeId) {
        setActiveId(next[0].id)
      }
      return next
    })
  }

  const handleSubmit = async (customQuery?: string) => {
    const text = (customQuery ?? query).trim()
    if (!text || isLoading || !activeConv) return

    const attachedFile = imageFile
    const attachedPreview = imagePreviewUrl

    const userMsg: ChatMessage = {
      id: crypto.randomUUID(),
      role: 'user',
      content: text,
      timestamp: new Date().toISOString(),
      topK,
      imagePreviewUrl: attachedPreview || undefined,
      imageName: attachedFile?.name,
    }

    setConversations((prev) =>
      prev.map((c) => {
        if (c.id !== activeConv.id) return c
        const isFirst = c.messages.length === 0
        return {
          ...c,
          title: isFirst ? text.slice(0, 48) + (text.length > 48 ? '...' : '') : c.title,
          messages: [...c.messages, userMsg],
        }
      }),
    )

    setQuery('')
    setImageFile(null)
    setImagePreviewUrl(null)
    if (fileInputRef.current) fileInputRef.current.value = ''
    setIsLoading(true)

    try {
      const res = await askQuestion({ query: text, topK, image: attachedFile })
      const assistantMsg: ChatMessage = {
        id: crypto.randomUUID(),
        role: 'assistant',
        content: res.answer,
        timestamp: new Date().toISOString(),
        response: res,
      }
      setConversations((prev) =>
        prev.map((c) =>
          c.id === activeConv.id ? { ...c, messages: [...c.messages, assistantMsg] } : c,
        ),
      )
      setActiveResponse(res)
      setFocusedRank(null)
      setEvidenceOpen(true)
      setEvidenceTab(res.highlighted_pages.length > 0 ? 'highlights' : 'flow')
    } catch (err) {
      const errText = err instanceof Error ? err.message : 'Something went wrong.'
      const assistantMsg: ChatMessage = {
        id: crypto.randomUUID(),
        role: 'assistant',
        content: errText,
        timestamp: new Date().toISOString(),
        error: errText,
      }
      setConversations((prev) =>
        prev.map((c) =>
          c.id === activeConv.id ? { ...c, messages: [...c.messages, assistantMsg] } : c,
        ),
      )
    } finally {
      setIsLoading(false)
      textareaRef.current?.focus()
    }
  }

  const handleCitationClick = (resp: AskResponse, rank: number) => {
    setActiveResponse(resp)
    setFocusedRank(rank)
    setEvidenceOpen(true)
    const hasHighlight = resp.highlighted_pages.some((p) => p.ranks.includes(rank))
    setEvidenceTab(hasHighlight ? 'highlights' : 'citations')
  }

  const openEvidenceForMessage = (resp: AskResponse, tab: EvidenceTab) => {
    setActiveResponse(resp)
    setFocusedRank(null)
    setEvidenceOpen(true)
    setEvidenceTab(tab)
  }

  const toggleOcr = (id: string) => {
    setOcrOpenIds((prev) => ({ ...prev, [id]: !prev[id] }))
  }

  return (
    <div className="app-shell">
      {/* Sidebar */}
      <aside className={`sidebar ${sidebarOpen ? 'open' : 'closed'}`}>
        <div className="sidebar-brand">
          <div className="brand-mark">
            <BookOpen size={18} />
          </div>
          <div className="brand-text">
            <h1>PRAMANA</h1>
            <span>Financial &amp; Govt Reports</span>
          </div>
        </div>

        <button type="button" className="new-chat-btn" onClick={handleNewChat}>
          <MessageSquarePlus size={16} />
          <span>New Chat</span>
        </button>

        {/* Settings matching Streamlit Sidebar */}
        <div className="sidebar-section">
          <div className="section-label">
            <SlidersHorizontal size={13} />
            <span>Settings</span>
          </div>
          <div className="slider-card">
            <div className="slider-header">
              <span>Top-K Retrieved Chunks</span>
              <span className="slider-value">{topK}</span>
            </div>
            <input
              type="range"
              min={3}
              max={15}
              value={topK}
              onChange={(e) => setTopK(Number(e.target.value))}
              className="range-input"
            />
            <div className="slider-ticks">
              <span>3</span>
              <span>9</span>
              <span>15</span>
            </div>
          </div>
        </div>

        {/* Backend Status */}
        <div className="sidebar-section">
          <div className="status-card">
            <div className="status-row">
              <span
                className={`status-dot ${
                  health?.ready_for_rag ? 'ready' : health ? 'warn' : 'off'
                }`}
              />
              <span className="status-title">
                {health?.ready_for_rag
                  ? 'FastAPI · Index Ready'
                  : health
                    ? 'FastAPI · Index Missing'
                    : 'FastAPI Offline'}
              </span>
            </div>
            <p className="status-sub">
              {health
                ? `${health.pdf_count} PDF reports detected in Data/`
                : healthError || 'Start src.app.server with uvicorn'}
            </p>
          </div>
        </div>

        {/* Conversation History */}
        <div className="sidebar-section history-section">
          <div className="section-label">
            <span>Recent Chats</span>
          </div>
          <div className="history-list">
            {conversations.map((conv) => (
              <div
                key={conv.id}
                className={`history-item ${conv.id === activeConv?.id ? 'active' : ''}`}
                onClick={() => setActiveId(conv.id)}
              >
                <span className="history-title">{conv.title}</span>
                <button
                  type="button"
                  className="history-del"
                  onClick={(e) => {
                    e.stopPropagation()
                    handleDeleteChat(conv.id)
                  }}
                  title="Delete chat"
                >
                  <Trash2 size={13} />
                </button>
              </div>
            ))}
          </div>
        </div>
      </aside>

      {/* Main Chat Pane */}
      <main className="chat-main">
        <header className="topbar">
          <div className="topbar-left">
            <button
              type="button"
              className="icon-btn"
              onClick={() => setSidebarOpen((v) => !v)}
              title="Toggle sidebar"
            >
              <Menu size={18} />
            </button>
            <div>
              <h2 className="topbar-title">{activeConv?.title || 'PRAMANA'}</h2>
              <p className="topbar-subtitle">
                Citation-grounded answers · Step-by-step flow &amp; calculations · PDF region highlights
              </p>
            </div>
          </div>
          <div className="topbar-right">
            <span className="topbar-pill">Top-K: {topK}</span>
            <button
              type="button"
              className={`icon-btn ${evidenceOpen ? 'active' : ''}`}
              onClick={() => setEvidenceOpen((v) => !v)}
              title="Toggle evidence panel"
            >
              <PanelRightOpen size={18} />
            </button>
          </div>
        </header>

        <div className="chat-scroll">
          {!activeConv || activeConv.messages.length === 0 ? (
            <div className="empty-state">
              <div className="empty-icon">
                <Sparkles size={28} />
              </div>
              <h3>Ask anything across Financial &amp; Government Reports</h3>
              <p>
                Get grounded answers with exact citations, highlighted PDF regions, optional image comparison via Chandra OCR, and a transparent breakdown of every calculation and reasoning step.
              </p>
              <div className="samples-grid">
                {SAMPLE_QUESTIONS.map((q) => (
                  <button
                    key={q}
                    type="button"
                    className="sample-card"
                    onClick={() => handleSubmit(q)}
                  >
                    <span className="sample-text">{q}</span>
                  </button>
                ))}
              </div>
            </div>
          ) : (
            <div className="messages-container">
              {activeConv.messages.map((msg) => {
                if (msg.role === 'user') {
                  return (
                    <div key={msg.id} className="msg-row user">
                      <div className="user-bubble">
                        {msg.imagePreviewUrl && (
                          <div className="user-image-chip">
                            <img src={msg.imagePreviewUrl} alt={msg.imageName || 'Uploaded'} />
                            <span>{msg.imageName || 'Uploaded image'}</span>
                          </div>
                        )}
                        <p>{msg.content}</p>
                        <span className="msg-meta">
                          {formatTime(msg.timestamp)} · Top-K {msg.topK ?? topK}
                        </span>
                      </div>
                    </div>
                  )
                }

                if (msg.error) {
                  return (
                    <div key={msg.id} className="msg-row assistant">
                      <div className="assistant-card error">
                        <div className="error-header">
                          <AlertCircle size={16} />
                          <span>Unable to complete request</span>
                        </div>
                        <p>{msg.error}</p>
                      </div>
                    </div>
                  )
                }

                const resp = msg.response!
                const verified = resp.verification?.verified
                const ocrOpen = !!ocrOpenIds[msg.id]

                return (
                  <div key={msg.id} className="msg-row assistant">
                    <div className="assistant-avatar">
                      <Sparkles size={15} />
                    </div>
                    <div className="assistant-card">
                      {/* Header status badges */}
                      <div className="assistant-header">
                        <span className={`verify-badge ${verified ? 'ok' : 'warn'}`}>
                          {verified ? <ShieldCheck size={13} /> : <ShieldAlert size={13} />}
                          <span>{verified ? 'Verified' : resp.verification?.reason || 'Unverified'}</span>
                        </span>
                        {resp.conflicts.length > 0 && (
                          <span className="verify-badge warn">
                            {resp.conflicts.length} conflict{resp.conflicts.length > 1 ? 's' : ''} flagged
                          </span>
                        )}
                        <span className="msg-time">{formatTime(msg.timestamp)}</span>
                      </div>

                      {/* Rendered Markdown Answer */}
                      <MarkdownAnswer
                        content={resp.answer}
                        selectedRanks={resp.selected_ranks}
                        onCitationClick={(rank) => handleCitationClick(resp, rank)}
                      />

                      {/* Quick Action Chips */}
                      <div className="assistant-actions">
                        {resp.highlighted_pages.length > 0 && (
                          <button
                            type="button"
                            className="action-chip"
                            onClick={() => openEvidenceForMessage(resp, 'highlights')}
                          >
                            <CheckCircle2 size={13} />
                            <span>
                              {resp.highlighted_pages.length} highlighted page
                              {resp.highlighted_pages.length > 1 ? 's' : ''}
                            </span>
                          </button>
                        )}
                        <button
                          type="button"
                          className="action-chip"
                          onClick={() => openEvidenceForMessage(resp, 'citations')}
                        >
                          <span>
                            Sources ({resp.selected_ranks.length}/{resp.citations.length})
                          </span>
                        </button>
                        <button
                          type="button"
                          className="action-chip"
                          onClick={() => openEvidenceForMessage(resp, 'flow')}
                        >
                          <span>Open flow pane</span>
                        </button>
                      </div>

                      {/* Inline Flow & Calculations Explainer */}
                      <FlowExplainer response={resp} defaultExpanded={resp.calculations.length > 0} />

                      {/* Optional Chandra OCR Extracted Text */}
                      {resp.image_text && (
                        <div className="ocr-box">
                          <button
                            type="button"
                            className="ocr-toggle"
                            onClick={() => toggleOcr(msg.id)}
                          >
                            {ocrOpen ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
                            <span>Extracted text from uploaded image (Chandra OCR)</span>
                          </button>
                          {ocrOpen && <pre className="ocr-pre">{resp.image_text}</pre>}
                        </div>
                      )}
                    </div>
                  </div>
                )
              })}

              {isLoading && (
                <div className="msg-row assistant">
                  <div className="assistant-avatar pulse">
                    <Loader2 size={15} className="spin" />
                  </div>
                  <div className="assistant-card loading-card">
                    <div className="loading-title">Searching &amp; reasoning...</div>
                    <div className="loading-steps">
                      <span>Query analysis</span>
                      <span>Hybrid retrieval</span>
                      <span>Calculations &amp; verification</span>
                      <span>PDF highlights</span>
                    </div>
                  </div>
                </div>
              )}
              <div ref={chatEndRef} />
            </div>
          )}
        </div>

        {/* Composer */}
        <footer className="composer-wrap">
          <div className="composer-card">
            {imagePreviewUrl && (
              <div className="attachment-preview">
                <img src={imagePreviewUrl} alt="Upload preview" />
                <div className="attachment-info">
                  <span className="attachment-name">{imageFile?.name}</span>
                  <span className="attachment-sub">Will run Chandra OCR for comparison</span>
                </div>
                <button
                  type="button"
                  className="icon-btn"
                  onClick={() => handleImagePick(null)}
                  title="Remove image"
                >
                  <X size={14} />
                </button>
              </div>
            )}

            <div className="composer-row">
              <input
                ref={fileInputRef}
                type="file"
                accept="image/png,image/jpeg,image/jpg"
                hidden
                onChange={(e) => handleImagePick(e.target.files?.[0] || null)}
              />
              <button
                type="button"
                className="attach-btn"
                onClick={() => fileInputRef.current?.click()}
                title="Upload an image to compare (Chandra OCR)"
                disabled={isLoading}
              >
                <ImagePlus size={18} />
              </button>

              <textarea
                ref={textareaRef}
                rows={1}
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && !e.shiftKey) {
                    e.preventDefault()
                    handleSubmit()
                  }
                }}
                placeholder="Ask a question about Economic Survey, CAG, or Kerala Budget reports..."
                className="composer-input"
                disabled={isLoading}
              />

              <button
                type="button"
                className="send-btn"
                onClick={() => handleSubmit()}
                disabled={isLoading || !query.trim()}
                title="Send question"
              >
                {isLoading ? <Loader2 size={17} className="spin" /> : <Send size={17} />}
              </button>
            </div>
          </div>
          <p className="composer-hint">
            Press <kbd>Enter</kbd> to send · <kbd>Shift</kbd>+<kbd>Enter</kbd> for new line · Attach PNG/JPG for forensic comparison
          </p>
        </footer>
      </main>

      {/* Right Evidence Panel */}
      <EvidencePanel
        response={activeResponse}
        activeTab={evidenceTab}
        onTabChange={setEvidenceTab}
        focusedRank={focusedRank}
        onZoomImage={(page) => setZoomedPage(page)}
        isOpen={evidenceOpen}
        onClose={() => setEvidenceOpen(false)}
      />

      {/* Fullscreen Lightbox for Highlighted PDF Page */}
      {zoomedPage && (
        <div className="lightbox" onClick={() => setZoomedPage(null)}>
          <div className="lightbox-inner" onClick={(e) => e.stopPropagation()}>
            <div className="lightbox-header">
              <span>{zoomedPage.caption}</span>
              <button type="button" className="icon-btn" onClick={() => setZoomedPage(null)}>
                <X size={18} />
              </button>
            </div>
            <div className="lightbox-body">
              <img src={zoomedPage.image_data_url} alt={zoomedPage.caption} />
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
