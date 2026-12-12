# 生命周期与版本规则表

模块 `modules/oss` 为三个桶各写一条 `lifecycle_rule`，天数写死在模块里（不暴露成变量），
避免不同环境被人为改成不符合验收要求的数字。下表是 `terraform plan` 里应看到的取值。

| 桶 | 规则 | 参数 | 语义 |
| --- | --- | --- | --- |
| exports（prefix `app/exports/`） | `expiration` + `abort_multipart_upload` | 7 天 / 3 天 | 当前版本 7 天后过期删除；未完成分片 3 天后中止 |
| backups（prefix `app/backups/`） | `transitions` / `noncurrent_version_expiration` | IA 30 天、Archive 180 天、旧版 30 天 | 当前版 30 天转低频、180 天转归档；旧版本 30 天清理 |
| media | `noncurrent_version_expiration` | 30 天 | 当前版本不过期；开启版本控制，历史版本保留 30 天后清理 |

## 取值口径

- 天数按 OSS 规则语义：`expiration.days = 7` 表示对象最后一次修改后满 7 天删除，按天粒度执行，不是按分钟倒计时。
- media 的规则是桶级；exports 只作用于 `app/exports/`，backups 只作用于 `app/backups/`。
- backups 转 Archive 后对象不可直接读取，需先发起 Restore；恢复前先看 README 的恢复说明。
- OSS 对低频 IA 有 30 天最短存储期、对归档 Archive 有 60 天最短存储期，30 天转低频、180 天转归档都满足最短期。
- media 与 backups 的历史版本都在 30 天后清理；backups 的当前版再按 30/180 天转 IA/Archive。
- 生命周期变更先在 `envs/dev` 里 apply 观察一天再上生产；`terraform plan` 应先看到预期的差异再执行。
