-- LinearClaw Database Schema
-- Version: 1.1.0 (2026-03-11)
-- 新增：phase_history, task_relations 表

-- ============================================
-- 1. Tasks 表
-- ============================================
CREATE TABLE IF NOT EXISTS tasks (
  id TEXT PRIMARY KEY,                    -- TSK-001
  title TEXT NOT NULL,
  goal TEXT,                              -- 任务目标
  spec TEXT,                              -- 详细规格 (Markdown)
  
  -- 状态机
  state TEXT NOT NULL DEFAULT 'backlog',  -- backlog/ready/running/blocked/waiting/done
  state_reason TEXT,                      -- 状态变更原因
  state_changed_at DATETIME,              -- 上次状态变更时间
  
  -- 执行配置
  agent_id TEXT,                          -- 指定的 Agent
  model TEXT,                             -- 指定的模型
  prompt_template TEXT,                   -- 默认 prompt 模板
  tools_allowed TEXT,                     -- 允许的工具列表 (JSON array)
  timeout_seconds INTEGER DEFAULT 600,    -- 超时时间
  
  -- 上下文
  context_pack TEXT,                      -- JSON: { files: [], links: [], notes: "" }
  
  -- 元数据
  project TEXT,                           -- 项目名称 (jaaz, linearclaw, etc.)
  priority TEXT DEFAULT 'medium',         -- high/medium/low
  labels TEXT,                            -- JSON array
  checklist TEXT,                         -- JSON array: [{text, checked}]
  assignee TEXT,                          -- 指派对象 (agent:pm, agent:fs, agent:qa)
  due DATE,                               -- 截止日期 (YYYY-MM-DD)
  source TEXT,                            -- 来源 (feishu:xxx, agent:xxx)
  
  -- 统计
  run_count INTEGER DEFAULT 0,            -- 总执行次数
  error_count INTEGER DEFAULT 0,          -- 错误次数
  total_duration_ms INTEGER DEFAULT 0,    -- 总耗时
  
  -- 时间戳
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  last_run_at DATETIME                    -- 最后执行时间
);

CREATE INDEX IF NOT EXISTS idx_tasks_state ON tasks(state);
CREATE INDEX IF NOT EXISTS idx_tasks_agent ON tasks(agent_id);
CREATE INDEX IF NOT EXISTS idx_tasks_project ON tasks(project);
CREATE INDEX IF NOT EXISTS idx_tasks_created ON tasks(created_at DESC);

-- ============================================
-- 2. Runs 表
-- ============================================
CREATE TABLE IF NOT EXISTS runs (
  id TEXT PRIMARY KEY,                    -- RUN-001
  task_id TEXT NOT NULL REFERENCES tasks(id),
  session_key TEXT,                       -- OpenClaw session key
  subagent_run_id TEXT,                   -- subagent run id (如果通过 subagent 启动)
  
  -- 状态
  status TEXT NOT NULL DEFAULT 'pending', -- pending/running/completed/failed/killed
  exit_code INTEGER,                      -- 退出码
  
  -- 配置
  agent_id TEXT,                          -- 实际使用的 Agent
  model TEXT,                             -- 实际使用的模型
  prompt TEXT,                            -- 实际使用的 prompt
  tools_used TEXT,                        -- JSON array
  
  -- 结果
  output_preview TEXT,                    -- 输出预览 (前 500 字符)
  error_message TEXT,                     -- 错误信息
  
  -- Token 统计
  input_tokens INTEGER DEFAULT 0,
  output_tokens INTEGER DEFAULT 0,
  total_tokens INTEGER DEFAULT 0,
  
  -- 时间
  started_at DATETIME,
  finished_at DATETIME,
  duration_ms INTEGER,
  
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_runs_task ON runs(task_id);
CREATE INDEX IF NOT EXISTS idx_runs_status ON runs(status);
CREATE INDEX IF NOT EXISTS idx_runs_session ON runs(session_key);

-- ============================================
-- 3. Phase History 表 ✨ NEW
-- ============================================
CREATE TABLE IF NOT EXISTS phase_history (
  id TEXT PRIMARY KEY,
  session_key TEXT NOT NULL,
  task_id TEXT REFERENCES tasks(id),
  
  -- 阶段信息
  phase TEXT NOT NULL,                    -- planning/research/implementing/testing/completing
  previous_phase TEXT,                    -- 上一个阶段
  
  -- 推断依据
  confidence REAL DEFAULT 0.5,            -- 置信度 0-1
  hints TEXT,                             -- JSON array: ["检测到写入操作", "批量读取文件"]
  tool_calls TEXT,                        -- JSON array: 触发阶段转换的工具调用
  
  -- Token 信息
  input_tokens INTEGER,
  output_tokens INTEGER,
  
  -- 时间
  started_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  ended_at DATETIME,
  duration_ms INTEGER
);

CREATE INDEX IF NOT EXISTS idx_phase_session ON phase_history(session_key);
CREATE INDEX IF NOT EXISTS idx_phase_task ON phase_history(task_id);
CREATE INDEX IF NOT EXISTS idx_phase_time ON phase_history(started_at DESC);

-- ============================================
-- 4. Task Relations 表 ✨ NEW
-- ============================================
CREATE TABLE IF NOT EXISTS task_relations (
  id TEXT PRIMARY KEY,
  source_task_id TEXT NOT NULL REFERENCES tasks(id),
  target_task_id TEXT NOT NULL REFERENCES tasks(id),
  
  -- 关联类型
  relation_type TEXT NOT NULL,            -- same_files/same_agent/temporal/semantic
  
  -- 关联强度
  weight REAL DEFAULT 1.0,                -- 关联强度 0-1
  
  -- 关联详情
  metadata TEXT,                          -- JSON: { sharedFiles: [], agentId: "" }
  
  -- 来源
  detected_by TEXT DEFAULT 'automatic',  -- automatic/manual
  
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  
  UNIQUE(source_task_id, target_task_id, relation_type)
);

CREATE INDEX IF NOT EXISTS idx_relation_source ON task_relations(source_task_id);
CREATE INDEX IF NOT EXISTS idx_relation_target ON task_relations(target_task_id);
CREATE INDEX IF NOT EXISTS idx_relation_type ON task_relations(relation_type);

-- ============================================
-- 5. Task Session Links 表
-- ============================================
CREATE TABLE IF NOT EXISTS task_session_links (
  id TEXT PRIMARY KEY,
  task_id TEXT NOT NULL REFERENCES tasks(id),
  session_key TEXT NOT NULL,
  
  -- 关联类型
  link_type TEXT NOT NULL,                -- spawned/manual/steered
  
  -- 元数据
  agent_id TEXT,
  model TEXT,
  note TEXT,                              -- 手动关联时的备注
  
  -- 时间
  linked_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  unlinked_at DATETIME                     -- 取消关联时间
);

CREATE INDEX IF NOT EXISTS idx_link_task ON task_session_links(task_id);
CREATE INDEX IF NOT EXISTS idx_link_session ON task_session_links(session_key);

-- ============================================
-- 6. Artifacts 表
-- ============================================
CREATE TABLE IF NOT EXISTS artifacts (
  id TEXT PRIMARY KEY,
  task_id TEXT REFERENCES tasks(id),
  run_id TEXT REFERENCES runs(id),
  
  -- 类型
  type TEXT NOT NULL,                     -- file/url/doc/feishu
  
  -- 内容
  name TEXT NOT NULL,                     -- 文件名或标题
  path TEXT,                              -- 本地路径 (type=file)
  url TEXT,                               -- URL (type=url/doc)
  
  -- 元数据
  description TEXT,
  content_type TEXT,                      -- MIME type
  
  -- 来源
  created_by TEXT,                        -- agent/user
  
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_artifact_task ON artifacts(task_id);
CREATE INDEX IF NOT EXISTS idx_artifact_run ON artifacts(run_id);

-- ============================================
-- 7. Events 表 (审计 + 推送)
-- ============================================
CREATE TABLE IF NOT EXISTS events (
  id TEXT PRIMARY KEY,
  type TEXT NOT NULL,                     -- 事件类型
  
  -- 关联
  task_id TEXT REFERENCES tasks(id),
  run_id TEXT REFERENCES runs(id),
  session_key TEXT,
  
  -- 内容
  payload TEXT,                           -- JSON
  
  -- 投递状态
  delivered INTEGER DEFAULT 0,            -- 是否已推送
  delivered_at DATETIME,
  
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_events_task ON events(task_id);
CREATE INDEX IF NOT EXISTS idx_events_type ON events(type);
CREATE INDEX IF NOT EXISTS idx_events_time ON events(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_events_undelivered ON events(delivered, created_at);

-- ============================================
-- 8. Sessions Cache 表
-- ============================================
CREATE TABLE IF NOT EXISTS sessions_cache (
  session_key TEXT PRIMARY KEY,           -- OpenClaw session key
  session_id TEXT,                        -- UUID
  
  -- 状态
  status TEXT,                            -- active/idle/archived
  agent_id TEXT,
  model TEXT,
  
  -- 来源
  label TEXT,                             -- session label
  channel TEXT,
  
  -- 关联
  linked_task_id TEXT,                    -- 关联的 Task ID
  
  -- Token 统计
  input_tokens INTEGER DEFAULT 0,
  output_tokens INTEGER DEFAULT 0,
  total_tokens INTEGER DEFAULT 0,
  
  -- 时间
  created_at DATETIME,
  updated_at DATETIME,
  last_message_at DATETIME,
  synced_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  
  -- 原始数据
  raw_json TEXT                           -- sessions.json 中的原始数据
);

CREATE INDEX IF NOT EXISTS idx_session_status ON sessions_cache(status);
CREATE INDEX IF NOT EXISTS idx_session_agent ON sessions_cache(agent_id);
CREATE INDEX IF NOT EXISTS idx_session_task ON sessions_cache(linked_task_id);

-- ============================================
-- 9. Activity Stream 表 ✨ NEW
-- ============================================
CREATE TABLE IF NOT EXISTS activity_stream (
  id TEXT PRIMARY KEY,
  session_key TEXT NOT NULL,
  task_id TEXT REFERENCES tasks(id),
  
  -- 活动类型
  activity_type TEXT NOT NULL,            -- tool_call/message/thinking/phase_change
  
  -- 内容
  title TEXT NOT NULL,                    -- 简短描述
  detail TEXT,                            -- 详细信息
  
  -- 工具信息 (activity_type = tool_call)
  tool_name TEXT,
  tool_args TEXT,                         -- JSON
  
  -- 时间
  occurred_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  
  -- 冗余字段（便于查询）
  agent_id TEXT,
  model TEXT
);

CREATE INDEX IF NOT EXISTS idx_activity_session ON activity_stream(session_key);
CREATE INDEX IF NOT EXISTS idx_activity_task ON activity_stream(task_id);
CREATE INDEX IF NOT EXISTS idx_activity_time ON activity_stream(occurred_at DESC);
CREATE INDEX IF NOT EXISTS idx_activity_type ON activity_stream(activity_type);

-- ============================================
-- 10. Task Logs 表 ✨ NEW (阶段过程记录)
-- ============================================
CREATE TABLE IF NOT EXISTS task_logs (
  id TEXT PRIMARY KEY,
  task_id TEXT NOT NULL REFERENCES tasks(id),
  
  -- 阶段信息
  phase TEXT NOT NULL,                    -- planning/research/implementing/testing/completing
  phase_order INTEGER,                    -- 1, 2, 3... (执行顺序)
  
  -- 总结内容
  summary TEXT NOT NULL,                  -- 阶段总结（一行，用于列表展示）
  detail TEXT,                            -- 详细内容（Markdown）
  
  -- 定位信息（跳转到原始内容）
  session_key TEXT,                       -- 关联的 session
  message_start_idx INTEGER,              -- 对应 session 消息起始索引
  message_end_idx INTEGER,                -- 对应 session 消息结束索引
  jsonl_line_start INTEGER,               -- JSONL 文件行号（可选）
  jsonl_line_end INTEGER,
  
  -- 时间
  started_at DATETIME,
  ended_at DATETIME,
  duration_ms INTEGER,
  
  -- 元数据
  key_files TEXT,                         -- JSON array: 涉及的关键文件
  key_tools TEXT,                         -- JSON array: 使用的工具
  confidence REAL,                        -- 置信度 0-1
  
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_task_logs_task ON task_logs(task_id);
CREATE INDEX IF NOT EXISTS idx_task_logs_phase ON task_logs(phase);
CREATE INDEX IF NOT EXISTS idx_task_logs_order ON task_logs(task_id, phase_order);
CREATE INDEX IF NOT EXISTS idx_task_logs_session ON task_logs(session_key);

-- ============================================
-- Views
-- ============================================

-- Task 摘要视图
CREATE VIEW IF NOT EXISTS v_task_summary AS
SELECT 
  t.id,
  t.title,
  t.state,
  t.agent_id,
  t.priority,
  t.run_count,
  t.error_count,
  t.created_at,
  t.last_run_at,
  ph.phase AS current_phase,
  ph.confidence AS phase_confidence,
  COUNT(DISTINCT tsl.session_key) AS session_count,
  COUNT(DISTINCT tr.target_task_id) AS relation_count
FROM tasks t
LEFT JOIN phase_history ph ON t.id = ph.task_id AND ph.ended_at IS NULL
LEFT JOIN task_session_links tsl ON t.id = tsl.task_id
LEFT JOIN task_relations tr ON t.id = tr.source_task_id
GROUP BY t.id, ph.id;

-- Session 摘要视图
CREATE VIEW IF NOT EXISTS v_session_summary AS
SELECT
  sc.session_key,
  sc.agent_id,
  sc.model,
  sc.status,
  sc.linked_task_id,
  sc.last_message_at,
  ph.phase AS current_phase,
  ph.confidence AS phase_confidence,
  COUNT(DISTINCT asa.id) AS activity_count
FROM sessions_cache sc
LEFT JOIN phase_history ph ON sc.session_key = ph.session_key AND ph.ended_at IS NULL
LEFT JOIN activity_stream asa ON sc.session_key = asa.session_key
GROUP BY sc.session_key, ph.id;

-- 任务关系图视图
CREATE VIEW IF NOT EXISTS v_task_graph AS
SELECT
  tr.source_task_id AS source,
  tr.target_task_id AS target,
  tr.relation_type,
  tr.weight,
  tr.metadata,
  t1.title AS source_title,
  t2.title AS target_title
FROM task_relations tr
JOIN tasks t1 ON tr.source_task_id = t1.id
JOIN tasks t2 ON tr.target_task_id = t2.id;

-- ============================================
-- Triggers
-- ============================================

-- 更新 tasks.updated_at
CREATE TRIGGER IF NOT EXISTS trg_tasks_updated_at
AFTER UPDATE ON tasks
FOR EACH ROW
BEGIN
  UPDATE tasks SET updated_at = CURRENT_TIMESTAMP WHERE id = NEW.id;
END;

-- 创建任务时发送事件
CREATE TRIGGER IF NOT EXISTS trg_task_created_event
AFTER INSERT ON tasks
FOR EACH ROW
BEGIN
  INSERT INTO events (id, type, task_id, payload, created_at)
  VALUES (
    'EVT-' || lower(hex(randomblob(8))),
    'task.created',
    NEW.id,
    json_object('title', NEW.title, 'state', NEW.state),
    CURRENT_TIMESTAMP
  );
END;

-- 任务状态变更时发送事件
CREATE TRIGGER IF NOT EXISTS trg_task_state_changed_event
AFTER UPDATE OF state ON tasks
FOR EACH ROW WHEN OLD.state != NEW.state
BEGIN
  INSERT INTO events (id, type, task_id, payload, created_at)
  VALUES (
    'EVT-' || lower(hex(randomblob(8))),
    'task.state_changed',
    NEW.id,
    json_object('from', OLD.state, 'to', NEW.state, 'reason', NEW.state_reason),
    CURRENT_TIMESTAMP
  );
END;

-- Run 创建时发送事件
CREATE TRIGGER IF NOT EXISTS trg_run_created_event
AFTER INSERT ON runs
FOR EACH ROW
BEGIN
  INSERT INTO events (id, type, task_id, run_id, payload, created_at)
  VALUES (
    'EVT-' || lower(hex(randomblob(8))),
    'run.created',
    NEW.task_id,
    NEW.id,
    json_object('session_key', NEW.session_key, 'agent_id', NEW.agent_id),
    CURRENT_TIMESTAMP
  );
END;

-- 阶段变更时发送事件 ✨ NEW
CREATE TRIGGER IF NOT EXISTS trg_phase_changed_event
AFTER INSERT ON phase_history
FOR EACH ROW
BEGIN
  INSERT INTO events (id, type, task_id, session_key, payload, created_at)
  VALUES (
    'EVT-' || lower(hex(randomblob(8))),
    'phase.changed',
    NEW.task_id,
    NEW.session_key,
    json_object(
      'phase', NEW.phase,
      'previous_phase', NEW.previous_phase,
      'confidence', NEW.confidence,
      'hints', NEW.hints
    ),
    CURRENT_TIMESTAMP
  );
END;

-- 任务关联发现时发送事件 ✨ NEW
CREATE TRIGGER IF NOT EXISTS trg_relation_detected_event
AFTER INSERT ON task_relations
FOR EACH ROW
BEGIN
  INSERT INTO events (id, type, task_id, payload, created_at)
  VALUES (
    'EVT-' || lower(hex(randomblob(8))),
    'relation.detected',
    NEW.source_task_id,
    json_object(
      'target_task_id', NEW.target_task_id,
      'relation_type', NEW.relation_type,
      'weight', NEW.weight
    ),
    CURRENT_TIMESTAMP
  );
END;

-- ============================================
-- 初始化数据
-- ============================================

-- 默认看板列配置（可以存放在 tasks 的 label 中）
-- 这里只是占位，实际配置可以在前端硬编码或存放于单独的配置表

-- ============================================
-- Version History
-- ============================================
-- v1.1.0 (2026-03-11): 新增 phase_history, task_relations, activity_stream 表
-- v1.0.0 (2026-03-11): 初始版本
