'use client';

import { useState, useMemo, useCallback } from 'react';
import { Board } from '@/components/board/Board';
import { Header } from '@/components/layout/Header';
import { Sidebar } from '@/components/layout/Sidebar';
import { CreateTaskModal } from '@/components/common/CreateTaskModal';
import { TaskDrawer } from '@/components/drawer/TaskDrawer';
import { useDrawerStore } from '@/hooks/useDrawerStore';
import { useTasks, useCreateTask, useUpdateTask } from '@/hooks/useApi';
import { useWebSocket } from '@/hooks/useWebSocket';
import { Task, TaskStatus } from '@/services/api';

const DEFAULT_COLUMNS: { id: TaskStatus; title: string; color: string }[] = [
  { id: 'backlog', title: 'Backlog', color: '#71717a' },
  { id: 'ready', title: 'Ready', color: '#fbbf24' },
  { id: 'running', title: 'Running', color: '#3b82f6' },
  { id: 'blocked', title: 'Blocked', color: '#ef4444' },
  { id: 'waiting', title: 'Waiting', color: '#a855f7' },
  { id: 'done', title: 'Done', color: '#22c55e' },
];

// 将 API Task 转换为组件需要的格式
function adaptTask(task: Task) {
  return {
    id: task.id,
    title: task.title,
    status: task.state,
    agentId: undefined,
    project: task.project,
    priority: task.priority,
    labels: task.labels,
    runCount: task.run_count,
    sessionCount: 0,
    lastRunAt: task.last_run_at,
    createdAt: task.created_at,
    updatedAt: task.updated_at,
  };
}

export default function Home() {
  const [isCreateModalOpen, setIsCreateModalOpen] = useState(false);
  const { tasks, loading, error, refetch } = useTasks();
  const { createTask, loading: creating } = useCreateTask();
  const { updateTask } = useUpdateTask();
  const { openDrawer } = useDrawerStore();
  
  // 初始化 WebSocket 连接
  useWebSocket();

  const adaptedTasks = useMemo(() => tasks.map(adaptTask), [tasks]);

  const handleCreateTask = async (data: { title: string; goal?: string; priority?: 'p0' | 'p1' | 'p2' }) => {
    const result = await createTask({
      title: data.title,
      goal: data.goal,
      priority: data.priority,
    });
    if (result) {
      setIsCreateModalOpen(false);
      refetch();
    }
  };

  const handleTaskClick = useCallback((task: { id: string }) => {
    openDrawer(task.id);
  }, [openDrawer]);

  const handleTaskMove = useCallback(async (taskId: string, newStatus: TaskStatus) => {
    console.log('[Page] Moving task:', taskId, '->', newStatus);
    try {
      await updateTask(taskId, { state: newStatus });
      console.log('[Page] Task updated, refetching...');
      refetch();
    } catch (error) {
      console.error('[Page] Failed to update task:', error);
    }
  }, [updateTask, refetch]);

  return (
    <div className="h-screen flex flex-col bg-[#0a0a0b]">
      {/* Header */}
      <Header onCreateTask={() => setIsCreateModalOpen(true)} />

      {/* Main Content */}
      <div className="flex-1 flex overflow-hidden">
        {/* Sidebar */}
        <Sidebar />

        {/* Board */}
        <main className="flex-1 overflow-hidden">
          {loading ? (
            <div className="flex items-center justify-center h-full">
              <div className="text-[#71717a]">Loading tasks...</div>
            </div>
          ) : error ? (
            <div className="flex items-center justify-center h-full">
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
          ) : (
            <Board
              tasks={adaptedTasks}
              columns={DEFAULT_COLUMNS}
              onTaskClick={handleTaskClick}
              onTaskMove={handleTaskMove}
            />
          )}
        </main>
      </div>

      {/* Create Task Modal */}
      <CreateTaskModal
        isOpen={isCreateModalOpen}
        onClose={() => setIsCreateModalOpen(false)}
        onSubmit={handleCreateTask}
        loading={creating}
      />

      {/* Task Drawer */}
      <TaskDrawer />
    </div>
  );
}
