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
| scripts/offline-check.py | 12 条 plan/policy 断言，另含 --self-test（固定 fixture 跑同一套断言） |
| scripts/extract-ac2.py / restore-version.py / verify-oss-ac.sh | AC2 抽取、AC4 恢复、云端 AC1/3/4 取证 |
| docs/checks/ | 本地校验日志（命令+输出+EXIT）、AC1–AC4 取证日志与恢复截图 |

## 二、设计与资源

三个桶全部 acl=private，默认 SSE-KMS（algorithm=KMS，kms_master_key_id=var.kms_key_id），各挂一份
referer_config（allow_empty=false，referers 直接取 var.cors_origins 原值，不二次拼 scheme），
并各由一条 alicloud_oss_bucket_public_access_block 阻止公共访问（provider 2.3.0 没有桶内字段）。

| 桶 | 用途 | 版本控制 | lifecycle_rule | 作用范围 |
| --- | --- | --- | --- | --- |
| media | 会员上传的图片与附件 | Enabled | noncurrent_version_expiration=30d、abort_multipart_upload=7d | 桶级 |
| exports | 导出文件 | 未开启 | expiration=7d、abort_multipart_upload=3d | prefix app/exports/ |
| backups | 备份与日志归档 | Enabled | transitions IA=30d / Archive=180d、noncurrent_version_expiration=30d、abort=7d | prefix app/backups/ |

CORS 三桶同一条规则：allowed_origins=var.cors_origins、methods=[GET,PUT,HEAD]、
allowed_headers=[Content-Type,Content-MD5,Content-Length,Authorization,x-oss-security-token]、
expose_headers=[ETag,x-oss-request-id]、max_age_seconds=600。

RAM 只授对象级动作，资源精确到 桶/前缀/*：media 与 exports 为 PutObject/GetObject/DeleteObject，
backups 为 PutObject/GetObject、不含 DeleteObject（删除保护靠版本控制 + 180 天转 Archive，误删只多一个 delete marker）。
策略以 Custom 类型附加到传入的 app_role_name；模块不建角色、不建 KMS 密钥。

几个取舍：exports 不开启版本控制（对象 7 天即过期，历史版本没有业务价值，还会多出存储与请求计费）；
media 的历史版本清理用桶级规则，覆盖所有上传对象；backups 的当前版按 30/180 天转 IA/Archive、旧版本 30 天清理，
两者作用对象不同、不冲突；三桶统一禁空 Referer 是防盗链口径优先，服务端调用需带 Referer（README 给 oss2 示例）。

terraform plan 的资源总数 **8**：3 × alicloud_oss_bucket + 3 × alicloud_oss_bucket_public_access_block
+ 1 × alicloud_ram_policy + 1 × alicloud_ram_role_policy_attachment，见 docs/checks/20-plan-prefix.txt 的 TOTAL 8。

## 三、验收证据

### AC1 匿名访问返回 403

```bash
curl -sS -o anon-body.xml -w "%{http_code}" \
  https://clawhunt-3131-verify-20261212041806-media.oss-cn-chengdu.aliyuncs.com/app/media/probe.txt
```

输出 `403`；响应体 Code=AccessDenied、Message=You have no right to access this object because of bucket acl.、
RequestId=6B1C5AB829E31A3635078926。管理员 HEAD 同一对象返回 200，证明对象存在，403 来自桶 ACL。
日志 docs/checks/ac1-anonymous-403.log。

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

### AC3 越权写与删备份被拒

环境无 STS，按等价方式建临时 RAM 用户（策略与 ram.tf 同构）并签发受限 AK，三次请求结果：

1. 写 media 桶未授权前缀 other/x.txt → HTTP 403 AccessDenied，RequestId=6B1C6707D888493233AB2D0A
2. 删 backups 桶 app/backups/seed.bin → HTTP 403 AccessDenied，RequestId=6B1C6708BE40FC30356F1816
3. 对照：写授权前缀 app/media/x.txt → HTTP 200，ETag=7ADBF85100CF10684E99C2DD2FEB0569

前两条证明前缀级最小授权生效，第三条证明策略没有把正常写入一起拒掉。取证后临时用户、策略与验证桶已删除。
日志 docs/checks/ac3-access-denied.log。

### AC4 按 README 恢复上一版本

```bash
# 1) v1 → v2 → 不带 versionId 删除，产生 delete marker，GET 变为 404 NoSuchKey
# 2) README 主路径：删掉 delete marker，对象回到上一版
python scripts/restore-version.py --bucket clawhunt-3131-verify-20261212051659-media \
  --key app/media/delete-marker-demo-20261212-051700.txt --drop-delete-marker
#   delete_object(versionId=CAEQhwQY...): HTTP 204
#   DROP_MARKER_OK   EXIT=0
```

恢复后 GET 200，sha256=42f2b5718a1dd430ae98de6f3c097f36b7168dde5f6a46f0b48f85af671a6f0b 与删除前的 v2 相同，cmp 结果 YES；
控制台恢复窗口截图 docs/checks/ac4-restore-window.png。另按 --version-id 写回的一次取证见 ac4-restore-script.log（RESTORE_OK，
sha256=b8063cfdb09e9e864e2c11d81154350d04ee3d5784d636261771e4767dd45d9e，与 v1 一致）。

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

一键脚本：`powershell -File scripts/run-local-checks.ps1`（terraform 不在 PATH 时用 -Terraform 指定），
逐步把命令、原始输出与 EXIT 写入 docs/checks/。plan 不需要真实凭据：配置无 data source、state 为空，provider 只做结构校验。

## 五、已知边界

- 不建 KMS 密钥、不建 RAM 角色：kms_key_id 与 app_role_name 由账号侧提供，模块只引用。
- 防盗链在鉴权之前生效：不带 Referer 或 Referer 不在白名单的请求（服务端 SDK、预签名 URL 的脚本调用）返回 403 AccessDenied，与 RAM 越权同码；服务端需显式带 Referer 头（README 给了 oss2 示例）。模块不为任何桶开空 Referer 例外，否则「禁止空 Referer」验收不成立。
- 转 Archive 后读取需先 Restore；低频/归档有最短存储期，30/180 天取值已满足。
- 云端 AC1/AC3/AC4 需真实账号执行；本地链只覆盖 plan 与脚本逻辑。
- 本次没有在客户账号里 apply（交付方无客户凭据）：验收在独立验证桶上按模块同样的桶配置完成，
  模块自身的部署路径就是 envs/dev 的 init→plan→apply 三步，参数从 tfvars 读。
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
