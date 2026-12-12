#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""反向校验交付正文：附录必须逐项对应仓库文件，证据串必须能在日志里找到。"""
import argparse
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]


def fence(text, header, lang):
    i = text.index(header)
    j = text.index('```' + lang + '\n', i) + len('```' + lang + '\n')
    k = text.index('\n```', j)
    return text[j:k].strip('\n')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--body', required=True)
    args = ap.parse_args()
    body_path = pathlib.Path(args.body)
    body = body_path.read_text(encoding='utf-8-sig').replace('\r\n', '\n')
    bad = []
    total = 0

    def need(cond, name, detail=''):
        nonlocal total
        total += 1
        print(('ok  ' if cond else 'FAIL') + ' ' + name + ('' if cond else ' :: ' + detail))
        if not cond:
            bad.append(name)

    # 1. 附录 A 必须与仓库策略文件等价（按 JSON 解析结果比较，忽略空白）
    body_pol = json.loads(fence(body, '## 附录 A', 'json'))
    repo_pol = json.loads((ROOT / 'policies/oss-app-policy.json').read_text(encoding='utf-8'))
    need(body_pol == repo_pol, 'appendix-A-policy-matches-repo')

    # 2. 附录 B 的命令必须与 README 恢复一节同源，且脚本参数真实存在
    appb = fence(body, '## 附录 B', 'bash')
    readme = (ROOT / 'README.md').read_text(encoding='utf-8')
    restore_src = (ROOT / 'scripts/restore-version.py').read_text(encoding='utf-8')
    cmds = [ln.strip() for ln in appb.split('\n') if ln.strip().startswith('python ')]
    need(len(cmds) == 2, 'appendix-B-two-commands', str(cmds))
    for cmd in cmds:
        flags = re.findall(r'--[a-z-]+', cmd)
        head = cmd.split(' --key ')[0]
        need(head in readme, 'appendix-B-in-readme: ' + head)
        for f in flags:
            need(f in restore_src, 'flag-exists: ' + f)

    # 3. 证据串必须逐字出现在对应日志里
    checks = ROOT / 'docs/checks'
    ac1 = (checks / 'ac1-anonymous-403-all.log').read_text(encoding='utf-8')
    ac3 = (checks / 'ac3-access-denied.log').read_text(encoding='utf-8')
    ac4 = (checks / 'ac4-drop-marker.log').read_text(encoding='utf-8')
    ass = (checks / '06-plan-assert.log').read_text(encoding='utf-8')
    plan = (checks / '20-plan-prefix.txt').read_text(encoding='utf-8')
    ids = ['6B1CEBFA51A02B32327732A1', '6B1CEBFBBE40FC373122CC93', '6B1CEBFCC0627D31395696A8']
    for i in ids:
        need(i in body and i in ac1, 'AC1-requestid-in-log: ' + i)
    for rid in ['6B1C6707D888493233AB2D0A', '6B1C6708BE40FC30356F1816']:
        need(rid in body and rid in ac3, 'AC3-requestid-in-log: ' + rid)
    need('7ADBF85100CF10684E99C2DD2FEB0569' in body and '7ADBF85100CF10684E99C2DD2FEB0569' in ac3, 'AC3-etag-in-log')
    sha = '42f2b5718a1dd430ae98de6f3c097f36b7168dde5f6a46f0b48f85af671a6f0b'
    need(sha in body and sha in ac4 and 'DROP_MARKER_OK' in body, 'AC4-sha256-and-drop-marker-in-log')
    need('assertions=12' in body and 'assertions=12' in ass, 'assertions-12-in-log')
    need('TOTAL 8' in plan and '资源总数 **8**' in body, 'plan-resources-8-in-log')
    need('Plan 9' not in body and '资源总数 9' not in body, 'no-stale-plan-9')

    # 4. 已废弃的独立 referer 资源与旧字段不得残留
    for stale in ['alicloud_oss_bucket_referer', 'allow_empty_referer', 'referer_list']:
        need(stale not in body, 'no-stale-referer-api: ' + stale)

    # 5. 正文长度限制（提交系统硬上限 10000，留余量）
    n = len(body)
    need(n < 9950, 'body-length<%d>' % n)
    print('BODY_CHARS=%d' % n)
    if bad:
        print('VERIFY_FAILED=%d' % len(bad))
        return 1
    print('BODY_VERIFY_OK checks=%d' % total)
    return 0


if __name__ == '__main__':
    sys.exit(main())