import { Citation, KnowledgeSource, Message, Modality, RetrievalConfig } from '../types';

export interface QueryPayload {
  query: string;
  activeSourceIds: string[];
  modalities: Modality[];
  config: RetrievalConfig;
  attachmentNames: string[];
}

export async function runRagQuery(
  payload: QueryPayload,
  sources: KnowledgeSource[]
): Promise<Message> {
  if (!payload.config.demoMode && payload.config.apiBaseUrl) {
    const response = await fetch(`${payload.config.apiBaseUrl.replace(/\/$/, '')}/api/query`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        query: payload.query,
        source_ids: payload.activeSourceIds,
        modalities: payload.modalities,
        top_k: payload.config.topK,
        min_score: payload.config.minScore,
        mode: payload.config.mode,
        reranker: payload.config.reranker,
      }),
    });

    if (!response.ok) {
      throw new Error(`Backend responded with HTTP ${response.status}`);
    }

    const data = await response.json();
    return {
      id: `msg-${Date.now()}`,
      role: 'assistant',
      content: data.answer ?? 'No answer returned from backend.',
      timestamp: formatTime(),
      citations: data.citations ?? [],
      latencyMs: data.latency_ms,
      modalitiesUsed: data.modalities_used ?? payload.modalities,
    };
  }

  // Demo mode: simulate realistic retrieval latency and grounded multimodal citations
  const delay = payload.config.reranker ? 720 : 410;
  await new Promise((resolve) => setTimeout(resolve, delay));

  const eligibleSources = sources.filter(
    (s) => s.selected && payload.modalities.includes(s.modality)
  );
  const picked = (eligibleSources.length ? eligibleSources : sources).slice(
    0,
    Math.min(payload.config.topK, 3)
  );

  const citations: Citation[] = picked.map((source, idx) =>
    buildMockCitation(source, idx + 1, payload.query)
  );

  const qLower = payload.query.toLowerCase();
  const focusHint =
    qLower.includes('latency') || qLower.includes('benchmark') || qLower.includes('table')
      ? 'Cross-checking the benchmark CSV and architecture report confirms that **Hybrid + Rerank** consistently achieves the best Recall@5 (91.8%) at ~248 ms p95 latency.'
      : qLower.includes('diagram') || qLower.includes('image') || qLower.includes('pipeline')
        ? 'Inspecting the visual ingestion pipeline shows two parallel branches — **Text/OCR** and **Vision-Language Region Crops** — fused via Reciprocal Rank Fusion before final generation.'
        : qLower.includes('audio') || qLower.includes('meeting') || qLower.includes('review')
          ? 'From the transcribed review sync, the team prioritized keeping reranker overhead under **400 ms p95** while chunking slide decks by semantic layout rather than fixed token windows.'
          : `Based on your **${picked.length} selected source${picked.length === 1 ? '' : 's'}** using **${payload.config.mode}** retrieval${payload.config.reranker ? ' with cross-encoder reranking' : ''}, here is a synthesized multimodal answer for your query.`;

  const attachmentLine =
    payload.attachmentNames.length > 0
      ? `\n\n• **Attached Input:** Included ${payload.attachmentNames.map((n) => `\`${n}\``).join(', ')} in the cross-modal query context.`
      : '';

  const bulletLines = citations
    .map((c) => `• **${c.sourceName}** (${c.locator}) — ${c.excerpt} [${c.index}]`)
    .join('\n\n');

  return {
    id: `msg-${Date.now()}`,
    role: 'assistant',
    timestamp: formatTime(),
    latencyMs: delay + Math.floor(Math.random() * 140),
    modalitiesUsed: Array.from(new Set(citations.map((c) => c.modality))),
    citations,
    content: `${focusHint}${attachmentLine}\n\n${bulletLines}\n\n*Demo Mode is active. Switch to Live Backend in Settings to query your \`${payload.config.apiBaseUrl}\` service.*`,
  };
}

function buildMockCitation(source: KnowledgeSource, index: number, query: string): Citation {
  const keywords = query
    .split(/\s+/)
    .map((w) => w.replace(/[^a-zA-Z0-9]/g, ''))
    .filter((w) => w.length > 4)
    .slice(0, 3);

  const locatorByModality: Record<Modality, string> = {
    pdf: `Page ${4 + index * 3} · §2.${index}`,
    image: `Region ${String.fromCharCode(64 + index)}${index}`,
    audio: `0${index}:12 – 0${index}:54`,
    video: `0${index}:40 (Keyframe)`,
    table: `Rows ${index * 10}–${index * 10 + 5}`,
  };

  return {
    id: `cit-${Date.now()}-${index}`,
    index,
    sourceId: source.id,
    sourceName: source.name,
    modality: source.modality,
    score: Number((0.95 - index * 0.045).toFixed(2)),
    locator: locatorByModality[source.modality],
    excerpt: source.summary,
    highlightTerms: keywords.length ? keywords : ['multimodal', 'retrieval'],
    ...(source.modality === 'table'
      ? {
          tablePreview: {
            headers: ['Config', 'Recall@5', 'Precision', 'p95'],
            rows: [
              ['Vector Only', '0.742', '0.688', '136 ms'],
              ['Hybrid RRF', '0.864', '0.819', '159 ms'],
              ['Hybrid + Rerank', '0.918', '0.874', '248 ms'],
            ],
          },
        }
      : {}),
    ...(source.modality === 'image'
      ? {
          imageRegion: {
            label: 'Detected Diagram Region',
            x: 18,
            y: 22,
            w: 62,
            h: 48,
            caption: `Matched visual region in ${source.name} against the semantic query.`,
          },
        }
      : {}),
  };
}

export function detectModality(fileName: string): Modality {
  const ext = fileName.split('.').pop()?.toLowerCase() ?? '';
  if (['png', 'jpg', 'jpeg', 'webp', 'gif', 'svg'].includes(ext)) return 'image';
  if (['mp3', 'wav', 'm4a', 'ogg', 'flac'].includes(ext)) return 'audio';
  if (['mp4', 'webm', 'mov', 'mkv'].includes(ext)) return 'video';
  if (['csv', 'tsv', 'xlsx', 'xls', 'json'].includes(ext)) return 'table';
  return 'pdf';
}

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function formatTime(): string {
  return new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', hour12: false });
}
