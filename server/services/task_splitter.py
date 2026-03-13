"""
Task Splitter - 分析 session 并拆解成多个 Task

支持三种拆解策略：
1. 基于时间间隔（超过 30 分钟无消息 → 新 Task）
2. 基于关键词（检测 "现在做 X"、"接下来 Y"、"然后 Z" 等）
3. 基于文件/项目（操作不同文件/目录 → 不同 Task）

智能总结方案：
- 优先使用 summarize CLI（支持 glm/gemini 模型）
- 降级使用 oracle CLI（需要 OpenAI/Gemini API key）
- 最终降级使用规则提取
"""

import json
import re
import subprocess
import os
import tempfile
from typing import Optional
from datetime import datetime
from dataclasses import dataclass, field
from concurrent.futures import ThreadPoolExecutor

from services.data_collector import DataCollector
from services.database import get_db

# 线程池用于执行 CLI
_executor = ThreadPoolExecutor(max_workers=2)


@dataclass
class TaskSuggestion:
    """Task 建议"""
    title: str
    goal: str
    messages_range: list[int]  # [start, end] 消息索引范围
    suggested_state: str  # backlog/ready/running/done
    priority: str  # high/medium/low
    confidence: float  # 0.0 - 1.0
    split_reason: str  # 拆分原因
    key_files: list[str] = field(default_factory=list)  # 涉及的关键文件
    key_tools: list[str] = field(default_factory=list)  # 使用的工具
    timestamp_start: Optional[int] = None  # 开始时间戳
    timestamp_end: Optional[int] = None  # 结束时间戳


class TaskSplitter:
    """分析 session 并拆解成多个 Task"""

    # 时间间隔阈值（分钟）
    TIME_GAP_THRESHOLD_MINUTES = 30

    # 主题切换关键词
    TOPIC_CHANGE_PATTERNS = [
        r"现在(做|开始|处理)",
        r"接下来",
        r"然后(我们)?(来做|开始)",
        r"之后",
        r"另外",
        r"顺便",
        r"先(完成|做)",
        r"第一步|第二步|第三步",
        r"首先|其次|最后",
        r"Let me (now|then|next)",
        r"Now (let's|I'll)",
        r"Next,",
        r"Then,",
        r"After that",
    ]

    # 高优先级关键词
    HIGH_PRIORITY_PATTERNS = [
        r"紧急",
        r"urgent",
        r"bug",
        r"fix",
        r"重要",
        r"critical",
        r"必须",
        r"ASAP",
        r"尽快",
    ]

    def __init__(self):
        self.collector = DataCollector()
        self.db = get_db()

    def analyze_session(self, session_key: str) -> list[dict]:
        """
        分析 session，返回建议的 Task 列表

        Returns:
            [
                {
                    "title": "Task 1",
                    "goal": "...",
                    "messages_range": [0, 15],
                    "suggested_state": "done",
                    "confidence": 0.8
                },
                ...
            ]
        """
        # 获取 session 数据
        summary = self.collector.get_session_summary(session_key)
        messages = summary.get("messages", [])

        if not messages:
            # 没有消息，返回一个默认 Task
            return [self._create_default_task(session_key, summary)]

        # 获取完整的 JSONL 条目（包含工具调用等信息）
        jsonl_entries = self.collector.get_session_jsonl(session_key, lines=500)

        # 综合使用多种策略检测分割点
        split_points = self._detect_split_points(messages, jsonl_entries)

        # 根据分割点创建 Task 建议
        tasks = self._create_task_suggestions(
            messages, jsonl_entries, split_points, session_key, summary
        )

        return [self._task_to_dict(t) for t in tasks]

    def split_by_time_gap(
        self, messages: list, gap_minutes: int = None
    ) -> list[list[int]]:
        """
        按时间间隔拆分消息

        Args:
            messages: 消息列表
            gap_minutes: 时间间隔阈值（分钟）

        Returns:
            [[0, 15], [16, 35], ...] 消息索引范围列表
        """
        if gap_minutes is None:
            gap_minutes = self.TIME_GAP_THRESHOLD_MINUTES

        if not messages:
            return []

        ranges = []
        start_idx = 0
        prev_timestamp = None

        for idx, msg in enumerate(messages):
            timestamp = msg.get("timestamp")
            if timestamp is None:
                continue

            if prev_timestamp is not None:
                gap_ms = timestamp - prev_timestamp
                gap_min = gap_ms / (1000 * 60)

                if gap_min >= gap_minutes:
                    # 发现时间间隔，创建新的分段
                    ranges.append([start_idx, idx - 1])
                    start_idx = idx

            prev_timestamp = timestamp

        # 添加最后一个分段
        ranges.append([start_idx, len(messages) - 1])

        return ranges

    def detect_topic_change(self, messages: list) -> list[int]:
        """
        检测主题切换点

        Returns:
            [3, 15, 28, ...] 切换点的消息索引
        """
        change_points = []

        for idx, msg in enumerate(messages):
            if msg.get("role") != "user":
                continue

            content = msg.get("content", "")
            if not content:
                continue

            # 检查是否匹配主题切换模式
            for pattern in self.TOPIC_CHANGE_PATTERNS:
                if re.search(pattern, content, re.IGNORECASE):
                    change_points.append(idx)
                    break

        return change_points

    def detect_file_context_change(
        self, jsonl_entries: list, messages: list
    ) -> list[int]:
        """
        检测文件/项目上下文切换点

        Returns:
            [5, 12, ...] 切换点的消息索引
        """
        # 映射 JSONL 条目到消息索引
        msg_to_entry_map = self._build_msg_entry_map(jsonl_entries, messages)

        change_points = []
        prev_files = set()

        for idx, msg in enumerate(messages):
            if msg.get("role") != "user":
                continue

            # 获取此消息附近的工具调用涉及的文件
            entry_idx = msg_to_entry_map.get(idx, idx)
            current_files = self._extract_files_from_entries(
                jsonl_entries, start_idx=max(0, entry_idx - 3), end_idx=entry_idx + 3
            )

            # 检查是否有明显的文件上下文变化
            if prev_files and current_files:
                # 计算文件集合的相似度
                intersection = prev_files & current_files
                union = prev_files | current_files
                if union:
                    similarity = len(intersection) / len(union)
                    # 如果相似度低于 0.3，认为是上下文切换
                    if similarity < 0.3:
                        change_points.append(idx)

            prev_files = current_files

        return change_points

    def _detect_split_points(
        self, messages: list, jsonl_entries: list
    ) -> list[int]:
        """
        综合检测分割点

        使用投票机制：多个策略都指向同一个分割点时，置信度更高

        Returns:
            排序后的分割点索引列表
        """
        # 策略 1: 时间间隔
        time_gaps = set()
        prev_timestamp = None
        for idx, msg in enumerate(messages):
            timestamp = msg.get("timestamp")
            if timestamp is None:
                continue
            # 确保 timestamp 是数字
            if isinstance(timestamp, str):
                try:
                    # 尝试解析 ISO 格式时间戳
                    from datetime import datetime
                    dt = datetime.fromisoformat(timestamp.replace('Z', '+00:00'))
                    timestamp = int(dt.timestamp() * 1000)
                except (ValueError, TypeError):
                    continue
            timestamp = int(timestamp)
            if prev_timestamp is not None:
                gap_min = (timestamp - prev_timestamp) / (1000 * 60)
                if gap_min >= self.TIME_GAP_THRESHOLD_MINUTES:
                    time_gaps.add(idx)
            prev_timestamp = timestamp

        # 策略 2: 主题切换
        topic_changes = set(self.detect_topic_change(messages))

        # 策略 3: 文件上下文切换
        file_changes = set(self.detect_file_context_change(jsonl_entries, messages))

        # 合并所有分割点，并计算置信度
        all_points = time_gaps | topic_changes | file_changes

        # 过滤：只保留至少被两个策略支持的分割点，或者时间间隔分割点
        # 这样可以避免过度分割
        final_points = set()
        for point in all_points:
            support_count = 0
            if point in time_gaps:
                support_count += 2  # 时间间隔权重更高
            if point in topic_changes:
                support_count += 1
            if point in file_changes:
                support_count += 1

            if support_count >= 2:
                final_points.add(point)

        # 如果没有有效的分割点，尝试使用所有主题切换点
        if not final_points and topic_changes:
            final_points = topic_changes

        return sorted(final_points)

    def _create_task_suggestions(
        self,
        messages: list,
        jsonl_entries: list,
        split_points: list[int],
        session_key: str,
        summary: dict,
    ) -> list[TaskSuggestion]:
        """根据分割点创建 Task 建议"""
        tasks = []

        if not split_points:
            # 没有分割点，整个 session 作为一个 Task
            tasks.append(
                self._create_task_from_range(
                    messages, jsonl_entries, 0, len(messages) - 1, session_key, summary
                )
            )
        else:
            # 有分割点，创建多个 Task
            prev_end = -1
            for split_idx in split_points:
                if split_idx > prev_end + 1:
                    tasks.append(
                        self._create_task_from_range(
                            messages,
                            jsonl_entries,
                            prev_end + 1,
                            split_idx - 1,
                            session_key,
                            summary,
                        )
                    )
                prev_end = split_idx - 1

            # 最后一个分段
            if prev_end + 1 < len(messages):
                tasks.append(
                    self._create_task_from_range(
                        messages,
                        jsonl_entries,
                        prev_end + 1,
                        len(messages) - 1,
                        session_key,
                        summary,
                    )
                )

        return tasks

    def _create_task_from_range(
        self,
        messages: list,
        jsonl_entries: list,
        start_idx: int,
        end_idx: int,
        session_key: str,
        summary: dict,
    ) -> TaskSuggestion:
        """从消息范围创建 Task 建议"""
        segment_messages = messages[start_idx : end_idx + 1]

        # 提取标题和目标
        title, goal = self._extract_title_and_goal(segment_messages)

        # 推断状态
        suggested_state = self._infer_state(segment_messages, end_idx, len(messages))

        # 推断优先级
        priority = self._infer_priority(segment_messages)

        # 计算置信度
        confidence = self._calculate_confidence(segment_messages)

        # 提取关键文件和工具
        key_files = self._extract_key_files(messages, jsonl_entries, start_idx, end_idx)
        key_tools = self._extract_key_tools(jsonl_entries, start_idx, end_idx)

        # 获取时间范围
        timestamp_start = None
        timestamp_end = None
        if segment_messages:
            timestamp_start = segment_messages[0].get("timestamp")
            timestamp_end = segment_messages[-1].get("timestamp")

        # 拆分原因
        split_reason = f"消息范围 [{start_idx}, {end_idx}]"

        return TaskSuggestion(
            title=title,
            goal=goal,
            messages_range=[start_idx, end_idx],
            suggested_state=suggested_state,
            priority=priority,
            confidence=confidence,
            split_reason=split_reason,
            key_files=key_files,
            key_tools=key_tools,
            timestamp_start=timestamp_start,
            timestamp_end=timestamp_end,
        )

    def _extract_title_and_goal(self, messages: list, use_oracle: bool = True) -> tuple[str, str]:
        """
        提取 Task 标题和目标
        
        Args:
            messages: 消息列表
            use_oracle: 是否使用 oracle CLI 做智能总结（默认 True）
        
        Returns:
            (title, goal) 元组
        """
        # 过滤有效消息
        valid_messages = self._filter_valid_messages(messages)
        
        if not valid_messages:
            return "Untitled Task", None
        
        # 尝试使用 oracle CLI 做智能总结
        if use_oracle:
            try:
                title, goal = self._extract_title_via_oracle(valid_messages)
                if title and title != "Untitled Task":
                    return title, goal
            except Exception as e:
                print(f"[TaskSplitter] oracle failed, fallback to rule-based: {e}")
        
        # 降级：规则提取
        return self._extract_title_rule_based(valid_messages)
    
    def _filter_valid_messages(self, messages: list) -> list:
        """过滤有效的消息（排除系统消息和元数据）"""
        skip_patterns = [
            "A new session",
            "Sender (untrusted metadata)",
            "OpenClaw runtime context",
            "[Inter-session message]",
            "[Internal task completion",
            "This context is runtime-generated",
            "System:",
        ]
        
        valid = []
        for msg in messages:
            if msg.get("role") != "user":
                continue
            content = msg.get("content", "")
            if not content:
                continue
            # 跳过系统消息
            if any(pattern in content[:100] for pattern in skip_patterns):
                continue
            # 跳过 JSON 格式的消息（通常是元数据）
            if content.strip().startswith("{") and "untrusted" in content[:100]:
                continue
            # 跳过太短的消息
            if len(" ".join(content.split())) < 5:
                continue
            valid.append(msg)
        
        return valid
    
    def _extract_title_via_oracle(self, messages: list) -> tuple[str, str]:
        """
        使用 summarize CLI 或 oracle CLI 做智能总结
        
        优先级：
        1. summarize CLI（临时文件） - 支持 glm 模型
        2. oracle CLI - 需要 OpenAI/Gemini API key
        3. 抛出异常，降级到规则提取
        """
        # 格式化消息
        msg_text = self._format_messages_for_oracle(messages[:10])
        
        prompt = f"""分析以下对话，生成任务标题和目标。

对话内容：
{msg_text}

要求：
1. title: 简洁的任务标题（不超过30字，概括核心任务）
2. goal: 任务目标描述（不超过100字，说明具体要完成什么）

只返回 JSON，不要其他内容：
{{"title": "任务标题", "goal": "任务目标"}}
"""
        
        # 方案 1: 使用 summarize CLI（临时文件）
        try:
            import tempfile
            with tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False) as f:
                f.write(prompt)
                temp_path = f.name
            
            try:
                output = self._run_summarize_sync(temp_path)
                parsed = json.loads(output)
                return parsed.get("title", "Untitled Task"), parsed.get("goal")
            finally:
                os.unlink(temp_path)
        except Exception as e:
            print(f"[TaskSplitter] summarize CLI failed: {e}")
        
        # 方案 2: 使用 oracle CLI
        try:
            output = self._run_oracle_sync(prompt)
            parsed = json.loads(output)
            return parsed.get("title", "Untitled Task"), parsed.get("goal")
        except Exception as e:
            print(f"[TaskSplitter] oracle CLI failed: {e}")
            raise
    
    def _run_summarize_sync(self, file_path: str) -> str:
        """同步执行 summarize CLI"""
        # 优先使用 OpenAI（因为 OPENAI_API_KEY 已配置）
        cmd = [
            "summarize",
            file_path,
            "--model", "openai/gpt-4o-mini",  # 使用 OpenAI
            "--length", "short",
        ]
        
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=60,
        )
        
        if result.returncode != 0:
            raise RuntimeError(f"summarize failed: {result.stderr}")
        
        # summarize 返回的是总结文本
        output = result.stdout.strip()
        
        # 尝试从输出中提取 JSON
        import re
        json_match = re.search(r'\{[^{}]*"title"[^{}]*"goal"[^{}]*\}', output, re.DOTALL)
        if json_match:
            return json_match.group(0)
        
        # 如果没有找到 JSON，构造一个简单的响应
        # summarize 返回的是总结，我们用它作为 goal
        return json.dumps({
            "title": output[:50] + "..." if len(output) > 50 else output,
            "goal": output[:200]
        })
    
    def _run_oracle_sync(self, prompt: str) -> str:
        """同步执行 oracle CLI"""
        # 优先使用 OpenAI（因为 OPENAI_API_KEY 已配置）
        cmd = [
            "oracle",
            "--engine", "api",
            "--model", "gpt-4o-mini",  # 使用 OpenAI（便宜）
            "-p", prompt,
        ]
        
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=60,
        )
        
        if result.returncode != 0:
            raise RuntimeError(f"oracle failed: {result.stderr}")
        
        output = result.stdout.strip()
        
        # 清理可能的 markdown 代码块
        if "```" in output:
            # 提取代码块中的内容
            import re
            # 匹配 ```json ... ``` 或 ``` ... ```
            match = re.search(r'```(?:json)?\s*\n(.*?)\n```', output, re.DOTALL)
            if match:
                return match.group(1).strip()
        
        return output
    
    def _format_messages_for_oracle(self, messages: list) -> str:
        """格式化消息供 oracle 分析"""
        lines = []
        for i, msg in enumerate(messages):
            content = msg.get("content", "")
            # 截取前 500 字
            content = " ".join(content.split())[:500]
            lines.append(f"[{i+1}] {content}")
        return "\n".join(lines)
    
    def _extract_title_rule_based(self, messages: list) -> tuple[str, str]:
        """规则提取标题和目标（降级方案）"""
        content = messages[0].get("content", "")
        clean_content = " ".join(content.split())
        
        # 取前 50 字作为标题
        title = clean_content[:50].strip()
        if len(clean_content) > 50:
            title += "..."
        # 取前 100 字作为目标
        goal = clean_content[:100].strip()
        
        return title, goal

    def _infer_state(
        self, messages: list, end_idx: int, total_messages: int
    ) -> str:
        """推断 Task 状态"""
        # 如果是最后一个分段，检查是否有明确的结束标志
        if end_idx >= total_messages - 1:
            # 检查最后几条消息
            for msg in reversed(messages[-5:]):
                if msg.get("role") == "assistant":
                    content = msg.get("content", "").lower()
                    if any(
                        kw in content
                        for kw in [
                            "完成",
                            "finished",
                            "done",
                            "成功",
                            "success",
                            "已解决",
                        ]
                    ):
                        return "done"

            # 如果 session 还在运行中
            return "running"

        # 中间的分段，假设已完成
        return "done"

    def _infer_priority(self, messages: list) -> str:
        """推断优先级"""
        for msg in messages:
            content = msg.get("content", "").lower()
            for pattern in self.HIGH_PRIORITY_PATTERNS:
                if re.search(pattern, content, re.IGNORECASE):
                    return "high"
        return "medium"

    def _calculate_confidence(self, messages: list) -> float:
        """计算置信度"""
        if not messages:
            return 0.3

        # 基础置信度
        confidence = 0.5

        # 有用户消息
        user_msgs = [m for m in messages if m.get("role") == "user"]
        if user_msgs:
            confidence += 0.1

        # 有 assistant 回复
        assistant_msgs = [m for m in messages if m.get("role") == "assistant"]
        if assistant_msgs:
            confidence += 0.1

        # 消息数量较多
        if len(messages) >= 5:
            confidence += 0.1

        return min(confidence, 1.0)

    def _build_msg_entry_map(
        self, jsonl_entries: list, messages: list
    ) -> dict[int, int]:
        """构建消息索引到 JSONL 条目索引的映射"""
        # 简化实现：假设消息顺序与 JSONL 条目顺序一致
        return {i: i for i in range(len(messages))}

    def _extract_files_from_entries(
        self, jsonl_entries: list, start_idx: int, end_idx: int
    ) -> set[str]:
        """从 JSONL 条目中提取文件路径"""
        files = set()
        for entry in jsonl_entries[start_idx : end_idx + 1]:
            # 从工具调用中提取文件路径
            tool_name = entry.get("tool_name") or entry.get("name")
            tool_args = entry.get("arguments", {})

            if tool_name in ["read", "write", "edit"]:
                if "file_path" in tool_args:
                    files.add(tool_args["file_path"])
                if "path" in tool_args:
                    files.add(tool_args["path"])
            elif tool_name == "exec":
                # 从命令中提取可能的文件路径
                command = tool_args.get("command", "")
                # 简单匹配文件路径模式
                import re

                paths = re.findall(r"[./\w]+\.\w+", command)
                files.update(paths[:3])  # 最多取 3 个

        return files

    def _extract_key_files(
        self, messages: list, jsonl_entries: list, start_idx: int, end_idx: int
    ) -> list[str]:
        """提取涉及的关键文件"""
        files = self._extract_files_from_entries(jsonl_entries, start_idx, end_idx)
        # 返回最常见的文件（按路径长度排序，优先返回项目文件）
        sorted_files = sorted(
            files, key=lambda x: (x.count("/"), len(x)), reverse=True
        )
        return sorted_files[:5]

    def _extract_key_tools(
        self, jsonl_entries: list, start_idx: int, end_idx: int
    ) -> list[str]:
        """提取使用的关键工具"""
        tools = set()
        for entry in jsonl_entries[start_idx : end_idx + 1]:
            tool_name = entry.get("tool_name") or entry.get("name")
            if tool_name:
                tools.add(tool_name)
        return list(tools)[:10]

    def _create_default_task(self, session_key: str, summary: dict) -> dict:
        """创建默认 Task（当没有消息时）"""
        return TaskSuggestion(
            title=f"Session: {session_key}",
            goal="Auto-generated task from session",
            messages_range=[0, 0],
            suggested_state="backlog",
            priority="medium",
            confidence=0.3,
            split_reason="No messages found",
        )

    def _task_to_dict(self, task: TaskSuggestion) -> dict:
        """将 TaskSuggestion 转换为字典"""
        return {
            "title": task.title,
            "goal": task.goal,
            "messages_range": task.messages_range,
            "suggested_state": task.suggested_state,
            "priority": task.priority,
            "confidence": task.confidence,
            "split_reason": task.split_reason,
            "key_files": task.key_files,
            "key_tools": task.key_tools,
            "timestamp_start": task.timestamp_start,
            "timestamp_end": task.timestamp_end,
        }


def analyze_session(session_key: str) -> list[dict]:
    """
    分析 session 并返回 Task 建议（便捷函数）
    """
    splitter = TaskSplitter()
    return splitter.analyze_session(session_key)


async def create_multiple_tasks(
    session_key: str, task_indices: Optional[list[int]] = None
) -> dict:
    """
    从 session 创建多个 Task

    Args:
        session_key: Session 键
        task_indices: 选择创建哪些 Task（None = 全部）

    Returns:
        {
            "success": True,
            "created": [...],
            "skipped": [...],
            "errors": [...]
        }
    """
    splitter = TaskSplitter()
    db = get_db()

    # 分析 session
    suggestions = splitter.analyze_session(session_key)

    # 选择要创建的 Task
    if task_indices is not None:
        selected = [suggestions[i] for i in task_indices if i < len(suggestions)]
    else:
        selected = suggestions

    results = {
        "success": True,
        "session_key": session_key,
        "created": [],
        "skipped": [],
        "errors": [],
    }

    for idx, suggestion in enumerate(selected):
        try:
            # 创建 Task
            task = db.insert_task(
                {
                    "title": suggestion["title"],
                    "goal": suggestion["goal"],
                    "state": suggestion["suggested_state"],
                    "priority": suggestion["priority"],
                    # model 字段预期为 str，这里用会话模型/或留空
                    "model": None,
                }
            )

            # 创建 session 关联
            db.insert_session_link(
                {
                    "task_id": task["id"],
                    "session_key": session_key,
                    "link_type": "automatic_split",
                }
            )

            results["created"].append(
                {
                    "task_id": task["id"],
                    "title": task["title"],
                    "suggestion_index": idx,
                }
            )

        except Exception as e:
            results["errors"].append(
                {
                    "suggestion_index": idx,
                    "title": suggestion["title"],
                    "error": str(e),
                }
            )

    if results["errors"]:
        results["success"] = len(results["created"]) > 0

    return results
