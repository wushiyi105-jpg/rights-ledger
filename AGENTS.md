# AGENTS

本仓遵守 `docs/PRODUCT_STANDARD.md`（《新项目立项与商用交付标准 v1.3》）。

## 架构边界

- 业务规则只在 `rights_ledger/domain/` 的纯函数：渠道判断、期限、证据确认、矩阵、导出、ZIP。
- Web、CLI、导出共用 `rights_ledger/app/service.py` 的用例；路由只做表单解析、错误映射和模板渲染。
- 数据库访问在 `adapters/db.py`；迁移只通过 Alembic，禁止在业务代码里临时建表。
- 助手只返回字段候选和 `field/page/quote` 来源，全部标“待确认”；模型输出不直接写正式记录。
- 409 用 `RevisionConflict`，404 用 `NotFound`；不要静默覆盖别人的 revision。

## 产品约束

- 核验只到“已录条件 + 已确认证据”，不把待核实条款算成可用。
- 发布日当天仍在授权期内视为有效；到期、渠道不符、缺证据、条款模糊分别给出原因。
- 未排格不进入异常，也不当作已通过。
- 导出必须确定性：同一快照两次导出的 ZIP/CSV 字节一致；清单不写实际生成时间。
- 手机端保持四渠道矩阵可读，异常区用卡片，避免中文竖排。

## 提交前

```powershell
uv run ruff check .
uv run ruff format --check .
uv run mypy rights_ledger
uv run pytest --cov=rights_ledger
uv run python -m rights_ledger export
```

截图用真实 Edge + Playwright，至少覆盖 1280 工作台、390 工作台、390 核验单、真实 409；不要用设计稿或 mock 冒充。

第三方参考只记思路，不复制代码、历史或整套界面。
