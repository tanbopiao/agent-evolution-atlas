# Agent 自装手册 · agent-evolution-atlas

本仓库是纯文档与实测归档库，无可安装包、无 MCP 服务。智能体按以下步骤使用。

## 1. 环境确认

- 任意可读 Markdown 的环境即可；如需跑样本内红队脚本，备 Python 3.8+ 与 git。

## 2. 获取（源码路径）

```bash
git clone https://github.com/tanbopiao/agent-evolution-atlas.git
cd agent-evolution-atlas
```

## 3. 验证

```bash
ls samples/   # 应看到 4 个样本目录（EMA-001/002/003/005）
```

## 4. 首次调用自检

- 打开 `README.md` 样本索引，任选一个样本读 `samples/<目录>/report.md`；
- 确认报告含三节：机制拆解、信任模型分析、红队实测。

## 5. 常见问题

- **没有 pip 包 / MCP 服务？** 是的，本库为归档性质，按报告复现步骤本地执行即可。
- **能对在线系统复现吗？** 不能。所有实测仅限本地隔离环境与公开开源代码。
