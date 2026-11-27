# -*- coding: utf-8 -*-
"""端到端验证:真实 MakeHuman + 插件 9_ai_mcp,走 MHClient 全链路。
运行: cd F:\\xwy\\IDKWTFFFF\\makehuman_mcp && uv run python e2e_check.py
"""
import base64
import json
import sys

from makehuman_mcp.client import client, MHError

OUT_PNG = r"F:\xwy\IDKWTFFFF\lifeafter\renders\ai_mcp_e2e"


def step(name, fn):
    print('== %s ...' % name, flush=True)
    try:
        r = fn()
        print('   OK:', json.dumps(r, ensure_ascii=False)[:400], flush=True)
        return r
    except MHError as e:
        print('   FAIL:', str(e)[:800], flush=True)
        return None


def save_png(data, path):
    with open(path, 'wb') as f:
        f.write(base64.b64decode(data['image_b64']))
    print('   saved: %s (%dx%d)' % (path, data['width'], data['height']), flush=True)


def main():
    step('ping', lambda: client.request('ping'))
    st = step('get_status', lambda: client.request('get_status'))
    if st is None:
        print('MakeHuman 不在线,中止')
        return 1

    step('list_modifier_groups', lambda: client.request('list_modifiers', {'limit': 1}))
    step('search 下巴 modifiers',
         lambda: client.request('list_modifiers', {'search': 'chin', 'limit': 8}))

    step('set_macro(女性/年轻/偏瘦)',
         lambda: client.request('set_macro', {'gender': 0.0, 'age': 0.35, 'weight': 0.4}))
    step('set_modifiers(脸型微调)',
         lambda: client.request('set_modifiers', {'values': {
             'head/head-age-decr|incr': -0.45,
             'macrodetails-height/Height': 0.55,
         }}))
    step('symmetry', lambda: client.request('symmetry', {'direction': 'left'}))

    step('camera face', lambda: client.request('camera_preset', {'preset': 'face'}))
    shot = step('screenshot face', lambda: client.request('screenshot', {'max_width': 900}))
    if shot:
        save_png(shot, OUT_PNG + '_face.png')

    step('load_model test.mhm', lambda: client.request('load_model', {'name': 'test'}))
    outfit = step('get_outfit', lambda: client.request('get_outfit'))
    step('camera full-body',
         lambda: client.request('camera_preset', {'preset': 'full-body'}))
    shot2 = step('screenshot full-body',
                 lambda: client.request('screenshot', {'max_width': 900}))
    if shot2:
        save_png(shot2, OUT_PNG + '_body.png')

    if outfit and outfit.get('hair'):
        cur = outfit['hair']
        step('list hair 前3', lambda: {'n': len(client.request('list_assets', {'type': 'hair'})['items'])})
        step('换一件发型再换回',
             lambda: _hair_roundtrip(cur))

    step('save_model ai_e2e', lambda: client.request('save_model', {'name': 'ai_e2e'}))
    step('list_models', lambda: client.request('list_models'))
    step('run_python 身高', lambda: client.request('run_python', {'code': 'human.getHeightCm()'}))

    step('export obj', lambda: client.request('export_model',
         {'format': 'obj', 'name': 'ai_e2e'}))
    step('export glb(Blender 管线, 30-60s)',
         lambda: client.request('export_model', {'format': 'glb', 'name': 'ai_e2e', 'c': True},
                                timeout=300))
    return 0


def _hair_roundtrip(cur):
    assets = client.request('list_assets', {'type': 'hair'})
    items = assets['items']
    other = None
    for it in items:
        if it['path'] != cur:
            other = it
            break
    if other is None:
        return '只有一款发型,跳过'
    client.request('wear_asset', {'type': 'hair', 'path': other['path']})
    client.request('remove_asset', {'type': 'hair'})
    client.request('wear_asset', {'type': 'hair', 'path': cur})
    now = client.request('get_outfit')
    return {'switched_to': other['name'], 'restored': now.get('hair') == cur}


if __name__ == '__main__':
    sys.exit(main())
