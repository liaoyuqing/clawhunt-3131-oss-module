#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""对 terraform plan JSON 做离线断言：不需要阿里云凭据，也不需要 apply。
用法：
  python scripts/offline-check.py --plan envs/dev/plan.json --policy policies/oss-app-policy.json
  python scripts/offline-check.py --self-test      # 用仓库内 fixture 跑完整 check()
退出码 0 = 全部断言通过；任何一条失败打印 FAIL n 并退出 1。
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
N = 0


def K(cond, what):
    global N
    N += 1
    if not cond:
        print('FAIL %d: %s' % (N, what))
        sys.exit(1)
    print('ok %d: %s' % (N, what))


def iter_resources(plan):
    def walk(module):
        for r in module.get('resource_changes', []) + module.get('resources', []):
            after = (r.get('change') or {}).get('after') or r.get('values') or {}
            yield r['type'], r['name'], after, r['type'] + '.' + r['name']
        for child in module.get('child_modules', []):
            yield from walk(child)
    return list(walk(plan.get('planned_values', {}).get('root_module', {})))


def render_policy(text, variables):
    for k, v in variables.items():
        text = text.replace('${%s}' % k, str(v))
    return json.loads(text)


def check(plan, policy_text):
    V = {k: v['value'] for k, v in plan['variables'].items()}
    R = iter_resources(plan)
    B = {n: v for ty, n, v, _ in R if ty == 'alicloud_oss_bucket'}
    P = [v for ty, n, v, _ in R if ty == 'alicloud_oss_bucket_public_access_block']
    POL = [v for ty, n, v, _ in R if ty == 'alicloud_ram_policy']
    ATT = [v for ty, n, v, _ in R if ty == 'alicloud_ram_role_policy_attachment']
    X = V['prefix'] + '-' + V['env']
    RL = [o.rstrip('*') + '*' for o in V['cors_origins']]

    def head_ok(v, suffix):
        return (v['bucket'], v['acl'], v['server_side_encryption_rule'][0]['kms_master_key_id'],
                v['cors_rule'][0]['allowed_origins']) == (X + '-' + suffix, 'private', V['kms_key_id'], V['cors_origins'])

    K(set(B) == {'media', 'exports', 'backups'} and all(head_ok(B[n], n) for n in B),
      '3 buckets, private ACL, KMS key and CORS origins wired from variables')

    K(B['media']['versioning'] == [{'status': 'Enabled'}]
      and B['backups']['versioning'] == [{'status': 'Enabled'}]
      and not B['exports']['versioning'],
      'versioning enabled on media/backups, off on exports')

    le = B['exports']['lifecycle_rule'][0]
    K(le['id'] == 'exports-expire-7d' and le['expiration'][0]['days'] == 7
      and le['prefix'] == 'app/exports/' and le['abort_multipart_upload'][0]['days'] == 3,
      'exports lifecycle: 7d expiration under app/exports/, 3d abort')

    lm = B['media']['lifecycle_rule'][0]
    K(lm['id'] == 'media-noncurrent-version-expire-30d'
      and lm['noncurrent_version_expiration'][0]['days'] == 30 and not lm.get('expiration'),
      'media lifecycle: noncurrent versions expire in 30d, no current-version expiry')

    lk = B['backups']['lifecycle_rule'][0]
    T = {t['storage_class']: t['days'] for t in lk['transitions']}
    K(lk['id'] == 'backups-tier-and-expire' and T == {'IA': 30, 'Archive': 180}
      and lk['noncurrent_version_expiration'][0]['days'] == 30 and lk['prefix'] == 'app/backups/',
      'backups lifecycle: IA 30d, Archive 180d, noncurrent expiry 30d under app/backups/')

    K(len(P) == 3 and all(x['block_public_access'] for x in P)
      and {x['bucket'] for x in P} == {x['bucket'] for x in B.values()},
      'public access blocked on all three buckets')

    # Referer 白名单是三桶各自的内联 referer_config，不再有独立资源。
    K(all(v['referer_config'] == [{'allow_empty': False, 'referers': RL}] for v in B.values()),
      'all three buckets carry referer_config(allow_empty=false, referers=cors_origins)')

    K(len(POL) == 1, 'exactly one RAM policy resource planned')

    plan_pol = json.loads(POL[0]['policy_document'])
    S = {x['Sid']: x for x in plan_pol['Statement']}
    K(S['BackupsWriteOnly']['Action'] == ['oss:PutObject', 'oss:GetObject']
      and S['MediaAndExportsObjectReadWrite']['Action'] == ['oss:PutObject', 'oss:GetObject', 'oss:DeleteObject'],
      'RAM statements: media/exports read-write-delete, backups write+read only')
    K(S['BackupsWriteOnly']['Resource'] == ['acs:oss:*:*:%s-backups/app/backups/*' % X]
      and all(r.startswith('acs:oss:*:*:%s-' % X) for r in S['MediaAndExportsObjectReadWrite']['Resource']),
      'RAM resources scoped to the three bucket ARNs and their app/ prefixes')

    K(len(ATT) == 1 and ATT[0]['role_name'] == V['app_role_name']
      and ATT[0]['policy_name'] == POL[0]['policy_name'],
      'policy attached to the role passed in as app_role_name')

    repo_pol = render_policy(policy_text, V)
    K(repo_pol == plan_pol,
      'policies/oss-app-policy.json renders byte-for-byte equal to the planned policy document')

    print('OFFLINE_CHECK_OK assertions=%d failed=0' % N)


def self_test():
    plan = json.loads((ROOT / 'docs/checks/plan-fixture.json').read_text(encoding='utf-8'))
    policy = (ROOT / 'docs/checks/policy-fixture.json').read_text(encoding='utf-8')
    check(plan, policy)
    print('SELFTEST_ASSERTIONS=%d SELFTEST_OK' % N)


def main():
    args = sys.argv[1:]
    if '--self-test' in args:
        return self_test()
    def opt(name):
        return args[args.index(name) + 1]
    plan = json.loads(Path(opt('--plan')).read_text(encoding='utf-8-sig'))
    policy = Path(opt('--policy')).read_text(encoding='utf-8')
    check(plan, policy)
    return 0


if __name__ == '__main__':
    sys.exit(main())