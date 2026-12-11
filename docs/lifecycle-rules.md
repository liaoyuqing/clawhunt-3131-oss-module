# 生命周期与版本规则表

模块 `modules/oss` 为三个桶各写一条 `lifecycle_rule`，天数写死在模块里（不暴露成变量），
避免不同环境被人为改成不符合验收要求的数字。下表是 `terraform plan` 里应看到的取值。

| 桶 | 规则 | 参数 | 语义 |
| --- | --- | --- | --- |
| exports | `expiration` + `abort_multipart_upload` | 7 天 / 3 天 | 当前版本 7 天后过期删除；未完成分片 3 天后中止 |
| backups | `transitions` + `noncurrent_version_expiration` | IA 30 天、Archive 180 天、历史版本 30 天 | 30 天转低频、180 天转归档；非当前版本 30 天后清理 |
| media | `noncurrent_version_expiration` | 30 天 | 当前版本不过期；开启版本控制，历史版本保留 30 天后清理 |

## 取值口径

- 天数按 OSS 规则语义：`expiration.days = 7` 表示对象最后一次修改后满 7 天删除，按天粒度执行，不是按分钟倒计时。
- media 与 exports 的生命周期规则作用于整个桶（`prefix = ""`）；backups 规则使用 `prefix = "app/backups/"`，只对备份前缀转档与清理，不会误伤桶内其他对象。
- backups 转 Archive 后对象不可直接读取，需先发起 Restore；恢复前先看 `scripts/restore-version.py` 与 README 的恢复说明。
- OSS 对低频 IA 有 30 天最短存储期、对归档 Archive 有 60 天最短存储期，30 天转低频、180 天转归档都满足最短期。
- 历史版本清理只删非当前版本，不删当前版本；media 与 backups 因此可以按版本号回滚（见 README 的恢复命令）。
- 生命周期变更先在 `envs/dev` 里 apply 观察一天再上生产；`terraform plan` 应先看到预期的差异再执行。
