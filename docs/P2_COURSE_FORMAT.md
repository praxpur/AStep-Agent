# 课程目录包v1（P2-A）

这是数据格式，不是可执行插件。schema_version=1与course_version分开；运行时Pydantic模型与导出的JSON Schema共同约束，跨引用/先修环/hash另由程序检查。

目录包含manifest.json、十个chapter记录、knowledge、policy、P01至P13 assignment、声明的sources与starter/assets/expected数据。实际文件集合必须与file_hashes完全相同；manifest.json自身以原始字节hash标识版本。单文件25MiB、总64MiB、最多2000文件、JSON元数据总1MiB、编译payload最多1.5MiB。首版不解压课程zip。

## 材料与权限

knowledge.kind为required/elective/template；material_state为available/partial/outline_only/missing。已学知识在独立ProgressSnapshot/course_progress中，不接受课程包写入learned字段。正文可用必须有实际来源及定位；缺正文可以正常安装并明确显示缺失，不补造内容。

课程必须有十章及十三项目，每项目需要学生决策、注册检查器及success/scope_denied/repair数据用例。starter的HTML/CSS/JS只作为不可信学生文件；Python/Rust/终端脚本/插件或包内任意检查器不接受。检查器ID仅允许course_checks.py固定注册项，来源文字与包内JSON不能增加应用工具。

policy.review_state只是资料。安装数据库policy_approval始终not_approved，导入不会自动放开模型、工具或写权限。当前没有P3 AI代码应用能力。

## 授权与事务

Rust select_path(kind=course_package)交互选择目录并签发五分钟单次票据，绑定course.import。UI只传location_token；Rust消费并注入会话nonce/目录，拒绝UI传_保留参数；Python再验授权、普通路径、目录联接/符号链接/硬链接、hash、类型、ID与依赖环。

验证全部通过后复制捕获的不可变文件，再用SQLite事务安装元数据。重复同版本同hash返回already_installed；同版本内容变化拒绝，必须新版本。失败清理本次生成目录并回滚记录，原课程/项目/快照/事件保留。课程源目录之后修改，不改变已安装副本。

## 受控API

- course.import：location_token（仅Rust入口）；返回installation_id、course/version、材料状态统计、not_approved。
- course.list：无参数；返回安装版本摘要。
- course.get：course_id/course_version；返回已校验元数据，knowledge_index_state=not_built。原始来源正文不直接混入知识检索。

JSON Schema位于packages/contracts/courses-v1；实际模型在course_schema.py，安装与引用校验在courses.py。人工夹具在tests/fixtures/courses/minimal-v1，生成器scripts/create-course-fixture.py明确标为非教材。它有10章/13项目记录，不代表真实教学能力或正式教材已经整理完成。

SQLite增量到v3，迁移前备份；本批测试使用独立临时数据，不升级用户正在使用的P1数据。P1发行包仍为0.2.0，不含P2功能；不要用旧包打开已升级的开发数据库。没有重打NSIS、安装程序或操作原生窗口。
