# 维护本仓库

改 Skill 的标准、方法、入口或打包逻辑时看这里。写论文请用安装后的 Skill，不要用本文件当写作提示词。Agent 改本仓库时同时遵循 [AGENTS.md](AGENTS.md)。内容归属见[架构](docs/architecture.md)。

## 命令

需要 Python 3.11 或更新版本：

```bash
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python scripts/package_skills.py --check-only
python scripts/package_skills.py --output-dir dist
```

`requirements.txt` 只服务构建（PyYAML）。安装包里的正文检查器使用标准库。`dist/` 不入库。

## 改动范围

- 成文目标改 `shared/core.md`，基础读取要求改 `shared/protocols/reading.md`。构建时两份文件分别嵌入三个入口。
- 判定口径改对应 `shared/standards/` 文件，并更新相关 evals 用例。
- 加载表改执行入口，刷新事件改 `shared/protocols/context.md`，工具结果处理改 `shared/tooling/documents.md`。必读资料由加载表直接链接，方法与标准可附单向回查链接。
- 使用者可见的行为变化写入 `CHANGELOG.md` 的 Unreleased。

## 发版

1. 将 `VERSION` 更新为待发布的版本号，并把本次变更整理进带日期的 Changelog 版本节。
2. 通过测试、源码校验和打包检查，将发版改动合入 `main`。
3. 在 `main` 上包含发版改动的提交打 `vMAJOR.MINOR.PATCH` 标签并推送。Release 工作流核对标签、`VERSION` 和 Changelog，再构建并发布安装包。
