#!/usr/bin/env python3
"""AC2 断言：从 terraform show -json 的 plan 里核对 exports 桶 7 天过期。

用法（在 envs/dev 下，plan 之后执行）：
    terraform plan -input=false -out ac2.tfplan
    terraform show -json ac2.tfplan > plan-ac2.json
    python ../../scripts/extract-ac2.py plan-ac2.json

只依赖标准库；不需要云凭据。找到 exports 桶且 expiration.days == 7 时打印
AC2_ASSERT_EXPORTS_7D=PASS 并以 0 退出，否则打印 FAIL 并以 1 退出。
"""
import json
import sys


def walk(module, acc):
    for res in module.get("resources") or []:
        acc.append(res)
    for child in module.get("child_modules") or []:
        walk(child, acc)


def first(value):
    if isinstance(value, list):
        return value[0] if value else {}
    return value or {}


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else "plan-ac2.json"
    with open(path, encoding="utf-8") as fh:
        plan = json.load(fh)

    resources = []
    walk(plan["planned_values"]["root_module"], resources)

    found = False
    for res in resources:
        if res.get("type") != "alicloud_oss_bucket":
            continue
        values = res.get("values") or {}
        bucket = values.get("bucket") or ""
        rules = values.get("lifecycle_rule") or []
        print(
            "resource=%-10s bucket=%-24s versioning=%s lifecycle_rules=%d"
            % (res.get("name"), bucket, values.get("versioning"), len(rules))
        )
        for rule in rules:
            exp = first(rule.get("expiration"))
            noncurrent = first(rule.get("noncurrent_version_expiration"))
            abort = first(rule.get("abort_multipart_upload"))
            print(
                "  rule=%-28s expiration_days=%s noncurrent_days=%s abort_days=%s"
                % (rule.get("id"), exp.get("days"), noncurrent.get("days"), abort.get("days"))
            )
            if bucket.endswith("-exports") and exp.get("days") == 7:
                found = True

    print("AC2_ASSERT_EXPORTS_7D=" + ("PASS" if found else "FAIL"))
    return 0 if found else 1


if __name__ == "__main__":
    sys.exit(main())
