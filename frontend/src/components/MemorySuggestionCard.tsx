import React, { useState } from 'react';
import { BookmarkCheck, Brain, Check, Loader2, X } from 'lucide-react';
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
    <div className="my-2.5 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[#EBD2C3] bg-[#FBF1EB]/60 px-3.5 py-2.5 animate-studio-in">
      <div className="flex min-w-0 items-start gap-2.5">
        <div className="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-lg bg-[#C26B3F]/15 text-[#B25429]">
          <Brain className="h-3.5 w-3.5" />
        </div>
        <div className="min-w-0 text-xs">
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="font-semibold text-[#18181B]">记住偏好：</span>
            <span
              className={`rounded px-1.5 py-0.5 text-[10px] font-medium ${
                isAvoid ? 'bg-red-100 text-red-700' : 'bg-[#EBF3F1] text-[#255E57]'
              }`}
            >
              {isAvoid ? '避免' : '偏好'}
            </span>
            <span className="font-medium text-[#27272A]">{suggestion.label}</span>
          </div>
          {suggestion.reason && (
            <p className="mt-0.5 text-[11px] text-[#6B7280]">{suggestion.reason}</p>
          )}
        </div>
      </div>

      <div className="flex shrink-0 items-center gap-1.5">
        {isSaved ? (
          <span className="inline-flex items-center gap-1 rounded-lg bg-[#EBF3F1] px-2.5 py-1 text-xs font-medium text-[#255E57]">
            <BookmarkCheck className="h-3.5 w-3.5" />
            已写入长期记忆
          </span>
        ) : (
          <>
            <button
              type="button"
              disabled={saving}
              onClick={handleSave}
              className="inline-flex items-center gap-1 rounded-lg bg-[#255E57] px-2.5 py-1 text-xs font-medium text-white transition-colors hover:bg-[#1D4B45] disabled:opacity-50"
            >
              {saving ? (
                <Loader2 className="h-3 w-3 animate-spin" />
              ) : (
                <Check className="h-3 w-3" />
              )}
              记住到长期记忆
            </button>
            <button
              type="button"
              disabled={saving}
              onClick={() => onDismiss(suggestion.id)}
              className="inline-flex items-center gap-1 rounded-lg border border-[#E7E5E0] bg-white px-2 py-1 text-xs font-medium text-[#6B7280] transition-colors hover:bg-[#FAF9F6] hover:text-[#18181B]"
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
