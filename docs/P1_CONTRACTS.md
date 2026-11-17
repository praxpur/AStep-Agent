# P1接口与恢复契约

外部传输继续使用UTF-8 JSONL v1，2MiB上限；应用/后端版本必须均为0.2.0。stdout仅协议，诊断不包含原始请求、密钥或代码正文。Rust只开放P1固定方法，所有参数由Python再查字段、类型、范围和项目归属。

| 方法 | 关键输入 | 关键行为 |
|---|---|---|
| project.create / project.open | Rust路径选择location_token；create另有name | token一次、五分钟、绑定方法，Rust消费后临时注入受控路径及会话nonce；UI不能注入_保留字段 |
| project.list / project.files | 无 / project_id | 当前可管理文件hash、revision、blocked状态；不暴露应用内部文件 |
| file.read / file.save | project_id、相对path；save需base_hash、expected_revision、operation_id、text | 保存前双检hash，自动快照、prepared日志、逐文件原子替换、committed；同ID不同内容拒绝 |
| snapshot.create / list / diff / restore | project_id、snapshot_id；restore需单次confirm_token、operation_id | diff票据绑定项目/revision/目标hash；恢复前安全快照；失败不覆写未知外部修改 |
| asset.import | 一次选择票据、project_id/revision/operation_id | 文件签名/限额、hash命名、防覆盖、来源默认unknown |
| preview.capture | project_id、entry、expected_revision、test_mode | 只复制受控revision文件，独立进程/context；test_mode不加载/保存实际state；迟到截图标stale |
| export.site | 项目revision、一次目录票据 | 新子目录，排除内部数据、敏感扫描、HTML引用检查、来源清单；deployment=not_configured |
| workspace.get / events | 无 / after_seq、limit | 持久化workspace、数据库ID、单调事件seq；恢复去重，事件不含正文或密钥 |
| provider.get / probe | 无 | get不返回密钥；probe由Rust从系统凭据临时注入，认证/格式失败返回明确状态 |

`provider.config.save`是后端内部方法，不在前端通用agent_request白名单。前端只能调用独立的provider_save_config命令，Rust检查HTTPS配置后写系统凭据，再将无密钥元数据送Python，失败时恢复旧凭据。没有读回密钥命令。

`select_path`只接受project_parent/project_open/asset/export。`agent_restart`只重启固定随包exe，旋转会话nonce、清除旧路径票据，取消旧请求并允许按seq补读。不暴露可执行路径、shell、任意HTTP、SQL或浏览器evaluate。

Windows凭据采用当前用户Generic Credential；这不等于抵抗同用户恶意进程或给Python提供OS安全沙箱。P3仍需模型角色/节点动态工具白名单、无进展熔断、课程策略与上下文检查，不能将P1用户工作台权限直接授予模型。

P2-A开发增量：select_path新增course_package，Rust通用方法新增course.import/list/get；API/票据细节见P2_COURSE_FORMAT.md。P1发行工件不变，源码开发数据库已增量到v3。
