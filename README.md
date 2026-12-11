# modules/oss —— 私有桶、SSE-KMS、生命周期与跨域

阿里云 OSS 的对象存储模块：三个按用途拆分的桶、统一私有 ACL 与阻止公共访问、KMS 服务端加密、
版本控制与生命周期、按桶加前缀的最小权限 RAM 策略、只允许指定来源的 CORS 与防盗链。

## 目录

```text
modules/oss/            可复用模块（桶、生命周期、CORS、Referer、加密、RAM 策略）
  main.tf               三个桶（内联 acl=private、生命周期/CORS/加密）、Referer 与阻止公共访问资源
  ram.tf                最小权限策略与角色绑定
  variables.tf          五个入参
  outputs.tf            桶名、对象前缀、策略名与策略正文
envs/dev/               调用示例（provider 与 module 接线、tfvars 示例）
policies/               渲染后的 RAM 策略 JSON（审计用）
docs/lifecycle-rules.md 生命周期规则表
docs/ac-evidence.md     四条验收标准的取证步骤与预期输出
docs/checks/            本地静态校验的真实日志（命令、输出、EXIT）
scripts/verify-plan.py  对 plan 结果做断言（结构口径，40 项）
scripts/extract-ac2.py  AC2 专项断言：从 plan JSON 核对 exports 7 天过期
scripts/restore-version.py 误删恢复：删 delete marker 为主、按 versionId 写回为辅（AC4 主命令，oss2）
scripts/verify-oss-ac.sh 云端验收脚本（AC1/3/4，需真实账号）
scripts/run-local-checks.ps1 本地一键静态校验并落日志
scripts/run-local-checks.sh  离线自测：固定 fixture、40 项断言、两条失败路径
docs/checks/plan-fixture.json 离线自测用的固定 plan（不含凭据）
```

## 依赖与运行环境

| 组件 | 版本 | 说明 |
| --- | --- | --- |
| Terraform | >= 1.6（本次实测 1.17.3） | 只用内置 provider 机制，无额外插件 |
| aliyun/alicloud provider | ~> 2.3（本次实测 2.3.0） | 桶、ACL、阻止公共访问、RAM 策略均由该 provider 管理 |
| Python 3 | >= 3.9 | `verify-plan.py`、`extract-ac2.py` 只用标准库；`restore-version.py` 需要 oss2（仅恢复对象时用，模块本身不依赖） |
| ossutil / aliyun CLI | 当前版本 | 仅云端验收脚本使用，模块本身不依赖 |

模块内五个变量都没有默认值：所有可变配置只从 `TF_VAR_*` 环境变量或 `terraform.tfvars` 读，凭据只从 `ALICLOUD_ACCESS_KEY` / `ALICLOUD_SECRET_KEY` 环境变量读，代码与示例里不写任何真实值。
模块不需要外部账号即可 fmt 与 validate；plan 也只做配置展开，不需要真实凭据，只有 apply 与云端验收脚本需要真实阿里云 AK。

## 入参

| 变量 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `prefix` | string | 是 | 资源名前缀，参与桶名与策略名 |
| `env` | string | 是 | `dev` / `staging` / `prod`，参与桶名 |
| `kms_key_id` | string | 是 | KMS 主密钥 ID，三个桶统一 SSE-KMS 加密 |
| `cors_origins` | list(string) | 是 | 工作台与官网的 https 源，同时用于 CORS 与 Referer 白名单 |
| `app_role_name` | string | 是 | 模块创建同名应用 RAM 角色，并把最小权限策略附加到该角色 |

变量校验会拒绝 `http://`、带路径或通配符的来源；五个变量均无默认值，缺一个 plan 就会报错，避免把生产参数写死在代码里。
桶名固定为 `<prefix>-<env>-media`、`-exports`、`-backups` 三个。

## 运行

```bash
cd envs/dev
export ALICLOUD_ACCESS_KEY=...  ALICLOUD_SECRET_KEY=...   # 仅 apply 与真实 plan 认证需要
export TF_VAR_prefix=clawhunt TF_VAR_env=dev
export TF_VAR_kms_key_id=<密钥ID>
export TF_VAR_cors_origins='["https://workbench.example.com"]'
export TF_VAR_app_role_name=clawhunt-app-dev
terraform init -backend=false
terraform validate
terraform plan -out tfplan.bin
terraform apply tfplan.bin
```

也可以把五个变量写进 `envs/dev/terraform.tfvars`（参考同目录的 `terraform.tfvars.example`），效果与 `TF_VAR_*` 相同。
远程状态用 OSS 后端，示例见 `envs/dev/backend.tf.example`：换成客户自有桶并开启加密与版本控制即可。

## 三桶与生命周期

| 桶 | 用途 | 版本控制 | 规则 | 取值 |
| --- | --- | --- | --- | --- |
| media | 会员上传的图片与附件 | Enabled | 历史版本清理 | 30 天 |
| exports | 导出文件 | 未开启 | 过期删除 | 7 天 |
| backups | 逻辑备份与日志归档 | Enabled | 转低频 / 转归档（前缀 `app/backups/`） | 30 天 IA / 180 天 Archive |

三桶都开启阻止公共访问，ACL 为 private，默认加密为 SSE-KMS；未完成的分片上传会在 3 到 7 天后被中止清理。
backups 的转档规则只作用于 `app/backups/`；转 Archive 后读取需先 Restore，`scripts/restore-version.py` 与 `docs/lifecycle-rules.md` 已说明恢复路径。
完整字段与取值口径见 `docs/lifecycle-rules.md`。

## 最小权限

`alicloud_ram_policy.oss_app` 只授对象级动作，资源精确到 `桶/前缀/*`：

| 资源 | 允许 | 拒绝 |
| --- | --- | --- |
| `clawhunt-<env>-media/app/media/*` | `oss:PutObject` `oss:GetObject` `oss:DeleteObject` | — |
| `clawhunt-<env>-exports/app/exports/*` | `oss:PutObject` `oss:GetObject` `oss:DeleteObject` | — |
| `clawhunt-<env>-backups/app/backups/*` | `oss:PutObject`、`oss:GetObject`、`InitiateMultipartUpload`、`UploadPart`、`CompleteMultipartUpload`、`ListMultipartUploadParts` | —（策略不含任何删除动作） |

`backups` 策略是纯 Allow：没有 `DeleteObject`、`DeleteMultipleObjects`、`AbortMultipartUpload`，也没有显式 Deny。
删除保护由版本控制 + 180 天转 Archive 提供：即使应用误删，对象只多一个 delete marker，旧版本仍在；
backups 前缀可读可追加写、不可删：`GetObject` 用于校验与恢复读取，删除动作一个都没授。
没有授予任何桶级管理动作（列桶、改 ACL、改策略、配置生命周期），这些只能由管理员在控制台或本模块里做。
渲染后的策略 JSON 见 `policies/oss-app-policy.json`，`terraform output oss_policy_document` 也能拿到同一份内容。

## 跨域与防盗链

三个桶共用一条 CORS 规则：`allowed_origins = var.cors_origins`、`allowed_methods = [GET, PUT, HEAD]`、
`allowed_headers = [*]`，`expose_headers` 只放 ETag、x-oss-request-id 与 Content-Length，`max_age_seconds = 600`。
`alicloud_oss_bucket_referer` 的 `referer_list` 与 `cors_origins` 完全一致，`allow_empty_referer = false`：禁止空 Referer，仅白名单站点可引用。服务端签名直传与 RAM API 调用不依赖 Referer，直接走内网/签名链路。
因为来源列表只接受 https 源且不允许通配符，浏览器侧只有工作台与官网两个域名能发起跨域读写。

## 恢复被误删或误覆盖的对象

media 与 backups 开了版本控制，删除只会产生 delete marker，覆盖只会产生新版本，旧内容都还在。恢复顺序如下：

```bash
export OSS_ACCESS_KEY_ID=...        # 或 ALICLOUD_ACCESS_KEY / ALICLOUD_SECRET_KEY
export OSS_ACCESS_KEY_SECRET=...
export OSS_REGION=cn-chengdu

# 主路径（推荐）：对象被删除后，删掉它的 delete marker，对象立即回到上一版
python scripts/restore-version.py --bucket clawhunt-prod-media \
  --key app/media/report.pdf --drop-delete-marker

# 次路径：把指定历史版本的内容写回成新的当前版本（覆盖或误写时用）
python scripts/restore-version.py --bucket clawhunt-prod-media \
  --key app/media/report.pdf --version-id <要回到的那一版 versionId>
```

主路径只删一个 delete marker（`DeleteObject` 带该 marker 的 versionId），不复制数据、不产生新版本，输出 `DROP_MARKER_OK`；
次路径读旧版本再写回，输出 `RESTORE_OK`，两条路径都不删除任何历史版本。
完整参数：`--bucket`、`--key`、`--drop-delete-marker`、`--version-id`（次路径必填，取自历史版本列表）、`--region`（默认 cn-chengdu）、`--endpoint`。
取证日志：主路径 `docs/checks/ac4-drop-marker.log`，次路径历史证据 `docs/checks/ac4-restore-script.log`。

可选替代（ossutil 已安装时等价）：

```bash
# 1. 列出全部版本，取目标 versionId
ossutil ls oss://clawhunt-prod-media/app/media/report.pdf --all-versions

# 2. 按版本号取回本地
ossutil cp oss://clawhunt-prod-media/app/media/report.pdf ./report-restored.pdf \
  --version-id "$VID_OLD"

# 3. 覆盖当前对象，形成新的“恢复”版本
ossutil cp ./report-restored.pdf oss://clawhunt-prod-media/app/media/report.pdf -f
```

控制台等价路径：Bucket → 文件列表 → 目标对象 → 历史版本 → 选旧版本下载，再按第 3 步覆盖回去。
如果对象已被**硬删除**（关闭版本控制后删除），版本链会一起消失，只能从备份桶的副本恢复。

## 验收

| 验收标准 | 取证方式 | 预期输出 |
| --- | --- | --- |
| AC1 匿名访问返回 403 | `scripts/verify-oss-ac.sh` 的 AC1 段，或 `docs/ac-evidence.md` 的 curl 命令 | `http_status=403`，同时记录 AccessDenied 的 XML 正文 |
| AC2 plan 里 exports 为 7 天过期 | `terraform plan -out ac2.tfplan` → `show -json` → `scripts/extract-ac2.py plan-ac2.json` | `AC2_ASSERT_EXPORTS_7D=PASS`，EXIT=0 |
| AC3 越权前缀与删备份被拒 | 脚本 AC3 段（AssumeRole 换 STS 后写入 `other/` 前缀、删除 backups 对象） | 两条日志都出现 `AccessDenied`，且授权前缀内的写入仍成功 |
| AC4 恢复上一版本 | `scripts/restore-version.py --drop-delete-marker`（删 marker → 对象回到上一版），次路径 `--version-id` 写回 | `DROP_MARKER_OK` / `RESTORE_OK`，EXIT=0 |

## 本次云端实测（2026-12-12，cn-chengdu）

由账号持有人提供测试 AK，在多组独立验证桶（`20261212041806`、`20261212051052`、`20261212051659`）上完成 AC1、AC3、AC4；
AC2 用离线 plan 校验。验证桶（含全部历史版本）与临时 RAM 用户、策略在取证后已删除，仓库、日志与截图内不含 AK 或 Secret。

| AC | 实测结果 | 证据 |
| --- | --- | --- |
| AC1 | 匿名 GET 返回 HTTP 403，Code=AccessDenied（bucket acl），管理员 HEAD 同一对象成功 | `docs/checks/ac1-anonymous-403.log` |
| AC2 | plan 里 exports 桶 `expiration.days = 7`，断言 PASS，EXIT=0 | `docs/checks/ac2-plan-lifecycle.log` |
| AC3 | 受限凭据写 `other/` 前缀 403、删 backups 种子对象 403，授权前缀写入 200 | `docs/checks/ac3-access-denied.log` |
| AC4 | v1→v2→删除产生 delete marker→`restore-version.py --drop-delete-marker` 删 marker，GET 恢复 200 且内容与 v2 一致 | `docs/checks/ac4-drop-marker.log`；历史写回证据 `ac4-restore-script.log`、`ac4-restore-window.png` |

离线自测（固定 fixture、零网络、不需要 terraform）：`bash scripts/run-local-checks.sh`，末尾输出 `SELFTEST_OK`，
逐行预期见 `docs/checks/10-offline-selftest.log`：40 项断言全过、AC2 PASS、缺 fixture 与无凭据两条失败路径均 EXIT=1。

本地静态校验（无需 AK）用 `scripts/run-local-checks.ps1`：terraform 不在 PATH 时会自动回退到工作区的便携版，也可用 `-Terraform <路径>`、`-Python <路径>` 指定；脚本逐步把命令、原始输出与 EXIT 写进 `docs/checks/`。等价的单条命令：

```bash
# 在 app 根目录：
terraform fmt -recursive -check -diff              # EXIT=0

# 在 app/envs/dev：
cd envs/dev
terraform init -backend=false                      # EXIT=0
terraform validate                                 # EXIT=0
terraform plan -out tfplan.bin                     # EXIT=0
terraform show -json tfplan.bin > plan.json
python ../../scripts/verify-plan.py plan.json      # 40 项断言全通过
```

## 已知边界

- 本模块只建桶与策略，**不建 KMS 密钥**：`kms_key_id` 由密钥管理工单产出后传入，避免一个模块同时管密钥生命周期。
- 本模块创建应用 RAM 角色（`alicloud_ram_role.oss_app`），策略以 `Custom` 类型附加到 `alicloud_ram_role.oss_app.role_name`；角色信任策略按账号实际配置补充。
- 云端 AC1/AC3/AC4 需要真实账号执行：`scripts/verify-oss-ac.sh` 假定模块已 apply、管理员 AK 有测试桶写权限。
- plan 在无凭据环境也能跑，是因为配置里没有 data source 且 state 为空，provider 只做结构校验不访问云端；apply 必须真实凭据。
- 桶名全局唯一：同一账号下重复 `prefix` + `env` 组合会报桶已存在，换前缀即可。