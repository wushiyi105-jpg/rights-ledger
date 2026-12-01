# Rights Ledger

**发布权利档案夹：把素材、授权原件、期限、渠道、署名和一次发布计划放进同一本档案夹，逐格核到证据。**

一张图能不能投这个渠道，证据在哪，到期没有，署名怎么写。Rights Ledger 不替人做法律判断，它把已录条件和授权原文摆在一起，让发布前该处理的格子显出来。

![Rights Ledger 工作台](assets/shots/02-workbench-1280.png)

## 它解决什么

发布前最常见的问题不是「有没有授权」，而是：

- 授权原件在某个文件夹里，计划表在另一个表里，没人把两者按渠道对上。
- 合同写了「品牌相关传播」，但没说邮件 EDM 算不算；有人默认算，有人不敢用。
- 素材到期日就是发布日，或只授了印刷却先上了官网。
- 核验结论只存在于聊天记录里，审片人拿不到一份能复核的单。

这个工作台把流程固定成六步：**素材档案 → 授权证据 → 期限/渠道/署名条件 → 本次发布计划矩阵 → 逐格核验 → 可复核证据包**。`待核实` 不会被算成可用，`未排` 也不会被误报成异常。

## 真实样例

内置六件虚构素材、五份授权原文、一个冬季发布计划和 15 个计划内用项。运行 `demo` 或打开 `/app` 会得到同一份结果：

```text
15 项计划：10 项符合已录条件，2 项超出，3 项待核实，9 格未排。
```

三处异常各有不同成因：

- `AST-005` 旧版票根插画：授权已于 `2026-11-15` 到期，仍被排进 `2026-12-20` 的印刷物料。
- `AST-006` 社媒图标组：只授权官网和社交媒体，没有印刷渠道。
- `AST-004` 潮声环境音：缺少授权证据，且「品牌相关传播是否包含邮件 EDM」在原文里没有说明；官网、社交媒体、邮件三格都进入待核实。

这些不是截图里的假数字。落地页、工作台、核验单和 CSV / Markdown / ZIP 都来自同一份核验快照。

## 跑起来

需要 Python 3.10+ 和 [uv](https://github.com/astral-sh/uv)。

```powershell
uv sync --locked
uv run python -m rights_ledger seed
uv run python -m rights_ledger web --port 8000
```

打开 `http://127.0.0.1:8000`。

也可以直接用 Docker：

```powershell
docker build -t rights-ledger:0.1.3 .
docker run --rm -p 8000:8000 -v rights-ledger-data:/app/data rights-ledger:0.1.3
```

数据库默认 `data/rights-ledger.db`，可用 `RIGHTS_LEDGER_DB` 覆盖；本机设置默认 `data/settings.json`，可用 `RIGHTS_LEDGER_SETTINGS` 覆盖。旧版只有 `records` 表的数据库会在首次启动时自动迁移，旧记录保留。

## 一次真实操作

1. **登记素材**：名称、类型、来源与作者、缩略图。新素材得到 `AST-007` 这样的编号。
2. **登记权利条件**：条款状态、授权开始/截止、允许渠道、署名、地域、使用限制、模糊条款说明，并关联一份授权证据。
3. **登记授权证据**：文件标题、版本、页码、可引用原句、原文全文。系统保存 SHA-256，证据页可下载原件。
4. **编本次发布计划**：填发布日、负责人，在 `6 素材 × 4 渠道` 的矩阵里勾选本次要投的格子。
5. **核验并留档**：生成不可变快照，逐格给出 `符合已录条件 / 超出 / 待核实 / 未排`。计划再次编辑后，旧核验单会标成旧版，不会被新计划覆盖。
6. **导出证据包**：CSV、Markdown、素材登记表、证据索引和 ZIP。ZIP 内还有每份证据原文和带 SHA-256 的 `manifest.json`。

并发保护：保存计划或权利条件时带 `base_revision`。如果别人已经改过，旧页面提交会得到 409 冲突页，而不是静默覆盖。

## 页面

| 页面 | 路径 | 用途 |
| --- | --- | --- |
| 落地页 | `/` | 产品边界、样例结果、入口 |
| 本次计划 | `/app` | 发布摘要、素材 × 渠道矩阵、待处理项、最近核验 |
| 素材档案 | `/app/assets` | 六件素材卡片、缩略图、证据数、条件状态 |
| 素材详情 | `/app/assets/{id}` | 权利条件、本次用途、证据列表、编辑表单 |
| 新增素材 | `/app/assets/new` | 新建素材并进入权利登记 |
| 授权证据 | `/app/evidence/{id}` | 原文摘录、全文、页码、SHA-256、关联素材 |
| 计划编辑 | `/app/plans/{id}` | 发布日、负责人、逐格勾选渠道 |
| 核验记录 | `/app/checks` | 历史核验单与计划版本 |
| 核验单 | `/app/checks/{id}` | 快照矩阵、异常表、四份导出 |
| AI 助手 | `/app/assistant` | 粘贴授权原文，提取字段候选；全部标待确认 |
| 设置 | `/app/settings` | 本机显示名、默认渠道单位、数据路径 |
| 模型设置 | `/app/settings/ai` | OpenAI 兼容 Base URL、模型、Key；Key 只显示末四位 |
| 帮助 | `/help` | 数据位置、失败恢复、产品边界 |
| 健康检查 | `/health` | 版本、素材数、计划格、核验数 |

## 导出与确定性

一次核验可带走：

- `release-check.csv`：24 格逐项，含是否计划、结论、原因、用途、证据和条件。
- `release-check.md`：给审片人的可读结论，列出 15 个计划内用项和 9 格未排。
- `asset-register.csv`：素材、来源、条款状态、期限、渠道、署名、地域、限制、证据数。
- `evidence-index.csv`：证据编号、文件版本、页码、摘录、SHA-256、确认状态。
- `evidence-pack.zip`：以上四份 + `evidence/*.txt` + `manifest.json`。

ZIP 内文件时间固定为 `2026-11-30T00:00:00`，清单不含实际生成时间；同一快照两次导出字节一致。`uv run python -m rights_ledger export` 会在 `examples/` 写出真实文件，发现两次导出不一致就以非零码退出，并把逐文件 SHA-256 写入 `determinism.json`。

`examples/` 里的文件是仓库内可直接打开的样例产物：

```text
release-check.csv      4936 bytes
release-check.md       2649 bytes
asset-register.csv     1535 bytes
evidence-index.csv     1516 bytes
evidence-pack.zip      8593 bytes
determinism.json        910 bytes
```

## AI 边界

AI 助手只做一件事：从授权原文里提出字段候选，并给出 `字段 / 页码 / 原句` 来源。每条候选都标「待确认」，模型输出不会直接写进正式记录；用户确认后仍走素材表单校验。

未配置模型、鉴权失败、限流、超时、JSON 不合法时，原文保留，用户可手填继续。Key 以 Fernet 密文本机保存，页面只显示末四位；真实模型连接需要用户用自己的 Key 验证，CI 不调用第三方模型。

## 工程

FastAPI + Jinja2 + SQLite + SQLAlchemy 2.0 + Alembic + Pydantic + Typer，Python ≥3.10。分层：

```text
rights_ledger/
  domain/      纯函数：渠道判断、期限、证据、矩阵、导出、ZIP
  app/         用例服务与 AI 字段草稿
  ports/       模型客户端与存储协议
  adapters/    SQLite、Alembic、OpenAI 兼容模型
  iface/       Web 路由、CLI、配置、设置存储
templates/     20 个 Jinja 模板
static/        档案夹视觉 CSS、7 张原创 SVG 缩略图
migrations/    0001 旧版记录表、0002 权利工作台七张业务表
evidence/      五份虚构授权原文
examples/      真实导出样例
assets/shots/  13 张桌面/手机截图 + demo.gif
```

验证命令：

```powershell
uv run ruff check .
uv run ruff format --check .
uv run mypy rights_ledger
uv run pytest --cov=rights_ledger
uv run python -m rights_ledger export
```

`v0.1.3` 的本机结果：33 个测试通过，ruff / format / mypy 19 个源文件 0 问题，coverage 80%；新增设置页保存 303、刷新提示消失和值保留回归；4 张同提交设置页截图（1280/390）均无横向溢出。`v0.1.2` 的空库和旧 `records` 库迁移测试继续保留，真实旧库迁移后保留 2 条旧记录。

## 已知边界

- 本地单机版，无多用户登录和权限系统；身份与偏好存本机 `data/settings.json`。
- 核验只到「已录条件 + 已确认证据」为止，不替代律师意见，也不判断合同本身是否有效。
- 同一素材的多份证据可以并存，但当前核验以关联到权利条件的那份为准；版本冲突要人工处理。
- 真实模型 Key、Safari / 旧安卓、弱网、手机键盘、打印尺寸和真实用户试用未验证。
- 样例、授权文件和六件素材均为虚构，仅用于演示流程，不对应真实品牌或作者。

## 许可

MIT。

---

小米 · GitHub [@wushiyi105-jpg](https://github.com/wushiyi105-jpg) · 17612850106
