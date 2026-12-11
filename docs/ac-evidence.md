# 验收取证清单（AC1 至 AC4）

本文件给出四条验收标准各自的执行入口、命令、预期输出与证据落点。
2026-12-12 已由账号持有人提供测试 AK，在 cn-chengdu 的三个独立验证桶上完成 AC1、AC3、AC4 的真实取证，
命令、原始响应与 EXIT 都落进 `docs/checks/`；验证桶与临时 RAM 用户/策略在取证后已删除，仓库与日志内不含任何凭据。
AC2 完全在本地取证。下表是本次结论，后面各节保留在客户账号里复跑的命令。

| AC | 本次实测结论 | 证据文件 |
| --- | --- | --- |
| AC1 | 匿名 GET 返回 HTTP 403，Code=AccessDenied（bucket acl），对象本身存在 | `docs/checks/ac1-anonymous-403.log` |
| AC2 | plan 中 exports 桶 `expiration.days = 7`，断言 PASS，EXIT=0 | `docs/checks/ac2-plan-lifecycle.log` |
| AC3 | 受限凭据写 `other/` 前缀 403、删 backups 种子对象 403，授权前缀写 200 | `docs/checks/ac3-access-denied.log` |
| AC4 | v1→v2→删除产生 delete marker→按 versionId 取回 v1，sha256 一致 | `docs/checks/ac4-version-restore.log`、`docs/checks/ac4-restore-window.png` |

## 前置：模块已 apply

```bash
cd envs/dev
terraform init -backend=false
terraform apply -var kms_key_id=<KMS 主密钥 ID>
terraform output bucket_names
```

`bucket_names` 输出三个桶名，后续命令用它替换示例里的 `clawhunt-prod-media` 等名字。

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
cd envs/dev
terraform plan -out tfplan.bin                      # 无需真实凭据，配置里没有 data source
terraform show -json tfplan.bin > plan.json
python3 ../../scripts/verify-plan.py plan.json      # EXIT=0 表示 36 项断言全过
grep -A3 'exports-expire-7d' <(terraform show tfplan.bin)   # 人读：能看到 days = 7
```

预期：`plan` 里 `module.oss.alicloud_oss_bucket.exports` 的 `lifecycle_rule` 显示 `expiration { days = 7 }`；
断言脚本输出 `PASS  AC2 exports expiration.days == 7`，末尾 `合计 36 项断言，通过 36 项，失败 0 项`。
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

# 4. 删除 backups 桶对象：应用角色只写不可删，应被拒
ossutil rm oss://clawhunt-prod-backups/app/backups/seed.bin -f

# 5. 对照：授权前缀内写入必须成功，证明拒绝来自前缀与动作而不是策略整体失效
ossutil cp probe.txt oss://clawhunt-prod-media/app/media/probe-by-app.txt -f
```

预期：第 3、4 步的 stderr 出现 `AccessDenied`（或 `You have no right to access this object`），`EXIT` 非 0；第 5 步 `EXIT=0`。
证据：`docs/checks/ac3-access-denied.log`（本次实测用临时 RAM 用户 + 受限 AK 代替 STS，策略与 `policies/oss-app-policy.json` 同构：越权前缀 403 `AccessDenied` RequestId 6B1C5C8E488C3832357BE404，删 backups 对象 403 `Access denied by bucket policy` RequestId 6B1C5C8E29E31A333009BA27，授权前缀写入 200）。
云端侧同样能在操作审计里看到这两条被拒记录：RAM 角色的 `PutObject` 与 `DeleteObject` 请求返回 403。

## AC4 按 README 命令恢复已删除对象的上一版本

```bash
# 1. 造出两个版本
printf 'v1\n' > v1.txt; ossutil cp v1.txt oss://clawhunt-prod-media/app/media/restore-demo.txt -f
printf 'v2\n' > v2.txt; ossutil cp v2.txt oss://clawhunt-prod-media/app/media/restore-demo.txt -f

# 2. 列出版本，抄下第一版的 versionId
ossutil ls oss://clawhunt-prod-media/app/media/restore-demo.txt --all-versions

# 3. 按版本号取回，再用它覆盖当前对象
ossutil cp oss://clawhunt-prod-media/app/media/restore-demo.txt ./restored.txt --version-id <第一版 versionId>
ossutil cp ./restored.txt oss://clawhunt-prod-media/app/media/restore-demo.txt -f

# 4. 内容比对，证明回到第一版
cmp restored.txt v1.txt && echo RESTORED-OK
```

预期：`cmp` 无差异并打印 `RESTORED-OK`；控制台的历史版本列表里能看到第 3 步产生的新版本。
证据：`docs/checks/ac4-version-restore.log`（本次实测：v1/v2/delete marker 的 versionId 列表、删除后 GET 返回 404 NoSuchKey、按 v1 versionId 取回后 sha256 `b8063cfd…` 与 v1 相等）；`docs/checks/ac4-restore-window.png` 是同一次命令在 PowerShell 窗口里的真实截屏。
脚本化：`bash scripts/verify-oss-ac.sh` 的 AC4 段会做同样的比对并断言内容一致；`VID_OLD` 由执行者从版本列表里取，避免脚本猜版本号。

## 截图与文本证据

本次已附 `docs/checks/ac4-restore-window.png`：PowerShell 窗口里执行同一份恢复脚本的截屏（窗口标题、版本列表、404 delete marker、恢复命令与 sha256 都在画面内），与 `ac4-version-restore.log` 逐字段一致。
在客户账号复跑时，控制台「历史版本」列表一张、恢复后对象内容一张即可，并保留同批次的文本日志便于平台复核。
