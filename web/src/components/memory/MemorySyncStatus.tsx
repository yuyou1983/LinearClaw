'use client';

import { useEffect, useState, useCallback } from 'react';
import { api, MemorySyncStatus as MemorySyncStatusType, MemorySyncState } from '@/services/api';

interface MemorySyncStatusProps {
  className?: string;
  compact?: boolean;
  onSyncComplete?: () => void;
}

const SYNC_STATE_CONFIG: Record<MemorySyncState, { color: string; bg: string; icon: string }> = {
  idle: { color: 'text-[#71717a]', bg: 'bg-[#27272a]', icon: '○' },
  syncing: { color: 'text-[#3b82f6]', bg: 'bg-blue-500/20', icon: '◐' },
  success: { color: 'text-[#22c55e]', bg: 'bg-green-500/20', icon: '●' },
  error: { color: 'text-[#ef4444]', bg: 'bg-red-500/20', icon: '✕' },
};

export function MemorySyncStatus({ className = '', compact = false, onSyncComplete }: MemorySyncStatusProps) {
  const [status, setStatus] = useState<MemorySyncStatusType | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const fetchStatus = useCallback(async () => {
    try {
      const data = await api.getMemorySyncStatus();
      setStatus(data);
      setError(null);
    } catch (err) {
      console.error('Failed to fetch memory sync status:', err);
      setError('Failed to load sync status');
    }
  }, []);

  useEffect(() => {
    fetchStatus();
    // Poll every 30 seconds
    const interval = setInterval(fetchStatus, 30000);
    return () => clearInterval(interval);
  }, [fetchStatus]);

  const handleSync = async () => {
    if (loading || status?.sync_state === 'syncing') return;
    
    setLoading(true);
    setStatus(prev => prev ? { ...prev, sync_state: 'syncing' as MemorySyncState } : null);
    
    try {
      const result = await api.triggerMemorySync();
      await fetchStatus();
      onSyncComplete?.();
      console.log('[MemorySync] Sync completed:', result);
    } catch (err) {
      console.error('[MemorySync] Sync failed:', err);
      setStatus(prev => prev ? { ...prev, sync_state: 'error' as MemorySyncState, error_message: String(err) } : null);
      setError('Sync failed');
    } finally {
      setLoading(false);
    }
  };

  const formatTime = (dateStr: string | null | undefined) => {
    if (!dateStr) return 'Never';
    const date = new Date(dateStr);
    const now = new Date();
    const diffMs = now.getTime() - date.getTime();
    const diffMins = Math.floor(diffMs / 60000);
    const diffHours = Math.floor(diffMs / 3600000);
    const diffDays = Math.floor(diffMs / 86400000);

    if (diffMins < 1) return 'Just now';
    if (diffMins < 60) return `${diffMins}m ago`;
    if (diffHours < 24) return `${diffHours}h ago`;
    if (diffDays < 7) return `${diffDays}d ago`;
    return date.toLocaleDateString();
  };

  const stateConfig = status ? SYNC_STATE_CONFIG[status.sync_state] : SYNC_STATE_CONFIG.idle;

  // Compact mode - just show indicator dot and sync button
  if (compact) {
    return (
      <div className={`flex items-center gap-2 ${className}`}>
        <div className={`flex items-center gap-1.5 px-2 py-1 rounded-md ${stateConfig.bg}`}>
          <span className={`text-xs ${stateConfig.color} ${status?.sync_state === 'syncing' ? 'animate-pulse' : ''}`}>
            {stateConfig.icon}
          </span>
          {status && (
            <span className="text-xs text-[#a1a1aa]">
              {status.task_count} tasks
            </span>
          )}
        </div>
        <button
          onClick={handleSync}
          disabled={loading || status?.sync_state === 'syncing'}
          className="px-2 py-1 text-xs bg-[#27272a] hover:bg-[#3f3f46] text-[#a1a1aa] hover:text-[#fafafa] rounded transition-colors disabled:opacity-50"
          title="Sync memory tasks"
        >
          {loading || status?.sync_state === 'syncing' ? '...' : '↻'}
        </button>
      </div>
    );
  }

  // Full mode
  return (
    <div className={`bg-[#18181b] border border-[#27272a] rounded-lg p-4 ${className}`}>
      <div className="flex items-center justify-between mb-3">
        <h3 className="text-sm font-medium text-[#fafafa]">Memory Tasks</h3>
        <button
          onClick={handleSync}
          disabled={loading || status?.sync_state === 'syncing'}
          className="flex items-center gap-1.5 px-3 py-1.5 text-xs bg-[#3b82f6] hover:bg-[#60a5fa] text-white rounded transition-colors disabled:opacity-50"
        >
          {loading || status?.sync_state === 'syncing' ? (
            <>
              <span className="animate-spin">◐</span>
              Syncing...
            </>
          ) : (
            <>
              <span>↻</span>
              Sync Now
            </>
          )}
        </button>
      </div>

      {error && (
        <div className="mb-3 p-2 bg-red-500/10 border border-red-500/20 rounded text-xs text-red-400">
          {error}
        </div>
      )}

      {status ? (
        <div className="space-y-2">
          {/* Sync State */}
          <div className="flex items-center gap-2">
            <span className={`text-sm ${stateConfig.color} ${status.sync_state === 'syncing' ? 'animate-pulse' : ''}`}>
              {stateConfig.icon}
            </span>
            <span className="text-sm text-[#a1a1aa]">
              {status.sync_state === 'syncing' && 'Syncing...'}
              {status.sync_state === 'success' && 'Synced'}
              {status.sync_state === 'error' && 'Sync failed'}
              {status.sync_state === 'idle' && 'Ready'}
            </span>
          </div>

          {/* Task Count */}
          <div className="flex items-center justify-between text-sm">
            <span className="text-[#71717a]">Tasks</span>
            <span className="text-[#fafafa] font-medium">{status.task_count}</span>
          </div>

          {/* Last Sync */}
          <div className="flex items-center justify-between text-sm">
            <span className="text-[#71717a]">Last sync</span>
            <span className="text-[#a1a1aa]">{formatTime(status.last_sync_at)}</span>
          </div>

          {/* Error Message */}
          {status.sync_state === 'error' && status.error_message && (
            <div className="mt-2 p-2 bg-red-500/10 rounded text-xs text-red-400">
              {status.error_message}
            </div>
          )}
        </div>
      ) : (
        <div className="text-sm text-[#71717a]">Loading...</div>
      )}
    </div>
  );
}
