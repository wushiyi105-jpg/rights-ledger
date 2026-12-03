# UI 证据 · v0.1.2

## 环境

- 浏览器：Microsoft Edge `158.0.4370.45`，Playwright `1.65.2` Chromium 通道，无头模式。
- 桌面视口 `1280 × 900`，手机视口 `390 × 844`，窄屏 `360 × 800`。
- 截图均为真实页面，不是设计稿或 mock；服务地址 `127.0.0.1:8766`，数据库为 `data/tmp-shots.db`，种子与正式库一致。
- 全页截图高度会超过视口，下表“尺寸”是实际 PNG 像素。

## 截图

| 文件 | 尺寸 | 页面 | 覆盖点 |
| --- | --- | --- | --- |
| `assets/shots/01-landing-1280.png` | 1280×1195 | 落地页 | 产品边界、档案卡、矩阵预览、入口 |
| `assets/shots/02-workbench-1280.png` | 1280×1600 | 本次计划 | 计划头、四项指标、15 格计划 / 24 格矩阵、待处理、最近核验、矩阵读法 |
| `assets/shots/03-assets-1280.png` | 1280×1266 | 素材档案 | 六件素材、缩略图、证据数、条件状态 |
| `assets/shots/04-asset-detail-1280.png` | 1280×1518 | 素材详情 | `AST-005` 已录条件、本次用途、证据、编辑表单 |
| `assets/shots/05-evidence-1280.png` | 1280×1396 | 授权证据 | 摘录、全文、版本/页码、SHA-256、核验侧栏 |
| `assets/shots/06-plan-edit-1280.png` | 1280×1382 | 计划编辑 | 15 格已选、四渠道复选框、保存与重核 |
| `assets/shots/07-check-1280.png` | 1280×1973 | 核验单 | 快照、指标、逐格结论、异常表、导出、引用范围、读法 |
| `assets/shots/08-settings-1280.png` | 1280×900 | 设置 | 身份、模型状态、数据路径 |
| `assets/shots/09-workbench-390.png` | 390×2446 | 手机工作台 | 四渠道矩阵单屏、待处理卡片、最近核验、读法 |
| `assets/shots/10-check-390.png` | 390×2979 | 手机核验单 | 日期不拆行、异常卡片、导出、引用范围 |
| `assets/shots/11-404-390.png` | 390×844 | 手机 404 | 档案夹语气、返回入口 |
| `assets/shots/12-workbench-360.png` | 360×2466 | 360 工作台 | 极窄屏矩阵与标题 |
| `assets/shots/13-conflict-409-1280.png` | 1280×900 | 真实 409 | 旧 `base_revision=4` 提交到已升到 r5 的计划，页面标题「档案已被别人改过」 |
| `assets/demo.gif` | 1280×800，5 帧 | 主流程 | 落地页 → 工作台 → 素材 → 证据 → 核验单 |

## 真实 409 的生成方式

1. 在截图库上先把计划从 r4 更新到 r5（`POST /app/plans/plan-mist-2026`，303）。
2. 浏览器打开计划编辑页，表单里的 `base_revision` 仍为 `4`。
3. 点「保存计划」，服务端比较 revision 失败，返回 409 并渲染 `conflict.html`。
4. 页面标题、正文和当前 revision 均由服务端返回，截图为该次真实响应。

## 已肉眼复核

- 1280 工作台标题不再有单字换行；矩阵和读法两栏在首屏内可见。
- 390 / 360 矩阵四渠道表头单行显示；15 个计划格和 9 个未排格都能在一屏宽度内看到，不横向溢出。
- 390 核验单的异常区使用卡片，中文不竖排；发布日 `2026-12-20` 不被拆行。
- 核验单编号在盖章框内完整显示，不越出边框。
- 409 页面标题与档案夹语气一致，没有回退到通用错误页。

## 未覆盖

- Safari、Firefox、旧安卓 WebView、真实手机键盘、弱网和打印尺寸未实测。
- 真实模型连接未用开发者 Key 代验；AI 助手失败态由测试和模拟响应覆盖，未截真实第三方错误页。
- 真实用户试用 0 人；截图只证明本机 Edge 渲染和交互，不证明跨设备一致性。
## v0.1.3 设置页保存与刷新补件

`scripts/capture_settings_v013.py` 真实启动 `127.0.0.1:8145`，Playwright 1.65.2 + Microsoft Edge 158.0.4370.45 headless，临时 DB/设置隔离。

| 文件 | 尺寸 | 覆盖点 |
| --- | --- | --- |
| `assets/shots/rights-ledger-v0.1.3-settings-1280-initial.png` | 1280×900 | 页脚 v0.1.3，无保存提示，初始 `本机用户/渠道` |
| `assets/shots/rights-ledger-v0.1.3-settings-1280-saved.png` | 1280×900 | 303 后显示「设置已保存。」，`小米/渠道` |
| `assets/shots/rights-ledger-v0.1.3-settings-1280-refreshed.png` | 1280×900 | 去查询串刷新提示消失，值保留 |
| `assets/shots/rights-ledger-v0.1.3-settings-390-saved.png` | 780×1688（390×844，DPR 2） | 手机保存提示与值，无横向溢出 |

UI JSON：`assets/evidence/rights-ledger-v0.1.3-settings-ui.json`，SHA-256 `4262d3c4d29f5a7864d13f01f350987db3cf567b7a5fe98285901fd77f60304f`；4 组检查全 true。手机为视口模拟，不是真机。

## 真实路由截图（D5）

- 截图不是离线模板渲染：同提交启动 uvicorn，SQLite 中创建真实暂停任务，Playwright 访问 `/app/review-tasks/{task_id}`。
- 宽度：1280 / 768 / 390 / 360；证据 JSON 同时记录取消 POST、恢复 POST 与完成态页面检查。
