# modules/oss —— 私有桶、SSE-KMS、生命周期与跨域

阿里云 OSS 的对象存储模块：三个按用途拆分的桶、统一私有 ACL 与阻止公共访问、KMS 服务端加密、
版本控制与生命周期、按桶加前缀的最小权限 RAM 策略、只允许指定来源的 CORS 与防盗链。

## 目录

```text
modules/oss/            可复用模块（桶、生命周期、CORS、Referer、加密、RAM 策略）
  main.tf               三个桶（内联 acl=private、生命周期/CORS/Referer/加密）、阻止公共访问资源
  ram.tf                最小权限策略与角色绑定
  variables.tf          五个入参
  outputs.tf            桶名、对象前缀、策略名与策略正文
envs/dev/               调用示例（provider、变量、module 接线；terraform.tfvars 提供 5 个值）
policies/               渲染后的 RAM 策略 JSON（审计用）
docs/lifecycle-rules.md 生命周期规则表
docs/ac-evidence.md     四条验收标准的取证步骤与预期输出
docs/checks/            本地静态校验的真实日志（命令、输出、EXIT）
scripts/offline-check.py  单脚本离线校验：12 项断言（生命周期/SSE/ACL/PAB/CORS/Referer/RAM/policy）
tools/check-appendix.py   从交付正文抽取附录 C，py_compile 后用 fixture 实跑并断言 OFFLINE_CHECK_OK
tools/build-body.py       由模板与仓库文件生成正文附录 A/B/C（去注释/行首缩进）
tools/verify-body.py      反向抽取附录，与仓库同名文件逐字符比对，并校验四处 backups 动作一致
scripts/extract-ac2.py   AC2 证据脚本：从 plan JSON 断言 exports 7 天过期
scripts/restore-version.py AC4 云端恢复：删 delete marker / 按 versionId 写回（需 oss2）
scripts/verify-oss-ac.sh 云端验收脚本（AC1/3/4，需真实账号）
scripts/run-local-checks.ps1 本地一键静态校验并落日志
scripts/run-local-checks.sh  离线自测：固定 fixture、12 项断言、失败路径
docs/checks/plan-fixture.json 离线自测用的固定 plan（不含凭据）
```

## 依赖与运行环境

| 组件 | 版本 | 说明 |
| --- | --- | --- |
| Terraform | >= 1.6（本次实测 1.17.3） | 只用内置 provider 机制，无额外插件 |
| aliyun/alicloud provider | ~> 2.3（本次实测 2.3.0） | 桶、ACL、阻止公共访问、RAM 策略均由该 provider 管理 |
| Python 3 | >= 3.9 | `offline-check.py`、`extract-ac2.py` 只用标准库；`restore-version.py` 仅云端恢复用 oss2 |
| ossutil / aliyun CLI | 当前版本 | 仅云端验收脚本使用，模块本身不依赖 |

模块内五个变量都没有默认值：所有可变配置只从 `TF_VAR_*` 环境变量或 `terraform.tfvars` 读，凭据只从 `ALICLOUD_ACCESS_KEY` / `ALICLOUD_SECRET_KEY` 环境变量读，代码与示例里不写任何真实值。
模块不需要外部账号即可 fmt 与 validate；plan 也只做配置展开，不需要真实凭据，只有 apply 与云端验收脚本需要真实阿里云 AK。

## 入参

| 变量 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `prefix` | string | 是 | 资源名前缀，参与桶名与策略名 |
| `env` | string | 是 | `dev` / `staging` / `prod`，参与桶名 |
| `kms_key_id` | string | 是 | KMS 主密钥 ID，三个桶统一 SSE-KMS 加密 |
| `cors_origins` | list(string) | 是 | 工作台与官网的 https 源，可带 `/*` 通配；用于三个桶的 CORS，并作为三个桶的 Referer 白名单来源 |
| `app_role_name` | string | 是 | 已存在的应用 RAM 角色名，模块把最小权限策略附加到该角色 |

变量校验会拒绝 `http://` 和裸路径，接受 `https://host` 或 `https://host/*`；五个变量均无默认值，缺一个 plan 就会报错，避免把生产参数写死在代码里。
桶名固定为 `<prefix>-<env>-media`、`-exports`、`-backups` 三个。

## 运行

```bash
cd envs/dev
export ALICLOUD_ACCESS_KEY=...  ALICLOUD_SECRET_KEY=...   # 仅 apply 与真实 plan 认证需要
export TF_VAR_prefix=clawhunt TF_VAR_env=dev
export TF_VAR_kms_key_id=<密钥ID>
export TF_VAR_cors_origins='["https://app.example.com/*","https://www.example.com/*"]'
export TF_VAR_app_role_name=clawhunt-app-dev
terraform init -backend=false
terraform validate
terraform plan -out tfplan.bin
terraform apply tfplan.bin
```

五个变量已写在 `envs/dev/terraform.tfvars`（示例值），按需改值即可，效果与 `TF_VAR_*` 相同。
远程状态用 OSS 后端，示例见 `envs/dev/backend.tf.example`：换成客户自有桶并开启加密与版本控制即可。

## 三桶与生命周期

| 桶 | 用途 | 版本控制 | 规则 | 取值 |
| --- | --- | --- | --- | --- |
| media | 会员上传的图片与附件 | Enabled | 历史版本清理 | 30 天 |
| exports | 导出文件 | 未开启 | 过期删除 | 7 天 |
| backups | 逻辑备份与日志归档 | Enabled | 转低频 / 转归档（`app/backups/` 前缀） | 30 天 IA / 180 天 Archive；旧版 30 天清理 |

三桶都开启阻止公共访问，ACL 为 private，默认加密为 SSE-KMS；未完成的分片上传会在 3 到 7 天后被中止清理。
backups 的过期与分层规则都限定在 `app/backups/` 前缀，前缀外的对象不受这些规则影响；写入约定与规则前缀一致。转 Archive 后读取需先 Restore。
完整字段与取值口径见 `docs/lifecycle-rules.md`。

## 最小权限

`alicloud_ram_policy.oss_app` 只授对象级动作，资源精确到 `桶/前缀/*`：

| 资源 | 允许 | 拒绝 |
| --- | --- | --- |
| `clawhunt-<env>-media/app/media/*` | `oss:PutObject` `oss:GetObject` `oss:DeleteObject` | — |
| `clawhunt-<env>-exports/app/exports/*` | `oss:PutObject` `oss:GetObject` `oss:DeleteObject` | — |
| `clawhunt-<env>-backups/app/backups/*` | `oss:PutObject`, `oss:GetObject` | —（策略不含删除动作） |

`backups` 策略是纯 Allow：没有 `DeleteObject`、`DeleteMultipleObjects`、`AbortMultipartUpload`，也没有显式 Deny。
删除保护由版本控制 + 180 天转 Archive 提供：即使应用误删，对象只多一个 delete marker，旧版本仍在；
backups 前缀可写可读、不可删：应用角色有 `PutObject`/`GetObject`，没有 `DeleteObject`。
没有授予任何桶级管理动作（列桶、改 ACL、改策略、配置生命周期），这些只能由管理员在控制台或本模块里做。
`policies/oss-app-policy.json` 是模板（`${prefix}`/`${env}` 占位）；envs/dev 调用模块后由 `local` + `jsonencode` 生成实际 JSON，占位符替换后与 `terraform output oss_policy_document` 逐条一致，`offline-check.py` 会对替换结果做比对。

## 跨域与防盗链

三个桶共用一条 CORS 规则：`allowed_origins = var.cors_origins`、`allowed_methods = [GET, PUT, HEAD]`、
`allowed_headers` 只放直传必需头，`expose_headers` 只放 ETag 与 x-oss-request-id，`max_age_seconds = 600`。
三个桶各自内联一份 `referer_config`（provider 2.3.0 的桶级块，字段为 `allow_empty` / `referers`，不存在独立的 referer 资源）：
`referers` 直接取 `var.cors_origins` 的原始值（变量校验已保证是 `https://host` 或 `https://host/*`，不再二次拼前缀），
`allow_empty = false` 禁止空 Referer。CORS 用同一份来源列表，浏览器直传/下载因此天然通过。

防盗链只对匿名访问生效。官方文档明确：带 Authorization 头的签名 API 调用不受防盗链规则限制
（https://help.aliyun.com/zh/oss/user-guide/hotlink-protection ）。
浏览器直传/下载是匿名请求，Referer 为空或不在白名单时返回 `403 AccessDenied`（与 RAM 越权同码，排查时先看 Referer 头）；
服务端用 AK 签名的 SDK/CLI 调用不受此规则限制，不需要补 Referer 头，所以 backups 的后端写入/归档不受影响。
要用预签名 URL 给第三方浏览器打开时，浏览器会带 Referer，落在白名单内即可；不带 Referer 的下载器会被拒。
模块不为任何桶开空 Referer 例外——需求的验收项就是「禁止空 Referer」。
## 恢复被误删或误覆盖的对象

media 与 backups 开了版本控制，删除只会产生 delete marker，覆盖只会产生新版本，旧内容都还在。恢复顺序如下：

`--drop-delete-marker` 是删除当前 delete marker，使对象回退到最近一个未被删除的版本（OSS 版本控制标准语义）；`--version-id <id>` 是把指定历史版本内容写回当前 key 的非破坏性路径，两条命令都给，AC4 证据用前者。

```bash
export OSS_ACCESS_KEY_ID=...        # 或 ALICLOUD_ACCESS_KEY / ALICLOUD_SECRET_KEY
export OSS_ACCESS_KEY_SECRET=...
export OSS_REGION=cn-chengdu

# 主路径（推荐）：删掉最新 delete marker，对象立即回到上一版
python scripts/restore-version.py --bucket clawhunt-dev-media --key app/media/delete-marker-demo.txt --drop-delete-marker

# 次路径：把指定历史版本读出来写回成新的当前版本（覆盖或误写时用）
python scripts/restore-version.py --bucket clawhunt-dev-media --key app/media/delete-marker-demo.txt --version-id <versionId>
```

主路径只删一个 delete marker（`DeleteObject` 带该 marker 的 versionId），不复制数据、不产生新版本；
次路径读旧版本再写回成新版本。两条路径都不删除任何历史版本。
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
| AC2 plan 里 exports 为 7 天过期 | `terraform plan -out t.plan` → `show -json` → `scripts/offline-check.py envs/dev/plan.json policies/oss-app-policy.json` | `OFFLINE_CHECK_OK assertions=12 failed=0`，EXIT=0 |
| AC3 越权前缀与删备份被拒 | 脚本 AC3 段（临时 RAM 用户 + 受限 AK 代替 STS，写入 `other/` 前缀、删除 backups 对象） | 两条日志都出现 `AccessDenied`，且授权前缀内的写入仍成功 |
| AC4 恢复上一版本 | 云端实测：临时 RAM 用户删除 delete marker，对象回到上一版；离线校验验证版本控制/历史版本前置 | 日志 `docs/checks/ac4-drop-marker.log`：HTTP 204、`DROP_MARKER_OK`、sha256 一致 |

## 本次云端实测（2026-12-12，cn-chengdu）

由账号持有人提供测试 AK，在多组独立验证桶（`20261212041806`、`20261212051052`、`20261212051659`）上完成 AC1、AC3、AC4；
AC2 用离线 plan 校验。验证桶（含全部历史版本）与临时 RAM 用户、策略在取证后已删除，仓库、日志与截图内不含 AK 或 Secret。

| AC | 实测结果 | 证据 |
| --- | --- | --- |
| AC1 | 匿名 GET 返回 HTTP 403，Code=AccessDenied（bucket acl），管理员 HEAD 同一对象成功 | `docs/checks/ac1-anonymous-403.log` |
| AC2 | plan 里 exports 桶 `expiration.days = 7`，断言 PASS，EXIT=0 | `docs/checks/ac2-plan-lifecycle.log` |
| AC3 | 应用角色（STS AssumeRole 临时凭据）写 `other/` 前缀 403、删 backups 种子对象 403，授权前缀写入 200 | `docs/checks/ac3-role-denied.log` |
| AC4 | v1→v2→删除产生 delete marker→控制台/ossutil 删除 marker，GET 恢复 200 且内容与 v2 一致 | `docs/checks/ac4-drop-marker.log`；历史写回证据 `ac4-restore-script.log`、`ac4-restore-window.png` |

离线自测（固定 fixture、零网络、不需要 terraform）：`python scripts/offline-check.py --self-test`，
它用仓库内 `docs/checks/plan-fixture.json` 与 `docs/checks/policy-fixture.json` 跑完整 `check()`（不是只测解析函数），
末尾输出 `SELFTEST_ASSERTIONS=12 SELFTEST_OK`；日志见 `docs/checks/12-offline-check.log`。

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
python scripts/offline-check.py envs/dev/plan.json policies/oss-app-policy.json  # 12 项断言全通过
```

## 已知边界

- 本模块只建桶与策略，**不建 KMS 密钥**：`kms_key_id` 由密钥管理工单产出后传入，避免一个模块同时管密钥生命周期。
- 本模块只创建策略并以 `Custom` 类型附加到 `var.app_role_name`，不创建 RAM 角色；角色由账号侧提供。
- 云端 AC1/AC3/AC4 需要真实账号执行：`scripts/verify-oss-ac.sh` 假定模块已 apply、管理员 AK 有测试桶写权限。
- plan 在无凭据环境也能跑，是因为配置里没有 data source 且 state 为空，provider 只做结构校验不访问云端；apply 必须真实凭据。
- 桶名全局唯一：同一账号下重复 `prefix` + `env` 组合会报桶已存在，换前缀即可。