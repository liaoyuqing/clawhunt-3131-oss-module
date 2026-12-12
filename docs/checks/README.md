# 本地校验日志

01–12 与 09/10 由 `scripts/run-local-checks.ps1` 或其中的命令真实执行后写入；13/16 为专项核对日志，命令见文件头。格式统一为「命令行 + 原始输出 + EXIT」，重跑脚本会原地覆盖。

| 文件 | 命令 | 本次 EXIT |
| --- | --- | --- |
| `01-fmt-check.log` | `terraform fmt -recursive -check -diff` | 0 |
| `02-init.log` | `terraform init -backend=false -input=false -no-color` | 0 |
| `03-validate.log` | `terraform validate -no-color` | 0 |
| `04-plan.log` | `terraform plan -input=false -no-color -out tfplan.bin` | 0 |
| `05-plan-json.log` | `terraform show -json tfplan.bin` | 0 |
| `06-plan-assert.log` | `python scripts/offline-check.py --plan envs/dev/plan.json --policy policies/oss-app-policy.json` | 0 |
| `07-bash-syntax.log` | `bash -n scripts/verify-oss-ac.sh` | 0 |
| `08-policy-json.log` | `python -m json.tool policies/oss-app-policy.json` | 0 |
| `09-scripts-smoke.log` | 两个验收脚本 `--help` 与失败路径（extract 读 plan、restore 无凭据） | 0/0/0/1 |
| `10-offline-selftest.log` | `bash scripts/run-local-checks.sh`（固定 fixture、8 项断言、fixture 缺失失败路径） | 0（`SELFTEST_OK`） |
| `11-module-standalone.log` | `terraform fmt -check`、`modules/oss` 独立 `init -backend=false` + `validate` | 0/0/0 |
| `12-offline-check.log` | `scripts/offline-check.py --self-test` 2 项 + 真实 plan 8 项断言（CHARS=9949） | 0（全条） |
| `ac2-plan-lifecycle.log` | `terraform plan` → `show -json` → `offline-check.py` | 0 |
| `13-build-appendix.log` | v25 正文附录 A/B/C 字符（A=6226 B=70 C=3084, CHARS=9949） | 0 |
| `16-appendix-selftest.log` | `tools/check-appendix.py` 抽取正文附录 C、`py_compile`、真实 plan 实跑 | 0（`APPENDIX_CHECK_OK`） |
| `17-appendix-package.log` | 从正文附录 A 抽包到 `tools/_tmp/v25app`，独立 `init/validate/plan` | 0/0/0（Plan 9） |
| `18-body-build.log` | `tools/build-body.py` 由模板与仓库文件生成 v25 附录 | 0（BUILD_OK） |
| `19-body-verify.log` | `tools/verify-body.py` 反向抽取 9 个文件、校验四处 backups 动作一致 | 0（APPENDIX_MATCH=9/9）
| `20-plan-prefix.txt` | 从 plan.json 取三桶 prefix 与 media Referer 实际值 | 0 | |
| `14-appendix-a-validate.log` | 抽取正文附录 A 为单模块后 `fmt -check` + `init -backend=false` + `validate` | 0/0/0 |
| `provider-schema-oss.json` | `terraform providers schema -json` 里与本模块相关的资源片段 | 0 |

重跑方式：`powershell -NoProfile -ExecutionPolicy Bypass -File scripts/run-local-checks.ps1`（在 `app` 目录下；terraform 不在 PATH 时脚本自动使用工作区便携版）。上一次重跑 2026-12-12，8 步全部 EXIT=0；另附 AC2 专项与脚本冒烟日志。

plan 与 provider schema 需要 provider 插件；`02-init.log` 里记录了 `aliyun/alicloud v2.3.0` 的安装行。
plan 用的是非真实凭据：配置里没有 data source，state 为空，provider 只做结构校验，不访问云端。