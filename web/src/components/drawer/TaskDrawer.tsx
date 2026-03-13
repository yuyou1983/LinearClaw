'use client';

import { useEffect, useState } from 'react';
import { useDrawerStore } from '@/hooks/useDrawerStore';
import { useTask, useRuns } from '@/hooks/useApi';
import { api, Task, Run, TaskStatus } from '@/services/api';
import { RunTaskDialog } from '@/components/common/RunTaskDialog';
import { TaskLogList } from '@/components/task/TaskLog';

const STATUS_OPTIONS: { value: TaskStatus; label: string; color: string }[] = [
  { value: 'backlog', label: 'Backlog', color: '#71717a' },
  { value: 'ready', label: 'Ready', color: '#fbbf24' },
  { value: 'running', label: 'Running', color: '#3b82f6' },
  { value: 'blocked', label: 'Blocked', color: '#ef4444' },
  { value: 'waiting', label: 'Waiting', color: '#a855f7' },
  { value: 'done', label: 'Done', color: '#22c55e' },
];

const PRIORITY_OPTIONS: { value: 'p0' | 'p1' | 'p2'; label: string; color: string }[] = [
  { value: 'p0', label: 'P0', color: '#ef4444' },
  { value: 'p1', label: 'P1', color: '#fbbf24' },
  { value: 'p2', label: 'P2', color: '#3b82f6' },
];

type TabType = 'details' | 'logs';

export function TaskDrawer() {
  const { isOpen, taskId, closeDrawer } = useDrawerStore();
  const { task, loading, updateTask } = useTask(taskId);
  const { runs, runTask, killRun } = useRuns(taskId);

  const [activeTab, setActiveTab] = useState<TabType>('details');
  const [isEditing, setIsEditing] = useState(false);
  const [editedTitle, setEditedTitle] = useState('');
  const [editedGoal, setEditedGoal] = useState('');
  const [editedPriority, setEditedPriority] = useState<'p0' | 'p1' | 'p2' | undefined>();
  const [editedStatus, setEditedStatus] = useState<TaskStatus | undefined>();
  const [showRunDialog, setShowRunDialog] = useState(false);

  // 同步编辑状态
  useEffect(() => {
    if (task) {
      setEditedTitle(task.title);
      setEditedGoal(task.goal || '');
      setEditedPriority(task.priority);
      setEditedStatus(task.state);
    }
  }, [task]);

  const handleSave = async () => {
    if (!task) return;

    try {
      await updateTask({
        title: editedTitle,
        goal: editedGoal,
        priority: editedPriority,
        state: editedStatus,
      });
      setIsEditing(false);
    } catch (error) {
      console.error('Failed to save:', error);
    }
  };

  const handleCancel = () => {
    if (task) {
      setEditedTitle(task.title);
      setEditedGoal(task.goal || '');
      setEditedPriority(task.priority);
      setEditedStatus(task.state);
    }
    setIsEditing(false);
  };

  if (!isOpen || !taskId) return null;

  return (
    <>
      {/* 背景遮罩 */}
      <div
        className="fixed inset-0 bg-black/50 z-40"
        onClick={closeDrawer}
      />

      {/* 抽屉 */}
      <div className="fixed right-0 top-0 h-full w-[400px] bg-[#18181b] border-l border-[#27272a] z-50 overflow-y-auto">
        {loading ? (
          <div className="flex items-center justify-center h-full">
            <div className="text-[#71717a]">Loading...</div>
          </div>
        ) : !task ? (
          <div className="flex items-center justify-center h-full">
            <div className="text-[#71717a]">Task not found</div>
          </div>
        ) : (
          <div className="p-6">
            {/* 头部 */}
            <div className="flex items-center justify-between mb-6">
              <div className="text-xs text-[#71717a] font-mono">
                {task.id}
              </div>
              <button
                onClick={closeDrawer}
                className="text-[#71717a] hover:text-[#fafafa] text-xl"
              >
                ×
              </button>
            </div>

            {/* 标题 */}
            <div className="mb-4">
              {isEditing ? (
                <input
                  type="text"
                  value={editedTitle}
                  onChange={(e) => setEditedTitle(e.target.value)}
                  className="w-full bg-[#0a0a0b] border border-[#27272a] rounded px-3 py-2 text-[#fafafa] text-lg font-medium focus:outline-none focus:border-[#3b82f6]"
                />
              ) : (
                <h1
                  className="text-lg font-medium text-[#fafafa] cursor-pointer hover:text-[#3b82f6]"
                  onClick={() => setIsEditing(true)}
                >
                  {task.title}
                </h1>
              )}
            </div>

            {/* Tabs */}
            <div className="flex border-b border-[#27272a] mb-4">
              <button
                onClick={() => setActiveTab('details')}
                className={`px-4 py-2 text-sm font-medium transition-colors relative ${
                  activeTab === 'details'
                    ? 'text-[#fafafa]'
                    : 'text-[#71717a] hover:text-[#a1a1aa]'
                }`}
              >
                Details
                {activeTab === 'details' && (
                  <span className="absolute bottom-0 left-0 right-0 h-0.5 bg-[#3b82f6]" />
                )}
              </button>
              <button
                onClick={() => setActiveTab('logs')}
                className={`px-4 py-2 text-sm font-medium transition-colors relative ${
                  activeTab === 'logs'
                    ? 'text-[#fafafa]'
                    : 'text-[#71717a] hover:text-[#a1a1aa]'
                }`}
              >
                Logs
                {activeTab === 'logs' && (
                  <span className="absolute bottom-0 left-0 right-0 h-0.5 bg-[#3b82f6]" />
                )}
              </button>
            </div>

            {/* Tab Content */}
            {activeTab === 'logs' ? (
              <TaskLogList taskId={task.id} />
            ) : (
              <>
            
            {/* 状态选择 */}
            <div className="mb-6">
              <label className="block text-xs text-[#71717a] mb-2">Status</label>
              {isEditing ? (
                <div className="flex flex-wrap gap-2">
                  {STATUS_OPTIONS.map((opt) => (
                    <button
                      key={opt.value}
                      onClick={() => setEditedStatus(opt.value)}
                      className={`px-3 py-1.5 rounded text-sm ${
                        editedStatus === opt.value
                          ? 'text-white'
                          : 'bg-[#27272a] text-[#a1a1aa] hover:bg-[#3f3f46]'
                      }`}
                      style={editedStatus === opt.value ? { backgroundColor: opt.color } : {}}
                    >
                      {opt.label}
                    </button>
                  ))}
                </div>
              ) : (
                <div
                  className="inline-block px-3 py-1.5 rounded text-sm text-white cursor-pointer"
                  style={{ backgroundColor: STATUS_OPTIONS.find(s => s.value === task.state)?.color }}
                  onClick={() => setIsEditing(true)}
                >
                  {STATUS_OPTIONS.find(s => s.value === task.state)?.label}
                </div>
              )}
            </div>

            {/* 优先级 */}
            <div className="mb-6">
              <label className="block text-xs text-[#71717a] mb-2">Priority</label>
              {isEditing ? (
                <div className="flex gap-2">
                  {PRIORITY_OPTIONS.map((opt) => (
                    <button
                      key={opt.value}
                      onClick={() => setEditedPriority(
                        editedPriority === opt.value ? undefined : opt.value
                      )}
                      className={`px-3 py-1.5 rounded text-sm ${
                        editedPriority === opt.value
                          ? 'text-white'
                          : 'bg-[#27272a] text-[#a1a1aa] hover:bg-[#3f3f46]'
                      }`}
                      style={editedPriority === opt.value ? { backgroundColor: opt.color } : {}}
                    >
                      {opt.label}
                    </button>
                  ))}
                </div>
              ) : (
                task.priority ? (
                  <div
                    className="inline-block px-3 py-1.5 rounded text-sm text-white cursor-pointer"
                    style={{ backgroundColor: PRIORITY_OPTIONS.find(p => p.value === task.priority)?.color }}
                    onClick={() => setIsEditing(true)}
                  >
                    {task.priority.toUpperCase()}
                  </div>
                ) : (
                  <div
                    className="inline-block px-3 py-1.5 rounded text-sm bg-[#27272a] text-[#71717a] cursor-pointer"
                    onClick={() => setIsEditing(true)}
                  >
                    No priority
                  </div>
                )
              )}
            </div>

            {/* Goal */}
            <div className="mb-6">
              <label className="block text-xs text-[#71717a] mb-2">Goal</label>
              {isEditing ? (
                <textarea
                  value={editedGoal}
                  onChange={(e) => setEditedGoal(e.target.value)}
                  className="w-full bg-[#0a0a0b] border border-[#27272a] rounded px-3 py-2 text-[#fafafa] text-sm focus:outline-none focus:border-[#3b82f6] min-h-[80px] resize-none"
                  placeholder="What should this task accomplish?"
                />
              ) : (
                <div
                  className="text-sm text-[#a1a1aa] cursor-pointer hover:text-[#fafafa] min-h-[40px]"
                  onClick={() => setIsEditing(true)}
                >
                  {task.goal || <span className="text-[#52525b]">No goal set</span>}
                </div>
              )}
            </div>

            {/* 编辑按钮 */}
            {isEditing && (
              <div className="flex gap-2 mb-6">
                <button
                  onClick={handleSave}
                  className="flex-1 bg-[#3b82f6] hover:bg-[#2563eb] text-white py-2 rounded text-sm font-medium"
                >
                  Save
                </button>
                <button
                  onClick={handleCancel}
                  className="flex-1 bg-[#27272a] hover:bg-[#3f3f46] text-[#a1a1aa] py-2 rounded text-sm font-medium"
                >
                  Cancel
                </button>
              </div>
            )}

            {/* 编辑提示 */}
            {!isEditing && (
              <button
                onClick={() => setIsEditing(true)}
                className="w-full mb-4 py-2 text-sm text-[#71717a] hover:text-[#a1a1aa] border border-[#27272a] hover:border-[#3f3f46] rounded"
              >
                Edit
              </button>
            )}

            {/* Run Task 按钮 */}
            {task.state !== 'done' && (
              <button
                onClick={() => setShowRunDialog(true)}
                className="w-full mb-6 py-2 text-sm bg-[#3b82f6] hover:bg-[#2563eb] text-white rounded font-medium transition-colors flex items-center justify-center gap-2"
              >
                <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M14.752 11.168l-3.197-2.132A1 1 0 0010 9.87v4.263a1 1 0 001.555.832l3.197-2.132a1 1 0 000-1.664z" />
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
                </svg>
                Run Task
              </button>
            )}

            {/* Runs 列表 */}
            <div className="mb-6">
              <h3 className="text-xs text-[#71717a] mb-3">
                Runs ({runs.length})
              </h3>
              {runs.length === 0 ? (
                <div className="text-sm text-[#52525b] py-4 text-center border border-dashed border-[#27272a] rounded">
                  No runs yet
                </div>
              ) : (
                <div className="space-y-2">
                  {runs.map((run) => (
                    <RunItem key={run.id} run={run} />
                  ))}
                </div>
              )}
            </div>

            {/* Sessions 链接 */}
            {task.running_runs > 0 && (
              <div className="mb-6">
                <h3 className="text-xs text-[#71717a] mb-3">
                  Active Sessions
                </h3>
                <div className="flex items-center gap-2 text-sm text-[#3b82f6]">
                  <span className="animate-pulse">●</span>
                  <span>{task.running_runs} running</span>
                </div>
              </div>
            )}

            {/* 元信息 */}
            <div className="mt-8 pt-4 border-t border-[#27272a] text-xs text-[#52525b] space-y-1">
              <div>Created: {new Date(task.created_at).toLocaleString()}</div>
              <div>Updated: {new Date(task.updated_at).toLocaleString()}</div>
              {task.last_run_at && (
                <div>Last run: {new Date(task.last_run_at).toLocaleString()}</div>
              )}
            </div>
            </>
            )}
          </div>
        )}
      </div>

      {/* Run Task Dialog */}
      {task && (
        <RunTaskDialog
          isOpen={showRunDialog}
          onClose={() => setShowRunDialog(false)}
          taskId={task.id}
          taskGoal={task.goal}
          onSuccess={() => {
            // 刷新 runs 列表会自动发生，因为 useRuns 会重新获取
          }}
        />
      )}
    </>
  );
}

function RunItem({ run }: { run: Run }) {
  const stateColors: Record<string, string> = {
    pending: '#71717a',
    running: '#3b82f6',
    completed: '#22c55e',
    failed: '#ef4444',
    killed: '#71717a',
  };

  return (
    <div className="bg-[#0a0a0b] border border-[#27272a] rounded p-3">
      <div className="flex items-center justify-between mb-2">
        <div className="text-xs text-[#71717a] font-mono">{run.id}</div>
        <div
          className="text-xs px-2 py-0.5 rounded"
          style={{
            backgroundColor: stateColors[run.state] + '20',
            color: stateColors[run.state]
          }}
        >
          {run.state}
        </div>
      </div>
      {run.session_key && (
        <div className="text-xs text-[#a1a1aa] mb-1">
          Session: <span className="font-mono">{run.session_key.slice(0, 16)}...</span>
        </div>
      )}
      <div className="flex items-center justify-between text-xs text-[#52525b]">
        <span>{run.agent_id}</span>
        {run.duration_ms && (
          <span>{(run.duration_ms / 1000).toFixed(1)}s</span>
        )}
      </div>
      {run.error && (
        <div className="mt-2 text-xs text-red-400 bg-red-500/10 rounded p-2">
          {run.error}
        </div>
      )}
    </div>
  );
}
