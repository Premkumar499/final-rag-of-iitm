export type Modality = 'pdf' | 'image' | 'audio' | 'video' | 'table';

export type SourceStatus = 'indexed' | 'processing' | 'error';

export interface KnowledgeSource {
  id: string;
  name: string;
  modality: Modality;
  size: string;
  chunks: number;
  status: SourceStatus;
  selected: boolean;
  addedAt: string;
  previewUrl?: string;
  summary: string;
  pages?: number;
  duration?: string;
  rows?: number;
}

export interface Citation {
  id: string;
  index: number;
  sourceId: string;
  sourceName: string;
  modality: Modality;
  score: number;
  locator: string; // e.g., "Page 14", "02:34 - 03:12", "Rows 42-48", "Region B2"
  excerpt: string;
  highlightTerms: string[];
  tablePreview?: {
    headers: string[];
    rows: string[][];
  };
  imageRegion?: {
    label: string;
    x: number;
    y: number;
    w: number;
    h: number;
    caption: string;
  };
}

export interface Attachment {
  id: string;
  name: string;
  modality: Modality;
  size: string;
  previewUrl?: string;
}

export interface Message {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  timestamp: string;
  citations?: Citation[];
  attachments?: Attachment[];
  latencyMs?: number;
  modalitiesUsed?: Modality[];
}

export interface Conversation {
  id: string;
  title: string;
  updatedAt: string;
  messages: Message[];
}

export interface RetrievalConfig {
  topK: number;
  minScore: number;
  mode: 'hybrid' | 'vector' | 'keyword';
  reranker: boolean;
  embeddingModel: string;
  apiBaseUrl: string;
  demoMode: boolean;
}
