#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""omni-repo 全仓体检：一条命令看清「有哪些软件 / 谁没自动化 / 哪里违规」。

用法：
    python scripts/omni_doctor.py                 # 打印中文报告
    python scripts/omni_doctor.py --strict        # 有 ❌ 时退出码 1（CI 用）
    python scripts/omni_doctor.py --out 报告.md   # 同时写文件
    python scripts/omni_doctor.py --json          # 机器可读

纯本地文件系统检查，不需要网络、不需要 token；clone 下来就能跑。
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys

SKIP_DIRS = {'.git', '__pycache__', '.venv', 'venv', 'node_modules', 'dist', 'build'}
# 平台最小模板 / 示例目录不算正式软件
TEMPLATE_DIRS = {'app', 'gradle', 'tests', 'examples', 'template', 'hello'}
BINARY_EXT = {'.exe', '.apk', '.aab', '.msi', '.dmg', '.ipa', '.zip', '.7z',
              '.tar', '.gz', '.jks', '.keystore', '.pem', '.key', '.p12', '.pfx'}
SECRET_PAT = re.compile(r'(ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|'
                        r'-----BEGIN [A-Z ]*PRIVATE KEY-----|AKIA[0-9A-Z]{16})')
TEST_HINT = re.compile(r'(test|tests|自检|selfcheck|check)', re.I)
BUILD_HINT = re.compile(r'(build|打包|spec|\.bat$|\.sh$)', re.I)


def find_root(explicit: str | None) -> pathlib.Path:
    if explicit:
        return pathlib.Path(explicit).resolve()
    here = pathlib.Path(__file__).resolve()
    for p in [here.parent, *here.parent.parents]:
        if (p / 'AGENTS.md').is_file() and (p / 'build-manifest.json').is_file():
            return p
    return pathlib.Path.cwd().resolve()


def software_dirs(root: pathlib.Path) -> list[pathlib.Path]:
    out: list[pathlib.Path] = []
    for base in ('desktop', 'android'):
        b = root / base
        if not b.is_dir():
            continue
        for d in sorted(b.iterdir()):
            if d.is_dir() and d.name not in SKIP_DIRS and d.name not in TEMPLATE_DIRS:
                # 正式软件必须有 VERSION；没有的只是模板/脚手架
                if (d / 'VERSION').is_file() or (d / 'README.md').is_file():
                    out.append(d)
    return out


def all_files(root: pathlib.Path) -> list[pathlib.Path]:
    return [p for p in root.rglob('*')
            if p.is_file() and not any(x in SKIP_DIRS for x in p.relative_to(root).parts)]


def read(p: pathlib.Path) -> str:
    try:
        return p.read_text(encoding='utf-8')
    except Exception:
        return ''


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--root')
    ap.add_argument('--strict', action='store_true')
    ap.add_argument('--out')
    ap.add_argument('--json', action='store_true')
    args = ap.parse_args()

    root = find_root(args.root)
    files = all_files(root)
    rel = lambda p: p.relative_to(root).as_posix()
    dirs = software_dirs(root)

    issues: list[dict] = []
    def add(level: str, title: str, detail: str, fix: str = '') -> None:
        issues.append({'level': level, 'title': title, 'detail': detail, 'fix': fix})

    # ---- 1. 软件识别
    software = []
    for d in dirs:
        fs = [p for p in files if p.parent == d or str(p).startswith(str(d) + '/')]
        names = [p.name for p in fs]
        ver = read(d / 'VERSION').strip() if (d / 'VERSION').is_file() else ''
        software.append({
            'name': d.name, 'dir': rel(d), 'version': ver or '(缺)',
            'files': len(fs),
            'readme': 'README.md' in names,
            'version_file': bool(ver),
            'tests': any(TEST_HINT.search(n) for n in names),
            'build': any(BUILD_HINT.search(n) for n in names),
        })

    # ---- 2. 清单覆盖
    mf_path = root / 'build-manifest.json'
    try:
        mf = json.loads(read(mf_path))
        apps = mf.get('apps', [])
    except Exception as e:
        apps = []
        add('❌', 'build-manifest.json 无法解析', str(e), '修好 JSON 语法')
    registered = {a.get('name') for a in apps}
    auto = {a.get('name') for a in apps if a.get('auto_build', True)}
    unregistered = [s['name'] for s in software if s['name'] not in registered]
    manual = [a.get('name') for a in apps if not a.get('auto_build', True)]

    # ---- 3. workflow 覆盖
    wfs = [p for p in files if p.parent == root / '.github/workflows'
           and p.suffix in ('.yml', '.yaml')]
    wf_text = '\n'.join(read(p) for p in wfs)
    no_ci = [s['name'] for s in software
             if not any(s['name'] in p.name for p in wfs) and s['name'] not in wf_text]

    # ---- 4. 基础规范
    for s in software:
        if not s['readme']:
            add('❌', f"{s['name']} 缺 README.md", '违反「一个软件一个子目录 + 怎么跑」铁律')
        if not s['version_file']:
            add('❌', f"{s['name']} 缺 VERSION", '版本不可追溯')
        if not s['tests']:
            add('⚠️', f"{s['name']} 没有自检/测试", '建议补回归测试并接入 CI')

    # ---- 5. 发布策略（本地能看到的：规范文档互相打架）
    docs = ['AGENTS.md', 'BACKUP_GUIDE.md', 'AI_GUIDE.md', 'CLAUDE.md',
            '.cursorrules', 'README.md', '仓库地图.md']
    conflict = []
    for f in docs:
        t = read(root / f)
        if '永不覆盖' in t and ('只保留最新版' in t or '覆盖固定' in t):
            conflict.append(f)
    if conflict:
        add('❌', '规范文档互相矛盾',
            '同时写了「永不覆盖」和「只保留最新版」：' + ', '.join(conflict),
            '统一为 v2「永不覆盖 / 一版一独立 Release」')

    # ---- 6. 二进制 / 密钥入库
    bin_hits = [rel(p) for p in files if p.suffix.lower() in BINARY_EXT]
    if bin_hits:
        add('❌', '二进制成品或密钥入库', ', '.join(bin_hits[:6]), '移到 Release / Secrets')
    secret_hits = []
    for p in files:
        if p.suffix.lower() in {'.md', '.txt', '.py', '.json', '.yml', '.yaml', '.bat', '.sh'}:
            m = SECRET_PAT.search(read(p))
            if m:
                secret_hits.append(f'{rel(p)}: {m.group(0)[:12]}…')
    if secret_hits:
        add('❌', '疑似明文密钥', ', '.join(secret_hits[:4]), '立即撤销并改用 Secrets / OIDC')

    # ---- 7. 汇总
    if unregistered:
        add('❌', f'清单漏登记 {len(unregistered)} 个软件', ', '.join(unregistered),
            '补进 build-manifest.json')
    if no_ci:
        add('⚠️', f'{len(no_ci)} 个软件没有专用流水线', ', '.join(no_ci),
            '补 workflow 或纳入 ci.yml 矩阵')
    if manual:
        add('⚠️', f'{len(manual)} 个软件标记为手工发布', ', '.join(manual),
            '补构建脚本后把 auto_build 改为 true')

    # ---- 报告
    lines = ['# omni-repo 仓库体检报告', '',
             f'- 扫描根目录：`{root}`',
             f'- 跟踪文件：**{len(files)}**',
             f'- 识别软件：**{len(software)}**（清单登记 {len(registered)}，自动构建 {len(auto)}）',
             f'- 流水线：**{len(wfs)}** 条', '',
             '## 软件一览', '',
             '| 软件 | 版本 | 文件 | README | VERSION | 自检 | 清单 | 流水线 |',
             '| --- | --- | ---: | :---: | :---: | :---: | :---: | :---: |']
    for s in software:
        lines.append('| {name} | {version} | {files} | {r} | {v} | {t} | {m} | {c} |'.format(
            name=s['name'], version=s['version'], files=s['files'],
            r='✅' if s['readme'] else '❌', v='✅' if s['version_file'] else '❌',
            t='✅' if s['tests'] else '⚠️',
            m='✅' if s['name'] in registered else '❌',
            c='✅' if s['name'] not in no_ci else '⚠️'))
    lines += ['', '## 体检结论', '']
    if not issues:
        lines.append('✅ **全部通过**，没有发现违规项。')
    else:
        for it in issues:
            lines.append(f"### {it['level']} {it['title']}")
            if it['detail']:
                lines.append('')
                lines.append(it['detail'])
            if it['fix']:
                lines.append('')
                lines.append(f"**建议**：{it['fix']}")
            lines.append('')
    lines += ['---', '',
              '> 由 `scripts/omni_doctor.py` 自动生成。CI 中每次 push 都会跑一遍，',
              '> 结果写进 Actions 的 Step Summary；`--strict` 时有 ❌ 直接让 job 失败。']

    report = '\n'.join(lines) + '\n'
    if args.json:
        print(json.dumps({'root': str(root), 'software': software,
                          'registered': sorted(registered), 'auto_build': sorted(auto),
                          'workflows': [p.name for p in wfs], 'issues': issues},
                         ensure_ascii=False, indent=2))
    else:
        print(report)
    if args.out:
        pathlib.Path(args.out).write_text(report, encoding='utf-8')

    fatal = sum(1 for i in issues if i['level'] == '❌')
    return 1 if (args.strict and fatal) else 0


if __name__ == '__main__':
    sys.exit(main())
