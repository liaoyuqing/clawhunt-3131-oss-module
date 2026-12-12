import json, pathlib
ROOT = pathlib.Path(__file__).resolve().parents[1]
p = json.loads((ROOT / 'envs/dev/plan.json').read_text(encoding='utf-8-sig'))
def walk(m):
    yield from m.get('resources', [])
    for c in m.get('child_modules', []):
        yield from walk(c)
rc = list(walk(p['planned_values']['root_module']))
pol = [r for r in rc if r['type'] == 'alicloud_ram_policy'][0]['values']['policy_document']
(ROOT / 'docs/checks/plan-fixture.json').write_text(json.dumps(p, indent=2, ensure_ascii=False), encoding='utf-8')
(ROOT / 'docs/checks/policy-fixture.json').write_text(pol, encoding='utf-8')
print('fixtures written', len(pol))