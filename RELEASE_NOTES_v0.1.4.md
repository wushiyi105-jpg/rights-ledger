# Rights Ledger v0.1.4

补能力版本：落地 AI 权利复核台的判断、解释、生成与工具反馈规划四项能力。

## 变更

- 复核目标为一条真实发布核验单快照；模型只读取已整理的计划、逐格结论、期限/渠道/署名条件和工具返回，不读取证据原文或上传文件。
- 规划：第一步自动 `plan_context`，有异常格走 `exceptions → cell_context → review_basis → finish`，干净计划 `plan_context → finish`；最多 5 步，重复动作/工具失败/非法动作收口。
- 判断：有超出授权格下限 high，仅有待核实格下限 medium，计划内全部符合 none/low；引用白名单 `summary`/`metric:*`/`cell:*`/`tool:*`，定位不到写“来源未定位”。
- 解释：计划内/符合/超出/待核实/未排计数由领域层插入，模型点名异常格与渠道用途，不改写数字。
- 生成：四段式权利处置备忘录可编辑、可保存、可导出；`expected_revision` 乐观锁，409 保留本次编辑并回填 revision。
- 新增四提示词、复核页模板、本地测试桩与证据采集脚本。

## 验证

- 本机：37/37 通过，coverage 78.86%；`ruff check .` 通过；`mypy rights_ledger` 20 个源文件 0 问题。
- UI 证据：`scripts/capture_review_v014.py` 起真实 uvicorn + 本地桩，Chromium 抓 6 张截图、复核 UI JSON、复核 Markdown 与桩轨迹；见 `docs/V0.1.4-VERIFICATION.md`。
- 代码提交 `557782a`，master CI run [`46906613297`](https://github.com/wushiyi105-jpg/rights-ledger/actions/runs/46906613297) success：37/37 通过，coverage 78.86%，Docker 健康检查 `version=0.1.4`；tag 与 Release 并入整批交付阶段统一处理。
- 边界：手机为 Playwright 视口模拟，不是真机；真实模型 Key、真实用户试用、弱网/旧安卓未验证；本地桩不代表真实模型输出质量。
