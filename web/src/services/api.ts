const API_BASE = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:3777';

interface ApiError {
  code: string;
  message: string;
  details?: Record<string, unknown>;
}

class ApiClient {
  private baseUrl: string;

  constructor(baseUrl: string) {
    this.baseUrl = baseUrl;
  }

  private async request<T>(
    path: string,
    options: RequestInit = {}
  ): Promise<T> {
    const url = `${this.baseUrl}${path}`;
    
    const response = await fetch(url, {
      ...options,
      headers: {
        'Content-Type': 'application/json',
        ...options.headers,
      },
    });

    if (!response.ok) {
      const error: ApiError = await response.json().catch(() => ({
        code: 'UNKNOWN_ERROR',
        message: `HTTP ${response.status}`,
      }));
      throw new Error(error.message || 'API request failed');
    }

    return response.json();
  }

  // Tasks
  async getTasks(params?: {
    state?: string;
    priority?: string;
    search?: string;
    limit?: number;
    offset?: number;
  }) {
    const searchParams = new URLSearchParams();
    if (params?.state) searchParams.set('state', params.state);
    if (params?.priority) searchParams.set('priority', params.priority);
    if (params?.search) searchParams.set('search', params.search);
    if (params?.limit) searchParams.set('limit', params.limit.toString());
    if (params?.offset) searchParams.set('offset', params.offset.toString());
    
    const query = searchParams.toString();
    return this.request<{ tasks: Task[]; total: number }>(
      `/api/v1/tasks${query ? `?${query}` : ''}`
    );
  }

  async getTask(id: string) {
    return this.request<Task>(`/api/v1/tasks/${id}`);
  }

  async createTask(data: CreateTaskInput) {
    return this.request<Task>('/api/v1/tasks', {
      method: 'POST',
      body: JSON.stringify(data),
    });
  }

  async updateTask(id: string, data: UpdateTaskInput) {
    return this.request<Task>(`/api/v1/tasks/${id}`, {
      method: 'PATCH',
      body: JSON.stringify(data),
    });
  }

  async deleteTask(id: string) {
    return this.request<void>(`/api/v1/tasks/${id}`, {
      method: 'DELETE',
    });
  }

  // Runs
  async getRuns(taskId: string) {
    return this.request<{ runs: Run[] }>(`/api/v1/tasks/${taskId}/runs`);
  }

  async runTask(taskId: string, options: RunOptions) {
    return this.request<{ run: Run; session: Session }>(
      `/api/v1/tasks/${taskId}/run`,
      {
        method: 'POST',
        body: JSON.stringify(options),
      }
    );
  }

  async killRun(runId: string) {
    return this.request<{ run: Run }>(`/api/v1/runs/${runId}/kill`, {
      method: 'POST',
    });
  }

  // Sessions
  async getSessions(params?: { status?: string; linked?: boolean }) {
    const searchParams = new URLSearchParams();
    if (params?.status) searchParams.set('status', params.status);
    if (params?.linked !== undefined) searchParams.set('linked', params.linked.toString());
    
    const query = searchParams.toString();
    const result = await this.request<{ sessions: any[] }>(
      `/api/v1/sessions${query ? `?${query}` : ''}`
    );
    
    // 转换蛇形命名为驼峰命名
    const sessions = result.sessions.map((s) => ({
      ...s,
      sessionKey: s.session_key || s.sessionKey,
      sessionId: s.session_id || s.sessionId,
      updatedAt: s.updated_at || s.updatedAt,
      sessionFile: s.session_file || s.sessionFile,
    }));
    
    return { sessions };
  }

  async steerSession(sessionKey: string, message: string) {
    return this.request<{ session_key: string; steered_at: string }>(
      `/api/v1/sessions/${sessionKey}/steer`,
      {
        method: 'POST',
        body: JSON.stringify({ message }),
      }
    );
  }

  async attachSession(taskId: string, sessionKey: string) {
    return this.request<{ link: TaskSessionLink }>(
      `/api/v1/tasks/${taskId}/attach-session`,
      {
        method: 'POST',
        body: JSON.stringify({ session_key: sessionKey }),
      }
    );
  }

  async summarizeSession(sessionKey: string) {
    return this.request<Task>(`/api/v1/sessions/${encodeURIComponent(sessionKey)}/summarize`, {
      method: 'POST',
    });
  }

  async createTaskFromSession(sessionKey: string) {
    return this.request<{ success: boolean; task: Task }>(
      `/api/v1/sessions/${encodeURIComponent(sessionKey)}/create-task`,
      { method: 'POST' }
    );
  }

  async syncSessions(limit: number = 10) {
    return this.request<{ processed: number; created: number; failed: number }>(
      `/api/v1/sync?limit=${limit}`,
      { method: 'POST' }
    );
  }

  // Sync Status
  async getSyncStatus() {
    return this.request<{ last_sync: string; total_sessions: number; watcher_running: boolean }>(
      '/api/v1/sync/status'
    );
  }

  async syncPull() {
    return this.request<{ changes: { added: string[]; updated: string[]; removed: string[] } }>(
      '/api/v1/sync/pull',
      { method: 'POST' }
    );
  }

  // Session Analysis
  async analyzeSession(sessionKey: string) {
    return this.request<{ task_suggestions: TaskSuggestion[]; total_suggested: number }>(
      `/api/v1/sessions/${encodeURIComponent(sessionKey)}/analyze`,
      { method: 'POST' }
    );
  }

  async createMultipleTasks(sessionKey: string, taskIndices?: number[]) {
    return this.request<{ created: Task[]; errors: { index: number; error: string }[] }>(
      `/api/v1/sessions/${encodeURIComponent(sessionKey)}/create-tasks`,
      {
        method: 'POST',
        body: JSON.stringify({ task_indices: taskIndices })
      }
    );
  }

  // Task Logs
  async getTaskLogs(taskId: string) {
    return this.request<{ logs: TaskLog[]; total: number }>(
      `/api/v1/tasks/${taskId}/logs`
    );
  }

  async createTaskLog(taskId: string, data: CreateTaskLogInput) {
    return this.request<TaskLog>(`/api/v1/tasks/${taskId}/logs`, {
      method: 'POST',
      body: JSON.stringify(data),
    });
  }

  async generateTaskLogs(taskId: string) {
    return this.request<{ logs: TaskLog[]; total: number }>(
      `/api/v1/tasks/${taskId}/generate-logs`,
      { method: 'POST' }
    );
  }

  async deleteTaskLogs(taskId: string) {
    return this.request<{ deleted: number }>(
      `/api/v1/tasks/${taskId}/logs`,
      { method: 'DELETE' }
    );
  }

  // Memory Task Sync
  async getMemorySyncStatus() {
    return this.request<MemorySyncStatus>('/api/v1/memory/status');
  }

  async triggerMemorySync() {
    return this.request<{ success: boolean; synced_at: string; task_count: number }>(
      '/api/v1/memory/sync',
      { method: 'POST' }
    );
  }

  async getMemoryTasks(params?: { limit?: number; offset?: number }) {
    const searchParams = new URLSearchParams();
    if (params?.limit) searchParams.set('limit', params.limit.toString());
    if (params?.offset) searchParams.set('offset', params.offset.toString());
    
    const query = searchParams.toString();
    return this.request<{ tasks: MemoryTask[]; total: number }>(
      `/api/v1/memory/tasks${query ? `?${query}` : ''}`
    );
  }
}

// Types
export type TaskStatus = 'backlog' | 'ready' | 'running' | 'blocked' | 'waiting' | 'done';

export interface Task {
  id: string;
  title: string;
  goal?: string;
  spec?: string;
  state: TaskStatus;
  project?: string;
  priority?: 'p0' | 'p1' | 'p2';
  labels?: string[];
  run_count: number;
  error_count: number;
  running_runs: number;
  created_at: string;
  updated_at: string;
  last_run_at?: string;
}

export interface CreateTaskInput {
  title: string;
  goal?: string;
  spec?: string;
  priority?: 'p0' | 'p1' | 'p2';
  labels?: string[];
  runbook?: {
    agentId: string;
    model?: string;
    prompt?: string;
    tools?: string[];
    timeout?: number;
  };
}

export interface UpdateTaskInput {
  title?: string;
  state?: TaskStatus;
  priority?: 'p0' | 'p1' | 'p2';
  spec?: string;
  goal?: string;
}

export interface Run {
  id: string;
  task_id: string;
  session_key?: string;
  state: 'pending' | 'running' | 'completed' | 'failed' | 'killed';
  agent_id: string;
  model?: string;
  started_at: string;
  finished_at?: string;
  duration_ms?: number;
  error?: string;
}

export interface RunOptions {
  agentId: string;
  model?: string;
  prompt?: string;
  tools?: string[];
  timeout?: number;
}

export interface Session {
  sessionKey: string;      // 驼峰命名（前端用）
  session_key?: string;     // 蛇形命名（后端返回）
  sessionId: string;
  updatedAt: number;
  updated_at?: number;
  model?: string;
  status: 'active' | 'idle' | 'terminated';
  channel?: string;
  sessionFile?: string;
  session_file?: string;
  agent_id?: string;
  agent_name?: string;
}

export interface TaskSessionLink {
  id: string;
  task_id: string;
  session_key: string;
  link_type: 'spawned' | 'manual';
  linked_at: string;
}

export interface TaskSuggestion {
  title: string;
  goal?: string;
  spec?: string;
  suggested_state: TaskStatus;
  priority?: 'p0' | 'p1' | 'p2';
  labels?: string[];
}

export type TaskPhase = 'planning' | 'research' | 'implementing' | 'testing' | 'completing';

export interface TaskLog {
  id: string;
  task_id: string;
  phase: TaskPhase;
  phase_order: number;
  summary: string;
  detail?: string;
  session_key?: string;
  message_start_idx?: number;
  message_end_idx?: number;
  jsonl_line_start?: number;
  jsonl_line_end?: number;
  started_at?: string;
  ended_at?: string;
  duration_ms?: number;
  key_files?: string[];
  key_tools?: string[];
  confidence?: number;
  created_at: string;
}

export interface CreateTaskLogInput {
  phase: TaskPhase;
  phase_order?: number;
  summary: string;
  detail?: string;
  session_key?: string;
  message_start_idx?: number;
  message_end_idx?: number;
  key_files?: string[];
  key_tools?: string[];
  confidence?: number;
}

// Memory Task Sync Types
export type MemorySyncState = 'idle' | 'syncing' | 'success' | 'error';

export interface MemorySyncStatus {
  last_sync_at: string | null;
  task_count: number;
  sync_state: MemorySyncState;
  error_message?: string;
  next_sync_at?: string;
}

export interface MemoryTask {
  id: string;
  title: string;
  description?: string;
  status: string;
  priority?: 'p0' | 'p1' | 'p2';
  labels?: string[];
  created_at: string;
  updated_at: string;
}

export const api = new ApiClient(API_BASE);
