# 本地校验日志

本目录的日志均由命令真实执行后写入，格式为「命令行 + 原始输出 + EXIT」，重跑会原地覆盖。
`scripts/run-local-checks.ps1` 一条命令会依次写出 01–09 与 06b；AC 日志由云端验证脚本产生。

## v28 本次运行（2026-12-12，terraform 1.9.8 + alicloud 2.3.0）

| 文件 | 命令 | EXIT |
| --- | --- | --- |
| `01-fmt-check.log` | `terraform fmt -recursive -check -diff` | 0 |
| `02-init.log` | `terraform init -backend=false -input=false -no-color` | 0 |
| `03-validate.log` | `terraform validate -no-color` | 0 |
| `04-plan.log` | `terraform plan -input=false -no-color -out tfplan.bin` | 0 |
| `05-plan-json.log` | `terraform show -json tfplan.bin > plan.json` | 0 |
| `06-plan-assert.log` | `python scripts/offline-check.py --plan plan.json --policy policies/oss-app-policy.json` | 0（12 条断言） |
| `06b-fixtures.log` | `python tools/make-fixtures.py`（用当前 plan 刷新自测 fixture） | 0 |
| `07-bash-syntax.log` | `bash -n scripts/verify-oss-ac.sh` | 0 |
| `08-policy-json.log` | `python -m json.tool policies/oss-app-policy.json` | 0 |
| `09-self-test.log` | `python scripts/offline-check.py --self-test`（fixture 跑完整 check()） | 0（12 条断言 + SELFTEST_OK） |
| `20-plan-prefix.txt` | `python tools/plan-summary.py`：资源总数、各桶 prefix/expiration/referer_allow_empty | 0（TOTAL 8） |
| `21-offline-sim.log` | `python scripts/offline-sim.py`：4 个策略动作判定 + 2 条恢复路径模拟 | 0（OFFLINE_SIM_OK） |
| `ac2-plan-lifecycle.log` | `python scripts/extract-ac2.py envs/dev/plan.json` | 0（AC2_ASSERT_EXPORTS_7D=PASS） |

## 云端取证（真实账号，2026-12-12，cn-chengdu）

| 文件 | 内容 |
| --- | --- |
| `referer-semantics.log` | 防盗链只对匿名访问生效（官方文档原文）；签名 SDK 调用不受限，实测 200 |
| `ac1-anonymous-403-all.log` | v29 三桶（media/exports/backups）匿名 GET 均 403 AccessDenied，ANON_ALL_403=PASS（2026-12-12 14:38） |
| `ac1-anonymous-403.log` | 早期单桶（media）匿名 403 取证，RequestId 6B1C5AB829E31A3635078926 |
| `ac3-role-denied.log` | 真实应用角色链路：policy 附加 RAM 角色 + sts:AssumeRole 临时凭据（V4）：越权写 403、删 backups 403、授权前缀写 200 |
| `ac3-access-denied.log` | 历史（v30）：临时 RAM 用户 + 受限 AK 的等价取证 |
| `ac4-drop-marker.log` | README 主路径删 delete marker，DROP_MARKER_OK，sha256 与 v2 一致 |
| `ac4-restore-script.log` | `--version-id` 写回路径，RESTORE_OK，sha256 与 v1 一致 |
| `ac4-restore-window.png` | 控制台对象恢复后的窗口截图 |

## 历史日志

`10/11/12/13/14/16/17/18/19/21/22/23` 是 v21–v27 的日志，对应旧版正文结构（附录 A 曾放全量 HCL），
仅作存档，v28 正文只引用上两节列出的文件。

重跑方式：在 `app` 目录执行 `powershell -NoProfile -ExecutionPolicy Bypass -File scripts/run-local-checks.ps1`，
terraform 不在 PATH 时用 `-Terraform <路径>` 指定；脚本用的凭据是随机串，plan 不访问云端。