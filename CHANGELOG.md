# Changelog

All notable changes to LinearClaw will be documented in this file.

## [1.2.0] - 2026-03-13

### Added
- **Project Field Support**
  - Added `project` field to database schema
  - Added `source` field to track task origin (feishu, agent, etc.)
  - Frontend TaskCard now displays project badge (linearclaw: blue, jaaz: purple)
  - Memory sync now syncs project field from MEMORY.md

### Fixed
- **Data Consistency**
  - `/api/v1/tasks/due/upcoming` now reads from database instead of MEMORY.md directly
  - Both frontend and cron notifications use the same data source
  - Status mapping: `running` in MEMORY.md now correctly maps to `running` in database

- **Cron Delivery**
  - Fixed cron tasks not showing in frontend due to missing `delivery.channel`
  - All cron jobs now use `delivery.channel: "webchat"`
  - Changed `due-task-checker` frequency from 30 minutes to 6 hours

## [1.1.0] - 2026-03-12

### Added
- **Memory Task Sync System**
  - MemoryParser to parse MEMORY.md tasks
  - MemoryTaskSync service for bidirectional sync
  - File locking mechanism to prevent concurrent conflicts
  - API endpoints: `/api/v1/memory/sync`, `/api/v1/memory/status`

- **Due Task Checker**
  - Check upcoming tasks (within configurable days)
  - Check overdue tasks
  - Generate daily/weekly reports

- **OpenClaw Cron Integration**
  - Task Sync cron job (every hour)
  - Due Task Checker cron job (every 30 minutes)
  - Overdue Check cron job (daily)
  - Daily Report cron job (09:00)
  - Weekly Review cron job (Monday 09:00)

### Changed
- Database schema v1.1.0 with new tables:
  - `phase_history` - Track task execution phases
  - `task_relations` - Task relationships
  - `activity_stream` - Real-time activity tracking
  - `task_logs` - Phase process records

## [1.0.0] - 2026-03-11

### Added
- Initial release
- Kanban board with drag-and-drop
- Task CRUD operations
- SQLite database
- FastAPI backend
- Next.js frontend with Tailwind CSS
- Basic task states: backlog, ready, running, blocked, waiting, done
- Priority levels: p0, p1, p2

---

## Version Naming Convention

- **MAJOR**: Breaking API changes
- **MINOR**: New features, backward compatible
- **PATCH**: Bug fixes, backward compatible
