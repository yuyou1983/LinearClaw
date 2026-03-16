# MEMORY.md - 长期记忆

> **最后更新**: 2026-03-12
> **Task Extractor**: 已启用 memory-task-extractor skill

---

## 📋 Active Tasks (待办事项)

### 🔴 P0 - Critical (紧急)
> 暂无

### 🟡 P1 - Important (重要)
- [ ] {{jaaz-comfyui-dynamic-loading}} Jaaz: ComfyUI 动态加载优化 (Added: 2026-03-12)
- [ ] {{jaaz-cloud-config-sync}} Jaaz: 云端配置同步功能 (Added: 2026-03-12)

### 🟢 P2 - Normal (一般)
- [ ] {{mimo-evaluate-re-enable}} MIMO: 评估是否重新启用舆情日报系统 (Added: 2026-03-12)
- [ ] {{explore-memory-task}} 探索 memory-task-extractor 与 Heartbeat 的深度集成 (Added: 2026-03-12)

---

## 🔄 Recurring Tasks (定期任务)

| 任务 | 频率 | 上次执行 | 下次到期 |
|------|------|----------|----------|
| Jaaz 运行状态检查 | 每周 | - | 待定 |
| 清理旧数据文件 | 每周 | - | 待定 |
| 更新新闻源和关键词 | 每月 | - | 待定 |
| 评估系统性能 | 每季度 | - | 待定 |

---

## ⏸️ Paused/Blocked (暂停/阻塞)

> 暂无

---

## ✅ Recently Completed (近期完成)

- [x] {{gtd-coach-skill}} 安装 GTD Coach skill (2026-03-12)
- [x] {{create-memory-task}} 创建 memory-task-extractor skill (2026-03-12)
- [x] {{local-account}} 本地账户模式改造 (2026-03-09)
- [x] {{config}} 文生图工具配置界面开发 (2026-03-09)
- [x] {{create-jaaz-agent}} 创建 Jaaz 专属 Agent (2026-03-11)

---

## 📁 Projects (项目档案)

### OpenViking - AI Agent 上下文数据库
- **状态**: 🟢 Active
- **位置**: `/Users/yuyou/code/OpenViking`
- **配置**: `~/.openviking/ov.conf`
- **服务**: launchd `com.openviking.server` @ `localhost:1933`
- **插件**: `memory-openviking` (remote 模式)
- **集成文档**: `memory/openviking-integration-guide.md`
- **下一步**: 测试自动捕获和召回功能
- **备注**: 旁路模式，不阻塞 OpenClaw 启动

### Jaaz - 多模态创作工具
- **状态**: 🟢 Active
- **位置**: `/Users/yuyou/code/jaaz`
- **分支**: `feature/local-account-mode`
- **访问**: `http://127.0.0.1:57990/`
- **Agent ID**: `jaaz`
- **下一步**: ComfyUI 动态加载优化
- **备注**: 已完成本地账户模式改造，禁用登录流程

### MIMO 舆情日报系统
- **状态**: 🔴 Stopped (2026-03-05)
- **位置**: `/Users/yuyou/.openclaw/workspace/mimo_data/`
- **模型**: xiaomi/mimo-v2-flash
- **下一步**: 评估是否重新启用

---

## 🛠️ 系统配置

### 已安装的 Skills
- `gtd-coach` - 目标管理与任务跟踪 (2026-03-12)
- `memory-task-extractor` - 记忆任务提取 (2026-03-12)

### 已创建的 Agents
- `jaaz` - Jaaz 项目专属 Agent (2026-03-11)

### LinearClaw Task System (2026-03-12)
基于 MEMORY.md 的结构化任务管理系统，支持 cron 定时更新。

| Cron Job | 表达式 | 功能 |
|----------|--------|------|
| Task Sync | `0 * * * *` | 每小时同步 MEMORY.md → tasks.json |
| Daily Report | `0 9 * * *` | 每天 9:00 生成任务报告 |
| Overdue Check | `0 */6 * * *` | 每 6 小时检查逾期任务 |
| Weekly Review | `0 9 * * 1` | 每周一 9:00 周回顾 |

**文件位置**: `~/.openclaw/workspace/linearclaw/`

### 关键配置
- **默认模型**: ksyun-mgw/glm-5
- **上下文窗口**: 262144

---

## 📝 历史记录

### 2026-03-12
- 安装 GTD Coach skill 作为参考
- 创建 memory-task-extractor skill
- 改进 MEMORY.md 结构，添加任务管理区域
- **创建 LinearClaw Task System**
  - 实现 task_sync.py 脚本
  - 配置 4 个 cron 定时任务
  - 集成任务同步、每日报告、逾期检查、周回顾

### 2026-03-11
- 创建 Jaaz 专属 Agent

### 2026-03-09
- 完成文生图工具配置界面
- 完成本地账户模式改造

### 2026-03-05
- 停用 MIMO 舆情日报系统

### 2026-02-10
- 系统创建日期

---

## 📌 Notes

### 注意事项
1. 数据可能存在延迟或不完整
2. 建议结合人工分析进行决策
3. 可根据需要调整数据收集策略

### Best Practices
- 完成任务后及时更新状态
- 新发现的待办事项添加到 Active Tasks
- 定期回顾 Recurring Tasks 执行情况
