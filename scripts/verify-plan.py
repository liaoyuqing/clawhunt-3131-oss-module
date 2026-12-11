#!/usr/bin/env python3
"""校验 terraform plan 的 JSON 结果是否满足本模块的验收口径。

用法：
  terraform plan -out tfplan.bin
  terraform show -json tfplan.bin > plan.json
  python3 scripts/verify-plan.py plan.json

只读本地 plan，不连云端；任何一条不满足即以退出码 1 结束。
"""

import json
import sys


def blk(obj, key):
    """plan JSON 里嵌套块是数组，取第一项；不存在时给空字典。"""
    value = (obj or {}).get(key)
    if isinstance(value, list):
        return value[0] if value else {}
    return value or {}


def items(plan, rtype, name=None):
    """按资源类型（可选名字）取 plan 中的 after 视图。"""
    out = []
    for rc in plan.get("resource_changes", []):
        if rc["type"] != rtype:
            continue
        if name is not None and rc["name"] != name:
            continue
        out.append(rc["change"].get("after") or {})
    return out


def one(plan, rtype, name):
    found = items(plan, rtype, name)
    if len(found) != 1:
        raise SystemExit(f"expected exactly one {rtype}.{name}, found {len(found)}")
    return found[0]


results = []


def check(label, ok, detail=""):
    results.append((label, bool(ok), detail))


def rule_by_id(bucket, rule_id):
    for rule in bucket.get("lifecycle_rule") or []:
        if rule.get("id") == rule_id:
            return rule
    return {}


def main(path):
    plan = json.load(open(path, encoding="utf-8-sig"))

    media = one(plan, "alicloud_oss_bucket", "media")
    exports = one(plan, "alicloud_oss_bucket", "exports")
    backups = one(plan, "alicloud_oss_bucket", "backups")
    buckets = (("media", media), ("exports", exports), ("backups", backups))

    # AC2：exports 只有一条 7 天过期的生命周期规则
    rule = rule_by_id(exports, "exports-expire-7d")
    check("AC2 exports 生命周期规则存在", bool(rule))
    days = blk(rule, "expiration").get("days")
    check("AC2 exports expiration.days == 7", days == 7, f"days={days}")

    # 版本控制与历史版本清理
    check("media 版本控制 Enabled", blk(media, "versioning").get("status") == "Enabled")
    m_rule = rule_by_id(media, "media-noncurrent-version-expire-30d")
    check("media 历史版本 30 天清理",
          blk(m_rule, "noncurrent_version_expiration").get("days") == 30)
    check("backups 版本控制 Enabled", blk(backups, "versioning").get("status") == "Enabled")
    b_rule = rule_by_id(backups, "backups-tier-and-expire")
    pairs = {(t.get("days"), t.get("storage_class")) for t in (b_rule.get("transitions") or [])}
    check("backups 30 天转 IA", (30, "IA") in pairs, f"pairs={sorted(pairs)}")
    check("backups 180 天转 Archive", (180, "Archive") in pairs, f"pairs={sorted(pairs)}")
    check("backups 不设历史版本过期", not b_rule.get("noncurrent_version_expiration"))

    # 私有与加密
    for name, bucket in buckets:
        sse = blk(bucket, "server_side_encryption_rule")
        check(f"{name} 使用 KMS 加密", sse.get("sse_algorithm") == "KMS", f"alg={sse.get('sse_algorithm')}")
        check(f"{name} KMS key 由变量传入", bool(sse.get("kms_master_key_id")))

    check("三个桶 ACL 均为 private",
          all(b.get("acl") == "private" for _, b in buckets),
          f"acls={[b.get('acl') for _, b in buckets]}")
    pabs = items(plan, "alicloud_oss_bucket_public_access_block")
    check("三个桶开启阻止公共访问",
          len(pabs) == 3 and all(p.get("block_public_access") is True for p in pabs),
          f"found={len(pabs)}")

    # 跨域与防盗链
    referers = items(plan, "alicloud_oss_bucket_referer")
    check("三个桶都有独立 Referer 资源", len(referers) == 3, f"found={len(referers)}")
    origins = blk(media, "cors_rule").get("allowed_origins") or []
    for name, bucket in buckets:
        cors = blk(bucket, "cors_rule")
        methods = sorted(cors.get("allowed_methods") or [])
        check(f"{name} CORS 方法恰为 GET/PUT/HEAD", methods == ["GET", "HEAD", "PUT"], f"methods={methods}")
        check(f"{name} CORS 来源无通配符", bool(origins) and all("*" not in o for o in origins), f"origins={origins}")
        referer = next((r for r in referers if r.get("bucket") == bucket.get("bucket")), {})
        check(f"{name} 禁止空 Referer", referer.get("allow_empty_referer") is False)
        check(f"{name} Referer 白名单与 CORS 来源一致", set(referer.get("referer_list") or []) == set(origins))

    # RAM 最小权限
    policy = one(plan, "alicloud_ram_policy", "oss_app")
    doc = json.loads(policy.get("policy_document") or "{}")
    statements = doc.get("Statement") or []
    allow = [s for s in statements if s.get("Effect") == "Allow"]
    check("策略不含显式 Deny", not any(s.get("Effect") == "Deny" for s in statements))

    media_bucket = media.get("bucket")
    exports_bucket = exports.get("bucket")
    backups_bucket = backups.get("bucket")

    allow_resources = {r for s in allow for r in (s.get("Resource") or [])}
    check("RAM 授权 media 前缀", f"acs:oss:*:*:{media_bucket}/app/media/*" in allow_resources)
    check("RAM 授权 exports 前缀", f"acs:oss:*:*:{exports_bucket}/app/exports/*" in allow_resources)
    check("RAM 授权 backups 前缀", f"acs:oss:*:*:{backups_bucket}/app/backups/*" in allow_resources)
    check("RAM 未授权桶级管理动作",
          not any(r.endswith(media_bucket) for r in allow_resources),
          f"resources={sorted(allow_resources)}")

    backup_actions = set()
    for statement in allow:
        if any(backups_bucket in r for r in (statement.get("Resource") or [])):
            backup_actions |= set(statement.get("Action") or [])
    check("backups 应用角色无任何删除动作", not any("Delete" in a for a in backup_actions),
          f"actions={sorted(backup_actions)}")
    check("backups 应用角色可读取", "oss:GetObject" in backup_actions, f"actions={sorted(backup_actions)}")
    check("backups 分片上传可列已上传分片",
          "oss:ListMultipartUploadParts" in backup_actions, f"actions={sorted(backup_actions)}")

    media_actions = set()
    for statement in allow:
        if any(media_bucket in r for r in (statement.get("Resource") or [])):
            media_actions |= set(statement.get("Action") or [])
    check("media 具备 Put/Get/DeleteObject",
          {"oss:PutObject", "oss:GetObject", "oss:DeleteObject"} <= media_actions,
          f"actions={sorted(media_actions)}")

    attachment = one(plan, "alicloud_ram_role_policy_attachment", "oss_app")
    roles = items(plan, "alicloud_ram_role")
    check("plan 含应用角色", len(roles) == 1, f"found={len(roles)}")
    role_name = (roles[0].get("role_name") or roles[0].get("name")) if roles else None
    check("策略挂到应用角色", attachment.get("role_name") == role_name,
          f"role={attachment.get('role_name')} expected={role_name}")

    width = max(len(label) for label, _, _ in results)
    failed = 0
    for label, ok, detail in results:
        failed += 0 if ok else 1
        line = f"{'PASS' if ok else 'FAIL'}  {label.ljust(width)}"
        if detail and not ok:
            line += f"  ({detail})"
        print(line)
    print()
    print(f"合计 {len(results)} 项断言，通过 {len(results) - failed} 项，失败 {failed} 项")
    return 1 if failed else 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("用法: python3 scripts/verify-plan.py plan.json")
    sys.exit(main(sys.argv[1]))