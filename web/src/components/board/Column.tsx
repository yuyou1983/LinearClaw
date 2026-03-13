'use client';

import { useDroppable, useDraggable } from '@dnd-kit/core';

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
  currentPhase?: 'planning' | 'research' | 'implementing' | 'testing';
}

interface ColumnConfig {
  id: string;
  title: string;
  color: string;
}

interface ColumnProps {
  column: ColumnConfig;
  tasks: TaskItem[];
  onTaskClick?: (task: TaskItem) => void;
  isOver?: boolean;
}

export function Column({ column, tasks, onTaskClick, isOver }: ColumnProps) {
  const { setNodeRef } = useDroppable({
    id: column.id,
    data: { column },
  });

  return (
    <div className="flex flex-col h-full min-w-[280px] max-w-[320px]">
      {/* 列头 */}
      <div className="flex items-center justify-between mb-3 px-1">
        <div className="flex items-center gap-2">
          <div
            className="w-2 h-2 rounded-full"
            style={{ backgroundColor: column.color }}
          />
          <h2 className="text-sm font-medium text-[#fafafa]">{column.title}</h2>
          <span className="text-xs text-[#71717a] bg-[#27272a] px-1.5 py-0.5 rounded">
            {tasks.length}
          </span>
        </div>
      </div>

      {/* 卡片列表 - Droppable 区域 */}
      <div
        ref={setNodeRef}
        className={`
          flex-1 overflow-y-auto space-y-2 pr-1 rounded-lg transition-colors p-2
          min-h-[200px]
          ${isOver ? 'bg-[#3b82f6]/20 border-2 border-dashed border-[#3b82f6]' : ''}
        `}
      >
        {tasks.length === 0 ? (
          <div className="flex items-center justify-center h-full min-h-[150px] border border-dashed border-[#27272a] rounded-md">
            <span className="text-xs text-[#71717a]">Drop tasks here</span>
          </div>
        ) : (
          tasks.map((task) => (
            <TaskCard
              key={task.id}
              task={task}
              statusColor={column.color}
              onClick={() => onTaskClick?.(task)}
            />
          ))
        )}
      </div>
    </div>
  );
}

interface TaskCardProps {
  task: TaskItem;
  statusColor: string;
  onClick?: () => void;
}

// Project 配置
const PROJECT_CONFIG: Record<string, { color: string }> = {
  linearclaw: { color: '#3b82f6' },
  jaaz: { color: '#a855f7' },
};

// Phase 配置
const PHASE_CONFIG: Record<string, { icon: string; label: string; color: string }> = {
  planning: { icon: '📋', label: 'Planning', color: '#a855f7' },
  research: { icon: '🔍', label: 'Research', color: '#3b82f6' },
  implementing: { icon: '⚙️', label: 'Implementing', color: '#fbbf24' },
  testing: { icon: '🧪', label: 'Testing', color: '#22c55e' },
};

function TaskCard({ task, statusColor, onClick }: TaskCardProps) {
  const priorityBadges: Record<string, string> = {
    p0: 'bg-red-500/20 text-red-400',
    p1: 'bg-yellow-500/20 text-yellow-400',
    p2: 'bg-blue-500/20 text-blue-400',
    high: 'bg-red-500/20 text-red-400',
    medium: 'bg-yellow-500/20 text-yellow-400',
    low: 'bg-blue-500/20 text-blue-400',
  };

  const projectConfig = task.project ? PROJECT_CONFIG[task.project] : null;
  const phaseInfo = task.currentPhase ? PHASE_CONFIG[task.currentPhase] : null;

  // 让卡片可拖动
  const { attributes, listeners, setNodeRef, transform, isDragging } = useDraggable({
    id: task.id,
    data: { task },
  });

  const style = transform
    ? {
        transform: `translate3d(${transform.x}px, ${transform.y}px, 0)`,
        borderLeftColor: statusColor,
      }
    : { borderLeftColor: statusColor };

  return (
    <div
      ref={setNodeRef}
      className={`
        bg-[#18181b] border border-[#27272a] border-l-2 rounded-md p-3 
        cursor-grab select-none touch-none
        hover:bg-[#1f1f23] hover:border-[#3f3f46]
        transition-all duration-150
        ${isDragging ? 'opacity-30 shadow-lg ring-2 ring-[#3b82f6]' : ''}
      `}
      style={style}
      onDoubleClick={onClick}
      {...attributes}
      {...listeners}
    >
      {/* 标题行 */}
      <div className="flex items-start justify-between gap-2 mb-2">
        <div className="flex items-center gap-1.5">
          <span className="text-xs text-[#71717a] font-mono">{task.id}</span>
          {/* Project Badge */}
          {projectConfig && (
            <span
              className="text-xs px-1.5 py-0.5 rounded"
              style={{ 
                backgroundColor: projectConfig.color + '20',
                color: projectConfig.color 
              }}
              title={`Project: ${task.project}`}
            >
              {task.project}
            </span>
          )}
        </div>
        <div className="flex items-center gap-1.5">
          {/* Phase 指示器 */}
          {phaseInfo && (
            <span
              className="text-xs px-1.5 py-0.5 rounded flex items-center gap-1"
              style={{ 
                backgroundColor: phaseInfo.color + '20',
                color: phaseInfo.color 
              }}
              title={phaseInfo.label}
            >
              <span>{phaseInfo.icon}</span>
              <span className="hidden sm:inline">{phaseInfo.label}</span>
            </span>
          )}
          {/* Priority */}
          {task.priority && (
            <span className={`text-xs px-1.5 py-0.5 rounded ${priorityBadges[task.priority] || 'bg-gray-500/20 text-gray-400'}`}>
              {task.priority.toUpperCase()}
            </span>
          )}
        </div>
      </div>

      {/* 标题 */}
      <h3 className="text-sm font-medium text-[#fafafa] mb-2 line-clamp-2">
        {task.title}
      </h3>

      {/* 元信息 */}
      <div className="flex items-center justify-between text-xs text-[#71717a]">
        <div className="flex items-center gap-2">
          {task.agentId && (
            <span className="text-[#a1a1aa]">{task.agentId}</span>
          )}
        </div>
        <div className="flex items-center gap-2">
          {task.runCount > 0 && (
            <span>{task.runCount} run{task.runCount > 1 ? 's' : ''}</span>
          )}
        </div>
      </div>

      {/* 运行状态指示 */}
      {task.status === 'running' && (
        <div className="mt-2 flex items-center gap-1.5 text-xs text-[#3b82f6]">
          <span className="animate-pulse">●</span>
          <span>Running...</span>
        </div>
      )}
    </div>
  );
}
