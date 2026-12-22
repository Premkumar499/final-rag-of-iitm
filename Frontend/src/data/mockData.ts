import { Conversation, KnowledgeSource, RetrievalConfig } from '../types';

export const DEFAULT_CONFIG: RetrievalConfig = {
  topK: 6,
  minScore: 0.65,
  mode: 'hybrid',
  reranker: true,
  embeddingModel: 'clip-vit-l-14 + bge-m3',
  apiBaseUrl: 'http://localhost:8000',
  demoMode: true,
};

export const INITIAL_SOURCES: KnowledgeSource[] = [
  {
    id: 'src-1',
    name: 'Q3_Product_Architecture_Report.pdf',
    modality: 'pdf',
    size: '4.2 MB',
    chunks: 84,
    status: 'indexed',
    selected: true,
    addedAt: '2m ago',
    pages: 32,
    summary: 'System architecture overview, latency benchmarks, hybrid retrieval pipeline design, and cost projections.',
  },
  {
    id: 'src-2',
    name: 'rag_pipeline_diagram.png',
    modality: 'image',
    size: '1.8 MB',
    chunks: 12,
    status: 'indexed',
    selected: true,
    addedAt: '14m ago',
    summary: 'High-resolution architecture flowchart covering ingestion, cross-modal embeddings, reranking, and generation.',
  },
  {
    id: 'src-3',
    name: 'benchmark_metrics_2026.csv',
    modality: 'table',
    size: '620 KB',
    chunks: 28,
    status: 'indexed',
    selected: true,
    addedAt: '1h ago',
    rows: 1420,
    summary: 'Precision@K, Recall@K, MRR, and p95 latency across vector-only vs. hybrid multimodal retrieval configs.',
  },
  {
    id: 'src-4',
    name: 'design_review_sync.mp3',
    modality: 'audio',
    size: '18.4 MB',
    chunks: 41,
    status: 'indexed',
    selected: true,
    addedAt: '3h ago',
    duration: '24:18',
    summary: 'Engineering discussion on chunking strategies for slide decks, audio diarization, and reranker latency budgets.',
  },
  {
    id: 'src-5',
    name: 'product_walkthrough_demo.mp4',
    modality: 'video',
    size: '42.6 MB',
    chunks: 63,
    status: 'indexed',
    selected: false,
    addedAt: 'Yesterday',
    duration: '11:45',
    summary: 'Screen-recorded demo showing keyframe extraction, OCR fallback on dense charts, and inline citation jumps.',
  },
];

export const INITIAL_CONVERSATIONS: Conversation[] = [
  {
    id: 'conv-1',
    title: 'Hybrid retrieval latency & accuracy',
    updatedAt: 'Just now',
    messages: [
      {
        id: 'm-1',
        role: 'user',
        content: 'How does hybrid multimodal retrieval compare to vector-only search across our PDF, diagram, and benchmark CSV?',
        timestamp: '14:52',
      },
      {
        id: 'm-2',
        role: 'assistant',
        timestamp: '14:52',
        latencyMs: 684,
        modalitiesUsed: ['pdf', 'table', 'image', 'audio'],
        content:
          'Hybrid retrieval (dense cross-modal vectors + BM25 lexical matching with a cross-encoder reranker) delivers the strongest balance of accuracy and latency across all indexed modalities:\n\n' +
          '• **Retrieval Accuracy:** Recall@5 improves from **74.2% → 91.8%** when combining text embeddings with vision-language embeddings and lexical reranking [1]. Exact error codes and model names in dense tables benefit most from BM25 fusion [2].\n\n' +
          '• **Latency Trade-off:** Enabling the second-stage reranker adds ~112 ms at p95, bringing end-to-end retrieval to **248 ms** — well inside the 400 ms budget agreed on during the design review sync [3].\n\n' +
          '• **Visual Pipeline Routing:** Diagrams and slide figures are indexed separately as region crops alongside OCR captions, allowing visual queries to match layout labels directly without degrading prose chunks [4].',
        citations: [
          {
            id: 'c-1',
            index: 1,
            sourceId: 'src-3',
            sourceName: 'benchmark_metrics_2026.csv',
            modality: 'table',
            score: 0.96,
            locator: 'Rows 14–18',
            excerpt: 'Hybrid + Rerank achieves 0.918 Recall@5 and 0.874 MRR versus 0.742 Recall@5 for dense vector-only retrieval.',
            highlightTerms: ['0.918', 'Recall@5', 'Hybrid + Rerank'],
            tablePreview: {
              headers: ['Strategy', 'Recall@5', 'MRR', 'p95 (ms)'],
              rows: [
                ['BM25 Only', '0.681', '0.612', '48'],
                ['Dense Vector', '0.742', '0.695', '136'],
                ['Hybrid (RRF)', '0.864', '0.811', '159'],
                ['Hybrid + Rerank', '0.918', '0.874', '248'],
              ],
            },
          },
          {
            id: 'c-2',
            index: 2,
            sourceId: 'src-1',
            sourceName: 'Q3_Product_Architecture_Report.pdf',
            modality: 'pdf',
            score: 0.93,
            locator: 'Page 14 · §3.2',
            excerpt:
              'Dense embeddings compress exact identifiers such as part numbers, SKU codes, and table column headers. Reciprocal Rank Fusion (RRF) with sparse BM25 scores recovers these high-precision hits with minimal overhead.',
            highlightTerms: ['Reciprocal Rank Fusion', 'BM25', 'exact identifiers'],
          },
          {
            id: 'c-3',
            index: 3,
            sourceId: 'src-4',
            sourceName: 'design_review_sync.mp3',
            modality: 'audio',
            score: 0.88,
            locator: '08:14 – 09:02',
            excerpt:
              'Speaker 2 (Maya): "As long as retrieval stays under 400 milliseconds at p95, we should definitely keep the cross-encoder reranker enabled by default for multimodal queries."',
            highlightTerms: ['400 milliseconds', 'cross-encoder reranker'],
          },
          {
            id: 'c-4',
            index: 4,
            sourceId: 'src-2',
            sourceName: 'rag_pipeline_diagram.png',
            modality: 'image',
            score: 0.85,
            locator: 'Region B2 · Indexer',
            excerpt:
              'Visual Ingestion Branch: extracts figure bounding boxes, generates dense CLIP-style embeddings, and pairs each region with structured OCR captions before merging into the unified vector index.',
            highlightTerms: ['Visual Ingestion Branch', 'CLIP-style embeddings', 'OCR captions'],
            imageRegion: {
              label: 'Dual-Path Cross-Modal Indexer',
              x: 24,
              y: 30,
              w: 52,
              h: 42,
              caption: 'Detected figure region showing Text + Vision dual embedding fusion into RRF Reranker.',
            },
          },
        ],
      },
    ],
  },
  {
    id: 'conv-2',
    title: 'Slide deck & audio chunking notes',
    updatedAt: '2h ago',
    messages: [],
  },
];

export const STARTER_PROMPTS = [
  {
    title: 'Compare benchmarks',
    prompt: 'Compare Recall@5 and p95 latency across vector-only and hybrid retrieval configs.',
    modality: 'table' as const,
  },
  {
    title: 'Explain pipeline diagram',
    prompt: 'Walk me through the dual-path ingestion flow shown in rag_pipeline_diagram.png.',
    modality: 'image' as const,
  },
  {
    title: 'Summarize design review',
    prompt: 'What latency budget and chunking decisions were made in design_review_sync.mp3?',
    modality: 'audio' as const,
  },
  {
    title: 'Extract PDF architecture',
    prompt: 'Summarize the key recommendations from Q3_Product_Architecture_Report.pdf.',
    modality: 'pdf' as const,
  },
];
