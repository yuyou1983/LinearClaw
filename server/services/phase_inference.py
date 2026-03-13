"""
Phase Inference - 从 JSONL 内容推断执行阶段

基于工具调用和消息内容推断 Agent 当前所处的工作阶段
"""

from enum import Enum
from typing import List, Dict, Optional, Any
from dataclasses import dataclass
import json


class Phase(str, Enum):
    """执行阶段"""
    PLANNING = "planning"
    RESEARCH = "research"
    IMPLEMENTING = "implementing"
    TESTING = "testing"
    COMPLETING = "completing"


@dataclass
class PhaseInferenceResult:
    """阶段推断结果"""
    phase: Phase
    confidence: float  # 0.0 - 1.0
    hints: List[str]   # 推断依据
    tool_calls: List[str]  # 相关工具调用


# 关键词配置
PHASE_KEYWORDS = {
    Phase.PLANNING: {
        "keywords": ["plan", "approach", "strategy", "design", "outline", "roadmap", "breakdown"],
        "tools": [],  # 无特定工具
    },
    Phase.RESEARCH: {
        "keywords": ["search", "read", "explore", "analyze", "investigate", "understand", "examine"],
        "tools": ["read", "web_search", "web_fetch", "image", "pdf"],
    },
    Phase.IMPLEMENTING: {
        "keywords": ["write", "edit", "create", "implement", "build", "update", "refactor", "fix"],
        "tools": ["write", "edit"],
    },
    Phase.TESTING: {
        "keywords": ["test", "verify", "check", "validate", "assert", "run", "execute", "passing", "failing"],
        "tools": [],  # exec 可能在很多阶段使用，不作为主要判断
    },
}

# 阶段优先级（用于解决冲突）
PHASE_PRIORITY = [
    Phase.TESTING,
    Phase.IMPLEMENTING,
    Phase.RESEARCH,
    Phase.PLANNING,
]


def extract_tool_names(jsonl_lines: List[Dict]) -> List[str]:
    """
    从 JSONL 行中提取工具调用名称

    Args:
        jsonl_lines: JSONL 行数据列表

    Returns:
        工具名称列表
    """
    tool_names = []
    
    for line in jsonl_lines:
        # 检查是否有 tool_use
        content = line.get("content", [])
        if isinstance(content, list):
            for block in content:
                if isinstance(block, dict):
                    if block.get("type") == "tool_use":
                        tool_name = block.get("name")
                        if tool_name:
                            tool_names.append(tool_name)
    
    return tool_names


def extract_text_content(jsonl_lines: List[Dict]) -> str:
    """
    从 JSONL 行中提取文本内容

    Args:
        jsonl_lines: JSONL 行数据列表

    Returns:
        合并的文本内容
    """
    texts = []
    
    for line in jsonl_lines:
        content = line.get("content", [])
        if isinstance(content, list):
            for block in content:
                if isinstance(block, dict) and block.get("type") == "text":
                    text = block.get("text", "")
                    if text:
                        texts.append(text)
        elif isinstance(content, str):
            texts.append(content)
    
    return " ".join(texts).lower()


def score_phase(text_content: str, tool_names: List[str], phase: Phase) -> tuple[float, List[str]]:
    """
    计算某个阶段的得分

    Args:
        text_content: 文本内容
        tool_names: 工具调用列表
        phase: 目标阶段

    Returns:
        (得分, 提示列表)
    """
    config = PHASE_KEYWORDS.get(phase, {"keywords": [], "tools": []})
    score = 0.0
    hints = []
    
    # 检查关键词
    keywords = config.get("keywords", [])
    keyword_matches = []
    for keyword in keywords:
        if keyword in text_content:
            keyword_matches.append(keyword)
    
    if keyword_matches:
        # Testing 阶段关键词权重更高
        keyword_weight = 0.5 if phase == Phase.TESTING else 0.3
        score += len(keyword_matches) * keyword_weight
        hints.append(f"关键词匹配: {', '.join(keyword_matches[:3])}")
    
    # 检查工具调用
    tools = config.get("tools", [])
    tool_matches = [t for t in tool_names if t in tools]
    
    if tool_matches:
        # 工具匹配权重更高
        score += len(tool_matches) * 0.5
        hints.append(f"工具调用: {', '.join(tool_matches[:5])}")
    
    # 限制最大分数
    return min(score, 1.0), hints


def infer_phase(jsonl_lines: List[Dict]) -> PhaseInferenceResult:
    """
    从 JSONL 内容推断当前阶段

    规则：
    - Planning: 包含 "plan", "approach", "strategy" 关键词
    - Research: 包含 "search", "read", "explore", "analyze"
    - Implementing: 包含 "write", "edit", "create", "implement"
    - Testing: 包含 "test", "verify", "check", "run"

    Args:
        jsonl_lines: JSONL 行数据列表（建议传入最近 50-200 行）

    Returns:
        PhaseInferenceResult 包含阶段、置信度和推断依据
    """
    if not jsonl_lines:
        return PhaseInferenceResult(
            phase=Phase.PLANNING,
            confidence=0.0,
            hints=["无数据"],
            tool_calls=[]
        )
    
    # 提取特征
    tool_names = extract_tool_names(jsonl_lines)
    text_content = extract_text_content(jsonl_lines)
    
    # 计算各阶段得分
    scores: Dict[Phase, tuple[float, List[str]]] = {}
    for phase in Phase:
        if phase == Phase.COMPLETING:
            continue  # completing 需要特殊处理
        scores[phase] = score_phase(text_content, tool_names, phase)
    
    # 找到最高分阶段（考虑优先级）
    best_phase = Phase.PLANNING
    best_score = 0.0
    best_hints: List[str] = []
    
    for phase in PHASE_PRIORITY:
        score, hints = scores.get(phase, (0.0, []))
        if score > best_score:
            best_score = score
            best_phase = phase
            best_hints = hints
    
    # 计算置信度
    total_score = sum(s for s, _ in scores.values())
    confidence = best_score / total_score if total_score > 0 else 0.0
    
    # 如果得分都很低，默认为 planning
    if best_score < 0.2:
        best_phase = Phase.PLANNING
        confidence = 0.3
        best_hints = ["默认阶段（无明确信号）"]
    
    return PhaseInferenceResult(
        phase=best_phase,
        confidence=round(confidence, 2),
        hints=best_hints,
        tool_calls=tool_names[-10:]  # 最近 10 个工具调用
    )


def detect_phase_transition(
    previous: Optional[Phase],
    current: Phase,
    confidence: float
) -> bool:
    """
    检测是否发生阶段转换

    Args:
        previous: 上一个阶段
        current: 当前阶段
        confidence: 当前阶段置信度

    Returns:
        是否发生有效转换
    """
    if previous is None:
        return True
    
    if previous == current:
        return False
    
    # 只有在置信度足够高时才确认转换
    return confidence >= 0.5


# 便捷函数
def infer_phase_from_strings(jsonl_string_lines: List[str]) -> PhaseInferenceResult:
    """
    从 JSONL 字符串列表推断阶段

    Args:
        jsonl_string_lines: JSONL 字符串行列表

    Returns:
        PhaseInferenceResult
    """
    parsed_lines = []
    for line in jsonl_string_lines:
        try:
            parsed_lines.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    
    return infer_phase(parsed_lines)
