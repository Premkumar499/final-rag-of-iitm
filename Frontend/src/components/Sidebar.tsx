import React, { useRef, useState } from 'react';
import {
  Layers,
  MessageSquare,
  Plus,
  Search,
  Trash2,
  UploadCloud,
  PanelLeftClose,
} from 'lucide-react';
import { Conversation, KnowledgeSource } from '../types';
import { ModalityBadge } from './ModalityBadge';

interface SidebarProps {
  sources: KnowledgeSource[];
  conversations: Conversation[];
  activeConversationId: string;
  onNewChat: () => void;
  onSelectConversation: (id: string) => void;
  onToggleSource: (id: string) => void;
  onDeleteSource: (id: string) => void;
  onInspectSource: (source: KnowledgeSource) => void;
  onUploadFiles: (files: FileList) => void;
  onClose: () => void;
}

export function Sidebar({
  sources,
  conversations,
  activeConversationId,
  onNewChat,
  onSelectConversation,
  onToggleSource,
  onDeleteSource,
  onInspectSource,
  onUploadFiles,
  onClose,
}: SidebarProps) {
  const [search, setSearch] = useState('');
  const [isDragging, setIsDragging] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const selectedCount = sources.filter((s) => s.selected).length;
  const filteredSources = sources.filter(
    (s) =>
      s.name.toLowerCase().includes(search.toLowerCase()) ||
      s.modality.toLowerCase().includes(search.toLowerCase())
  );

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(false);
    if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
      onUploadFiles(e.dataTransfer.files);
    }
  };

  return (
    <aside className="sidebar">
      <div className="sidebar__header">
        <div className="brand">
          <div className="brand__logo">
            <Layers size={17} />
          </div>
          <div>
            <div className="brand__name">PrismRAG</div>
            <div className="brand__tag">Multimodal Studio</div>
          </div>
        </div>
        <button className="icon-btn" onClick={onClose} title="Collapse sidebar">
          <PanelLeftClose size={16} />
        </button>
      </div>

      <div className="sidebar__action">
        <button className="btn-primary" onClick={onNewChat}>
          <Plus size={15} />
          <span>New Query</span>
        </button>
      </div>

      <div className="sidebar__section sidebar__section--grow">
        <div className="sidebar__section-head">
          <span className="sidebar__label">Knowledge Base</span>
          <span className="sidebar__count">
            {selectedCount}/{sources.length} active
          </span>
        </div>

        <div
          className={`dropzone ${isDragging ? 'dropzone--active' : ''}`}
          onClick={() => fileInputRef.current?.click()}
          onDragOver={(e) => {
            e.preventDefault();
            setIsDragging(true);
          }}
          onDragLeave={() => setIsDragging(false)}
          onDrop={handleDrop}
        >
          <div className="dropzone__icon">
            <UploadCloud size={16} />
          </div>
          <div>
            <div className="dropzone__title">Drop files to index</div>
            <div className="dropzone__sub">PDF, Image, CSV, Audio, Video</div>
          </div>
          <input
            ref={fileInputRef}
            type="file"
            multiple
            hidden
            accept=".pdf,.txt,.md,.png,.jpg,.jpeg,.webp,.csv,.xlsx,.mp3,.wav,.m4a,.mp4,.webm"
            onChange={(e) => {
              if (e.target.files && e.target.files.length > 0) {
                onUploadFiles(e.target.files);
                e.target.value = '';
              }
            }}
          />
        </div>

        <div className="search-box">
          <Search size={13} className="search-box__icon" />
          <input
            className="search-box__input"
            placeholder="Filter sources..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>

        <div className="source-list">
          {filteredSources.map((source) => (
            <div
              key={source.id}
              className={`source-item ${source.selected ? 'source-item--selected' : ''}`}
            >
              <input
                type="checkbox"
                className="source-item__check"
                checked={source.selected}
                onChange={() => onToggleSource(source.id)}
                title="Include in retrieval scope"
              />
              <div className="source-item__body" onClick={() => onInspectSource(source)}>
                <div className="source-item__name" title={source.name}>
                  {source.name}
                </div>
                <div className="source-item__meta">
                  <ModalityBadge modality={source.modality} compact />
                  <span>{source.chunks} chunks</span>
                  <span
                    className={`status-dot ${source.status === 'processing' ? 'status-dot--processing' : ''}`}
                    title={source.status}
                  />
                </div>
              </div>
              <button
                className="icon-btn source-item__del"
                onClick={() => onDeleteSource(source.id)}
                title="Remove source"
              >
                <Trash2 size={13} />
              </button>
            </div>
          ))}
          {filteredSources.length === 0 && (
            <div className="evidence-empty" style={{ padding: '20px 8px' }}>
              No matching sources found.
            </div>
          )}
        </div>
      </div>

      <div className="sidebar__section">
        <div className="sidebar__section-head">
          <span className="sidebar__label">Recent Sessions</span>
        </div>
        <div className="conv-list">
          {conversations.map((conv) => (
            <button
              key={conv.id}
              className={`conv-item ${conv.id === activeConversationId ? 'conv-item--active' : ''}`}
              onClick={() => onSelectConversation(conv.id)}
            >
              <MessageSquare size={14} style={{ flexShrink: 0, opacity: 0.7 }} />
              <span className="conv-item__title">{conv.title}</span>
            </button>
          ))}
        </div>
      </div>
    </aside>
  );
}
