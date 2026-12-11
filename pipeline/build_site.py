"""把 build/site/data/LNN.js（build_lesson.py 产出）汇总成整站：首页、各课页、更新对照页、题库页、目录与搜索索引。

用法：python build_site.py
"""
import json, re, shutil, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / 'web'
SITE = ROOT / 'build/site'
V = time.strftime('%m%d%H%M')


def tpl(name):
    return (WEB / 'templates' / name).read_text()


def page(title, up, body, scripts, foot_extra=''):
    head = tpl('head.html').replace('{{TITLE}}', title).replace('{{UP}}', up).replace('{{V}}', V)
    foot = tpl('foot.html').replace('{{EXTRA}}', foot_extra)
    tags = '\n'.join(f'<script src="{up}{s}?v={V}"></script>' for s in scripts)
    return f'{head}{body}\n{foot}\n{tags}\n</body>\n</html>\n'


def load(js):
    s = js.read_text()
    return json.loads(s[s.index('{'):s.rstrip().rstrip(';').rindex('}') + 1])


def main():
    lessons = [load(p) for p in sorted((SITE / 'data').glob('L[0-9][0-9].js'))]
    if not lessons: raise SystemExit('build/site/data 下还没有课程数据，先跑 build_lesson.py')
    shutil.copytree(WEB / 'assets', SITE / 'assets', dirs_exist_ok=True)

    catalog, search, updates, choice, exercises = [], [], [], [], []
    for L in lessons:
        n_q = sum(1 for s in L['sections'] if s.get('check')) + len(L.get('quiz', []))
        laws = [(i, l) for i, s in enumerate(L['sections']) for l in s.get('laws', [])]
        catalog.append({k: L.get(k) for k in ('id', 'chapter', 'title', 'track', 'summary', 'duration', 'tags')} |
                       {'sections': [s['title'] for s in L['sections']], 'lines': sum(len(s['sentences']) for s in L['scenes']),
                        'questions': n_q + len(L.get('exercises', [])), 'updates': len(laws)})
        for si, s in enumerate(L['scenes']):
            for x in s['sentences']: search.append([L['id'], si, x['t'], x['zh']])
        meta = {'lesson': L['id'], 'lessonTitle': L['title']}
        for i, l in laws: updates.append(l | meta | {'sec': i})
        for s in L['sections']:
            if s.get('check'): choice.append(s['check'] | meta | {'from': '随堂一问 · ' + s['title']})
        for q in L.get('quiz', []): choice.append(q | meta | {'from': '课末小测'})
        for x in L.get('exercises', []): exercises.append(x | meta)

        (SITE / L['id']).mkdir(exist_ok=True)
        (SITE / L['id'] / 'index.html').write_text(page(
            f'{L["id"]} {L["title"]} · 食品标准与法规', '../', '<main id="app"></main>',
            [f'data/{L["id"]}.js', 'assets/common.js', 'assets/demos.js', 'assets/lesson.js', 'assets/theme.js'],
            f' · {L["id"]} {L["title"]}'))

    dump = lambda name, var, obj: (SITE / 'data' / name).write_text(f'window.{var}=' + json.dumps(obj, ensure_ascii=False) + ';\n')
    dump('catalog.js', 'CATALOG', catalog)
    dump('search.js', 'SEARCH', search)
    dump('updates.js', 'UPDATES', updates)
    dump('bank.js', 'BANK', {'choice': choice, 'exercises': exercises})

    (SITE / 'index.html').write_text(page('食品标准与法规 · 视频课程与互动讲义', '', tpl('index.html').replace('{{N}}', str(len(lessons))),
                                          ['data/catalog.js', 'data/updates.js', 'assets/common.js', 'assets/home.js', 'assets/theme.js']))
    for sub, title, scripts in (('updates', '标准与法规更新对照', ['data/updates.js', 'assets/common.js', 'assets/updates.js', 'assets/theme.js']),
                                ('bank', '题库 · 课堂小测', ['data/bank.js', 'assets/common.js', 'assets/bank.js', 'assets/theme.js'])):
        (SITE / sub).mkdir(exist_ok=True)
        (SITE / sub / 'index.html').write_text(page(f'{title} · 食品标准与法规', '../', tpl(f'{sub}.html'), scripts))
    print(f'站点完成：{len(lessons)} 课，{len(search)} 句讲稿，{len(updates)} 条更新，{len(choice)} 道选择题，{len(exercises)} 道思考题')


if __name__ == '__main__':
    main()
