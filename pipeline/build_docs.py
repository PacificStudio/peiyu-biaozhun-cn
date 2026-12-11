"""给教授的两份 Word 文档（从 content/LNN.json 汇总）：
  1. 第四版修订参考：标准与法规更新清单.docx（横向，逐章表格，来源可点击）
  2. 习题库与课堂小测（含参考答案）.docx
用法：python build_docs.py  → build/docs/
"""
import json, time
from pathlib import Path
from docx import Document
from docx.enum.section import WD_ORIENT
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'build/docs'
LETTER = 'ABCDEFGH'
plain = lambda s: str(s or '').replace('**', '')


def lessons():
    return [json.loads(p.read_text()) for p in sorted((ROOT / 'content').glob('L[0-9][0-9].json'))]


def new_doc(landscape=False):
    d = Document()
    st = d.styles['Normal']; st.font.name = 'Noto Sans CJK SC'; st.font.size = Pt(10.5)
    st.element.rPr.rFonts.set(qn('w:eastAsia'), 'Noto Sans CJK SC')
    sec = d.sections[0]
    if landscape:
        sec.orientation = WD_ORIENT.LANDSCAPE
        sec.page_width, sec.page_height = Cm(29.7), Cm(21)
    for m in ('left_margin', 'right_margin', 'top_margin', 'bottom_margin'): setattr(sec, m, Cm(1.6))
    return d


def hyperlink(par, url, text):
    rid = par.part.relate_to(url, RT.HYPERLINK, is_external=True)
    hl = OxmlElement('w:hyperlink'); hl.set(qn('r:id'), rid)
    r = OxmlElement('w:r'); rpr = OxmlElement('w:rPr')
    c = OxmlElement('w:color'); c.set(qn('w:val'), '1F5FAF'); rpr.append(c)
    u = OxmlElement('w:u'); u.set(qn('w:val'), 'single'); rpr.append(u)
    r.append(rpr); t = OxmlElement('w:t'); t.text = text; r.append(t); hl.append(r)
    par._p.append(hl)


def updates_doc(LS):
    d = new_doc(landscape=True)
    n = sum(len(s.get('laws', [])) for L in LS for s in L['sections'])
    nv = sum(l.get('verified') is not False for L in LS for s in L['sections'] for l in s.get('laws', []))
    d.add_heading('《食品标准与法规》第四版修订参考：标准与法规更新清单', 0)
    d.add_paragraph(f'依据教材第三版逐章核对，截至 {time.strftime("%Y-%m-%d")}。共 {n} 条，其中已找到来源核实 {nv} 条；'
                    f'标“待核实”的 {n - nv} 条尚未找到可靠来源，请以官方发布为准。'
                    '状态：修订＝同一法规/标准内容修改；替代＝新版本或新编号取代旧版；废止＝已失效；新发布＝教材未收、建议补充；更名＝机构或文件名称变化。')
    widths = [Cm(5.6), Cm(6.0), Cm(1.4), Cm(3.6), Cm(8.0), Cm(1.4)]
    for L in LS:
        laws = [l for s in L['sections'] for l in s.get('laws', [])]
        if not laws: continue
        d.add_heading(f'{L["chapter"]} {L["title"]}（{len(laws)} 条）', 1)
        t = d.add_table(rows=1, cols=6); t.style = 'Table Grid'; t.autofit = False
        for i, h in enumerate(['教材第三版', '现行规定', '状态', '日期', '说明', '来源']):
            t.rows[0].cells[i].text = h
            t.rows[0].cells[i].paragraphs[0].runs[0].bold = True
        for l in laws:
            cells = t.add_row().cells
            cells[0].text = plain(l.get('old')); cells[1].text = plain(l['now'])
            cells[2].text = l['status']; cells[3].text = plain(l['date']); cells[4].text = plain(l.get('note'))
            if l.get('verified') is False:
                r = cells[2].add_paragraph().add_run('待核实'); r.bold = True; r.font.color.rgb = RGBColor(0xB2, 0x34, 0x2E)
            src = l.get('src') or ''
            if src.startswith('http'): hyperlink(cells[5].paragraphs[0], src, '来源')
            else: cells[5].text = plain(src)
        for row in t.rows:
            for c, w in zip(row.cells, widths):
                c.width = w
                for p in c.paragraphs:
                    for r in p.runs: r.font.size = Pt(9)
    OUT.mkdir(parents=True, exist_ok=True)
    f = OUT / '第四版修订参考：标准与法规更新清单.docx'; d.save(f); print(f)


def bank_doc(LS):
    d = new_doc()
    d.add_heading('《食品标准与法规》习题库与课堂小测（含参考答案）', 0)
    d.add_paragraph('每章三部分：一、教材章末思考题及参考要点（已按现行标准法规更新）；二、随堂一问（各小节）；三、课末小测。选择题答案与解析附在题后。')
    for L in LS:
        d.add_heading(f'{L["chapter"]} {L["title"]}', 1)
        d.add_heading('一、教材思考题', 2)
        for i, x in enumerate(L.get('exercises', []), 1):
            p = d.add_paragraph(); p.add_run(f'{i}. {plain(x["q"])}').bold = True; p.add_run(f'（{x.get("kind", "简答")}）')
            for a in (x['answer'] if isinstance(x['answer'], list) else [x['answer']]):
                d.add_paragraph(plain(a), style='List Bullet')
        for title, qs in (('二、随堂一问', [s['check'] for s in L['sections'] if s.get('check')]), ('三、课末小测', L.get('quiz', []))):
            d.add_heading(title, 2)
            for i, q in enumerate(qs, 1):
                d.add_paragraph(f'{i}. {plain(q["q"])}')
                d.add_paragraph('　'.join(f'{LETTER[k]}. {plain(o)}' for k, o in enumerate(q['options'])))
                r = d.add_paragraph().add_run(f'答案：{LETTER[q["answer"]]}。{plain(q["why"])}'); r.italic = True; r.font.size = Pt(9.5)
    f = OUT / '习题库与课堂小测（含参考答案）.docx'; d.save(f); print(f)


if __name__ == '__main__':
    LS = lessons()
    updates_doc(LS); bank_doc(LS)
