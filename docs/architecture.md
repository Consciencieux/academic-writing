# 架构

## 执行角色

根 SKILL.md 协调任务。Guide 规划、成文和修订，Audit 通读并诊断。一个 Agent 可依任务顺序执行这些角色。

从材料完成论文时，Guide 成文、Audit 审查完稿、Guide 修订确认问题。全文准备交付和重大结构重排完成后沿用该审查衔接。只读审查以诊断结束，局部写作按用户范围交付。

## 内容归属

标准按证据、组织、标题、语言、格式与元话语、图表、引证及一致性分文件。每份文件保存对应的判定、典型错误和例外。

Guide 的方法按论证安排、成文修订、资料引证、图表、交付、章节任务和标题命名组织。Guide 与 Audit 共用标题标准，分别用于命名和诊断。EVID-04 保存处理作者预期、反例与来源冲突的判定，Guide 在成文前核对关键前提，Audit 在审查中定位受影响的论断。

成文目标由 shared/core.md 维护，完整读取与复用由 shared/protocols/reading.md 维护。构建器按源码入口的独立标记嵌入两份文件。

## 加载层次与时机

| 层次 | 内容与调用时机 |
| --- | --- |
| 入口 | 根入口选择角色。Guide 与 Audit 各自携带成文目标和基础读取要求，可直接启动。 |
| 当前操作 | 按执行入口的加载表直接取得适用资料。中文正文的语言与成文资料常用，格式与元话语按内容触发。 |
| 交接与恢复 | 事件和动作由[上下文协议](../shared/protocols/context.md)维护。恢复时沿用当前执行入口的加载表。 |

参考文件之间的链接用于定位。完整读取与复用见[基础读取要求](../shared/protocols/reading.md)。

论文项目可以把[项目指令片段](../assets/project-AGENTS.snippet.md)放入宿主支持的项目指令位置，提供写作任务与恢复任务的入口提示。运行时由 Agent 使用宿主读取工具执行加载与接续。

## 工具与分发

scripts/lint_tex.py 与 scripts/lint_text.py 共用 language_checks.py。抽象词表从语言标准读取。操作及结果处理见[文稿工具](../shared/tooling/documents.md)。

构建器检查三个入口的嵌入标记、加载表的直接路径和运行文档的链接环，再将共享标准、方法和工具打进独立 Skill。协调和跨角色任务使用组合包。维护文档和评估材料留在源码仓库。

## 依据

Skill 格式依据 [Agent Skills 规范](https://agentskills.io/specification)。YAML 解析使用 [PyYAML](https://pyyaml.org/wiki/PyYAMLDocumentation)。仓库改动见 [CONTRIBUTING.md](../CONTRIBUTING.md)。写作质量评估见 [evals/README.md](../evals/README.md)。
