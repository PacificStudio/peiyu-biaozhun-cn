"""给教授的两份 Word 文档（从 content/LNN.json 汇总）：
  1. 第四版修订参考：标准与法规更新清单.docx
  2. 习题库与课堂小测（含参考答案）.docx
用法：python build_docs.py  → build/docs/
"""
import html, json, subprocess, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'build/docs'
E = lambda s: html.escape(str(s or '')).replace('**', '')
CSS = '''<style>body{font-family:"Noto Sans CJK SC";font-size:10.5pt} h1{font-size:18pt} h2{font-size:14pt;margin-top:18pt}
table{border-collapse:collapse;width:100%} td,th{border:1px solid #999;padding:3pt 5pt;vertical-align:top;font-size:9.5pt} th{background:#e8efe9}</style>'''
LETTER = 'ABCDEFGH'


def lessons():
    return [json.loads(p.read_text()) for p in sorted((ROOT / 'content').glob('L[0-9][0-9].json'))]


def to_docx(name, body):
    OUT.mkdir(parents=True, exist_ok=True)
    src = OUT / f'{name}.html'
    src.write_text(f'<html><head><meta charset="utf-8">{CSS}</head><body>{body}</body></html>')
    subprocess.run(['soffice', '-env:UserInstallation=file:///tmp/zf-lo', '--headless', '--convert-to', 'docx:MS Word 2007 XML',
                    '--outdir', str(OUT), str(src)], check=True, capture_output=True)
    src.unlink()
    print(OUT / f'{name}.docx')


def updates_doc(LS):
    rows, n, nv = [], 0, 0
    for L in LS:
        laws = [l for s in L['sections'] for l in s.get('laws', [])]
        if not laws: continue
        rows.append(f'<h2>{E(L["chapter"])} {E(L["title"])}（{len(laws)} 条）</h2><table><tr><th>教材第三版</th><th>现行规定</th><th>状态</th><th>日期</th><th>说明</th><th>来源</th></tr>')
        for l in laws:
            n += 1; nv += l.get('verified') is not False
            flag = '' if l.get('verified') is not False else '<br><b>【待核实】</b>'
            rows.append(f'<tr><td>{E(l.get("old"))}</td><td>{E(l["now"])}</td><td>{E(l["status"])}{flag}</td><td>{E(l["date"])}</td><td>{E(l.get("note"))}</td><td>{E(l.get("src"))}</td></tr>')
        rows.append('</table>')
    head = (f'<h1>《食品标准与法规》第四版修订参考：标准与法规更新清单</h1>'
            f'<p>依据教材第三版逐章核对，截至 {time.strftime("%Y-%m-%d")}。共 {n} 条，其中已找到来源核实 {nv} 条，'
            f'标“待核实”的 {n - nv} 条尚未找到可靠来源，请以官方发布为准。状态说明：修订＝同一法规/标准内容修改；替代＝新版本或新编号取代旧版；'
            f'废止＝已失效；新发布＝教材未收、建议补充；更名＝机构或文件名称变化。</p>')
    to_docx('第四版修订参考：标准与法规更新清单', head + ''.join(rows))


def bank_doc(LS):
    parts = ['<h1>《食品标准与法规》习题库与课堂小测（含参考答案）</h1>'
             '<p>每章三部分：一、教材章末思考题及参考要点（已按现行标准法规更新）；二、随堂一问（各小节）；三、课末小测。选择题答案与解析附在题后。</p>']
    for L in LS:
        parts.append(f'<h2>{E(L["chapter"])} {E(L["title"])}</h2><h3>一、教材思考题</h3>')
        for i, x in enumerate(L.get('exercises', []), 1):
            ans = x['answer'] if isinstance(x['answer'], list) else [x['answer']]
            parts.append(f'<p><b>{i}. {E(x["q"])}</b>（{E(x.get("kind", "简答"))}）</p><p>参考要点：</p><ol>' + ''.join(f'<li>{E(a)}</li>' for a in ans) + '</ol>')
        for title, qs in (('二、随堂一问', [s['check'] for s in L['sections'] if s.get('check')]), ('三、课末小测', L.get('quiz', []))):
            parts.append(f'<h3>{title}</h3>')
            for i, q in enumerate(qs, 1):
                opts = '　'.join(f'{LETTER[k]}. {E(o)}' for k, o in enumerate(q['options']))
                parts.append(f'<p>{i}. {E(q["q"])}<br>{opts}<br><i>答案：{LETTER[q["answer"]]}。{E(q["why"])}</i></p>')
    to_docx('习题库与课堂小测（含参考答案）', ''.join(parts))


if __name__ == '__main__':
    LS = lessons()
    updates_doc(LS); bank_doc(LS)
