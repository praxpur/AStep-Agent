# 课堂实验动态能力评分 v1

学生交卷后在原浏览器刷新完成页查看；C 题工作台的「记录与画像」显示该课堂题目所绑定课程项目的能力估计。核验前显示「待核验」。已有学生记录可以补评，评分导入不会改写答卷。

「学习画像」打开且网页可见时，每 8 秒更新一次，也可以点「刷新画像」。展开「阶段证据与更新记录」可查每个指标的得分、证据数、有效权重及其对阶段分的贡献。若辅助阶段中断过采集，画像会明确提示：编辑器输入贡献和审阅完成率不计入该场评分；人工核验结果仍保留。

## 组织者：评分、导入与回收

1. 按课堂采集操作卡导出答卷，生成「实验数据记录表」副本。填写功能通过项 0/1、解释 E1 与 E2（各 0–2）、经证实的 C 题定位结果（0/1）。在审阅表中填写「判定正确」和「是否纳入」；有歧义的单元不纳入。未测试或证据不充分的项目留空，已观察到的错误可以记 0。
2. 用本机 Python（需 `openpyxl`）将已核验的结果转换成 CSV：
   ```powershell
   python -X utf8 scripts/classroom_ratings.py "已评分.xlsx" "ability.csv"
   ```
   若需要补录可按下面量规编辑 CSV；也能在服务器用 `python -m app.classroom_score template /data /tmp/ability-template.csv` 生成空白评分行。模板会按已交阶段列出可填指标。保留表头；一条记录为「工作区、编号、阶段、指标、0–100 分、有效证据项数、出处」。出处写题号、验收项、run ID 或表格行号，不写姓名、密钥或全文。
3. 在 PowerShell 从项目根执行。需要使用私有临时文件，导入后删除本次中转文件：
   ```powershell
   $id = "ability-" + (Get-Date -Format yyyyMMdd-HHmmss)
   ssh counselor-app "install -d -m 700 ~/$id"
   scp .\ability.csv "counselor-app:$id/ratings.csv"
   ssh counselor-app "sudo docker exec -i astep-web-astep-web-1 /opt/venv/bin/python -m app.classroom_score import /data /dev/stdin < ~/$id/ratings.csv"
   ssh counselor-app "sudo docker exec -i astep-web-astep-web-1 /opt/venv/bin/python -m app.classroom_score import /data /dev/stdin --apply < ~/$id/ratings.csv"
   ssh counselor-app "rm ~/$id/ratings.csv && rmdir ~/$id"
   ```
   第一条 `import` 预览人工核验部分，确认编号和阶段后才加 `--apply`。导入按工作区事务保存；重试覆盖同一指标，不叠加。服务器文件访问为组织者专用，学生端没有评分写入接口。研究导出 `record.json` 中的 `ability` 是完整估计，`ability_before_post` 只用前测和辅助阶段。正式分析时用后者对照独立后测成绩，避免将后测同时当输入和验证标签。

## 指标与核验口径

| 维度 | 指标与权重 | 记录口径 |
|---|---|---|
| 概念理解 | `question_quality` 30%；`knowledge_check` 70% | 提问按是否明确描述目标、复现条件、预期/实际结果、尝试过的方法评；同一问题追问不能重复充当独立证据。解释题按 E1/E2 量规，不用自评替代。 |
| 代码实现 | `independent_correctness` 60%；`editor_contribution` 25%；`coding_effort` 15% | 独立 F1–F4 功能验收；编辑器输入占比 × 已核验的修复成功率（过程代理，不能判断最终代码作者）；有效投入由组织者结合任务难度、实质修改和阶段产出评分，活跃时间仅供核对。 |
| 调试验证 | `diagnosis_correctness` 30%；`repair_success` 50%；`retest` 20% | 归因表逐问题定位是否正确、C 题功能验收；复测依据有输入、预期及实际结果的记录核验，主动刷新次数不能替代复测。 |
| AI 协作与审查 | `review_quality` 60%；`review_completion` 25%；`appropriate_ai_use` 15% | 固定情境与真实 Diff 分阶段核验，只有可判定项进入分母；真实提案完成率 × 已核验审阅质量；合理使用按是否核对建议、保留有效改动并验证实际结果评分，不按拒绝率或 AI 字符占比给分。 |

手工过程指标应从独立的可核查条目评分：0 = 已观察到且明显无效；50 = 部分体现；100 = 充分体现。取条目均值，`n` 填独立有效条目数。独立前后测、AI 辅助和固定情境审阅分别记录为 `pre`、`assist`、`post`、`review`。没有 AI 提案时完成率缺测，不给零分。没有核心质量指标的维度不更新。

## 算法口径

- 有效阶段分 `E = Σ(w × x) / Σw`，只对有证据的指标归一化，并显示已覆盖权重。没有质量证据留空；零分仅表示已有有效证据且核验分为零。
- 指标支持度为 `w × min(n / 4, 1)`，充分度为支持度之和；显示低于 40%、40–74%、75% 起三个区间。这是可解释的覆盖提示，不是置信区间。
- `α = 阶段强度 × Σ(指标支持度 × 指标强度)`。独立为 0.65、辅助为 0.35、固定审阅为 0.50；行为代理强度为 0.5，其余为 1。首个有证据阶段直接用 `E` 初始化，不用默认 50 分。后续 `S ← (1−α)S + αE`，变化相对上一次有证据的阶段，历史以每阶段的核验快照计算。
- 四维权重为题设初始参数，并未用本批样本拟合。动态评分绑定到课堂记录对应的课程项目；多题套数据按题套、难度和章节分层分析，不能直接视为等值测验。`n` 是指标证据项次数，同一产出可能支持多个不同指标。
