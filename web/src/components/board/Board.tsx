'use client';

import { useMemo, useState } from 'react';
import {
  DndContext,
  DragOverlay,
  DragStartEvent,
  DragEndEvent,
  DragOverEvent,
  closestCenter,
  KeyboardSensor,
  PointerSensor,
  useSensor,
  useSensors,
} from '@dnd-kit/core';
import {
  arrayMove,
  SortableContext,
  sortableKeyboardCoordinates,
  verticalListSortingStrategy,
} from '@dnd-kit/sortable';
import { Column } from './Column';
import { api, TaskStatus } from '@/services/api';
import { MemorySyncStatus } from '@/components/memory';

interface TaskItem {
  id: string;
  title: string;
  status: string;
  agentId?: string;
  priority?: 'p0' | 'p1' | 'p2';
  project?: string;
  labels?: string[];
  runCount: number;
  sessionCount: number;
  lastRunAt?: string;
  createdAt: string;
  updatedAt: string;
}

interface ColumnConfig {
  id: string;
  title: string;
  color: string;
}

interface BoardProps {
  tasks: TaskItem[];
  columns?: ColumnConfig[];
  onTaskClick?: (task: TaskItem) => void;
  onTaskMove?: (taskId: string, newStatus: TaskStatus) => void;
}

const DEFAULT_COLUMNS: ColumnConfig[] = [
  { id: 'backlog', title: 'Backlog', color: '#71717a' },
  { id: 'ready', title: 'Ready', color: '#fbbf24' },
  { id: 'running', title: 'Running', color: '#3b82f6' },
  { id: 'blocked', title: 'Blocked', color: '#ef4444' },
  { id: 'waiting', title: 'Waiting', color: '#a855f7' },
  { id: 'done', title: 'Done', color: '#22c55e' },
];

export function Board({ 
  tasks, 
  columns = DEFAULT_COLUMNS, 
  onTaskClick,
  onTaskMove 
}: BoardProps) {
  const [activeTask, setActiveTask] = useState<TaskItem | null>(null);
  const [overId, setOverId] = useState<string | null>(null);

  // DnD sensors - 使用更宽松的激活约束
  const sensors = useSensors(
    useSensor(PointerSensor, {
      activationConstraint: {
        distance: 3,
      },
    }),
    useSensor(KeyboardSensor, {
      coordinateGetter: sortableKeyboardCoordinates,
    })
  );

  // 按状态分组
  const tasksByStatus = useMemo(() => {
    const grouped: Record<string, TaskItem[]> = {};
    columns.forEach((col) => {
      grouped[col.id] = [];
    });
    tasks.forEach((task) => {
      if (grouped[task.status]) {
        grouped[task.status].push(task);
      }
    });
    return grouped;
  }, [tasks, columns]);

  const handleDragStart = (event: DragStartEvent) => {
    const { active } = event;
    const task = tasks.find(t => t.id === active.id);
    setActiveTask(task || null);
    console.log('[DnD] Drag start:', active.id);
  };

  const handleDragOver = (event: DragOverEvent) => {
    const { over } = event;
    setOverId(over?.id as string || null);
  };

  const handleDragEnd = async (event: DragEndEvent) => {
    const { active, over } = event;
    setActiveTask(null);
    setOverId(null);
    
    console.log('[DnD] Drag end:', { active: active.id, over: over?.id });
    
    if (!over) {
      console.log('[DnD] No drop target');
      return;
    }

    const taskId = active.id as string;
    const newStatus = over.id as TaskStatus;

    // 检查是否真的改变了状态
    const task = tasks.find(t => t.id === taskId);
    if (!task) {
      console.log('[DnD] Task not found');
      return;
    }
    
    if (task.status === newStatus) {
      console.log('[DnD] Same status, skip');
      return;
    }

    console.log('[DnD] Moving task:', taskId, '->', newStatus);

    // 调用回调或直接更新
    if (onTaskMove) {
      onTaskMove(taskId, newStatus);
    } else {
      try {
        await api.updateTask(taskId, { state: newStatus });
        console.log('[DnD] Task updated successfully');
      } catch (error) {
        console.error('[DnD] Failed to update task:', error);
      }
    }
  };

  const handleDragCancel = () => {
    setActiveTask(null);
    setOverId(null);
    console.log('[DnD] Drag cancel');
  };

  return (
    <div className="flex flex-col h-full">
      {/* Header with sync status */}
      <div className="flex items-center justify-between px-4 py-2 border-b border-[#27272a]">
        <h2 className="text-sm font-medium text-[#a1a1aa]">Tasks</h2>
        <MemorySyncStatus compact onSyncComplete={() => {
          // Trigger a refresh of tasks if needed
          console.log('[Board] Memory sync completed');
        }} />
      </div>
      
      <DndContext
        sensors={sensors}
        collisionDetection={closestCenter}
        onDragStart={handleDragStart}
        onDragOver={handleDragOver}
        onDragEnd={handleDragEnd}
        onDragCancel={handleDragCancel}
      >
        <div className="flex gap-4 flex-1 p-4 overflow-x-auto">
          {columns.map((column) => (
            <Column
              key={column.id}
              column={column}
              tasks={tasksByStatus[column.id] || []}
              onTaskClick={onTaskClick}
              isOver={overId === column.id}
            />
          ))}
        </div>

        {/* 拖拽时的覆盖层 */}
        <DragOverlay dropAnimation={null}>
          {activeTask ? (
            <div className="bg-[#18181b] border-2 border-[#3b82f6] rounded-md p-3 shadow-xl">
              <span className="text-xs text-[#71717a] font-mono">{activeTask.id}</span>
              <h3 className="text-sm font-medium text-[#fafafa] mt-1">{activeTask.title}</h3>
            </div>
          ) : null}
        </DragOverlay>
      </DndContext>
    </div>
  );
}
