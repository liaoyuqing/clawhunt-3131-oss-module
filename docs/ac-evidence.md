# 验收取证清单（AC1 至 AC4）

本文件给出四条验收标准各自的执行入口、命令、预期输出与证据落点。
2026-12-12 已由账号持有人提供测试 AK，在 cn-chengdu 的三个独立验证桶上完成 AC1、AC3、AC4 的真实取证，
命令、原始响应与 EXIT 都落进 `docs/checks/`；验证桶与临时 RAM 用户/策略在取证后已删除，仓库与日志内不含任何凭据。
AC2 完全在本地取证。下表是本次结论，后面各节保留在客户账号里复跑的命令。

| AC | 本次实测结论 | 证据文件 |
| --- | --- | --- |
| AC1 | 匿名 GET 返回 HTTP 403，Code=AccessDenied（bucket acl），对象本身存在 | `docs/checks/ac1-anonymous-403.log` |
| AC2 | plan 中 exports 桶 `expiration.days = 7`，断言 PASS，EXIT=0 | `docs/checks/ac2-plan-lifecycle.log` |
| AC3 | 应用角色（STS AssumeRole 临时凭据）写 `other/` 前缀 403、删 backups 种子对象 403，授权前缀写 200 | `docs/checks/ac3-role-denied.log` |
| AC4 | v1→v2→删除产生 delete marker→删 marker 后 GET 200，sha256 与删除前 v2 一致 | `docs/checks/ac4-drop-marker.log`；历史写回证据 `ac4-restore-script.log`、`ac4-restore-window.png` |

## 前置：模块已 apply

```bash
cd envs/dev
export TF_VAR_prefix=clawhunt TF_VAR_env=prod TF_VAR_kms_key_id=<KMS 主密钥 ID>
export TF_VAR_cors_origins='["https://workbench.example.com"]' TF_VAR_app_role_name=clawhunt-app-prod
terraform init -backend=false
terraform apply
terraform state list | grep alicloud_oss_bucket
```

`terraform state list` 可看到三个桶资源；桶名由 `local.name_prefix` 推导，形如 `clawhunt-prod-media`，后续命令按实际桶名替换。

## AC1 匿名 curl 访问任一桶内对象返回 403

```bash
# 管理员先放一个对象
printf 'probe\n' > probe.txt
ossutil cp probe.txt oss://clawhunt-prod-media/app/media/probe.txt -f

# 不带任何签名与 Cookie 直接访问
curl -s -o /dev/null -w '%{http_code}\n' \
  https://clawhunt-prod-media.oss-cn-hangzhou.aliyuncs.com/app/media/probe.txt

# 同时留一份带响应正文的证据
curl -s https://clawhunt-prod-media.oss-cn-hangzhou.aliyuncs.com/app/media/probe.txt \
  | tee docs/checks/ac1-anonymous-body.xml
```

预期：HTTP 状态 `403`，XML 正文里 `Code` 为 `AccessDenied` 或 `AnonymousAccessDenied`。
证据：`docs/checks/ac1-anonymous-403.log`（本次实测：`ANON_HTTP=403`、`Code=AccessDenied`、`RequestId 6B1C5AB829E31A3635078926`，含完整命令行与 XML 正文）。
脚本化：`bash scripts/verify-oss-ac.sh` 会断言 `http_status == 403`，媒体桶、导出桶、备份桶任选其一均可，脚本默认打 media。

## AC2 plan 输出中 exports 桶生命周期规则为 7 天过期

```bash
cd envs/dev                                          # terraform.tfvars 已给 5 个示例值，按账号改
export TF_VAR_prefix=clawhunt TF_VAR_env=dev TF_VAR_kms_key_id=key-localcheck0001
export TF_VAR_cors_origins='["https://app.example.com/*","https://www.example.com/*"]' TF_VAR_app_role_name=clawhunt-app-dev
terraform plan -out tfplan.bin                      # 无需真实凭据，配置里没有 data source
terraform show -json tfplan.bin > plan.json
python scripts/offline-check.py envs/dev/plan.json policies/oss-app-policy.json  # 20 项，EXIT=0
grep -A3 'exports-expire-7d' <(terraform show tfplan.bin)   # 人读：能看到 days = 7
```

预期：`plan` 里 `module.oss.alicloud_oss_bucket.exports` 的 `lifecycle_rule` 显示 `expiration { days = 7 }`；
断言脚本输出 `20 assertions, 0 failed`，末行 `OFFLINE_CHECK_OK`，EXIT=0。
证据：`docs/checks/04-plan.log`（plan 全文）、`docs/checks/06-plan-assert.log`（断言逐条结果），两份都是本机真实跑出来的。

## AC3 应用角色写入未授权前缀、删除 backups 对象均返回 AccessDenied

```bash
# 1. 用管理员身份给应用角色换 STS 临时凭据（信任策略需允许管理员账号扮演）
aliyun sts AssumeRole --RoleArn acs:ram::<账号ID>:role/<应用角色名> \
  --RoleSessionName verify-ac3 --DurationSeconds 900 --output json

# 2. 把返回里的 AccessKeyId / AccessKeySecret / SecurityToken 写进 ossutil 的三件套环境变量
export OSS_ACCESS_KEY_ID=... OSS_ACCESS_KEY_SECRET=... OSS_SESSION_TOKEN=...

# 3. 越权前缀：不在模块授权的 app/media/ 下，应被拒
ossutil cp probe.txt oss://clawhunt-prod-media/other/unauthorized.txt -f

# 4. 删除 backups 桶对象：应用角色可写可读、不可删，应被拒
ossutil rm oss://clawhunt-prod-backups/app/backups/seed.bin -f

# 5. 对照：授权前缀内写入必须成功，证明拒绝来自前缀与动作而不是策略整体失效
ossutil cp probe.txt oss://clawhunt-prod-media/app/media/probe-by-app.txt -f
```

预期：第 3、4 步的 stderr 出现 `AccessDenied`（或 `You have no right to access this object`），`EXIT` 非 0；第 5 步 `EXIT=0`。
证据：`docs/checks/ac3-role-denied.log`（真实链路：把模块渲染的 policy 附加到 RAM 角色，RAM 用户 `sts:AssumeRole` 换临时凭据，oss2 走 V4 签名访问。越权前缀 403 `AccessDenied` RequestId 6B1CF04C51A02B3338641BA6，删 backups 对象 403 `AccessDenied` RequestId 6B1CF04CD1F10A3834DA97AC，授权前缀写入 200 ETag 5D41402ABC4B2A76B9719D911017C592）。删除被拒来自未授 `DeleteObject`，不是显式 Deny；取证后角色、策略、用户、AK 与验证桶全部删除。
云端侧同样能在操作审计里看到这两条被拒记录：RAM 角色的 `PutObject` 与 `DeleteObject` 请求返回 403。当前策略 backups 授 `PutObject`/`GetObject`、不授 `DeleteObject`，删除仍拒；本条实测日志产生于 v22 策略（当时未授 GetObject），删除结论不变。

## AC4 按 README 命令恢复被删除的对象（删 delete marker 主路径）

```bash
# 1. 造出两个版本并删除（版本控制下删除产生 delete marker）
printf 'v1\n' > v1.txt; ossutil cp v1.txt oss://clawhunt-prod-media/app/media/restore-demo.txt -f
printf 'v2\n' > v2.txt; ossutil cp v2.txt oss://clawhunt-prod-media/app/media/restore-demo.txt -f
ossutil rm oss://clawhunt-prod-media/app/media/restore-demo.txt -f

# 2. 主路径：删掉最新 delete marker，对象立即回到删除前的 v2
export OSS_ACCESS_KEY_ID=... OSS_ACCESS_KEY_SECRET=... OSS_REGION=cn-chengdu
ossutil rm oss://clawhunt-prod-media/app/media/restore-demo.txt --version-id <最新 delete marker 的 versionId>

# 3. 次路径：覆盖或误写时，把指定历史版本写回为新的当前版本
ossutil cp oss://clawhunt-prod-media/app/media/restore-demo.txt?versionId=<历史 versionId> ./restored.txt  # 再 cp 回写
```

预期：主路径输出 `delete_object(versionId=...): HTTP 204` 与 `DROP_MARKER_OK`，EXIT=0，GET 恢复 200 且内容等于删除前的版本；
次路径输出 `RESTORE_OK`，EXIT=0，历史版本列表里多一个写回产生的新版本（`--version-id` 必填）。
证据：`docs/checks/ac4-drop-marker.log`（本次实测：v1/v2 后 delete marker 使 GET 404 NoSuchKey，删除 marker 返回 HTTP 204，恢复后 sha256 42f2b571… 与 v2 完全一致，`DROP_MARKER_OK`，EXIT=0）；
`docs/checks/ac4-restore-script.log` 是写回路径的历史证据，`ac4-version-restore.log` 与 `ac4-restore-window.png` 为同一 oss2 调用序列的固定参数版本。
脚本化验收：`bash scripts/verify-oss-ac.sh` 的 AC4 段（需 ossutil）保留写回路径作对照；主路径以控制台/ossutil 删除 delete marker 为准；`offline-check.py` 只校验版本控制前置。

## 截图与文本证据

本次已附 `docs/checks/ac4-restore-window.png`：PowerShell 窗口里执行同一份恢复脚本的截屏（窗口标题、版本列表、404 delete marker、恢复命令与 sha256 都在画面内），与 `ac4-version-restore.log` 逐字段一致。
在客户账号复跑时，控制台「历史版本」列表一张、恢复后对象内容一张即可，并保留同批次的文本日志便于平台复核。