# Rights Ledger v0.1.3

设置页证据补件，不改变素材、授权证据、发布计划矩阵和核验逻辑。

## 变更

- 新增设置保存回归测试：`POST /app/settings` 返回 303 到 `?saved=1`，页面显示「设置已保存。」；去掉查询串刷新后提示消失，显示名与默认单位保留。
- 版本升到 `0.1.3`，页脚、`/health` 与 Docker 健康检查断言同步。
- 新增 4 张同提交设置页截图：桌面 1280 初始/保存/刷新，手机 390 保存后。
- 新增 `docs/V0.1.3-VERIFICATION.md` 和本文件。

## 验证

- 代码提交 `8c1091a0eadd768af3179dcf6add9d4e29ef5c46`；master CI `46690513899` 三个 job 全 success。
- CI 33/33、coverage 80.44%、ruff、format、mypy 19 源文件 0 问题；Docker `/health` version 0.1.3。
- 设置页桌面与手机均无横向溢出；保存后的设置文件与页面值一致。
- 手机为 Playwright 390×844、DPR 2 视口模拟，不是真机。

## 边界

真实模型 Key、真实用户试用、Safari/旧安卓、手机软键盘和弱网未验证。
