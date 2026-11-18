# Course data status

P2-F 建立了教材草稿课程包：`package/`（`course_id=frontend.textbook`，`course_version=0.1.1-draft`，`content_kind=textbook_draft`）。

- 第1-2章：知识点来自 `docs/planning/前端学习智能体开发方案/外部草稿/ch01_ch02_curriculum_draft.json`，并用真实 docx 正文校对段落定位；正文 docx 已复制进 `package/sources/`。
- 第3-10章：只有目录大纲（`outline_only`），标题与项目编号取自 `本科目录+ai.docx`，未编写正文。
- 13 个项目（P01-P13）均有 starter 与三分类测试用例；P01-P03 依据草稿项目信息，P04-P13 为大纲性质。
- 所有策略 `review_state=needs_review`，包安装后 `policy_approval=not_approved`；教材原文件未被修改。

目录说明：

- `package/`：可导入的课程包根目录（导入校验要求目录内文件与 `manifest.file_hashes` 完全一致，因此说明文档不能放在包内）。
- `REVIEW_NOTES.md`：第1-2章教材矛盾原样抄录、ID/枚举/定位映射与白名单取舍说明。
- `../../artifacts/reports/p2f-import-check.json`：本次导入与文本抽取校验结果。
