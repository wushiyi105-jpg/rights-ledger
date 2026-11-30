# 参考记录

本仓从 `wushiyi105-jpg` 的空仓起步，没有 fork、没有导入上游历史、没有复制第三方整套代码、文案或界面。以下只记公开概念与工程结构，不复制实现。

## 1. SPDX License List Data

- 页面：https://github.com/spdx/license-list-data
- 许可：CC0-1.0（数据）
- 用途：理解许可标识、标准化字段和“同一对象可有多个版本/例外”的结构。
- 本仓落地：证据编号、文件版本、页码和 SHA-256 分开记录；没有引用 SPDX 的具体许可文本或数据集。

## 2. FastAPI Full-Stack Template

- 仓库：https://github.com/fastapi/full-stack-fastapi-template
- 许可：MIT
- 用途：只参考“路由薄、用例集中、测试用临时数据库、CI 锁依赖”的工程分层。
- 本仓落地：`domain/app/ports/adapters/iface` 分层、`uv sync --locked`、临时 SQLite 测试；页面、领域规则和导出均为自写。

## 3. W3C PROV-O

- 文档：https://www.w3.org/TR/prov-o/
- 许可：W3C 文档许可
- 用途：理解“实体—活动—代理人”的可追溯表达，以及来源、生成时间和责任链要分开。
- 本仓落地：核验快照保存计划 revision、核验时间、证据编号和逐文件哈希；没有实现完整 PROV 模型，也没有复制本体文件。

## 4. Creative Commons “Licensing & marking”

- 页面：https://creativecommons.org/chooser/
- 用途：理解署名、渠道、地域和限制需要分开写，避免一句“可用于宣传”覆盖所有场景。
- 本仓落地：四渠道矩阵、署名要求、地域、使用限制和模糊条款说明分成独立字段；没有使用 CC 许可文本或图标。

## 依赖许可

FastAPI（MIT）、Uvicorn（BSD-3-Clause）、Jinja2（BSD-3-Clause）、SQLAlchemy（MIT）、Alembic（MIT）、Pydantic（MIT）、Typer（MIT）、cryptography（Apache-2.0 / BSD-3-Clause）、HTTPX（BSD-3-Clause）。

界面使用系统字体和七张自己绘制的 SVG，没有第三方图片、字体或图标库。
