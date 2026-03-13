import { useState, useEffect, useCallback } from 'react';
import { api, Task, CreateTaskInput, UpdateTaskInput, Run, Session } from '@/services/api';

// Tasks
export function useTasks(filters?: {
  state?: string;
  priority?: string;
  search?: string;
}) {
  const [tasks, setTasks] = useState<Task[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<Error | null>(null);

  const fetchTasks = useCallback(async () => {
    try {
      setLoading(true);
      const result = await api.getTasks(filters);
      setTasks(result.tasks);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err : new Error('Failed to fetch tasks'));
    } finally {
      setLoading(false);
    }
  }, [filters?.state, filters?.priority, filters?.search]);

  useEffect(() => {
    fetchTasks();
  }, [fetchTasks]);

  return { tasks, loading, error, refetch: fetchTasks };
}

export function useTask(id: string | null) {
  const [task, setTask] = useState<Task | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<Error | null>(null);

  useEffect(() => {
    if (!id) {
      setTask(null);
      return;
    }

    const fetchTask = async () => {
      try {
        setLoading(true);
        const result = await api.getTask(id);
        setTask(result);
        setError(null);
      } catch (err) {
        setError(err instanceof Error ? err : new Error('Failed to fetch task'));
      } finally {
        setLoading(false);
      }
    };

    fetchTask();
  }, [id]);

  const updateTask = async (data: UpdateTaskInput) => {
    if (!id) return null;
    try {
      const result = await api.updateTask(id, data);
      setTask(result);
      return result;
    } catch (err) {
      throw err instanceof Error ? err : new Error('Failed to update task');
    }
  };

  const deleteTask = async () => {
    if (!id) return;
    await api.deleteTask(id);
    setTask(null);
  };

  return { task, loading, error, updateTask, deleteTask };
}

export function useCreateTask() {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<Error | null>(null);

  const createTask = async (data: CreateTaskInput): Promise<Task | null> => {
    try {
      setLoading(true);
      const result = await api.createTask(data);
      setError(null);
      return result;
    } catch (err) {
      setError(err instanceof Error ? err : new Error('Failed to create task'));
      return null;
    } finally {
      setLoading(false);
    }
  };

  return { createTask, loading, error };
}

export function useUpdateTask() {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<Error | null>(null);

  const updateTask = async (id: string, data: UpdateTaskInput): Promise<Task | null> => {
    try {
      setLoading(true);
      console.log('[useUpdateTask] Updating task:', id, data);
      const result = await api.updateTask(id, data);
      console.log('[useUpdateTask] Result:', result);
      setError(null);
      return result;
    } catch (err) {
      console.error('[useUpdateTask] Error:', err);
      setError(err instanceof Error ? err : new Error('Failed to update task'));
      return null;
    } finally {
      setLoading(false);
    }
  };

  return { updateTask, loading, error };
}

// Runs
export function useRuns(taskId: string | null) {
  const [runs, setRuns] = useState<Run[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<Error | null>(null);

  useEffect(() => {
    if (!taskId) {
      setRuns([]);
      return;
    }

    const fetchRuns = async () => {
      try {
        setLoading(true);
        const result = await api.getRuns(taskId);
        setRuns(result.runs);
        setError(null);
      } catch (err) {
        setError(err instanceof Error ? err : new Error('Failed to fetch runs'));
      } finally {
        setLoading(false);
      }
    };

    fetchRuns();
  }, [taskId]);

  const runTask = async (options: { agentId: string; prompt?: string }) => {
    if (!taskId) return null;
    try {
      const result = await api.runTask(taskId, options);
      // Add new run to list
      setRuns((prev) => [result.run, ...prev]);
      return result;
    } catch (err) {
      throw err instanceof Error ? err : new Error('Failed to run task');
    }
  };

  const killRun = async (runId: string) => {
    try {
      const result = await api.killRun(runId);
      setRuns((prev) =>
        prev.map((r) => (r.id === runId ? result.run : r))
      );
      return result;
    } catch (err) {
      throw err instanceof Error ? err : new Error('Failed to kill run');
    }
  };

  return { runs, loading, error, runTask, killRun };
}

// Sessions
export function useSessions(filters?: { status?: string; linked?: boolean }) {
  const [sessions, setSessions] = useState<Session[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<Error | null>(null);

  const fetchSessions = useCallback(async () => {
    try {
      setLoading(true);
      const result = await api.getSessions(filters);
      setSessions(result.sessions);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err : new Error('Failed to fetch sessions'));
    } finally {
      setLoading(false);
    }
  }, [filters?.status, filters?.linked]);

  useEffect(() => {
    fetchSessions();
  }, [fetchSessions]);

  const steerSession = async (sessionKey: string, message: string) => {
    try {
      await api.steerSession(sessionKey, message);
      // Optionally refetch to update state
      fetchSessions();
    } catch (err) {
      throw err instanceof Error ? err : new Error('Failed to steer session');
    }
  };

  return { sessions, loading, error, refetch: fetchSessions, steerSession };
}
