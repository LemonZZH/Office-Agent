import React from 'react';
import { FileSpreadsheet, FileText, Presentation, SlidersHorizontal } from 'lucide-react';
import type { ArtifactType, ConcreteArtifactType, StudioTemplate, TemplatePalette } from '../types/studio';

export function getArtifactMeta(type?: string | null): {
  label: string;
  short: string;
  bg: string;
  text: string;
  border: string;
  dot: string;
  hex: string;
} {
  const norm = (type ?? 'auto').toLowerCase();
  if (norm === 'pptx') {
    return {
      label: '演示文稿',
      short: 'PPTX',
      bg: 'bg-[#FFF3ED]',
      text: 'text-[#C2410C]',
      border: 'border-[#C2410C]/20',
      dot: 'bg-[#C2410C]',
      hex: '#C2410C',
    };
  }
  if (norm === 'docx') {
    return {
      label: '文档方案',
      short: 'DOCX',
      bg: 'bg-[#EFF4FF]',
      text: 'text-[#1D4ED8]',
      border: 'border-[#1D4ED8]/20',
      dot: 'bg-[#1D4ED8]',
      hex: '#1D4ED8',
    };
  }
  if (norm === 'xlsx') {
    return {
      label: '电子表格',
      short: 'XLSX',
      bg: 'bg-[#ECFDF5]',
      text: 'text-[#047857]',
      border: 'border-[#047857]/20',
      dot: 'bg-[#047857]',
      hex: '#047857',
    };
  }
  return {
    label: '自动判断',
    short: 'AUTO',
    bg: 'bg-[#F3F4F6]',
    text: 'text-[#525866]',
    border: 'border-black/10',
    dot: 'bg-[#525866]',
    hex: '#525866',
  };
}

export const ArtifactIcon: React.FC<{ type?: string | null; className?: string }> = ({
  type,
  className = 'h-3.5 w-3.5',
}) => {
  const norm = (type ?? 'auto').toLowerCase();
  if (norm === 'pptx') return <Presentation className={className} />;
  if (norm === 'docx') return <FileText className={className} />;
  if (norm === 'xlsx') return <FileSpreadsheet className={className} />;
  return <SlidersHorizontal className={className} />;
};

export const ArtifactBadge: React.FC<{
  type?: ArtifactType | ConcreteArtifactType | string | null;
  size?: 'xs' | 'sm';
  showIcon?: boolean;
}> = ({ type, size = 'xs', showIcon = false }) => {
  const meta = getArtifactMeta(type);
  return (
    <span
      className={`inline-flex shrink-0 items-center gap-1 whitespace-nowrap rounded font-mono font-medium tracking-tight ${meta.bg} ${meta.text} ${
        size === 'xs' ? 'px-1.5 py-0.5 text-[10px]' : 'px-2 py-0.5 text-[11px]'
      }`}
    >
      {showIcon && <ArtifactIcon type={type} className="h-3 w-3 shrink-0" />}
      {meta.short}
    </span>
  );
};

export function extractTemplateColors(tpl: StudioTemplate): {
  bg: string;
  surface: string;
  primary: string;
  accent: string;
  text: string;
  muted: string;
  isDark: boolean;
} {
  const p: TemplatePalette = tpl.palette ?? tpl.theme ?? {};
  const bg = p.bg || (tpl.artifact_type === 'pptx' ? '#F8FAFC' : '#FFFFFF');
  const primary = p.primary || p.table_header_bg || p.header_bg || '#1D4ED8';
  const accent = p.accent || p.callout_border || p.accent_bg || '#C2410C';
  const surface = p.surface || p.table_stripe_bg || p.zebra_bg || '#F3F4F6';
  const isDark = isHexDark(bg);
  const text = p.text || (isDark ? '#F8FAFC' : '#0F1115');
  const muted = p.muted || (isDark ? '#94A3B8' : '#525866');
  return { bg, surface, primary, accent, text, muted, isDark };
}

export function isHexDark(hex: string): boolean {
  const cleaned = hex.replace('#', '').trim();
  if (cleaned.length !== 6) return false;
  const r = parseInt(cleaned.slice(0, 2), 16);
  const g = parseInt(cleaned.slice(2, 4), 16);
  const b = parseInt(cleaned.slice(4, 6), 16);
  if (Number.isNaN(r) || Number.isNaN(g) || Number.isNaN(b)) return false;
  const luminance = (0.299 * r + 0.587 * g + 0.114 * b) / 255;
  return luminance < 0.42;
}

export function formatBytes(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes <= 0) return '0 B';
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function formatRelativeTime(iso?: string): string {
  if (!iso) return '';
  const ts = Date.parse(iso);
  if (Number.isNaN(ts)) return '';
  const diffSec = Math.floor((Date.now() - ts) / 1000);
  if (diffSec < 60) return '刚刚';
  if (diffSec < 3600) return `${Math.floor(diffSec / 60)} 分钟前`;
  if (diffSec < 86400) return `${Math.floor(diffSec / 3600)} 小时前`;
  const d = new Date(ts);
  return `${d.getMonth() + 1}/${d.getDate()}`;
}
