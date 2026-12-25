import React, { useState } from 'react';
import { BookmarkCheck, Check, Loader2, X } from 'lucide-react';
import type { MemorySuggestion } from '../types/studio';

interface MemorySuggestionCardProps {
  suggestion: MemorySuggestion;
  onAccept: (suggestion: MemorySuggestion) => Promise<void>;
  onDismiss: (suggestionId: string) => void;
}

export const MemorySuggestionCard: React.FC<MemorySuggestionCardProps> = ({
  suggestion,
  onAccept,
  onDismiss,
}) => {
  const [saving, setSaving] = useState(false);

  if (suggestion.status === 'dismissed') return null;

  const isSaved = suggestion.status === 'saved';
  const isAvoid = suggestion.polarity === 'avoid';

  const handleSave = async () => {
    if (saving || isSaved) return;
    setSaving(true);
    try {
      await onAccept(suggestion);
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="my-2.5 flex flex-wrap items-center justify-between gap-2.5 rounded-lg border border-black/[0.08] bg-[#F7F7F8] px-3 py-2">
      <div className="min-w-0 flex-1 text-[12px]">
        <div className="flex flex-wrap items-center gap-1.5">
          <span className={`font-medium ${isAvoid ? 'text-[#C2410C]' : 'text-[#047857]'}`}>
            {isAvoid ? '避免' : '偏好'}
          </span>
          <span className="font-medium text-[#0F1115]">{suggestion.label}</span>
        </div>
        {suggestion.reason && (
          <p className="mt-0.5 text-[11px] text-[#868C98]">{suggestion.reason}</p>
        )}
      </div>

      <div className="flex shrink-0 items-center gap-1">
        {isSaved ? (
          <span className="inline-flex items-center gap-1 text-[11.5px] font-medium text-[#047857]">
            <BookmarkCheck className="h-3.5 w-3.5" />
            已记住
          </span>
        ) : (
          <>
            <button
              type="button"
              disabled={saving}
              onClick={handleSave}
              className="press-tactile inline-flex items-center gap-1 rounded-md bg-[#0F1115] px-2.5 py-1 text-[11.5px] font-medium text-white hover:bg-[#23262E] disabled:opacity-50"
            >
              {saving ? (
                <Loader2 className="h-3 w-3 animate-spin" />
              ) : (
                <Check className="h-3 w-3" />
              )}
              记住
            </button>
            <button
              type="button"
              disabled={saving}
              onClick={() => onDismiss(suggestion.id)}
              aria-label="忽略偏好建议"
              className="inline-flex items-center gap-1 rounded-md px-2 py-1 text-[11.5px] text-[#525866] transition-colors hover:bg-black/[0.06] hover:text-[#0F1115]"
            >
              <X className="h-3 w-3" />
              忽略
            </button>
          </>
        )}
      </div>
    </div>
  );
};
