# 本地校验日志

这些文件全部由 `scripts/run-local-checks.ps1` 真实执行后写入，格式统一为「命令行 + 原始输出 + EXIT」。
没有任何一条是手写或事后补的；重跑脚本会原地覆盖。

| 文件 | 命令 | 本次 EXIT |
| --- | --- | --- |
| `01-fmt-check.log` | `terraform fmt -recursive -check -diff` | 0 |
| `02-init.log` | `terraform init -backend=false -input=false -no-color` | 0 |
| `03-validate.log` | `terraform validate -no-color` | 0 |
| `04-plan.log` | `terraform plan -input=false -no-color -out tfplan.bin` | 0 |
| `05-plan-json.log` | `terraform show -json tfplan.bin` | 0 |
| `06-plan-assert.log` | `python scripts/offline-check.py envs/dev/plan.json policies/oss-app-policy.json` | 0 |
| `07-bash-syntax.log` | `bash -n scripts/verify-oss-ac.sh` | 0 |
| `08-policy-json.log` | `python -m json.tool policies/oss-app-policy.json` | 0 |
| `09-scripts-smoke.log` | 两个验收脚本 `--help` 与失败路径（extract 读 plan、restore 无凭据） | 0/0/0/1 |
| `10-offline-selftest.log` | `bash scripts/run-local-checks.sh`（固定 fixture、40 项断言、两条失败路径） | 0（`SELFTEST_OK`） |
| `11-module-standalone.log` | `terraform fmt -check`、`modules/oss` 独立 `init -backend=false` + `validate` | 0/0/0 |
| `12-offline-check.log` | `scripts/offline-check.py` 对真实 plan 的 38 项断言（含 -X dev）、fmt、模块 validate、plan 12 to add | 0（六条） |
| `ac2-plan-lifecycle.log` | `terraform plan` → `show -json` → `offline-check.py` | 0 |
| `13-build-appendix.log` | `node --experimental-strip-types tools/_tmp/build-appendix.ts`（附录逐字取自仓库文件） | 0 |
| `provider-schema-oss.json` | `terraform providers schema -json` 里与本模块相关的资源片段 | 0 |

重跑方式：`pwsh -NoProfile -File scripts/run-local-checks.ps1`（在 `app` 目录下；terraform 不在 PATH 时脚本自动使用工作区便携版）。上一次重跑 2026-12-12，8 步全部 EXIT=0；另附 AC2 专项与脚本冒烟日志。

plan 与 provider schema 需要 provider 插件；`02-init.log` 里记录了 `aliyun/alicloud v2.3.0` 的安装行。
plan 用的是非真实凭据：配置里没有 data source，state 为空，provider 只做结构校验，不访问云端。