# -*- coding: utf-8 -*-
"""카드 탭 — 자료 · 목록 · 거꾸로 찾기 · 정보 창.

🔴 **이 파일이 지키는 것 셋**

    ① 자료의 출처   보상·드랍처는 위키고 이름·플레이버는 클라이언트다. 뒤섞이면 안 된다
    ② 거꾸로 찾기   유니크 이름으로 검색하면 그것을 주는 카드가 나와야 한다 (사용자 결정)
    ③ 창 크기      카드 탭이 메인창을 안 끈다 (AP장 · 못은 유니크 967 아래)

⚠ 실 데이터를 안 건드리려고 **임시 폴더 사본**에서 돈다 (tests/README 의 그 규칙).
"""
import io
import os
import re
import shutil
import sys
import tempfile
import tkinter as tk

# 🔴 소스 폴더는 **이 파일 자리에서 찾는다** (ES장) — 경로를 박아 두면
#    저장소를 받은 사람 컴퓨터에서 통째로 안 돈다
SRC = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp(prefix="poe_card_")
for f in os.listdir(SRC):
    if f.endswith((".py", ".json", ".db")):
        shutil.copy2(os.path.join(SRC, f), tmp)
os.chdir(tmp)
sys.path.insert(0, tmp)
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

import poe_convert_gui_v02 as G                                       # noqa: E402
import poe_db as PDB                                                  # noqa: E402

n_fail = 0


def chk(name, cond, got=""):
    global n_fail
    if not cond:
        n_fail += 1
    print("  %-52s %s %s" % (name, "OK" if cond else "**실패**", got))


con = PDB.connect()
rows = PDB.cards(con)
allrows = PDB.cards(con, show_hidden=True)

print("── 자료 (build_cards.py) ──")
chk("card 표가 470장이다", len(allrows) == 470, len(allrows))
# 🔴 지워진 21장은 목록에서 빠진다 (유니크와 같은 처리). 449 는 mark_gone 판정과 같은 값이다
chk("  게임에 남은 449장만 보인다", len(rows) == 449, len(rows))
chk("  「Disabled」가 목록에 안 뜬다",
    not [r["ko"] for r in rows if r["reward_en"] == "Disabled"],
    [r["ko"] for r in rows if r["reward_en"] == "Disabled"][:3])
# ⚠ 「Disabled」로 거르면 일곱을 놓친다 — `removed` 로 걸러야 한다
chk("  옛 보상이 적힌 지워진 카드도 빠진다",
    not any(r["ko"] == "세 여신의 탄생" for r in rows))
by_en = dict((r["en"], r) for r in allrows)
chk("  이름이 한 장도 안 겹친다",
    len(set(r["ko"] for r in allrows)) == len(allrows),
    "%d갈래" % len(set(r["ko"] for r in allrows)))
chk("  세트 장수가 빈 줄이 없다",
    all(r["stack"] for r in allrows),
    [r["ko"] for r in allrows if not r["stack"]][:3])
chk("  쌓인 덱은 카드가 아니라 빠져 있다", "Stacked Deck" not in by_en)

# 🔴 인게임과 맞대 보는 값들. 바뀌면 자료가 어긋난 것이다
for en, ko, stack in (("The Doctor", "의사", 8), ("The Nurse", "간호사", 8),
                      ("House of Mirrors", "거울의 집", 9),
                      ("Rain of Chaos", "카오스의 비", 8)):
    r = by_en.get(en)
    chk("  %s = %s · %d장" % (en, ko, stack),
        r is not None and r["ko"] == ko and r["stack"] == stack,
        r and "%s %s장" % (r["ko"], r["stack"]))

print()
print("── 한글로 나오나 (이름·플레이버·드랍처는 클라이언트다) ──")
chk("의사의 보상이 「헤드헌터」다", by_en["The Doctor"]["reward_ko"] == "헤드헌터",
    by_en["The Doctor"]["reward_ko"])
chk("  영문 원본도 그대로 들고 있다",
    by_en["The Doctor"]["reward_en"] == "Headhunter",
    by_en["The Doctor"]["reward_en"])
chk("드랍처가 한글이다 (묘실)", by_en["The Doctor"]["drop_areas"] == "묘실",
    by_en["The Doctor"]["drop_areas"])

print()
print("── 🔴 드랍처 세 갈래 (EH장 · 사용자 지적 「드랍처가 비어 있다」) ──")
# ① 지역  ② 몬스터(메타 경로로 잇는다)  ③ 산문(손으로 옮긴 글)
_n_area = sum(1 for r in rows if r["drop_areas"])
_n_mons = sum(1 for r in rows if r["drop_mons"])
_n_dko = sum(1 for r in rows if r["drop_ko"])
_n_any = sum(1 for r in rows if r["drop_areas"] or r["drop_mons"] or r["drop_ko"])
chk("지역이 있는 카드 363", _n_area == 363, _n_area)
chk("몬스터가 있는 카드 70", _n_mons == 70, _n_mons)
chk("한글 산문이 있는 카드 55", _n_dko == 55, _n_dko)
chk("🔴 449장 중 441장에 드랍처가 있다", _n_any == 441, _n_any)
# 🔴 **사용자가 짚은 그 카드다** — 지역도 없고 몬스터 이름만 있으며 산문이 본체다
_tri = by_en["Triskaidekaphobia"]
chk("13 공포증에 드랍처가 있다", _tri["drop_ko"] == "우버 앗지리에게서 드랍",
    _tri["drop_ko"])
chk("  몬스터 이름도 클라이언트에서 왔다", _tri["drop_mons"] == "바알의 여왕 앗지리",
    _tri["drop_mons"])
# ⚠ 예전에는 `Drops from [[Uber Atziri]].` 이 그대로 찍혔다 — 마크업이 남으면 안 된다
_bad_mk = [r["ko"] for r in rows
           if r["drop_text"] and re.search(r"\[\[|<span|&lt;|&amp;|&#0", r["drop_text"])]
chk("🔴 위키 마크업이 한 줄도 안 남았다", not _bad_mk, _bad_mk[:3])
# 몬스터 이름은 눌러서 담는다 (건축가 25명이 기억선까지 50줄로 온다)
_ak = by_en["Akil's Prophecy"]["drop_mons"].split(" · ")
chk("  같은 몬스터를 두 번 안 적는다", len(_ak) == len(set(_ak)), len(_ak))
# 한글 산문에 영문이 남은 것은 **셋뿐**이고 다 클라이언트에 그 이름이 없는 것들이다
_left = sorted(set(w.strip() for r in rows if r["drop_ko"]
                   for w in re.findall(r"[A-Za-z][A-Za-z' ]{2,}", r["drop_ko"])))
chk("영문이 남은 낱말이 셋뿐이다 (클라이언트에 이름이 없다)",
    _left == ["Enriched", "Grasping Coffer", "Light Jewellery"], _left)
n_flav = sum(1 for r in allrows if r["flavour_ko"])
chk("한글 플레이버가 468장에 있다", n_flav == 468, n_flav)
# ⚠ 없는 둘은 **클라이언트가 안 들고 있는 것**이다. 결함이 아니라 사실이라 못을 박아 둔다
chk("  없는 둘은 겸손·자만심뿐이다",
    sorted(r["ko"] for r in allrows if not r["flavour_ko"]) == ["겸손", "자만심"],
    sorted(r["ko"] for r in allrows if not r["flavour_ko"]))
# 젬 보상도 한글이어야 한다 (링크가 아니라 맨 글로 오는 자리 · build_cards 의 그 처리)
chk("젬 보상도 한글이다 (싸늘한 바람)",
    "바알 한파" in by_en["A Chilling Wind"]["reward_ko"],
    by_en["A Chilling Wind"]["reward_ko"].replace("\n", " / "))
chk("  「Corrupted」가 「타락」으로 나온다",
    "타락" in by_en["A Chilling Wind"]["reward_ko"],
    by_en["A Chilling Wind"]["reward_ko"].replace("\n", " / "))

print()
print("── 🔴 보상 줄을 통째로 짓는다 (200줄 옮기기 · 사용자 지시) ──")
# 🔴 **앞 낱말만 바꾸면 안 된다** — 이것이 그때 화면에서 잡은 그 줄이다
chk("Merciless Tornado Wand = 무자비한 회오리 마법봉",
    by_en["The Brawny Battle Mage"]["reward_ko"].startswith("무자비한 회오리 마법봉"),
    by_en["The Brawny Battle Mage"]["reward_ko"].replace("\n", " / "))
chk("  기본형 이름이 통째로 옮겨진다 (앞 낱말만 바뀌지 않는다)",
    "회오리 Wand" not in by_en["The Brawny Battle Mage"]["reward_ko"])
chk("Glyphic Prophecy Wand = 상형 문자의 예언 마법봉",
    by_en["The Archmage's Right Hand"]["reward_ko"].startswith("상형 문자의 예언 마법봉"),
    by_en["The Archmage's Right Hand"]["reward_ko"].replace("\n", " / "))
# 접미는 한국어판 아이템 이름 짓는 법대로 「- 치타」 꼴로 뒤에 붙는다
chk("접미가 「- 」 꼴로 뒤에 붙는다 (무기 - 제작)",
    by_en["The Web"]["reward_ko"] == "무기 - 제작", by_en["The Web"]["reward_ko"])
chk("Surgeon's Flask = 의사의 플라스크",
    by_en["The Surgeon"]["reward_ko"] == "의사의 플라스크",
    by_en["The Surgeon"]["reward_ko"])


def _has(en, frag):
    return frag in (by_en[en]["reward_ko"] or "")


chk("Six-Link = 6연결 (클라이언트가 쓰는 말)",
    any("6연결" in (r["reward_ko"] or "") for r in allrows),
    [r["reward_ko"].replace("\n", " / ") for r in allrows
     if "6연결" in (r["reward_ko"] or "")][:2])
chk("Three-Implicit = 고정 속성 3개", _has("Winter's Embrace", "고정 속성 3개"),
    by_en["Winter's Embrace"]["reward_ko"].replace("\n", " / "))
chk("Double-Influenced = 영향을 둘 받는", _has("Costly Curio", "영향을 둘 받는"),
    by_en["Costly Curio"]["reward_ko"].replace("\n", " / "))
chk("Synthesised = 결합된", _has("Winter's Embrace", "결합된"))

# 🔴🔴 **못 — 보이는 카드에 영문이 한 글자도 없어야 한다** (EI장 · 사용자 지시).
#     200줄 → 34줄 → **0줄**로 온 자리다. 늘어난다는 것은 옮기던 규칙이 깨졌다는 뜻이다.
#     ⚠ **색칠 자료까지 같이 센다.** 맨 글만 세던 때에는 창에 뜨는 글에 영문이
#       81장이나 남아 있는데도 검사가 통과하고 있었다 (34줄로 보였다).
import json                                                           # noqa: E402


def _both(r):
    return (r["reward_ko"] or "") + " " + " ".join(
        t or "" for t, _c in json.loads(r["reward_rich"] or "[]"))


left = [(r["ko"], _both(r)) for r in rows if re.search(r"[A-Za-z]", _both(r))]
chk("🔴 보이는 449장의 보상에 영문이 0줄이다", not left,
    ["%s: %s" % (k, v.replace("\n", " ")) for k, v in left][:3])
# ⚠ 지워진 카드의 「Disabled」는 위키가 그렇게 적어 둔 것이다 (목록에 안 뜬다)
_gone_en = [r["ko"] for r in allrows if r["removed"] and "Disabled" in (r["reward_ko"] or "")]
chk("  지워진 카드의 「Disabled」는 그대로 둔다", len(_gone_en) == 14, len(_gone_en))
# 🔴 통짜로 옮긴 자리 — 낱말 하나씩 바꾸면 여기가 반쪽으로 남는다
for _en, _want in (("The Eldritch Decay", "우버 엘더 조각"),
                   ("The Inoculated", "고위 천사의 방어구"),
                   ("Gemcutter's Mercy", "강화 보조, 향상 보조 또는 계몽 보조"),
                   ("Lachrymal Necrosis", "타락한 피가 플레이어에게 유발될 수 없음"),
                   ("The Enforcer", "가시 장갑 - 점령자 (마무리 타격)"),
                   ("Keeper's Corruption", "섬뜩한 뼈 투구 (효과 집중)"),
                   ("Time-Lost Relic", "리그 전용 아이템"),
                   ("The Stormcaller", "아그네로드 지팡이"),
                   ("Deadly Joy", "격류의 교화")):
    chk("  %s = %s" % (_en, _want), _want in (by_en[_en]["reward_ko"] or ""),
        (by_en[_en]["reward_ko"] or "").replace("\n", " / "))
# 🔴 개수는 **딴 조각으로 온다** — 색칠 자료에서 「13x」가 뒤로 옮겨 붙어야 한다
_sea = json.loads(by_en["A Sea of Blue"]["reward_rich"])
chk("  색칠 자료의 개수가 뒤로 붙는다 (변화의 오브 13개)",
    _sea == [["변화의 오브 13개", "-currency"]], _sea)
# ⚠ 쉼표가 든 개수도 잡아야 한다 (「1,500x」)
chk("  쉼표가 든 개수도 옮긴다 (1,500개)",
    "1,500개" in (by_en["Avian Pursuit"]["reward_ko"] or ""),
    by_en["Avian Pursuit"]["reward_ko"])
# 🔴 창에 뜨는 라벨도 한글이라야 한다 — 예전에는 「지도 Tier:」·「Delirium:」이 남았다
_tri = " ".join(t for t, _c in json.loads(by_en["Triskaidekaphobia"]["reward_rich"]))
chk("  라벨도 한글이다 (지도 등급 · 환영)",
    "지도 등급" in _tri and "환영" in _tri and "Tier" not in _tri, _tri)

print()
print("── 색칠 자료 (reward_rich) ──")
import json                                                           # noqa: E402
rich = json.loads(by_en["The Doctor"]["reward_rich"])
chk("의사의 보상이 유니크 색이다", rich == [["헤드헌터", "-unique"]], rich)
bad = []
for r in allrows:
    try:
        v = json.loads(r["reward_rich"] or "[]")
        if not all(isinstance(x, list) and len(x) == 2 for x in v):
            bad.append(r["ko"])
    except ValueError:
        bad.append(r["ko"])
chk("470장 모두 색칠 자료가 읽힌다", not bad, bad[:3])
# 🔴 화면이 모르는 색이 있으면 안 된다 — 있으면 그 글자가 기본색으로 찍혀 조용히 어긋난다
klasses = set()
for r in allrows:
    for _t, k in json.loads(r["reward_rich"] or "[]"):
        if k:
            klasses.add(k)
chk("화면이 색을 다 안다", not (klasses - set(G.App.CARD_TC)),
    sorted(klasses - set(G.App.CARD_TC)))

print()
print("── 거꾸로 찾기 (사용자 결정) ──")
got = sorted(r["ko"] for r in PDB.cards_for_item(con, "헤드헌터"))
chk("헤드헌터를 주는 카드가 셋이다", got == ["마귀", "악마", "의사"], got)
chk("  없는 이름이면 빈 목록이다", PDB.cards_for_item(con, "있을 리 없는 이름") == [])
# ⚠ 부분 일치로 찾으면 「의사」가 딴 데 걸린다 — 줄 단위로 정확히 맞는지 본다
chk("  부분 일치로 새지 않는다",
    all("헤드헌터" in (r["reward_items_ko"] or "").split("\n")
        for r in PDB.cards_for_item(con, "헤드헌터")))
con.close()

print()
print("── 화면 ──")
app = G.App()
app.update_idletasks()
chk("메인창이 991px 그대로다", app.winfo_reqwidth() == 991, app.winfo_reqwidth())
# 🔴 **카드 탭이 제일 넓은 탭(유니크 967)을 안 넘어야** 메인창이 안 늘어난다
w = app.tab_card.winfo_reqwidth()
chk("카드 탭이 유니크 탭보다 좁다",
    w <= app.tab_uniq.winfo_reqwidth(), "카드 %d · 유니크 %d" % (w, app.tab_uniq.winfo_reqwidth()))
chk("  449장이 뜬다", len(app.card.get_children()) == 449,
    len(app.card.get_children()))
chk("  개수줄이 살아 있다", app.card_count.cget("text") == "449장",
    app.card_count.cget("text"))

app.card_q.set("헤드헌터")
app.card_refresh()
names = sorted(app.card.item(i, "values")[0] for i in app.card.get_children())
chk("검색창에 유니크 이름을 쳐도 카드가 걸린다", names == ["마귀", "악마", "의사"], names)
app.card_q.set("묘실")
app.card_refresh()
chk("  드랍 지역으로도 걸린다", len(app.card.get_children()) > 0,
    len(app.card.get_children()))
# 🔴 목록의 드랍처 칸 — 지역이 없으면 몬스터, 그것도 없으면 산문 (EH장)
app.card_q.set("13 공포증")
app.card_refresh()
_v = [app.card.item(i, "values") for i in app.card.get_children()]
chk("🔴 13 공포증의 드랍처 칸이 안 비어 있다",
    len(_v) == 1 and _v[0][3] == "바알의 여왕 앗지리", _v and _v[0][3])
app.card_q.set("우버 앗지리")
app.card_refresh()
chk("  한글 산문으로도 걸린다", len(app.card.get_children()) >= 2,
    [app.card.item(i, "values")[0] for i in app.card.get_children()])
_blank = sum(1 for r in app.card_rows if not r.get("drop_show"))
chk("  드랍처 칸이 비는 카드가 여덟뿐이다", _blank == 8, _blank)
app.card_q.set("")
app.card_refresh()
chk("  비우면 다시 449장", len(app.card.get_children()) == 449,
    len(app.card.get_children()))

# 장수 거르개
app.card_stack.set("8장 (%d)" % sum(1 for r in rows if r["stack"] == 8))
app.card_refresh()
n8 = len(app.card.get_children())
chk("장수 거르개가 듣는다", n8 == sum(1 for r in rows if r["stack"] == 8), n8)
app.card_stack.set(G.ALL)
app.card_refresh()

print()
print("── 정보 창 ──")
app.card_q.set("의사")
app.card_refresh()
# ⚠ **맨 윗줄이 의사가 아니다.** 「의사」로 찾으면 간호사도 걸린다 —
#   간호사의 보상이 의사이기 때문이다 (거꾸로 찾기가 제대로 도는 증거이기도 하다).
#   그래서 이름이 맞는 줄을 짚어서 연다
chk("「의사」로 찾으면 간호사도 같이 걸린다 (보상이 의사다)",
    len(app.card.get_children()) >= 2,
    [app.card.item(i, "values")[0] for i in app.card.get_children()])

# 🔴 **한 줄만 남게 걸러 놓고 연다.** 정보 창은 `identify_row(event.y)` 로 줄을 찾는데,
#    검사에서 y 를 손으로 만들면 그려진 자리와 어긋나 **엉뚱한 줄이 열린다**
#    (간호사·외과의사가 차례로 열려 검사가 헛돌았다). 줄이 하나면 그럴 일이 없다.
#    ⚠ 영문명(`The Doctor`)으로는 안 된다 — 간호사의 **보상**이 의사라 같이 걸린다.
#      플레이버 문구의 낱말이 그 카드에만 있다
app.card_q.set("클로펙")
app.card_refresh()
app.update()
chk("플레이버 낱말로 찾으면 한 줄만 남는다", len(app.card.get_children()) == 1,
    [app.card.item(i, "values")[0] for i in app.card.get_children()])
b = app.card.bbox(app.card.get_children()[0])


class _E(object):
    y = 0


ev = _E()
ev.y = (b[1] + 2) if b else 2
app.card_info(ev)
app.update()
wins = [w for w in app.winfo_children()
        if isinstance(w, tk.Toplevel) and w.winfo_viewable()]
chk("더블클릭하면 창이 뜬다", len(wins) == 1, [w.title() for w in wins])
if wins:
    win = wins[0]
    texts = []

    def walk(w):
        for c in w.winfo_children():
            if isinstance(c, tk.Label):
                texts.append(c.cget("text"))
            walk(c)
    walk(win)
    joined = " / ".join(texts)
    chk("  이름이 있다", "의사" in texts, texts[:3])
    chk("  세트 장수를 적는다", "8장을 모으면" in joined)
    chk("  보상이 있다", "헤드헌터" in texts)
    chk("  🔴 보상의 출처를 밝힌다 (위키다)", "poewiki" in joined)
    chk("  드랍 지역이 있다", "묘실" in joined)
    chk("  🔴 드랍처의 출처도 밝힌다 (EH장)", "드랍처도 poewiki" in joined)
    chk("  플레이버 문구가 있다", any("클로펙" in t for t in texts))
    # ⚠ 화면 글에 문서 문법·이모지가 새면 Tk 가 그대로 찍는다 (DA·DN장에서 두 번 물렸다)
    bad = [t for t in texts if "**" in t or "🔴" in t or "⚠" in t]
    chk("  🔴 화면 글에 **굵게**·이모지가 안 섞였다", not bad, bad[:2])
    chk("  창이 메인창을 안 끈다 (딴 창이다)", app.winfo_reqwidth() == 991,
        app.winfo_reqwidth())
    win.destroy()
app.update()

# 🔴 **사용자가 짚은 그 창** — 예전에는 `Drops from [[Uber Atziri]].` 이 찍혔다
app.card_q.set("13 공포증")
app.card_refresh()
app.update()
b = app.card.bbox(app.card.get_children()[0])
ev.y = (b[1] + 2) if b else 2
app.card_info(ev)
app.update()
wins = [w for w in app.winfo_children()
        if isinstance(w, tk.Toplevel) and w.winfo_viewable()]
if wins:
    texts = []
    walk(wins[0])
    joined = " / ".join(texts)
    chk("13 공포증 창에 한글 드랍처가 있다", "우버 앗지리에게서 드랍" in texts, texts)
    chk("  몬스터 이름도 적는다", "바알의 여왕 앗지리" in texts)
    chk("  🔴 위키 마크업이 안 찍힌다", "[[" not in joined and "Drops from" not in joined)
    wins[0].destroy()
app.card_q.set("")
app.card_refresh()
app.update()

print()
print("── 유니크 창의 「이 아이템을 주는 카드」 (거꾸로 찾기의 나머지 반쪽) ──")
app.uniq_q.set("헤드헌터")
app.uniq_refresh()
b = app.uniq.bbox(app.uniq.get_children()[0])
ev.y = (b[1] + 2) if b else 2
app.uniq_info(ev)
app.update()
wins = [w for w in app.winfo_children()
        if isinstance(w, tk.Toplevel) and w.winfo_viewable()]
if wins:
    texts = []

    def walk2(w):
        for c in w.winfo_children():
            if isinstance(c, tk.Label):
                texts.append(c.cget("text"))
            walk2(c)
    walk2(wins[0])
    joined = " / ".join(texts)
    chk("유니크 창에 「이 아이템을 주는 카드」가 있다", "이 아이템을 주는 카드" in texts,
        [t for t in texts if "카드" in t][:2])
    chk("  카드 셋이 장수와 함께 적힌다",
        all(any(x in t for t in texts) for x in ("의사", "악마", "마귀")),
        [t for t in texts if "장" in t][:4])
    wins[0].destroy()

print()
print("실패 %d개" % n_fail)
sys.exit(1 if n_fail else 0)
