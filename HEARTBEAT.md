# HEARTBEAT.md

# 定期检查任务

## OpenViking 服务检查
运行健康检查脚本:
```bash
~/.openviking/healthcheck.sh --quiet || echo "OpenViking 不可用"
```

如果返回非零，检查:
1. `launchctl list | grep openviking`
2. `launchctl load ~/Library/LaunchAgents/com.openviking.server.plist`

---
# 其他检查项可添加在下方
