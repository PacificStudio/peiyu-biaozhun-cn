import json
def S(zh, en, ask=False):
    d = {"zh": zh, "en": en}
    if ask: d["ask"] = True
    return d
def beat(slide, *says):
    return {"slide": slide, "say": list(says)}
def scene(name, *beats):
    return {"name": name, "beats": list(beats)}
LIM = {"title": 18, "head": 14}
def lint(L):
    errs = []
    def chk(v, n, where):
        s = v.replace("**", "")
        if len(s) > n: errs.append(f"{where}: {len(s)}>{n}: {s}")
    nsay = 0; nask = 0
    for sc in L["scenes"]:
        if not (1 <= len(sc["beats"]) <= 4): errs.append(f"{sc['name']} beats {len(sc['beats'])}")
        for b in sc["beats"]:
            sl = b["slide"]; t = sl["type"]; w = f"{sc['name']}[{t}]"
            if not (2 <= len(b["say"]) <= 6): errs.append(f"{w} says {len(b['say'])}")
            for x in b["say"]:
                nsay += 1; nask += bool(x.get("ask"))
                if not (14 <= len(x["zh"]) <= 80): errs.append(f"{w} zh len {len(x['zh'])}: {x['zh'][:20]}")
                if any(c in x["zh"] for c in "（）()*#"): errs.append(f"{w} bracket: {x['zh'][:30]}")
            chk(sl.get("title", ""), 18, w)
            if t == "point":
                chk(sl["head"], 14, w); assert len(sl["lines"]) <= 3, w
                for l in sl["lines"]: chk(l, 22, w)
            if t == "list":
                assert 3 <= len(sl["items"]) <= 6, w
                for l in sl["items"]: chk(l, 34, w)
            if t == "summary":
                assert 3 <= len(sl["items"]) <= 6, w
                for l in sl["items"]: chk(l, 30, w)
            if t == "grid":
                assert 2 <= len(sl["cards"]) <= 4, w
                for c in sl["cards"]: chk(c["head"], 10, w); chk(c["text"], 40, w)
            if t == "timeline":
                assert 3 <= len(sl["items"]) <= 6, w
                for c in sl["items"]: chk(c["text"], 24, w)
            if t == "quote": chk(sl["text"], 110, w)
            if t == "ask": chk(sl["q"], 50, w)
            if t == "flow":
                assert 3 <= len(sl["steps"]) <= 6, w
                for c in sl["steps"]: chk(c["label"], 8, w); chk(c["text"], 20, w)
            if t == "table":
                assert len(sl["rows"]) <= 6 and len(sl["head"]) <= 4, w
                for r in sl["rows"]:
                    for c in r: chk(c, 18, w)
    print(f"sentences={nsay} asks={nask} scenes={len(L['scenes'])}")
    for e in errs: print("LINT", e)
def dump(L, path):
    lint(L)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(L, f, ensure_ascii=False, indent=1)
