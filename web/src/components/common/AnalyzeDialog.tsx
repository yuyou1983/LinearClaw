'use client';

import { useState, useEffect } from 'react';
import { api, TaskSuggestion, TaskStatus } from '@/services/api';

const stateColors: Record<TaskStatus, string> = {
  backlog: 'bg-gray-500/20 text-gray-400',
  ready: 'bg-blue-500/20 text-blue-400',
  running: 'bg-yellow-500/20 text-yellow-400',
  blocked: 'bg-red-500/20 text-red-400',
  waiting: 'bg-purple-500/20 text-purple-400',
  done: 'bg-green-500/20 text-green-400',
};

interface AnalyzeDialogProps {
  isOpen: boolean;
  onClose: () => void;
  sessionKey: string;
  onSuccess?: () => void;
}

export function AnalyzeDialog({
  isOpen,
  onClose,
  sessionKey,
  onSuccess,
}: AnalyzeDialogProps) {
  const [loading, setLoading] = useState(false);
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [suggestions, setSuggestions] = useState<TaskSuggestion[]>([]);
  const [selectedIndices, setSelectedIndices] = useState<number[]>([]);

  // 分析 session
  useEffect(() => {
    if (isOpen && sessionKey) {
      setLoading(true);
      setError(null);
      setSuggestions([]);
      setSelectedIndices([]);
      
      api.analyzeSession(sessionKey)
        .then((result) => {
          setSuggestions(result.task_suggestions);
          // 默认全选
          setSelectedIndices(result.task_suggestions.map((_, i) => i));
        })
        .catch((err) => {
          setError(err instanceof Error ? err.message : 'Failed to analyze session');
        })
        .finally(() => {
          setLoading(false);
        });
    }
  }, [isOpen, sessionKey]);

  const toggleSelection = (index: number) => {
    setSelectedIndices((prev) =>
      prev.includes(index)
        ? prev.filter((i) => i !== index)
        : [...prev, index].sort()
    );
  };

  const toggleAll = () => {
    if (selectedIndices.length === suggestions.length) {
      setSelectedIndices([]);
    } else {
      setSelectedIndices(suggestions.map((_, i) => i));
    }
  };

  const handleCreate = async () => {
    if (selectedIndices.length === 0) return;
    
    setCreating(true);
    setError(null);

    try {
      const result = await api.createMultipleTasks(sessionKey, selectedIndices);
      if (result.errors.length > 0) {
        setError(`Created ${result.created.length} tasks, but ${result.errors.length} failed`);
      } else {
        onSuccess?.();
        onClose();
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to create tasks');
    } finally {
      setCreating(false);
    }
  };

  const handleClose = () => {
    if (!loading && !creating) {
      setSuggestions([]);
      setSelectedIndices([]);
      setError(null);
      onClose();
    }
  };

  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center">
      {/* Backdrop */}
      <div
        className="absolute inset-0 bg-black/60"
        onClick={handleClose}
      />
      
      {/* Dialog */}
      <div className="relative bg-[#18181b] border border-[#27272a] rounded-lg w-full max-w-2xl max-h-[80vh] flex flex-col shadow-xl">
        {/* Header */}
        <div className="flex items-center justify-between px-4 py-3 border-b border-[#27272a]">
          <h2 className="text-lg font-semibold text-[#fafafa]">分析拆解 Session</h2>
          <button
            onClick={handleClose}
            disabled={loading || creating}
            className="text-[#71717a] hover:text-[#a1a1aa] transition-colors"
          >
            <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
            </svg>
          </button>
        </div>

        {/* Content */}
        <div className="flex-1 overflow-auto p-4">
          {loading ? (
            <div className="flex items-center justify-center h-40">
              <div className="flex items-center gap-2 text-[#71717a]">
                <svg className="animate-spin h-5 w-5" viewBox="0 0 24 24">
                  <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" fill="none" />
                  <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z" />
                </svg>
                分析中...
              </div>
            </div>
          ) : suggestions.length === 0 ? (
            <div className="flex items-center justify-center h-40 text-[#71717a]">
              没有找到可创建的 Task 建议
            </div>
          ) : (
            <>
              {/* 全选按钮 */}
              <div className="flex items-center justify-between mb-3">
                <span className="text-sm text-[#a1a1aa]">
                  找到 {suggestions.length} 个 Task 建议
                </span>
                <button
                  onClick={toggleAll}
                  className="text-xs text-[#3b82f6] hover:underline"
                >
                  {selectedIndices.length === suggestions.length ? '取消全选' : '全选'}
                </button>
              </div>

              {/* Task 列表 */}
              <div className="space-y-2">
                {suggestions.map((task, i) => (
                  <label
                    key={i}
                    className={`flex items-start gap-3 p-3 rounded-lg cursor-pointer transition-colors ${
                      selectedIndices.includes(i)
                        ? 'bg-[#3b82f6]/10 border border-[#3b82f6]/30'
                        : 'bg-[#0a0a0b] border border-[#27272a] hover:border-[#3f3f46]'
                    }`}
                  >
                    <input
                      type="checkbox"
                      checked={selectedIndices.includes(i)}
                      onChange={() => toggleSelection(i)}
                      className="mt-1 w-4 h-4 rounded border-[#27272a] bg-[#0a0a0b] text-[#3b82f6] focus:ring-[#3b82f6] focus:ring-offset-0"
                    />
                    <div className="flex-1 min-w-0">
                      <div className="flex items-center gap-2 mb-1">
                        <span className="text-sm font-medium text-[#fafafa]">
                          {task.title}
                        </span>
                        <span className={`text-xs px-2 py-0.5 rounded ${stateColors[task.suggested_state]}`}>
                          {task.suggested_state}
                        </span>
                        {task.priority && (
                          <span className="text-xs text-[#f59e0b] font-mono uppercase">
                            {task.priority}
                          </span>
                        )}
                      </div>
                      {task.goal && (
                        <p className="text-xs text-[#a1a1aa] mb-1 line-clamp-2">
                          {task.goal}
                        </p>
                      )}
                      {task.labels && task.labels.length > 0 && (
                        <div className="flex gap-1 flex-wrap">
                          {task.labels.map((label, j) => (
                            <span
                              key={j}
                              className="text-xs px-1.5 py-0.5 rounded bg-[#27272a] text-[#71717a]"
                            >
                              {label}
                            </span>
                          ))}
                        </div>
                      )}
                    </div>
                  </label>
                ))}
              </div>
            </>
          )}

          {/* 错误提示 */}
          {error && (
            <div className="mt-4 p-3 bg-red-500/10 border border-red-500/30 rounded text-sm text-red-400">
              {error}
            </div>
          )}
        </div>

        {/* Footer */}
        <div className="flex items-center justify-between px-4 py-3 border-t border-[#27272a]">
          <span className="text-sm text-[#71717a]">
            已选择 {selectedIndices.length} / {suggestions.length} 个
          </span>
          <div className="flex gap-2">
            <button
              onClick={handleClose}
              disabled={loading || creating}
              className="px-4 py-2 rounded-md text-sm text-[#a1a1aa] hover:bg-[#27272a] transition-colors disabled:opacity-50"
            >
              取消
            </button>
            <button
              onClick={handleCreate}
              disabled={loading || creating || selectedIndices.length === 0}
              className="px-4 py-2 rounded-md bg-[#3b82f6] text-white text-sm font-medium hover:bg-[#60a5fa] disabled:opacity-50 disabled:cursor-not-allowed transition-colors flex items-center gap-2"
            >
              {creating ? (
                <>
                  <svg className="animate-spin h-4 w-4" viewBox="0 0 24 24">
                    <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" fill="none" />
                    <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z" />
                  </svg>
                  创建中...
                </>
              ) : (
                `创建 ${selectedIndices.length} 个 Tasks`
              )}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
