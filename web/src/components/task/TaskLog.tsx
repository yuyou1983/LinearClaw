'use client';

import { useState, useEffect } from 'react';
import { api } from '@/services/api';

export interface TaskLog {
  id: string;
  task_id: string;
  phase: 'planning' | 'research' | 'implementing' | 'testing' | 'completing';
  phase_order: number;
  summary: string;
  detail?: string;
  session_key?: string;
  message_start_idx?: number;
  message_end_idx?: number;
  started_at?: string;
  ended_at?: string;
  duration_ms?: number;
  key_files?: string[];
  key_tools?: string[];
  confidence?: number;
}

interface TaskLogListProps {
  taskId?: string;
  logs?: TaskLog[];
  loading?: boolean;
  onJumpToMessage?: (startIdx: number, endIdx: number) => void;
}

const phaseConfig: Record<TaskLog['phase'], { icon: string; label: string; color: string }> = {
  planning: { icon: '🧠', label: 'Planning', color: 'text-purple-400' },
  research: { icon: '🔍', label: 'Research', color: 'text-blue-400' },
  implementing: { icon: '⚙️', label: 'Implementing', color: 'text-yellow-400' },
  testing: { icon: '🧪', label: 'Testing', color: 'text-green-400' },
  completing: { icon: '✅', label: 'Completing', color: 'text-emerald-400' },
};

function formatDuration(ms?: number): string {
  if (!ms) return '';
  const seconds = Math.floor(ms / 1000);
  const minutes = Math.floor(seconds / 60);
  if (minutes > 0) {
    return `${minutes}m ${seconds % 60}s`;
  }
  return `${seconds}s`;
}

export function TaskLogList({ taskId, logs: propLogs, loading: propLoading, onJumpToMessage }: TaskLogListProps) {
  const [logs, setLogs] = useState<TaskLog[]>(propLogs || []);
  const [loading, setLoading] = useState(propLoading ?? false);
  const [error, setError] = useState<string | null>(null);

  // 从 API 加载 logs
  useEffect(() => {
    if (propLogs) {
      setLogs(propLogs);
      setLoading(propLoading ?? false);
      return;
    }

    if (!taskId) {
      return;
    }

    setLoading(true);
    setError(null);

    api.getTaskLogs(taskId)
      .then((result) => {
        setLogs(result.logs);
      })
      .catch((err) => {
        setError(err instanceof Error ? err.message : 'Failed to load logs');
      })
      .finally(() => {
        setLoading(false);
      });
  }, [taskId, propLogs, propLoading]);

  if (error) {
    return (
      <div className="flex flex-col items-center justify-center h-40 text-red-400">
        <svg className="w-10 h-10 mb-2" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z" />
        </svg>
        <span className="text-sm">{error}</span>
      </div>
    );
  }

  if (loading) {
    return (
      <div className="flex items-center justify-center h-40">
        <div className="flex items-center gap-2 text-[#71717a]">
          <svg className="animate-spin h-5 w-5" viewBox="0 0 24 24">
            <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" fill="none" />
            <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z" />
          </svg>
          Loading logs...
        </div>
      </div>
    );
  }

  if (logs.length === 0) {
    return (
      <div className="flex flex-col items-center justify-center h-40 text-[#71717a]">
        <svg className="w-10 h-10 mb-2" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
        </svg>
        <span className="text-sm">No logs yet</span>
        <span className="text-xs mt-1">Logs will appear as the task progresses</span>
      </div>
    );
  }

  return <TaskLogView logs={logs} onJumpToMessage={onJumpToMessage} />;
}

export function TaskLogView({ logs, onJumpToMessage }: { logs: TaskLog[]; onJumpToMessage?: (startIdx: number, endIdx: number) => void }) {
  const [expandedId, setExpandedId] = useState<string | null>(null);

  return (
    <div className="space-y-3">
      {logs.map((log) => {
        const config = phaseConfig[log.phase];
        const isExpanded = expandedId === log.id;
        const duration = formatDuration(log.duration_ms);

        return (
          <div
            key={log.id}
            className="bg-[#0a0a0b] border border-[#27272a] rounded-lg overflow-hidden"
          >
            {/* Header */}
            <div
              className="flex items-start gap-3 p-3 cursor-pointer hover:bg-[#18181b] transition-colors"
              onClick={() => setExpandedId(isExpanded ? null : log.id)}
            >
              {/* Phase Icon */}
              <div className="flex-shrink-0 text-lg">
                {config.icon}
              </div>

              {/* Content */}
              <div className="flex-1 min-w-0">
                <div className="flex items-center gap-2 mb-1">
                  <span className={`text-sm font-medium ${config.color}`}>
                    {config.label}
                  </span>
                  {duration && (
                    <span className="text-xs text-[#71717a]">
                      ({duration})
                    </span>
                  )}
                  {log.confidence && log.confidence < 0.7 && (
                    <span className="text-xs text-yellow-500" title={`Confidence: ${Math.round(log.confidence * 100)}%`}>
                      ⚠️
                    </span>
                  )}
                </div>
                <p className="text-sm text-[#a1a1aa] line-clamp-2">
                  {log.summary}
                </p>
              </div>

              {/* Expand Icon */}
              <svg
                className={`w-5 h-5 text-[#71717a] transition-transform ${isExpanded ? 'rotate-180' : ''}`}
                fill="none"
                stroke="currentColor"
                viewBox="0 0 24 24"
              >
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7" />
              </svg>
            </div>

            {/* Expanded Detail */}
            {isExpanded && log.detail && (
              <div className="px-3 pb-3 pt-0">
                <div className="bg-[#18181b] border border-[#27272a] rounded-md p-3">
                  <pre className="text-xs text-[#a1a1aa] whitespace-pre-wrap font-mono">
                    {log.detail}
                  </pre>

                  {/* Meta Info */}
                  <div className="flex flex-wrap gap-2 mt-3 pt-3 border-t border-[#27272a]">
                    {/* Key Files */}
                    {log.key_files && log.key_files.length > 0 && (
                      <div className="flex items-center gap-1 text-xs text-[#71717a]">
                        <span>📁</span>
                        <span>{log.key_files.slice(0, 3).join(', ')}{log.key_files.length > 3 ? '...' : ''}</span>
                      </div>
                    )}

                    {/* Key Tools */}
                    {log.key_tools && log.key_tools.length > 0 && (
                      <div className="flex items-center gap-1 text-xs text-[#71717a]">
                        <span>🔧</span>
                        <span>{log.key_tools.slice(0, 5).join(', ')}</span>
                      </div>
                    )}

                    {/* Jump Button */}
                    {onJumpToMessage && log.message_start_idx !== undefined && (
                      <button
                        onClick={(e) => {
                          e.stopPropagation();
                          onJumpToMessage(log.message_start_idx!, log.message_end_idx!);
                        }}
                        className="ml-auto text-xs text-[#3b82f6] hover:underline"
                      >
                        Jump to messages →
                      </button>
                    )}
                  </div>
                </div>
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}

export default TaskLogList;
