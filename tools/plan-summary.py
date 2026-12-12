import json, pathlib
ROOT = pathlib.Path(__file__).resolve().parents[1]
p = json.loads((ROOT/'envs/dev/plan.json').read_text(encoding='utf-8-sig'))
def walk(m):
    for r in m.get('resources', []):
        if r.get('mode') == 'managed':
            yield r['type'], r['name'], r.get('values', {})
    for c in m.get('child_modules', []):
        yield from walk(c)
rs = list(walk(p['planned_values']['root_module']))
lines = ['# plan 资源与前缀证据（envs/dev/plan.json，%d 个资源）' % len(rs), 'TOTAL %d' % len(rs)]
for t, n, v in rs:
    if t == 'alicloud_oss_bucket':
        lc = v['lifecycle_rule'][0]
        ref = v.get('referer_config') or [{}]
        lines.append('bucket %s prefix=%s expiration=%s referer_allow_empty=%s' % (
            n, lc.get('prefix'), (lc.get('expiration') or [{}])[0].get('days'), ref[0].get('allow_empty')))
    else:
        lines.append('resource %s.%s' % (t, n))
out = ROOT/'docs/checks/20-plan-prefix.txt'
out.write_text('\n'.join(lines) + '\n', encoding='utf-8')
print('\n'.join(lines))