export interface ArtifactStatus {
  exists: boolean
  path: string
}

export interface HealthResponse {
  status: string
  ready_for_rag: boolean
  artifacts: {
    chunks_jsonl: ArtifactStatus
    chroma_dir: ArtifactStatus
    document_inventory: ArtifactStatus
  }
  pdf_count: number
  pdfs: string[]
}

export interface CalculationStep {
  type: 'equation' | 'note'
  label: string
  detail: string
}

export interface Citation {
  rank: number
  chunk_id: string
  evidence_id: string
  document_id: string
  pdf_page: number
  selected: boolean
  has_bbox: boolean
  snippet: string
}

export interface HighlightedPage {
  document_id: string
  pdf_page: number
  ranks: number[]
  evidence_ids: string[]
  bbox_count: number
  caption: string
  image_data_url: string
}

export interface VerificationResult {
  verified: boolean
  decision: string
  reason: string
  unsupported_numbers: string[]
  unsupported_units: string[]
  invalid_citations: number[]
  citation_count?: number
}

export interface ConflictItem {
  period: string
  documents: string[]
  distinct_values_count: number
}

export interface FlowStep {
  id: string
  title: string
  status: 'done' | 'warning' | 'skipped'
  duration_ms?: number
  summary: string
  details: Record<string, unknown>
}

export interface PipelineFlow {
  total_ms: number
  is_multi_part: boolean
  query_analysis: {
    raw_query: string
    clean_query: string
    sub_queries: string[]
    table_refs: string[]
    chart_refs: string[]
    periods: string[]
    document_id: string | null
    is_standalone: boolean
    needs_prior_context: boolean
  }
  steps: FlowStep[]
}

export interface AskResponse {
  query: string
  answer: string
  reasoning: string
  think_trace: string
  selected_ranks: number[]
  calculations: CalculationStep[]
  citations: Citation[]
  verification: VerificationResult
  conflicts: ConflictItem[]
  image_text: string
  image_filename: string | null
  highlighted_pages: HighlightedPage[]
  pipeline_flow: PipelineFlow
}

export interface ChatMessage {
  id: string
  role: 'user' | 'assistant'
  content: string
  timestamp: string
  topK?: number
  imagePreviewUrl?: string
  imageName?: string
  response?: AskResponse
  error?: string
}

export interface Conversation {
  id: string
  title: string
  createdAt: string
  messages: ChatMessage[]
}
