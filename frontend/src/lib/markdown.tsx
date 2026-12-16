import React from 'react';

/**
 * Lightweight, safe editorial Markdown renderer with zero external runtime dependencies.
 * Supports headings, paragraphs, bold, italic, inline code, fenced code blocks,
 * bullet & numbered lists, blockquotes, horizontal rules, and simple tables.
 */
function renderInline(text: string): React.ReactNode[] {
  const nodes: React.ReactNode[] = [];
  const tokenRegex =
    /(`[^`]+`|\*\*[^*]+\*\*|__[^_]+__|\*[^*]+\*|\[([^\]]+)\]\((https?:\/\/[^\s)]+|\/api\/[^\s)]+)\))/g;

  let lastIdx = 0;
  let match: RegExpExecArray | null;
  let keyIdx = 0;

  while ((match = tokenRegex.exec(text)) !== null) {
    if (match.index > lastIdx) {
      nodes.push(text.slice(lastIdx, match.index));
    }

    const full = match[0];
    if (full.startsWith('`') && full.endsWith('`')) {
      nodes.push(
        <code
          key={`c-${keyIdx++}`}
          className="rounded bg-[#F1EFEA] px-1.5 py-0.5 font-mono text-[0.84em] text-[#255E57]"
        >
          {full.slice(1, -1)}
        </code>,
      );
    } else if (
      (full.startsWith('**') && full.endsWith('**')) ||
      (full.startsWith('__') && full.endsWith('__'))
    ) {
      nodes.push(
        <strong key={`b-${keyIdx++}`} className="font-semibold text-[#18181B]">
          {full.slice(2, -2)}
        </strong>,
      );
    } else if (full.startsWith('*') && full.endsWith('*')) {
      nodes.push(
        <em key={`i-${keyIdx++}`} className="italic text-[#3F3F46]">
          {full.slice(1, -1)}
        </em>,
      );
    } else if (full.startsWith('[')) {
      const label = match[2];
      const href = match[3];
      nodes.push(
        <a
          key={`a-${keyIdx++}`}
          href={href}
          target="_blank"
          rel="noopener noreferrer"
          className="font-medium text-[#255E57] underline decoration-[#255E57]/35 underline-offset-2 hover:decoration-[#255E57]"
        >
          {label}
        </a>,
      );
    }

    lastIdx = match.index + full.length;
  }

  if (lastIdx < text.length) {
    nodes.push(text.slice(lastIdx));
  }

  return nodes;
}

export const MarkdownContent: React.FC<{ content: string; className?: string }> = ({
  content,
  className = '',
}) => {
  if (!content.trim()) return null;

  const lines = content.replace(/\r\n/g, '\n').split('\n');
  const blocks: React.ReactNode[] = [];
  let i = 0;
  let blockKey = 0;

  while (i < lines.length) {
    const line = lines[i];

    // Skip empty lines
    if (!line.trim()) {
      i++;
      continue;
    }

    // Fenced code block
    if (line.trim().startsWith('```')) {
      const lang = line.trim().slice(3).trim();
      const codeLines: string[] = [];
      i++;
      while (i < lines.length && !lines[i].trim().startsWith('```')) {
        codeLines.push(lines[i]);
        i++;
      }
      i++; // skip closing fence
      blocks.push(
        <div
          key={`code-${blockKey++}`}
          className="my-3 overflow-hidden rounded-lg border border-[#E7E5E0] bg-[#18181B]"
        >
          {lang && (
            <div className="border-b border-white/10 px-3 py-1 font-mono text-[11px] uppercase tracking-wider text-zinc-400">
              {lang}
            </div>
          )}
          <pre className="overflow-x-auto p-3 font-mono text-xs leading-relaxed text-zinc-100">
            <code>{codeLines.join('\n')}</code>
          </pre>
        </div>,
      );
      continue;
    }

    // Horizontal rule
    if (/^(\s*[-*_]\s*){3,}$/.test(line)) {
      blocks.push(<hr key={`hr-${blockKey++}`} className="my-3 border-[#E7E5E0]" />);
      i++;
      continue;
    }

    // Headings
    const headingMatch = line.match(/^(#{1,4})\s+(.+)$/);
    if (headingMatch) {
      const level = headingMatch[1].length;
      const text = headingMatch[2].trim();
      const styles =
        level === 1
          ? 'mt-4 mb-2 text-base font-bold text-[#18181B]'
          : level === 2
            ? 'mt-3.5 mb-1.5 text-[15px] font-semibold text-[#18181B]'
            : 'mt-3 mb-1 text-sm font-semibold text-[#27272A]';
      blocks.push(
        <div key={`h-${blockKey++}`} className={styles}>
          {renderInline(text)}
        </div>,
      );
      i++;
      continue;
    }

    // Blockquote
    if (line.trim().startsWith('>')) {
      const quoteLines: string[] = [];
      while (i < lines.length && lines[i].trim().startsWith('>')) {
        quoteLines.push(lines[i].trim().replace(/^>\s?/, ''));
        i++;
      }
      blocks.push(
        <blockquote
          key={`q-${blockKey++}`}
          className="my-2.5 border-l-2 border-[#C26B3F] bg-[#FBF1EB]/50 py-1.5 pl-3 pr-2 text-[13.5px] text-[#3F3F46]"
        >
          {quoteLines.map((ql, idx) => (
            <p key={idx} className={idx > 0 ? 'mt-1' : ''}>
              {renderInline(ql)}
            </p>
          ))}
        </blockquote>,
      );
      continue;
    }

    // Markdown table
    if (
      line.includes('|') &&
      i + 1 < lines.length &&
      /^\s*\|?[\s:-]+\|[\s|:-]+\s*$/.test(lines[i + 1])
    ) {
      const parseRow = (row: string) =>
        row
          .trim()
          .replace(/^\|/, '')
          .replace(/\|$/, '')
          .split('|')
          .map((c) => c.trim());

      const headers = parseRow(line);
      i += 2; // skip header & separator
      const rows: string[][] = [];
      while (i < lines.length && lines[i].includes('|') && lines[i].trim()) {
        rows.push(parseRow(lines[i]));
        i++;
      }
      blocks.push(
        <div
          key={`tbl-${blockKey++}`}
          className="my-3 overflow-x-auto rounded-lg border border-[#E7E5E0]"
        >
          <table className="min-w-full border-collapse text-left text-xs">
            <thead className="bg-[#F4F2EC] text-[#18181B]">
              <tr>
                {headers.map((h, idx) => (
                  <th key={idx} className="border-b border-[#E7E5E0] px-3 py-2 font-semibold">
                    {renderInline(h)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-[#E7E5E0]/70 bg-white">
              {rows.map((r, rIdx) => (
                <tr key={rIdx} className="hover:bg-[#FAF9F6]">
                  {r.map((cell, cIdx) => (
                    <td key={cIdx} className="px-3 py-1.5 text-[#3F3F46]">
                      {renderInline(cell)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>,
      );
      continue;
    }

    // Unordered list
    if (/^\s*[-*•]\s+/.test(line)) {
      const items: string[] = [];
      while (i < lines.length && /^\s*[-*•]\s+/.test(lines[i])) {
        items.push(lines[i].replace(/^\s*[-*•]\s+/, '').trim());
        i++;
      }
      blocks.push(
        <ul key={`ul-${blockKey++}`} className="my-2 space-y-1.5 pl-4">
          {items.map((item, idx) => (
            <li key={idx} className="list-disc text-[14px] leading-relaxed text-[#27272A]">
              {renderInline(item)}
            </li>
          ))}
        </ul>,
      );
      continue;
    }

    // Ordered list
    if (/^\s*\d+[.)]\s+/.test(line)) {
      const items: string[] = [];
      while (i < lines.length && /^\s*\d+[.)]\s+/.test(lines[i])) {
        items.push(lines[i].replace(/^\s*\d+[.)]\s+/, '').trim());
        i++;
      }
      blocks.push(
        <ol key={`ol-${blockKey++}`} className="my-2 space-y-1.5 pl-5">
          {items.map((item, idx) => (
            <li key={idx} className="list-decimal text-[14px] leading-relaxed text-[#27272A]">
              {renderInline(item)}
            </li>
          ))}
        </ol>,
      );
      continue;
    }

    // Regular paragraph
    const paraLines: string[] = [line.trim()];
    i++;
    while (
      i < lines.length &&
      lines[i].trim() &&
      !/^(#{1,4}\s|```|>|\s*[-*•]\s|\s*\d+[.)]\s|(\s*[-*_]\s*){3,}$)/.test(lines[i])
    ) {
      paraLines.push(lines[i].trim());
      i++;
    }
    blocks.push(
      <p key={`p-${blockKey++}`} className="my-2 text-[14px] leading-relaxed text-[#27272A]">
        {renderInline(paraLines.join(' '))}
      </p>,
    );
  }

  return <div className={`studio-markdown ${className}`}>{blocks}</div>;
};
