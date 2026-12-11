# 生命周期与版本规则表

模块 `modules/oss` 为三个桶各写一条 `lifecycle_rule`，天数写死在模块里（不暴露成变量），
避免不同环境被人为改成不符合验收要求的数字。下表是 `terraform plan` 里应看到的取值。

| 桶 | 用途 | 版本控制 | 规则 ID | 规则动作 | 取值 |
| --- | --- | --- | --- | --- | --- |
| media | 会员上传的图片与附件 | Enabled | `media-noncurrent-version-expire-30d` | `noncurrent_version_expiration` | 历史版本 30 天后清理 |
| media |  |  |  | `abort_incomplete_multipart_upload` | 未完成分片 7 天后中止并清理 |
| exports | 导出文件 | 不开启 | `exports-expire-7d` | `expiration` | 当前版本 7 天后过期删除 |
| exports |  |  |  | `abort_incomplete_multipart_upload` | 未完成分片 3 天后中止 |
| backups | 逻辑备份与日志归档 | Enabled | `backups-tier-and-expire` | `transitions`（第 1 条） | 30 天后转低频 IA |
| backups |  |  |  | `transitions`（第 2 条） | 180 天后转归档 Archive |
| backups |  |  |  | `noncurrent_version_expiration` | 历史版本 30 天后清理 |
| backups |  |  |  | `abort_incomplete_multipart_upload` | 未完成分片 7 天后中止 |

## 取值口径

- 天数按 OSS 规则语义：`expiration.days = 7` 表示对象最后一次修改后满 7 天删除，按天粒度执行，不是按分钟倒计时。
- 生命周期规则在模块里统一作用于整个桶（`prefix = ""`），因为三个桶本来就一桶一用途；应用写入的前缀 `app/media/`、`app/exports/`、`app/backups/` 都在规则覆盖范围内。
- OSS 对低频 IA 有 30 天最短存储期、对归档 Archive 有 60 天最短存储期，30 天转低频、180 天转归档都满足最短期，不会产生提前删除的额外费用。
- 历史版本清理只删非当前版本，不删当前版本；media 与 backups 桶因此可以按版本号回滚到上一版本（见 README 的恢复命令）。
- 生命周期变更先在 `envs/dev` 里 apply 观察一天再上生产；`terraform plan` 应先看到 “1 to add / 1 to change” 的差异再执行。
