"""章号 ↔ 源文件。"""
import re, pathlib
P = pathlib.Path(__file__).resolve().parents[2]
CN = '一二三四五六七八九十'
def cn2n(s):
    if s == '十': return 10
    if s.startswith('十'): return 10 + CN.index(s[1]) + 1
    return CN.index(s) + 1
def num(name):
    m = re.search(r'第([一二三四五六七八九十]+)章', name); return cn2n(m.group(1))
def find(dirname, ext):
    return {num(f.name): f for f in (P / dirname).glob('*' + ext)}
