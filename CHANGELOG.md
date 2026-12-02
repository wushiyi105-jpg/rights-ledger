# 变更记录

## 0.1.4 · 2026-12-02

- 新增 AI 权利复核台：`app/ai_review.py` 组装计划/逐格上下文、四个受限工具（`plan_context`/`exceptions`/`cell_context`/`review_basis`）、引用解析、判断/解释/备忘录校验与最多 5 步规划收口。
- 模型端口与 OpenAI 兼容适配器补 `plan_trace/judge_trace/explain_trace/generate_memo`；复核草稿复用旧 `records` 表，备忘录保存走 `expected_revision` 乐观锁，409 保留本次编辑并回填当前 revision。
- 新增四提示词、复核页模板与复核样式；`tests/test_ai_review.py` 覆盖上下文计数与排除、问题分支工具链、干净分支收口、Web 发起/保存/409 回填/再保存/Markdown 导出。
- 本机 37/37 通过，coverage 78.86%；`ruff check .` 通过，`mypy rights_ledger` 20 个源文件 0 问题。
- 边界：手机证据为 Playwright 390×844 视口模拟，不是真机；真实模型连接、真实用户试用与弱网未验证；本地测试桩只证明协议与业务集成。

## 0.1.3 · 2026-12-01

- 设置页证据补件：新增保存 303、提示出现、去查询串刷新后提示消失且显示名/默认单位保留的回归测试。
- 版本升到 `0.1.3`，页脚、`/health` 与 Docker 健康检查断言同步。
- 新增 4 张同提交 Edge/Playwright 截图（桌面 1280 初始/保存/刷新、手机 390 保存后），均无横向溢出；设置文件与页面值一致。
- 本机 33/33、coverage 80%、ruff / format / mypy 19 源文件 0 问题；手机为 390×844、DPR 2 视口模拟，不是真机。
- 业务模型、发布计划矩阵和核验逻辑不变。

## 0.1.2 · 2026-11-30

- 产品重做：从「粘贴 CSV + 一次校验」改为发布权利档案夹，主流程固定为素材档案 → 授权证据 → 期限/渠道/署名条件 → 本次发布计划矩阵 → 逐格核验 → 证据包。
- 新增七张业务表：`assets`、`rights_evidence`、`rights_terms`、`release_plans`、`plan_items`、`release_checks`、`assistant_drafts`；旧 `records` 表保留，旧库自动迁移并保留已有记录。
- 新增 `6 素材 × 4 渠道` 矩阵，结论为 `符合已录条件 / 超出 / 待核实 / 未排`；发布日当天仍在授权期内视为有效，渠道和证据缺失分别给出原因。
- 新增六件虚构素材、五份可引用授权原文、一个冬季发布计划和 15 个计划格；样例结果固定为 10 符合 / 2 超出 / 3 待核实 / 9 未排。
- 新增核验快照与 revision 409：计划被编辑后旧核验单标旧版；旧页面提交返回冲突页，不静默覆盖。
- 新增确定性导出：`release-check.csv`、`release-check.md`、`asset-register.csv`、`evidence-index.csv`、`evidence-pack.zip`（含 `manifest.json` 和每份证据原文）； ZIP 固定时间，同一快照两次导出字节一致。
- 新增 AI 字段候选边界：只返回字段、页码、原句和待确认项；Pydantic 白名单校验；模型结果不直接写正式记录。
- 新增加密模型设置页（Fernet）、AI 助手、帮助、404、409、旧版记录页与健康检查。
- 新 UI：暗红档案夹 / 书签视觉、纸张纹理、七张原创 SVG 缩略图、桌面与 390/360 响应式矩阵；手机端异常改为卡片，避免中文竖排。
- 本机验证：32 个测试通过；ruff / ruff format / mypy 通过；coverage 约 80%；空库与旧 `records` 库迁移均覆盖；真实旧库迁移保留 2 条记录。
- 证据：13 张 Edge + Playwright 截图（1280/390/360，含真实 409）和 `assets/demo.gif`；真实导出样例在 `examples/`。
- 已知边界：真实模型 Key、真实用户试用、Safari/旧安卓、弱网、手机键盘和打印尺寸未验证。

## 0.1.1 · 2026-11-29

- 新增独立模型设置页 `/app/settings/ai`：OpenAI 兼容 Base URL、模型名、Key；Key 以 Fernet 密文本机保存，页面只显示末四位。
- 保存配置不请求模型；测试连接才发一次最小请求，失败码进页面。
- AI 助手改为真实模型适配器：只提出字段候选，每条标“待确认”；无模型/超时/JSON 错误保留原文，不再用本地规则假装 AI。
- 工作台顶部显示最近处理摘要，并加入“让 AI 帮我填”入口。
- CI 使用 `set -o pipefail`，pytest 失败码不被 `tee` 吞掉；同提交 JUnit 写入 job summary 和公开日志。
- 边界：真实模型连接与真实用户试用仍需你用自己的 Key/真实任务验证；不以开发者 Key 代验。

## 0.1.0 · 2026-11-28

- 首个可运行版本：权利台账主流程、Web 工作台、CLI、SQLite 持久化与导出。
- 样例：2 项超出。
