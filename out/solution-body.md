# S2-INFRA-006 · 私有对象存储模块（Terraform / 阿里云 OSS）

交付一个可被根模块直接调用的 OSS 模块：三个用途隔离的私有桶、SSE-KMS 默认加密、阻止公共访问、
版本控制与生命周期、按桶加前缀的最小权限 RAM 策略、CORS 与 Referer 防盗链，以及一条无需云凭据的离线校验链。
仓库 https://github.com/liaoyuqing/clawhunt-3131-oss-module（main），模块 modules/oss，调用示例 envs/dev。

## 一、交付物

| 路径 | 内容 |
| --- | --- |
| modules/oss/main.tf | 三个桶：acl=private、SSE-KMS(kms_key_id)、版本控制、lifecycle_rule、cors_rule、referer_config（三桶各一份） |
| modules/oss/ram.tf | 策略文档（jsonencode 生成）+ alicloud_ram_policy + 到 var.app_role_name 的附加 |
| modules/oss/variables.tf | prefix / env / kms_key_id / cors_origins / app_role_name，五个变量均无默认值 |
| modules/oss/outputs.tf | 桶名、对象前缀、策略名与策略正文 |
| envs/dev/ | provider ~>2.3（实测 2.3.0）、模块接线、terraform.tfvars 示例 |
| policies/oss-app-policy.json | 策略模板（prefix/env 由 plan 渲染），由断言 12 校验其渲染结果与 plan 完全一致 |
| docs/lifecycle-rules.md | 生命周期规则表：桶、前缀、天数、语义 |
| scripts/offline-check.py | 12 条 plan/policy 断言，另含 --self-test；源码 https://github.com/liaoyuqing/clawhunt-3131-oss-module/blob/main/scripts/offline-check.py |
| scripts/extract-ac2.py / restore-version.py / verify-oss-ac.sh | AC2 抽取、AC4 恢复、云端 AC1/3/4 取证 |
| docs/checks/ | 本地校验日志（命令+输出+EXIT）、AC1–AC4 取证日志与恢复截图 |

## 二、设计与资源

三个桶全部 acl=private，默认 SSE-KMS（algorithm=KMS，kms_master_key_id=var.kms_key_id），各挂一份
referer_config（allow_empty=false，referers 直接取 var.cors_origins 原值、不二次拼 scheme；防盗链只拦匿名请求，签名 API 不受限），
并各由一条 alicloud_oss_bucket_public_access_block 阻止公共访问（provider 2.3.0 没有桶内字段）。

| 桶 | 用途 | 版本控制 | lifecycle_rule | 作用范围 |
| --- | --- | --- | --- | --- |
| media | 会员上传的图片与附件 | Enabled | noncurrent_version_expiration=30d、abort_multipart_upload=7d | 桶级 |
| exports | 导出文件 | 未开启 | expiration=7d、abort_multipart_upload=3d | prefix app/exports/ |
| backups | 备份与日志归档 | Enabled | transitions IA=30d / Archive=180d、noncurrent_version_expiration=30d、abort=7d | prefix app/backups/ |

CORS 三桶同一条规则：allowed_origins=var.cors_origins、methods=[GET,PUT,HEAD]、
allowed_headers=[Content-Type,Content-MD5,Content-Length,Authorization,x-oss-security-token]、
expose_headers=[ETag,x-oss-request-id]、max_age_seconds=600。CORS 只决定浏览器能否跨域读取响应，不参与鉴权：匿名无签名请求仍 403（AC1 已证）。

RAM 只授对象级动作，资源精确到 桶/前缀/*：media 与 exports 为 PutObject/GetObject/DeleteObject，
backups 为 PutObject/GetObject、不含 DeleteObject（Get 用于恢复校验；删除保护靠版本控制 + 180 天转 Archive，误删只多一个 delete marker）。
策略以 Custom 类型附加到传入的 app_role_name；模块不建角色、不建 KMS 密钥。

几个取舍：exports 不开启版本控制（对象 7 天即过期，历史版本无业务价值）；
media 的历史版本清理用桶级规则，覆盖所有上传对象；backups 的当前版按 30/180 天转 IA/Archive、旧版本 30 天清理，
两者作用对象不同、不冲突；三桶统一禁空 Referer 是防盗链口径优先，签名 API 不受防盗链限制，后端写入照常。

terraform plan 的资源总数 **8**：3 × alicloud_oss_bucket + 3 × alicloud_oss_bucket_public_access_block
+ 1 × alicloud_ram_policy + 1 × alicloud_ram_role_policy_attachment，见 docs/checks/20-plan-prefix.txt 的 TOTAL 8。

## 三、验收证据

### AC1 三个桶匿名访问均返回 403

```bash
for b in media exports backups; do
  curl -sS -o anon-$b.xml -w "%{http_code}\n" \
    https://clawhunt-3131-ac1-20261212143848-$b.oss-cn-chengdu.aliyuncs.com/app/$b/probe.txt
done
```

日志原文（docs/checks/ac1-anonymous-403-all.log）：

```
media   HTTP=403 Code=AccessDenied RequestId=6B1CEBFA51A02B32327732A1
exports HTTP=403 Code=AccessDenied RequestId=6B1CEBFBBE40FC373122CC93
backups HTTP=403 Code=AccessDenied RequestId=6B1CEBFCC0627D31395696A8
RESULT: media=403 exports=403 backups=403
ANON_ALL_403=PASS
```

管理员 HEAD 同对象均 200，403 来自桶 ACL；验证后桶已删除。

### AC2 plan 中 exports 为 7 天过期

```bash
python scripts/extract-ac2.py envs/dev/plan.json
# AC2_ASSERT_EXPORTS_7D=PASS  EXIT=0
python scripts/offline-check.py --plan envs/dev/plan.json --policy policies/oss-app-policy.json
# ok 3: exports lifecycle: 7d expiration under app/exports/, 3d abort
# OFFLINE_CHECK_OK assertions=12 failed=0  EXIT=0
```

plan 事实：exports 的 lifecycle_rule[0].prefix=app/exports/、expiration.days=7、abort_multipart_upload.days=3。
日志 docs/checks/ac2-plan-lifecycle.log、06-plan-assert.log。

### AC3 应用角色越权被拒

把模块渲染的 policies/oss-app-policy.json 附加到 RAM 角色，RAM 用户 sts:AssumeRole 换临时凭据（带 SecurityToken，oss2 V4 签名）后访问 OSS。日志原文（docs/checks/ac3-role-denied.log）：

```
$ CreatePolicy ...（policy_document = policies/oss-app-policy.json 渲染后）
$ CreateRole ...（信任 Principal=acs:ram::1087********0105:user/...）
  AttachPolicyToRole: OK
$ STS AssumeRole acs:ram::1087********0105:role/...
  AssumeRole: OK (Expiration=2026-12-12T07:57:12Z)
$ role PUT media other/x.txt -> HTTP 403 Code=AccessDenied RequestId=6B1CF04C51A02B3338641BA6
$ role DELETE backups app/backups/seed.bin -> HTTP 403 Code=AccessDenied RequestId=6B1CF04CD1F10A3834DA97AC
$ role PUT media app/media/x.txt -> HTTP 200 ETag=5D41402ABC4B2A76B9719D911017C592
```

前两条越权写/删被拒，第三条写授权前缀成功；取证后资源已删除。

### AC4 按 README 恢复上一版本

```bash
# 1) v1 → v2 → 不带 versionId 删除，产生 delete marker，GET 变为 404 NoSuchKey
# 2) README 主路径：删掉 delete marker，对象回到上一版
python scripts/restore-version.py --bucket clawhunt-3131-verify-20261212051659-media \
  --key app/media/delete-marker-demo-20261212-051700.txt --drop-delete-marker
```

日志原文（docs/checks/ac4-drop-marker.log）：

```
  当前 GET: HTTP 404 NoSuchKey（delete marker 生效）
  delete_object(versionId=CAEQhwQY0ejxxfHum5MaIiBkYmU5ZWYxNmMxYTQ0ZGY2OTQyZTQ3N2NmZjE2NDQ5Mg--): HTTP 204
  DROP_MARKER_OK
[EXIT=0]
current sha256=42f2b5718a1dd430ae98de6f3c097f36b7168dde5f6a46f0b48f85af671a6f0b
v2      sha256=42f2b5718a1dd430ae98de6f3c097f36b7168dde5f6a46f0b48f85af671a6f0b
内容与 v2 一致: YES
```

恢复后 GET 200，sha256 与删除前的 v2 相同；控制台版本列表截图：

![AC4 恢复窗口](https://raw.githubusercontent.com/liaoyuqing/clawhunt-3131-oss-module/main/docs/checks/ac4-restore-window.png)

--version-id 写回见 ac4-restore-script.log（RESTORE_OK）。

## 四、可复现的本地校验链（不需要 AK）

| 命令 | 结果 |
| --- | --- |
| terraform fmt -recursive -check -diff | EXIT=0（01-fmt-check.log） |
| terraform init -backend=false / terraform validate | EXIT=0（02-init.log / 03-validate.log） |
| terraform plan -out tfplan.bin → terraform show -json | EXIT=0，8 个资源（04 / 05） |
| python scripts/offline-check.py --plan envs/dev/plan.json --policy policies/oss-app-policy.json | 12 条断言全过，EXIT=0（06） |
| python scripts/offline-check.py --self-test | SELFTEST_ASSERTIONS=12 SELFTEST_OK（09） |
| python scripts/extract-ac2.py envs/dev/plan.json | AC2_ASSERT_EXPORTS_7D=PASS（ac2） |
| bash -n scripts/verify-oss-ac.sh | EXIT=0（07-bash-syntax.log） |
| python -m json.tool policies/oss-app-policy.json | EXIT=0（08-policy-json.log） |

plan 与断言的原始输出（docs/checks/04-plan.log、06-plan-assert.log）：

```
Plan: 8 to add, 0 to change, 0 to destroy.  EXIT=0
ok 1: 3 buckets, private ACL, KMS key and CORS origins wired from variables
ok 3: exports lifecycle: 7d expiration under app/exports/, 3d abort
ok 7: all three buckets carry referer_config(allow_empty=false, referers=cors_origins)
ok 12: policies/oss-app-policy.json renders byte-for-byte equal to the planned policy document
OFFLINE_CHECK_OK assertions=12 failed=0
```
一键脚本：`powershell -File scripts/run-local-checks.ps1`（terraform 不在 PATH 时用 -Terraform），把命令、输出与 EXIT 写入 docs/checks/。
plan 用每次随机生成的临时凭据（`$env:ALICLOUD_ACCESS_KEY = "local-check-"+guid`），配合 `-refresh=false`：
配置无 data source、state 为空，plan 只做 schema 与配置展开，不调用云端 API，所以无真实 AK 也能复现。
它证明的是配置结构与断言，不等于云端 apply 成功——apply 需要客户 AK、已存在的 KMS key 和桶名空间。

## 五、已知边界

- 不建 KMS 密钥、不建 RAM 角色：kms_key_id 与 app_role_name 由账号侧提供，模块只引用。
- provider 2.3.0 把桶级 `acl` 标记为 deprecated（建议 `alicloud_oss_bucket_acl`），当前仍用桶级 acl=private，plan 有 6 条弃用警告、行为不受影响，升级时按资源替换即可。
- 角色粒度：策略附加到传入的 var.app_role_name。不同服务如需隔离，各传不同角色名并各调用一次模块，策略已按桶+前缀限定。
- 防盗链只对匿名访问生效：官方文档明确带 Authorization 头的签名调用不受 Referer 规则限制（见 docs/checks/referer-semantics.log），所以 backups 的后端写入/归档不受影响，AK 签名的 SDK 也不必补 Referer；匿名浏览器请求 Referer 为空或不在白名单时才返回 403。模块不为任何桶开空 Referer 例外，否则「禁止空 Referer」验收不成立。
- 转 Archive 后读取需先 Restore；低频/归档有最短存储期，30/180 天取值已满足。
- 云端 AC1/AC3/AC4 需真实账号执行；本地链只覆盖 plan 与脚本逻辑。
- 未在客户账号 apply（交付方无客户凭据）：验收在独立验证桶上按同样桶配置完成；部署路径即 envs/dev 的 init→plan→apply，参数读 tfvars。
- 桶名全局唯一：同 prefix+env 重复 apply 会报桶已存在，换前缀即可。

## 附录 A · RAM 策略 JSON（与 policies/oss-app-policy.json 一致）

```json
{"Version":"1","Statement":[{"Sid":"MediaAndExportsObjectReadWrite","Effect":"Allow","Action":["oss:PutObject","oss:GetObject","oss:DeleteObject"],"Resource":["acs:oss:*:*:${prefix}-${env}-media/app/media/*","acs:oss:*:*:${prefix}-${env}-exports/app/exports/*"]},{"Sid":"BackupsWriteOnly","Effect":"Allow","Action":["oss:PutObject","oss:GetObject"],"Resource":["acs:oss:*:*:${prefix}-${env}-backups/app/backups/*"]}]}
```

## 附录 B · 恢复命令（与 README 恢复一节同源）

```bash
# 主路径：删 delete marker，回退到上一版本
python scripts/restore-version.py --bucket clawhunt-dev-media --key app/media/report.pdf --drop-delete-marker
# 次路径：把指定历史版本写回为当前版本
python scripts/restore-version.py --bucket clawhunt-dev-media --key app/media/report.pdf --version-id <versionId>
```
## 附录 C · 核心 Terraform（modules/oss/main.tf 摘录：media 桶与阻止公共访问）

```hcl
resource "alicloud_oss_bucket" "media" {
  bucket        = local.bucket_media
  acl           = "private"
  force_destroy = false

  versioning { status = "Enabled" }

  server_side_encryption_rule {
    sse_algorithm     = "KMS"
    kms_master_key_id = var.kms_key_id
  }

  lifecycle_rule {
    id      = "media-noncurrent-version-expire-30d"
    enabled = true
    noncurrent_version_expiration { days = 30 }
    abort_multipart_upload { days = 7 }
  }

  cors_rule {
    allowed_origins = var.cors_origins
    allowed_methods = ["GET", "PUT", "HEAD"]
    allowed_headers = ["Content-Type", "Content-MD5", "Content-Length", "Authorization", "x-oss-security-token"]
    expose_headers  = ["ETag", "x-oss-request-id"]
    max_age_seconds = 600
  }

  referer_config {
    allow_empty = false
    referers    = var.cors_origins
  }
}

# 顶层资源（与上面的桶同级，不在 resource 内部）：三个桶共用一个定义，count=3 按下标挂桶
resource "alicloud_oss_bucket_public_access_block" "this" {
  count               = 3
  bucket              = local.buckets[count.index]
  block_public_access = true
}
```

exports 桶把 lifecycle_rule 换成 prefix=app/exports/ + expiration.days=7 + abort 3 天且不开启版本控制；
backups 桶开版本控制、prefix=app/backups/、transitions 30 天 IA / 180 天 Archive、旧版本 30 天清理。