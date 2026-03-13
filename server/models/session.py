"""
OpenClaw Session 数据模型

基于 sessions.json 结构分析报告定义的类型
"""

from typing import Optional
from pydantic import BaseModel, Field
from datetime import datetime


class DeliveryContext(BaseModel):
    """投递上下文"""
    channel: str


class Origin(BaseModel):
    """会话来源"""
    provider: str
    surface: str
    chatType: str


class SkillInfo(BaseModel):
    """简化版 Skill 信息"""
    name: str = ""
    primaryEnv: Optional[str] = None
    requiredEnv: list[str] = Field(default_factory=list)


class ResolvedSkill(BaseModel):
    """完整解析的 Skill 信息"""
    name: str
    description: str
    filePath: str
    baseDir: str
    source: str
    disableModelInvocation: bool = False
    primaryEnv: Optional[str] = None
    requiredEnv: list[str] = Field(default_factory=list)


class SkillsSnapshot(BaseModel):
    """Skills 快照"""
    prompt: str
    skills: list[SkillInfo] = Field(default_factory=list)
    resolvedSkills: list[ResolvedSkill] = Field(default_factory=list)
    version: int = 0

    model_config = {"extra": "ignore"}


class BootstrapTruncation(BaseModel):
    """Bootstrap 截断配置"""
    warningMode: str = "once"
    warningShown: bool = False
    truncatedFiles: int = 0
    nearLimitFiles: int = 0
    totalNearLimit: bool = False


class SandboxConfig(BaseModel):
    """沙箱配置"""
    mode: str = "off"
    sandboxed: bool = False


class SystemPromptStats(BaseModel):
    """System Prompt 统计"""
    chars: int
    projectContextChars: int
    nonProjectContextChars: int


class InjectedFile(BaseModel):
    """注入的工作区文件"""
    name: str
    path: str
    missing: bool
    rawChars: int
    injectedChars: int
    truncated: bool


class SkillEntry(BaseModel):
    """Skill 统计条目"""
    name: str
    blockChars: int


class SkillsReport(BaseModel):
    """Skills 报告"""
    promptChars: int
    entries: list[SkillEntry] = Field(default_factory=list)


class ToolEntry(BaseModel):
    """Tool 统计条目"""
    name: str
    summaryChars: int
    schemaChars: int
    propertiesCount: int


class ToolsReport(BaseModel):
    """Tools 报告"""
    listChars: int
    schemaChars: int
    entries: list[ToolEntry] = Field(default_factory=list)


class SystemPromptReport(BaseModel):
    """System Prompt 报告"""
    source: str
    generatedAt: int
    sessionId: str
    sessionKey: str
    provider: str
    model: str
    workspaceDir: str
    bootstrapMaxChars: int
    bootstrapTotalMaxChars: int
    bootstrapTruncation: BootstrapTruncation
    sandbox: SandboxConfig
    systemPrompt: SystemPromptStats
    injectedWorkspaceFiles: list[InjectedFile] = Field(default_factory=list)
    skills: SkillsReport
    tools: ToolsReport


class Session(BaseModel):
    """OpenClaw Session 对象"""
    sessionId: str
    updatedAt: int
    systemSent: bool = False
    abortedLastRun: bool = False
    chatType: Optional[str] = None
    deliveryContext: Optional[DeliveryContext] = None
    lastChannel: Optional[str] = None
    channel: Optional[str] = None
    origin: Optional[Origin] = None
    sessionFile: Optional[str] = None  # cron session 可能没有此字段
    compactionCount: int = 0
    skillsSnapshot: Optional[SkillsSnapshot] = None
    modelProvider: Optional[str] = None
    model: str
    contextTokens: Optional[int] = None
    inputTokens: Optional[int] = None
    outputTokens: Optional[int] = None
    totalTokens: Optional[int] = None
    totalTokensFresh: Optional[bool] = None
    cacheRead: Optional[int] = None
    cacheWrite: Optional[int] = None
    systemPromptReport: Optional[SystemPromptReport] = None

    @property
    def sessionKey_from_file(self) -> str:
        """从 sessionKey 获取（需从顶层键注入）"""
        return getattr(self, '_sessionKey', '')

    def is_active(self, threshold_seconds: int = 300) -> bool:
        """判断会话是否活跃（默认 5 分钟内更新）"""
        now = int(datetime.now().timestamp() * 1000)
        return (now - self.updatedAt) < threshold_seconds * 1000


class SessionSummary(BaseModel):
    """Session 摘要（用于列表展示）"""
    sessionKey: str
    sessionId: str
    updatedAt: int
    model: str
    status: str  # running | idle | aborted
    channel: Optional[str] = None
    sessionFile: Optional[str] = None


class SessionsRoot(BaseModel):
    """sessions.json 根对象"""
    root: dict[str, Session] = Field(default_factory=dict)

    class Config:
        populate_by_name = True
