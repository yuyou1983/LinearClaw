'use client';

import { useState } from 'react';
import { api } from '@/services/api';

// 硬编码 agent 列表（后端暂无 agents API）
const AGENT_OPTIONS = [
  { value: 'fs', label: 'fs (FileSystem)' },
  { value: 'pm', label: 'pm (Project Manager)' },
  { value: 'qa', label: 'qa (Quality Assurance)' },
];

const MODEL_OPTIONS = [
  { value: 'glm', label: 'GLM' },
  { value: 'gpt', label: 'GPT' },
  { value: 'mimo', label: 'MiMo' },
  { value: 'qwen', label: 'Qwen' },
];

interface RunTaskDialogProps {
  isOpen: boolean;
  onClose: () => void;
  taskId: string;
  taskGoal?: string;
  onSuccess?: () => void;
}

export function RunTaskDialog({
  isOpen,
  onClose,
  taskId,
  taskGoal,
  onSuccess,
}: RunTaskDialogProps) {
  const [agentId, setAgentId] = useState('fs');
  const [model, setModel] = useState('glm');
  const [prompt, setPrompt] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError(null);

    try {
      await api.runTask(taskId, {
        agentId,
        model,
        prompt: prompt.trim() || undefined,
      });
      onSuccess?.();
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to run task');
    } finally {
      setLoading(false);
    }
  };

  const handleClose = () => {
    if (!loading) {
      setPrompt('');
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
      <div className="relative bg-[#18181b] border border-[#27272a] rounded-lg w-full max-w-md p-4 shadow-xl">
        <h2 className="text-lg font-semibold text-[#fafafa] mb-4">Run Task</h2>
        
        <form onSubmit={handleSubmit}>
          {/* Agent 选择 */}
          <div className="mb-4">
            <label className="block text-sm text-[#a1a1aa] mb-1">Agent</label>
            <select
              value={agentId}
              onChange={(e) => setAgentId(e.target.value)}
              className="w-full h-10 bg-[#0a0a0b] border border-[#27272a] rounded-md px-3 text-sm text-[#fafafa] focus:border-[#3b82f6] focus:outline-none appearance-none cursor-pointer"
            >
              {AGENT_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </div>

          {/* Model 选择 */}
          <div className="mb-4">
            <label className="block text-sm text-[#a1a1aa] mb-1">Model</label>
            <select
              value={model}
              onChange={(e) => setModel(e.target.value)}
              className="w-full h-10 bg-[#0a0a0b] border border-[#27272a] rounded-md px-3 text-sm text-[#fafafa] focus:border-[#3b82f6] focus:outline-none appearance-none cursor-pointer"
            >
              {MODEL_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </div>

          {/* Prompt 覆盖 */}
          <div className="mb-4">
            <label className="block text-sm text-[#a1a1aa] mb-1">
              Prompt Override
              <span className="text-[#52525b] ml-1">(optional)</span>
            </label>
            <textarea
              value={prompt}
              onChange={(e) => setPrompt(e.target.value)}
              placeholder={taskGoal || 'Override the task goal...'}
              rows={3}
              className="w-full bg-[#0a0a0b] border border-[#27272a] rounded-md px-3 py-2 text-sm text-[#fafafa] placeholder-[#71717a] focus:border-[#3b82f6] focus:outline-none resize-none"
            />
            {taskGoal && !prompt && (
              <p className="mt-1 text-xs text-[#52525b]">
                Default: {taskGoal.length > 60 ? taskGoal.slice(0, 60) + '...' : taskGoal}
              </p>
            )}
          </div>

          {/* 错误提示 */}
          {error && (
            <div className="mb-4 p-3 bg-red-500/10 border border-red-500/30 rounded text-sm text-red-400">
              {error}
            </div>
          )}

          {/* Actions */}
          <div className="flex justify-end gap-2 mt-6">
            <button
              type="button"
              onClick={handleClose}
              disabled={loading}
              className="px-4 py-2 rounded-md text-sm text-[#a1a1aa] hover:bg-[#27272a] transition-colors disabled:opacity-50"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={loading}
              className="px-4 py-2 rounded-md bg-[#3b82f6] text-white text-sm font-medium hover:bg-[#60a5fa] disabled:opacity-50 disabled:cursor-not-allowed transition-colors flex items-center gap-2"
            >
              {loading ? (
                <>
                  <svg className="animate-spin h-4 w-4" viewBox="0 0 24 24">
                    <circle
                      className="opacity-25"
                      cx="12"
                      cy="12"
                      r="10"
                      stroke="currentColor"
                      strokeWidth="4"
                      fill="none"
                    />
                    <path
                      className="opacity-75"
                      fill="currentColor"
                      d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"
                    />
                  </svg>
                  Running...
                </>
              ) : (
                'Run Task'
              )}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
