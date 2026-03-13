'use client';

import { useState } from 'react';

interface CreateTaskModalProps {
  isOpen: boolean;
  onClose: () => void;
  onSubmit: (data: { title: string; goal?: string; priority?: 'p0' | 'p1' | 'p2' }) => void;
  loading?: boolean;
}

export function CreateTaskModal({ isOpen, onClose, onSubmit, loading }: CreateTaskModalProps) {
  const [title, setTitle] = useState('');
  const [goal, setGoal] = useState('');
  const [priority, setPriority] = useState<'p0' | 'p1' | 'p2' | undefined>(undefined);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!title.trim()) return;
    onSubmit({ title: title.trim(), goal: goal.trim() || undefined, priority });
    setTitle('');
    setGoal('');
    setPriority(undefined);
  };

  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center">
      {/* Backdrop */}
      <div
        className="absolute inset-0 bg-black/60"
        onClick={onClose}
      />
      
      {/* Modal */}
      <div className="relative bg-[#18181b] border border-[#27272a] rounded-lg w-full max-w-md p-4 shadow-xl">
        <h2 className="text-lg font-semibold text-[#fafafa] mb-4">Create New Task</h2>
        
        <form onSubmit={handleSubmit}>
          {/* Title */}
          <div className="mb-4">
            <label className="block text-sm text-[#a1a1aa] mb-1">Title *</label>
            <input
              type="text"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Enter task title"
              className="w-full h-10 bg-[#0a0a0b] border border-[#27272a] rounded-md px-3 text-sm text-[#fafafa] placeholder-[#71717a] focus:border-[#3b82f6] focus:outline-none"
              autoFocus
            />
          </div>

          {/* Goal */}
          <div className="mb-4">
            <label className="block text-sm text-[#a1a1aa] mb-1">Goal</label>
            <textarea
              value={goal}
              onChange={(e) => setGoal(e.target.value)}
              placeholder="Describe the task goal..."
              rows={3}
              className="w-full bg-[#0a0a0b] border border-[#27272a] rounded-md px-3 py-2 text-sm text-[#fafafa] placeholder-[#71717a] focus:border-[#3b82f6] focus:outline-none resize-none"
            />
          </div>

          {/* Priority */}
          <div className="mb-4">
            <label className="block text-sm text-[#a1a1aa] mb-1">Priority</label>
            <div className="flex gap-2">
              {(['p0', 'p1', 'p2'] as const).map((p) => (
                <button
                  key={p}
                  type="button"
                  onClick={() => setPriority(priority === p ? undefined : p)}
                  className={`
                    px-3 py-1.5 rounded text-sm font-medium transition-colors
                    ${priority === p
                      ? p === 'p0'
                        ? 'bg-red-500/20 text-red-400 border border-red-500/50'
                        : p === 'p1'
                        ? 'bg-yellow-500/20 text-yellow-400 border border-yellow-500/50'
                        : 'bg-blue-500/20 text-blue-400 border border-blue-500/50'
                      : 'bg-[#27272a] text-[#a1a1aa] hover:bg-[#3f3f46]'
                    }
                  `}
                >
                  {p.toUpperCase()}
                </button>
              ))}
            </div>
          </div>

          {/* Actions */}
          <div className="flex justify-end gap-2 mt-6">
            <button
              type="button"
              onClick={onClose}
              className="px-4 py-2 rounded-md text-sm text-[#a1a1aa] hover:bg-[#27272a] transition-colors"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={!title.trim() || loading}
              className="px-4 py-2 rounded-md bg-[#3b82f6] text-white text-sm font-medium hover:bg-[#60a5fa] disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
            >
              {loading ? 'Creating...' : 'Create Task'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
