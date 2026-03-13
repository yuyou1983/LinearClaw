'use client';

import { useState, useEffect } from 'react';
import { useRouter } from 'next/navigation';
import { useSessions } from '@/hooks/useApi';
import { api, Session } from '@/services/api';
import { AnalyzeDialog } from '@/components/common/AnalyzeDialog';

const statusColors: Record<string, string> = {
  active: 'bg-green-500/20 text-green-400',
  idle: 'bg-yellow-500/20 text-yellow-400',
  terminated: 'bg-gray-500/20 text-gray-400',
};

const statusDots: Record<string, string> = {
  active: 'bg-green-500',
  idle: 'bg-yellow-500',
  terminated: 'bg-gray-500',
};

export default function SessionsPage() {
  const { sessions, loading, error, refetch } = useSessions();
  const router = useRouter();
  const [summarizing, setSummarizing] = useState<string | null>(null);
  
  // 分析对话框状态
  const [analyzeSessionKey, setAnalyzeSessionKey] = useState<string | null>(null);
  
  // 同步状态
  const [syncStatus, setSyncStatus] = useState<{
    last_sync: string;
    total_sessions: number;
    watcher_running: boolean;
  } | null>(null);
  const [syncing, setSyncing] = useState(false);

  // 加载同步状态
  useEffect(() => {
    api.getSyncStatus()
      .then(setSyncStatus)
      .catch(console.error);
  }, []);

  const handleSyncPull = async () => {
    setSyncing(true);
    try {
      const result = await api.syncPull();
      setSyncStatus(prev => prev ? { ...prev, last_sync: new Date().toISOString() } : null);
      refetch();
      alert(`同步完成: +${result.changes.added.length} ~${result.changes.updated.length} -${result.changes.removed.length}`);
    } catch (e) {
      alert('同步失败: ' + (e instanceof Error ? e.message : 'Unknown error'));
    } finally {
      setSyncing(false);
    }
  };

  const handleSummarize = async (sessionKey: string) => {
    setSummarizing(sessionKey);
    try {
      const result = await api.createTaskFromSession(sessionKey);
      if (result.success && result.task) {
        alert(`Created task: ${result.task.title}`);
        router.push(`/?task=${result.task.id}`);
      }
    } catch (e) {
      alert('Failed: ' + (e instanceof Error ? e.message : 'Unknown error'));
    } finally {
      setSummarizing(null);
    }
  };

  return (
    <div className="h-screen flex flex-col bg-[#0a0a0b]">
      {/* Header */}
      <header className="h-14 border-b border-[#27272a] flex items-center justify-between px-4 bg-[#111113]">
        <div className="flex items-center gap-3">
          <div className="w-8 h-8 rounded-md bg-[#3b82f6] flex items-center justify-center text-white font-bold text-sm">
            LC
          </div>
          <h1 className="text-lg font-semibold text-[#fafafa]">Sessions</h1>
        </div>
        
        {/* 同步状态 */}
        <div className="flex items-center gap-4">
          {syncStatus && (
            <div className="flex items-center gap-3 text-sm">
              {/* Watcher 状态 */}
              <div className="flex items-center gap-1.5" title={syncStatus.watcher_running ? 'Watcher 运行中' : 'Watcher 未运行'}>
                <div className={`w-2 h-2 rounded-full ${syncStatus.watcher_running ? 'bg-green-500' : 'bg-gray-500'}`} />
                <span className="text-[#71717a]">Watcher</span>
              </div>
              
              {/* 最后同步时间 */}
              <span className="text-[#52525b]">|</span>
              <span className="text-[#71717a]">
                最后同步: {syncStatus.last_sync ? new Date(syncStatus.last_sync).toLocaleTimeString() : '—'}
              </span>
              
              {/* Session 数量 */}
              <span className="text-[#52525b]">|</span>
              <span className="text-[#71717a]">{syncStatus.total_sessions} sessions</span>
            </div>
          )}
          
          <button
            onClick={handleSyncPull}
            disabled={syncing}
            className="px-3 py-1.5 rounded-md bg-[#27272a] text-[#a1a1aa] text-sm hover:bg-[#3f3f46] transition-colors disabled:opacity-50"
          >
            {syncing ? '同步中...' : '手动同步'}
          </button>
          <button
            onClick={refetch}
            className="px-3 py-1.5 rounded-md bg-[#27272a] text-[#a1a1aa] text-sm hover:bg-[#3f3f46] transition-colors"
          >
            Refresh
          </button>
        </div>
      </header>

      {/* Content */}
      <div className="flex-1 flex overflow-hidden">
        {/* Sidebar */}
        <aside className="w-14 border-r border-[#27272a] bg-[#111113] flex flex-col items-center py-4 gap-2">
          <a
            href="/"
            className="w-10 h-10 rounded-md flex items-center justify-center text-[#71717a] hover:bg-[#1f1f23] hover:text-[#a1a1aa] transition-colors"
            title="Board"
          >
            <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 17V7m0 10a2 2 0 01-2 2H5a2 2 0 01-2-2V7a2 2 0 012-2h2a2 2 0 012 2m0 10a2 2 0 002 2h2a2 2 0 002-2M9 7a2 2 0 012-2h2a2 2 0 012 2m0 10V7m0 10a2 2 0 002 2h2a2 2 0 002-2V7a2 2 0 00-2-2h-2a2 2 0 00-2 2" />
            </svg>
          </a>
          <a
            href="/sessions"
            className="w-10 h-10 rounded-md flex items-center justify-center bg-[#3b82f6]/20 text-[#3b82f6]"
            title="Sessions"
          >
            <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M8 12h.01M12 12h.01M16 12h.01M21 12c0 4.418-4.03 8-9 8a9.863 9.863 0 01-4.255-.949L3 20l1.395-3.72C3.512 15.042 3 13.574 3 12c0-4.418 4.03-8 9-8s9 3.582 9 8z" />
            </svg>
          </a>
        </aside>

        {/* Main */}
        <main className="flex-1 overflow-auto p-6">
          {loading ? (
            <div className="flex items-center justify-center h-64">
              <div className="text-[#71717a]">Loading sessions...</div>
            </div>
          ) : error ? (
            <div className="flex items-center justify-center h-64">
              <div className="text-red-400">
                Error: {error.message}
                <button
                  onClick={refetch}
                  className="ml-2 text-[#3b82f6] hover:underline"
                >
                  Retry
                </button>
              </div>
            </div>
          ) : sessions.length === 0 ? (
            <div className="flex items-center justify-center h-64">
              <div className="text-[#71717a]">No active sessions</div>
            </div>
          ) : (
            <div className="bg-[#111113] border border-[#27272a] rounded-lg overflow-hidden">
              <table className="w-full">
                <thead>
                  <tr className="border-b border-[#27272a]">
                    <th className="text-left px-4 py-3 text-xs font-medium text-[#71717a] uppercase">Session</th>
                    <th className="text-left px-4 py-3 text-xs font-medium text-[#71717a] uppercase">Agent</th>
                    <th className="text-left px-4 py-3 text-xs font-medium text-[#71717a] uppercase">Status</th>
                    <th className="text-left px-4 py-3 text-xs font-medium text-[#71717a] uppercase">Created</th>
                    <th className="text-left px-4 py-3 text-xs font-medium text-[#71717a] uppercase">Task</th>
                    <th className="text-right px-4 py-3 text-xs font-medium text-[#71717a] uppercase">Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {[...sessions]
                    .sort((a, b) => (b.updatedAt || b.updated_at || 0) - (a.updatedAt || a.updated_at || 0))
                    .map((session, index) => (
                    <SessionRow 
                      key={session.sessionKey || session.session_key || `session-${index}`} 
                      session={session} 
                      onSummarize={handleSummarize}
                      summarizing={summarizing === (session.sessionKey || session.session_key)}
                      onAnalyze={setAnalyzeSessionKey}
                    />
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </main>
      </div>

      {/* 分析对话框 */}
      {analyzeSessionKey && (
        <AnalyzeDialog
          isOpen={true}
          onClose={() => setAnalyzeSessionKey(null)}
          sessionKey={analyzeSessionKey}
          onSuccess={() => {
            refetch();
            router.push('/');
          }}
        />
      )}
    </div>
  );
}

function SessionRow({ session, onSummarize, summarizing, onAnalyze }: { 
  session: Session; 
  onSummarize: (sessionKey: string) => void;
  summarizing: boolean;
  onAnalyze: (sessionKey: string) => void;
}) {
  const displaySession = session.sessionKey || session.session_key || 'unknown';
  const updatedAt = session.updatedAt || session.updated_at || 0;
  const updatedAtLabel = Number.isFinite(updatedAt)
    ? new Date(updatedAt).toLocaleString()
    : '—';
  const agentName = session.agent_name || 'unknown';
  
  const handleAnalyze = () => {
    const key = session.sessionKey || session.session_key;
    if (key) {
      onAnalyze(key);
    }
  };
  
  const handleSummarize = () => {
    const key = session.sessionKey || session.session_key;
    if (key) {
      onSummarize(key);
    }
  };
  
  return (
    <tr className="border-b border-[#27272a] last:border-0 hover:bg-[#18181b] transition-colors">
      <td className="px-4 py-3">
        <div className="flex items-center gap-2">
          <div className={`w-2 h-2 rounded-full ${statusDots[session.status]}`} />
          <span className="text-sm text-[#fafafa] font-mono truncate max-w-[200px]">
            {displaySession}
          </span>
        </div>
      </td>
      <td className="px-4 py-3">
        <span className="bg-gray-100 text-gray-600 text-xs px-2 py-0.5 rounded">
          {agentName}
        </span>
      </td>
      <td className="px-4 py-3">
        <span className={`text-xs px-2 py-1 rounded ${statusColors[session.status]}`}>
          {session.status}
        </span>
      </td>
      <td className="px-4 py-3">
        <span className="text-sm text-[#71717a]">
          {updatedAtLabel}
        </span>
      </td>
      <td className="px-4 py-3">
        <span className="text-sm text-[#71717a]">—</span>
      </td>
      <td className="px-4 py-3 text-right">
        <div className="flex items-center justify-end gap-2">
          <button
            onClick={handleAnalyze}
            className="text-xs px-3 py-1 rounded bg-[#8b5cf6] text-white hover:bg-[#7c3aed] transition-colors"
          >
            分析
          </button>
          <button
            onClick={handleSummarize}
            disabled={summarizing}
            className="text-xs px-3 py-1 rounded bg-[#3b82f6] text-white hover:bg-[#2563eb] disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
          >
            {summarizing ? 'Creating...' : '生成 Task'}
          </button>
          {session.status === 'active' && (
            <>
              <button className="text-xs px-2 py-1 rounded bg-[#27272a] text-[#a1a1aa] hover:bg-[#3f3f46] transition-colors">
                Steer
              </button>
              <button className="text-xs px-2 py-1 rounded bg-red-500/20 text-red-400 hover:bg-red-500/30 transition-colors">
                Kill
              </button>
            </>
          )}
        </div>
      </td>
    </tr>
  );
}
