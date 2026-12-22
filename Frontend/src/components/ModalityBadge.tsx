import { FileText, Image as ImageIcon, Mic, Video, Table2, type LucideIcon } from 'lucide-react';
import { Modality } from '../types';

export const MODALITY_META: Record<
  Modality,
  { label: string; short: string; color: string; bg: string; icon: LucideIcon }
> = {
  pdf: {
    label: 'PDF / Docs',
    short: 'PDF',
    color: 'var(--mod-pdf)',
    bg: 'var(--mod-pdf-bg)',
    icon: FileText,
  },
  image: {
    label: 'Images',
    short: 'IMG',
    color: 'var(--mod-image)',
    bg: 'var(--mod-image-bg)',
    icon: ImageIcon,
  },
  table: {
    label: 'Tables / CSV',
    short: 'CSV',
    color: 'var(--mod-table)',
    bg: 'var(--mod-table-bg)',
    icon: Table2,
  },
  audio: {
    label: 'Audio',
    short: 'AUD',
    color: 'var(--mod-audio)',
    bg: 'var(--mod-audio-bg)',
    icon: Mic,
  },
  video: {
    label: 'Video',
    short: 'VID',
    color: 'var(--mod-video)',
    bg: 'var(--mod-video-bg)',
    icon: Video,
  },
};

export const ALL_MODALITIES: Modality[] = ['pdf', 'image', 'table', 'audio', 'video'];

interface ModalityBadgeProps {
  modality: Modality;
  compact?: boolean;
}

export function ModalityBadge({ modality, compact = false }: ModalityBadgeProps) {
  const meta = MODALITY_META[modality];
  const Icon = meta.icon;

  return (
    <span
      className={`modality-badge ${compact ? 'modality-badge--compact' : ''}`}
      style={{ color: meta.color, backgroundColor: meta.bg }}
    >
      <Icon size={compact ? 11 : 12} />
      <span>{meta.short}</span>
    </span>
  );
}
