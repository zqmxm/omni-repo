#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把「软件清单 / 流水线」自动区块嵌进 仓库地图.md，不覆盖手写说明。

设计要点：仓库地图.md 前面几百行是你手写的中文说明和权威规则，非常值钱，
不能因为自动化就冲掉。所以本脚本只维护一对 HTML 注释标记之间的区块。

用法：
    python scripts/gen_repo_map.py --check    # CI 用：区块过期返回 1
    python scripts/gen_repo_map.py --write    # 生成/更新区块（保留其余全文）
    python scripts/gen_repo_map.py            # 只打印区块内容
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys

SKIP = {'.git', '__pycache__', '.venv', 'venv', 'node_modules', 'dist', 'build'}
TEMPLATE_DIRS = {'app', 'gradle', 'tests', 'examples', 'template', 'hello'}
BEGIN = '<!-- AUTO-MAP:BEGIN 由 scripts/gen_repo_map.py 生成，请勿手改此区块 -->'
END = '<!-- AUTO-MAP:END -->'


def root_of(explicit: str | None) -> pathlib.Path:
    if explicit:
        return pathlib.Path(explicit).resolve()
    here = pathlib.Path(__file__).resolve()
    for p in [here.parent, *here.parent.parents]:
        if (p / 'AGENTS.md').is_file() and (p / 'build-manifest.json').is_file():
            return p
    return pathlib.Path.cwd().resolve()


def read(p: pathlib.Path) -> str:
    try:
        return p.read_text(encoding='utf-8')
    except Exception:
        return ''


def make_block(root: pathlib.Path) -> str:
    files = [p for p in root.rglob('*')
             if p.is_file() and not any(x in SKIP for x in p.relative_to(root).parts)]
    try:
        apps = json.loads(read(root / 'build-manifest.json')).get('apps', [])
    except Exception:
        apps = []
    by_name = {a.get('name'): a for a in apps}

    sw = []
    for base in ('desktop', 'android'):
        b = root / base
        if not b.is_dir():
            continue
        for d in sorted(b.iterdir()):
            if (not d.is_dir() or d.name in SKIP or d.name in TEMPLATE_DIRS
                    or not (d / 'VERSION').is_file()):
                continue
            fs = [p for p in files if str(p).startswith(str(d) + '/') or p.parent == d]
            ver = read(d / 'VERSION').strip() or '—'
            sw.append((d.name, f'{base}/{d.name}', ver, len(fs),
                       '✅' if d.name in by_name else '❌ 未登记',
                       '自动' if by_name.get(d.name, {}).get('auto_build', True) else '手工'))

    wfs = sorted(p.name for p in files
                 if p.parent == root / '.github/workflows' and p.suffix in ('.yml', '.yaml'))
    auto_n = sum(1 for a in apps if a.get('auto_build', True))

    L = ['## 自动生成：软件与流水线', '',
         f'> 本节由脚本维护，**共 {len(sw)} 个软件**；清单登记 {len(apps)} 条，'
         f'其中 {auto_n} 个已接入自动构建。',
         '', '| 软件 | 目录 | 版本 | 文件 | 清单 | 构建 |',
         '| --- | --- | --- | ---: | :---: | :---: |']
    for n, d, v, c, reg, mode in sw:
        L.append(f'| {n} | `{d}/` | {v} | {c} | {reg} | {mode} |')
    L += ['', f'**流水线 {len(wfs)} 条**：', '']
    for w in wfs:
        L.append(f'- `{w}`')
    L += ['', '> 源码进目录、成品进 Release、密钥进 Secrets；'
          '由 `repo-doctor.yml` 每次 push 复查。']
    return '\n'.join(L)


def inject(current: str, block: str) -> str:
    body = BEGIN + '\n' + block + '\n' + END
    if BEGIN in current and END in current:
        return re.sub(re.escape(BEGIN) + r'.*?' + re.escape(END),
                      lambda _m: body, current, count=1, flags=re.S)
    return current.rstrip() + '\n\n' + body + '\n'


def current_block(current: str) -> str | None:
    m = re.search(re.escape(BEGIN) + r'\n(.*?)\n' + re.escape(END), current, re.S)
    return m.group(1) if m else None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--root')
    ap.add_argument('--check', action='store_true')
    ap.add_argument('--write', action='store_true')
    args = ap.parse_args()

    root = root_of(args.root)
    block = make_block(root)
    target = root / '仓库地图.md'
    current = read(target)

    if args.check:
        got = current_block(current)
        if got is None:
            print('❌ 仓库地图.md 缺少自动区块，请执行：python scripts/gen_repo_map.py --write')
            return 1
        if got.strip() == block.strip():
            print('✅ 仓库地图.md 自动区块与真实结构一致')
            return 0
        print('❌ 仓库地图.md 自动区块已过期，请执行：python scripts/gen_repo_map.py --write')
        import difflib
        print('\n'.join(list(difflib.unified_diff(
            got.splitlines(), block.splitlines(),
            fromfile='当前区块', tofile='应为区块', lineterm=''))[:60]))
        return 1
    if args.write:
        target.write_text(inject(current, block), encoding='utf-8')
        print('✅ 已更新自动区块（手写说明原样保留）:', target)
        return 0
    print(block)
    return 0


if __name__ == '__main__':
    sys.exit(main())
