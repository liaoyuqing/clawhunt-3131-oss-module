# 验收取证清单（AC1 至 AC4）

本文件给出四条验收标准各自的执行入口、命令、预期输出与证据落点。
**AC1、AC3、AC4 必须由持有阿里云账号（或测试 AK）的一方执行**，本仓库作者环境没有 AK，不声称已取得云侧结果；
AC2 可以完全在本地取证，`docs/checks/` 里是已跑过的真实日志。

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
证据：`docs/checks/ac1-anonymous-403.log`（脚本生成，含命令行与 `http_status=` 行）。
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
证据：`docs/checks/ac3-unauthorized-prefix.log`、`docs/checks/ac3-backups-delete.log`（脚本生成，含命令、原始 stderr 与 EXIT 行）。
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
证据：`docs/checks/ac4-version-list.log`（版本列表原始输出）、`docs/checks/ac4-restore.log`（恢复文件的 sha256 与源文件 sha256 相等）。
脚本化：`bash scripts/verify-oss-ac.sh` 的 AC4 段会做同样的比对并断言内容一致；`VID_OLD` 由执行者从版本列表里取，避免脚本猜版本号。

## 截图与文本证据

AC4 的买方验收可能要求截图：控制台「历史版本」列表一张、恢复后对象内容一张即可；
截图同时请保留上面的 `ac4-version-list.log` 与 `ac4-restore.log`，两份文本日志的字段值与截图一致，便于平台用文本复核。
