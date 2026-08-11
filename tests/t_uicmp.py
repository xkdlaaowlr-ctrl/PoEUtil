# -*- coding: utf-8 -*-
"""🔴 **화면에 실제로 찍히는 값**을 craftofexile 계산기 화면과 견준다.

`cmp_coe.py` 는 DB 를 견주고, 이 검사는 **표에 그려진 글자**를 견준다.
사람이 보는 것이 맞는지는 여기서만 확인된다.

기준 값은 2026-08-06 에 저쪽 화면에서 **눈으로 읽어 적은 것**이다.
BI장에서 우리 화면을 저쪽과 같은 모양(구획 ▸ 계열 ▸ 티어)으로 바꿨으므로
이제 **줄 하나하나가 그대로 맞아떨어져야** 한다.

    갑옷 (STR)  https://www.craftofexile.com/?game=poe1&b=45 …
    갑옷 (DEX)  https://www.craftofexile.com/?game=poe1&b=46 …   (사용자가 준 그 화면)

⚠ 임시 폴더 사본에서 돈다.
"""
import io
import os
import shutil
import sys
import tempfile

# 🔴 소스 폴더는 **이 파일 자리에서 찾는다** (ES장) — 경로를 박아 두면
#    저장소를 받은 사람 컴퓨터에서 통째로 안 돈다
SRC = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp(prefix="poe_uic_")
for f in os.listdir(SRC):
    if f.endswith((".py", ".json", ".db")):
        shutil.copy2(os.path.join(SRC, f), tmp)
os.chdir(tmp)
sys.path.insert(0, tmp)
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

import poe_convert_gui_v02 as G                                       # noqa: E402

fail = []


def chk(name, ok, note=""):
    print("  %-56s %s %s" % (name, "OK" if ok else "★실패★", note))
    if not ok:
        fail.append(name)


# ── 저쪽 화면에서 읽어 적은 값 ────────────────────────────────────────
# 갑옷 (STR) · 아이템 레벨 100 · 접두
STR_PRE = [  # (효과에 들어 있는 말, 티어, 요구, 가중치, 접두%, 전체%)
    ("생명력 최대치",              13, 86, 13000, 28.571, 12.536),
    ("방어도 +",                  11, 77, 11000, 24.175, 10.607),
    ("방어도 (",                   8, 86,  8000, 17.582,  7.714),
    ("기절 및 막기 회복",            6, 78,  6000, 13.186,  5.785),
    ("근접 공격자에게",              4, 35,  4000,  8.791,  3.857),
]
# 갑옷 (DEX) — 사용자가 보내 준 화면. 회피로 바뀔 뿐 숫자는 같다
DEX_PRE = [
    ("생명력 최대치",              13, 86, 13000, 28.571, 12.536),
    ("회피 +(",                   11, 77, 11000, 24.175, 10.607),
    ("회피 (",                     8, 86,  8000, 17.582,  7.714),
    ("기절 및 막기 회복",            6, 78,  6000, 13.186,  5.785),
    ("근접 공격자에게",              4, 35,  4000,  8.791,  3.857),
]
# 구획별 합계 (접두) — 저쪽 화면의 각 구획 Total 줄
DEX_TOT = [("기본", 46, 45500, 100.000, 43.876),
           ("쉐이퍼", 8, 3000, 6.593, 2.892),
           ("엘더", 6, 2200, 4.835, 2.121),
           ("십자군", 7, 2625, 5.769, 2.531),
           ("사냥꾼", 6, 2500, 5.494, 2.410),
           ("전쟁군주", 4, 1750, 3.846, 1.687),
           ("대속자", 5, 2250, 4.945, 2.169)]
SUF_TOT = ("기본", 63, 58200, 100.000, 56.123)      # 갑옷 (STR) 접미

app = G.App()
app.update_idletasks()
app.pick_tab("제작")
app.update()
app.cr_gen.set(G.AFFIX)
app.craft_mode()


def pick(cls_ko, attr, base_ko):
    app.cr_cls.set(cls_ko)
    app.craft_fill_attrs()
    app.cr_attr.set(attr)
    app.craft_fill_bases()
    idx = [i for i, b in enumerate(app.cr_bases) if b["ko"] == base_ko]
    if not idx:
        return False
    app.cr_base_cb.current(idx[0])
    app.cr_ilvl.set("100")
    app.cr_inf.set(G.INF_NONE)
    app.cr_inf2.set(G.INF_NONE)
    app.craft_refresh()
    app.update()
    return True


def group_of(tv, ko):
    for g in tv.get_children(""):
        if tv.item(g, "text").replace("◆ ", "") == ko:
            return g
    return None


def fams(tv, ko):
    """구획 안의 계열 줄 → [(효과, 값들)] (「합계」는 뺀다)."""
    g = group_of(tv, ko)
    if g is None:
        return []
    return [(tv.item(c, "text"), tv.item(c, "values"))
            for c in tv.get_children(g) if tv.item(c, "text") != "합계"]


def total_of(tv, ko):
    g = group_of(tv, ko)
    if g is None:
        return None
    for c in tv.get_children(g):
        if tv.item(c, "text") == "합계":
            return tv.item(c, "values")
    return None


def num(x):
    return float(str(x).replace(",", "").rstrip("%") or 0)


def check_rows(tv, ko, want, tag):
    got = fams(tv, ko)
    for needle, n_t, ilvl, w, pa, pw in want:
        row = next((v for t, v in got if needle in t), None)
        if row is None:
            chk("  %s %-16s" % (tag, needle), False, "화면에 없다")
            continue
        ok = (int(row[0]) == n_t and int(row[1]) == ilvl and num(row[2]) == w
              and abs(num(row[3]) - pa) < 0.002 and abs(num(row[4]) - pw) < 0.002)
        chk("  %s %-16s %2d티어 lv%-2d %6d %7.3f%% %7.3f%%"
            % (tag, needle, n_t, ilvl, w, pa, pw), ok,
            "" if ok else "우리 %s" % (tuple(row[:5]),))


# ══ 갑옷 (STR) ═══════════════════════════════════════════════════════
print("── 갑옷 (STR) · 저쪽 b=45 ──")
chk("우주의 판금 갑옷을 고를 수 있다", pick("갑옷", "힘", "우주의 판금 갑옷"))
check_rows(app.craft, "기본", STR_PRE, "접두")
t = total_of(app.craft, "기본")
chk("기본 구획 접두 합계 46티어 · 45,500 · 100% · 43.876%",
    t and int(t[0]) == 46 and num(t[2]) == 45500 and abs(num(t[4]) - 43.876) < 0.002, t)
t2 = total_of(app.craft2, "기본")
chk("기본 구획 접미 합계 63티어 · 58,200 · 56.123%",
    t2 and int(t2[0]) == SUF_TOT[1] and num(t2[2]) == SUF_TOT[2]
    and abs(num(t2[4]) - SUF_TOT[4]) < 0.002, t2)

# ══ 갑옷 (DEX) — 사용자가 보내 준 화면 ═══════════════════════════════
print("── 갑옷 (DEX) · 저쪽 b=46 (보내 준 그 화면) ──")
chk("연합의 의복을 고를 수 있다", pick("갑옷", "민첩", "연합의 의복"))
check_rows(app.craft, "기본", DEX_PRE, "접두")
print("  ── 구획 합계 ──")
for ko, n_t, w, pa, pw in DEX_TOT:
    t = total_of(app.craft, ko)
    ok = (t and int(t[0]) == n_t and num(t[2]) == w
          and abs(num(t[3]) - pa) < 0.002 and abs(num(t[4]) - pw) < 0.002)
    chk("  %-5s %2d티어 %6d %8.3f%% %7.3f%%" % (ko, n_t, w, pa, pw), ok,
        "" if ok else "우리 %s" % (t,))

# ══ 저쪽 화면의 낱줄 몇 개 (쉐이퍼·엘더) ═════════════════════════════
print("── 영향력 구획의 낱줄 ──")
check_rows(app.craft, "쉐이퍼",
           [("최대 마나", 2, 75, 800, 1.758, 0.771),
            ("냉기 피해로 받음", 2, 83, 800, 1.758, 0.771),
            ("번개 피해로 받음", 2, 82, 800, 1.758, 0.771),
            ("장착된 스킬 젬 레벨", 1, 80, 400, 0.879, 0.385),
            ("반사 원소 피해", 1, 68, 200, 0.439, 0.192)], "쉐이퍼")
check_rows(app.craft, "엘더",
           [("최대 생명력", 2, 85, 800, 1.758, 0.771),
            ("화염 피해로 받음", 2, 84, 800, 1.758, 0.771),
            ("장착된 보조 젬 레벨", 1, 80, 400, 0.879, 0.385),
            ("반사 물리 피해", 1, 68, 200, 0.439, 0.192)], "엘더")

# ══ 구조 자체 ════════════════════════════════════════════════════════
print("── 구조 ──")
names = [app.craft.item(g, "text") for g in app.craft.get_children("")]
chk("구획 차례가 저쪽과 같다",
    names[:8] == ["모든 모드 (기본 구획)", "기본", "쉐이퍼", "엘더", "십자군",
                  "사냥꾼", "전쟁군주", "대속자"], names)
chk("  장막·작업대·탐광·에센스도 있다",
    all(x in names for x in ("장막", "작업대", "탐광", "에센스")), names[8:])
chk("  작업대·탐광·에센스는 가중치를 안 적는다 (저쪽도 빈칸이다)",
    all(app.craft.item(g, "values")[2] == ""
        for g in app.craft.get_children("")
        if app.craft.item(g, "text") in ("작업대", "탐광", "에센스")))
# 무리 번호 — 같은 번호는 같이 못 붙는다
allrows = [v for ko in ("기본", "쉐이퍼", "엘더", "십자군", "사냥꾼")
           for _t, v in fams(app.craft, ko)]
nos = [str(v[5]) for v in allrows if str(v[5])]
chk("무리 번호가 붙는다", len(nos) > 5, nos[:10])
chk("  같은 번호가 여러 구획에 걸린다 (같이 못 붙는 무리)",
    len(nos) > len(set(nos)), sorted(nos))

app.destroy()
print()
print("실패 %d개 %s" % (len(fail), fail or ""))
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if fail else 0)
