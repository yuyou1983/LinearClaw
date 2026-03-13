'use client';

interface HeaderProps {
  onCreateTask?: () => void;
}

export function Header({ onCreateTask }: HeaderProps) {
  return (
    <header className="h-14 border-b border-[#27272a] flex items-center justify-between px-4 bg-[#111113]">
      {/* Logo */}
      <div className="flex items-center gap-3">
        <div className="w-8 h-8 rounded-md bg-[#3b82f6] flex items-center justify-center text-white font-bold text-sm">
          LC
        </div>
        <h1 className="text-lg font-semibold text-[#fafafa]">LinearClaw</h1>
      </div>

      {/* 搜索栏 */}
      <div className="flex-1 max-w-md mx-8">
        <div className="relative">
          <input
            type="text"
            placeholder="Search tasks... (Press / to focus)"
            className="w-full h-9 bg-[#18181b] border border-[#27272a] rounded-md px-3 py-1.5 text-sm text-[#fafafa] placeholder-[#71717a] focus:border-[#3b82f6] focus:outline-none transition-colors"
          />
          <kbd className="absolute right-2 top-1/2 -translate-y-1/2 text-xs text-[#71717a] bg-[#27272a] px-1.5 py-0.5 rounded">
            ⌘K
          </kbd>
        </div>
      </div>

      {/* 右侧操作 */}
      <div className="flex items-center gap-2">
        <button
          onClick={onCreateTask}
          className="h-9 px-3 rounded-md bg-[#3b82f6] text-white text-sm font-medium hover:bg-[#60a5fa] transition-colors"
        >
          + New Task
        </button>
      </div>
    </header>
  );
}
