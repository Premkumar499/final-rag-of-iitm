import { useEffect, useMemo, useState } from 'react';
import {
  Attachment,
  Citation,
  Conversation,
  KnowledgeSource,
  Message,
  Modality,
  RetrievalConfig,
} from './types';
import { DEFAULT_CONFIG, INITIAL_CONVERSATIONS, INITIAL_SOURCES } from './data/mockData';
import { ALL_MODALITIES } from './components/ModalityBadge';
import { Sidebar } from './components/Sidebar';
import { ChatArea } from './components/ChatArea';
import { InspectorPanel } from './components/InspectorPanel';
import { detectModality, formatBytes, formatTime, runRagQuery } from './services/ragApi';

export function App() {
  const [theme, setTheme] = useState<'dark' | 'light'>('dark');
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [inspectorOpen, setInspectorOpen] = useState(true);
  const [inspectorTab, setInspectorTab] = useState<'evidence' | 'settings'>('evidence');

  const [sources, setSources] = useState<KnowledgeSource[]>(INITIAL_SOURCES);
  const [conversations, setConversations] = useState<Conversation[]>(INITIAL_CONVERSATIONS);
  const [activeConvId, setActiveConvId] = useState<string>(INITIAL_CONVERSATIONS[0].id);

  const [activeModalities, setActiveModalities] = useState<Modality[]>(ALL_MODALITIES);
  const [config, setConfig] = useState<RetrievalConfig>(DEFAULT_CONFIG);
  const [draft, setDraft] = useState('');
  const [attachments, setAttachments] = useState<Attachment[]>([]);
  const [isLoading, setIsLoading] = useState(false);

  const [activeCitation, setActiveCitation] = useState<Citation | null>(
    INITIAL_CONVERSATIONS[0].messages[1]?.citations?.[0] ?? null
  );
  const [sourcePreview, setSourcePreview] = useState<KnowledgeSource | null>(null);

  useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme);
  }, [theme]);

  const activeConv = useMemo(
    () => conversations.find((c) => c.id === activeConvId) ?? conversations[0],
    [conversations, activeConvId]
  );

  const activeSourceCount = useMemo(() => sources.filter((s) => s.selected).length, [sources]);

  const handleNewChat = () => {
    const id = `conv-${Date.now()}`;
    const fresh: Conversation = {
      id,
      title: 'New multimodal query',
      updatedAt: 'Just now',
      messages: [],
    };
    setConversations((prev) => [fresh, ...prev]);
    setActiveConvId(id);
    setActiveCitation(null);
    setDraft('');
    setAttachments([]);
  };

  const handleToggleSource = (id: string) => {
    setSources((prev) => prev.map((s) => (s.id === id ? { ...s, selected: !s.selected } : s)));
  };

  const handleDeleteSource = (id: string) => {
    setSources((prev) => prev.filter((s) => s.id !== id));
    if (sourcePreview?.id === id) setSourcePreview(null);
  };

  const handleInspectSource = (source: KnowledgeSource) => {
    setActiveCitation(null);
    setSourcePreview(source);
    setInspectorTab('evidence');
    setInspectorOpen(true);
  };

  const handleUploadFiles = (files: FileList) => {
    const added: KnowledgeSource[] = Array.from(files).map((file) => {
      const modality = detectModality(file.name);
      return {
        id: `src-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
        name: file.name,
        modality,
        size: formatBytes(file.size),
        chunks: Math.max(4, Math.round(file.size / 42000)),
        status: 'processing',
        selected: true,
        addedAt: 'Just now',
        previewUrl: modality === 'image' ? URL.createObjectURL(file) : undefined,
        summary: `Uploaded ${modality.toUpperCase()} file ready for cross-modal retrieval (${formatBytes(file.size)}).`,
      };
    });

    setSources((prev) => [...added, ...prev]);

    // Simulate indexing completion
    setTimeout(() => {
      const ids = new Set(added.map((a) => a.id));
      setSources((prev) => prev.map((s) => (ids.has(s.id) ? { ...s, status: 'indexed' } : s)));
    }, 1500);
  };

  const handleToggleModality = (m: Modality) => {
    setActiveModalities((prev) =>
      prev.includes(m) ? (prev.length > 1 ? prev.filter((x) => x !== m) : prev) : [...prev, m]
    );
  };

  const handleSelectCitation = (citation: Citation) => {
    setSourcePreview(null);
    setActiveCitation(citation);
    setInspectorTab('evidence');
    setInspectorOpen(true);
  };

  const handleSend = async (promptOverride?: string) => {
    const text = (promptOverride ?? draft).trim();
    if (!text && attachments.length === 0) return;

    const currentConvId = activeConv.id;
    const userMsg: Message = {
      id: `msg-u-${Date.now()}`,
      role: 'user',
      content: text || `Analyze attached file${attachments.length > 1 ? 's' : ''}.`,
      timestamp: formatTime(),
      attachments: attachments.length > 0 ? [...attachments] : undefined,
    };

    const nextAttachments = [...attachments];
    if (!promptOverride) setDraft('');
    setAttachments([]);
    setIsLoading(true);

    setConversations((prev) =>
      prev.map((c) =>
        c.id === currentConvId
          ? {
              ...c,
              title: c.messages.length === 0 ? text.slice(0, 40) || 'Attachment query' : c.title,
              updatedAt: 'Just now',
              messages: [...c.messages, userMsg],
            }
          : c
      )
    );

    try {
      const reply = await runRagQuery(
        {
          query: userMsg.content,
          activeSourceIds: sources.filter((s) => s.selected).map((s) => s.id),
          modalities: activeModalities,
          config,
          attachmentNames: nextAttachments.map((a) => a.name),
        },
        sources
      );

      setConversations((prev) =>
        prev.map((c) =>
          c.id === currentConvId ? { ...c, messages: [...c.messages, reply] } : c
        )
      );

      if (reply.citations && reply.citations.length > 0) {
        setActiveCitation(reply.citations[0]);
        setSourcePreview(null);
        setInspectorTab('evidence');
      }
    } catch (err) {
      const errorMsg: Message = {
        id: `msg-e-${Date.now()}`,
        role: 'assistant',
        timestamp: formatTime(),
        content: `Could not reach backend at \`${config.apiBaseUrl}\`: ${
          err instanceof Error ? err.message : 'Unknown error'
        }. You can re-enable **Demo Mode** in Settings to continue testing the UI.`,
      };
      setConversations((prev) =>
        prev.map((c) =>
          c.id === currentConvId ? { ...c, messages: [...c.messages, errorMsg] } : c
        )
      );
    } finally {
      setIsLoading(false);
    }
  };

  const shellClass = [
    'app-shell',
    !sidebarOpen && !inspectorOpen ? 'app-shell--solo' : '',
    !sidebarOpen && inspectorOpen ? 'app-shell--no-sidebar' : '',
    sidebarOpen && !inspectorOpen ? 'app-shell--no-inspector' : '',
  ]
    .filter(Boolean)
    .join(' ');

  return (
    <div className={shellClass}>
      {sidebarOpen && (
        <Sidebar
          sources={sources}
          conversations={conversations}
          activeConversationId={activeConv.id}
          onNewChat={handleNewChat}
          onSelectConversation={setActiveConvId}
          onToggleSource={handleToggleSource}
          onDeleteSource={handleDeleteSource}
          onInspectSource={handleInspectSource}
          onUploadFiles={handleUploadFiles}
          onClose={() => setSidebarOpen(false)}
        />
      )}

      <ChatArea
        title={activeConv.title}
        messages={activeConv.messages}
        isLoading={isLoading}
        activeSourceCount={activeSourceCount}
        demoMode={config.demoMode}
        activeModalities={activeModalities}
        onToggleModality={handleToggleModality}
        draft={draft}
        onDraftChange={setDraft}
        attachments={attachments}
        onAddAttachments={(items) => setAttachments((prev) => [...prev, ...items])}
        onRemoveAttachment={(id) => setAttachments((prev) => prev.filter((a) => a.id !== id))}
        onSend={handleSend}
        activeCitationId={activeCitation?.id ?? null}
        onSelectCitation={handleSelectCitation}
        theme={theme}
        onToggleTheme={() => setTheme((t) => (t === 'dark' ? 'light' : 'dark'))}
        showSidebarBtn={!sidebarOpen}
        onOpenSidebar={() => setSidebarOpen(true)}
        inspectorOpen={inspectorOpen}
        onToggleInspector={() => setInspectorOpen((v) => !v)}
      />

      {inspectorOpen && (
        <InspectorPanel
          tab={inspectorTab}
          onTabChange={setInspectorTab}
          citation={activeCitation}
          sourcePreview={sourcePreview}
          config={config}
          onConfigChange={setConfig}
          onClose={() => setInspectorOpen(false)}
        />
      )}
    </div>
  );
}

export default App;
