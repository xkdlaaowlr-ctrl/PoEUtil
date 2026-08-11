# -*- coding: utf-8 -*-
"""스킬젬 탭 — 자료 · 목록 · 레벨별 수치 · 정보 창.

🔴 **이 파일이 지키는 것 넷**

    ① 인게임 값     화염구 20레벨 = 요구 70 · 지능 155 · 마나 20 · 1883~2825 화염 피해
    ② 목록이 깨끗한가  같은 이름이 두 번 뜨면 안 된다.
                   배틀로열(`Royale`) · 개발용(`[DNT]`) · 옛것(`…Old`) ·
                   **이름만 원본과 같은 변종 칸**이 다 걸러졌나
    ③ 자료의 출처    요구 능력치만 위키고 나머지는 클라이언트다
    ④ 창 크기       젬 탭이 메인창을 안 끈다 (AP장)

⚠ 실 데이터를 안 건드리려고 **임시 폴더 사본**에서 돈다 (tests/README 의 그 규칙).
"""
import io
import os
import shutil
import sys
import tempfile
import tkinter as tk

# 🔴 소스 폴더는 **이 파일 자리에서 찾는다** (ES장) — 경로를 박아 두면
#    저장소를 받은 사람 컴퓨터에서 통째로 안 돈다
SRC = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp(prefix="poe_gem_")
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
rows = PDB.gems(con)
allrows = PDB.gems(con, show_hidden=True)

print("── 자료 (build_gems.py) ──")
chk("gem 표에 872개가 보인다", len(rows) == 872, len(rows))
chk("  감춘 것까지는 888개다", len(allrows) == 888, len(allrows))
chk("  변성 젬이 215개다", sum(1 for r in rows if r["is_transfigured"]) == 215,
    sum(1 for r in rows if r["is_transfigured"]))
chk("  보조 젬이 270개다", sum(1 for r in rows if r["is_support"]) == 270,
    sum(1 for r in rows if r["is_support"]))

# 🔴 **목록이 깨끗한가** — 여기가 이 파일의 알맹이다.
#    같은 이름이 둘 뜨면 어느 쪽을 눌러야 할지 알 수 없다 (실제로 셋씩 떴다)
import collections                                                    # noqa: E402
dup = [k for k, n in collections.Counter(r["ko"] for r in rows).items() if n > 1]
chk("이름이 겹치는 젬이 없다", not dup, dup[:5])
bad = [r["ko"] for r in rows if "Royale" in (r["meta"] or "")]
chk("  배틀로열 전용이 안 섞였다", not bad, bad[:3])
bad = [r["ko"] for r in rows
       if any(m in (r["en"] or "") or m in (r["ko"] or "")
              for m in ("[DNT]", "[UNUSED]", "WIP "))]
chk("  개발용([DNT]·[UNUSED]·WIP)이 안 섞였다", not bad, bad[:3])
bad = [r["vid"] for r in rows if (r["vid"] or "").endswith("Old")]
chk("  옛것(…Old)이 안 섞였다", not bad, bad[:3])
# ⚠ 변성인데 이름이 원본과 같은 줄은 **변성판이 없는 젬의 빈 칸**이다. 들어오면 쌍둥이가 된다
bad = [r["ko"] for r in rows if r["is_transfigured"] and r["en"] == r["base_en"]]
chk("  이름이 원본과 같은 변종 칸이 안 섞였다", not bad, bad[:3])

print()
print("── 인게임 값과 맞대기 ──")
by_en = dict((r["en"], r) for r in rows if not r["is_transfigured"])
fb = by_en.get("Fireball")
chk("화염구가 있다 · 지능 젬이다", fb is not None and fb["attr"] == "지능",
    fb and fb["attr"])
chk("  태그가 한글이다", fb and "화염" in (fb["tags_ko"] or ""), fb and fb["tags_ko"])
lv = dict((r["lv"], r) for r in PDB.gem_levels(con, fb["vid"])) if fb else {}
chk("  40레벨까지 있다", len(lv) == 40, len(lv))
r20 = lv.get(20)
chk("  20레벨 요구 레벨이 70 이다", r20 and r20["req_lvl"] == 70, r20 and r20["req_lvl"])
chk("  20레벨 요구 지능이 155 다", r20 and r20["req_int"] == 155, r20 and r20["req_int"])
chk("  20레벨 마나가 20 이다", r20 and r20["mana"] == 20, r20 and r20["mana"])
chk("  20레벨 수치가 1883~2825 화염 피해다",
    r20 and "1883~2825 화염 피해" in (r20["stats_ko"] or ""), r20 and r20["stats_ko"])
chk("  1레벨은 9~14 화염 피해다",
    lv.get(1) and "9~14 화염 피해" in (lv[1]["stats_ko"] or ""),
    lv.get(1) and lv[1]["stats_ko"])

af = by_en.get("Added Fire Damage Support")
lv2 = dict((r["lv"], r) for r in PDB.gem_levels(con, af["vid"])) if af else {}
chk("화염 피해 추가 보조 20레벨 요구 힘이 111 이다",
    lv2.get(20) and lv2[20]["req_str"] == 111, lv2.get(20) and lv2[20]["req_str"])
chk("  보조 젬으로 잡힌다", af and af["is_support"] == 1)

print()
print("── 🔴 무엇을 지원하나 (GemEffects.SupportText) ──")
n_s = sum(1 for r in allrows if r["support_ko"])
chk("지원 문구가 붙은 젬이 271개다", n_s == 271, n_s)
# 🔴 **인게임 젬 카드의 그 줄 그대로**여야 한다 (조립한 글이 아니다)
for en, want in (("Added Fire Damage Support", "적을 명중하는 모든 스킬에 적용됩니다."),
                 ("Faster Attacks Support", "공격 스킬에 적용됩니다."),
                 ("Greater Multiple Projectiles Support", "투사체 스킬에 적용됩니다.")):
    r = by_en.get(en)
    chk("  %s = %s" % (en, want), r is not None and (r["support_ko"] or "") == want,
        r and r["support_ko"])
# ⛔ 자리 채우기 글이 화면으로 새면 안 된다 (3.29 보조 넷이 그것을 들고 있다)
bad = [r["ko"] for r in allrows if "DNT" in (r["support_ko"] or "")
       or "Supports" in (r["support_ko"] or "")]
chk("  [DNT] 자리 채우기 글이 안 샌다", not bad, bad[:4])
# ⚠ 보조가 아닌 젬도 이 줄을 갖는다 — 인게임도 그렇다. 그것을 지우면 안 된다
n_act = sum(1 for r in rows if r["support_ko"] and not r["is_support"])
chk("  보조가 아닌 액티브 젬도 갖는다 (주문투척 등)", n_act >= 5, "%d줄" % n_act)
chk("  화염구는 그 줄이 없다", not (by_en["Fireball"]["support_ko"] or ""),
    repr(by_en["Fireball"]["support_ko"]))

print()
print("── 🔴 퀄리티 20% 효과 (GrantedEffectQualityStats) ──")
n_q = sum(1 for r in allrows if r["qual_ko"])
chk("퀄리티 효과가 붙은 젬이 619개다", n_q == 619, n_q)
# 🔴 인게임과 맞대 보는 값들. 퍼밀(1/1000)에 20 을 곱한 값이라 배율이 틀리면 여기서 걸린다
for en, want in (("Added Fire Damage Support", "화염 피해 10% 증가"),
                 ("Increased Critical Strikes Support", "일반 치명타 확률 20% 증가"),
                 ("Multistrike Support", "근접 피해 10% 증가"),
                 ("Spell Echo Support", "주문 피해 10% 증가")):
    r = by_en.get(en)
    chk("  %s = %s" % (en, want), r is not None and (r["qual_ko"] or "") == want,
        r and (r["qual_ko"] or "").replace("\n", " · "))
# ⚠ 없는 젬도 있다 — 퀄리티 효과가 내부 스탯이라 띄울 글이 없는 것이다. 지어내지 않았다
chk("  화염구는 퀄리티 줄이 없다 (내부 스탯이라 글이 없다)",
    not (by_en["Fireball"]["qual_ko"] or ""),
    repr(by_en["Fireball"]["qual_ko"]))
# 🔴 배율 못 — 퍼밀을 그대로 쓰면 「화염 피해 500% 증가」가 된다
chk("  퍼밀을 그대로 쓰지 않는다 (500%% 가 아니다)",
    "500" not in (by_en["Added Fire Damage Support"]["qual_ko"] or ""))

print()
print("── 흰 젬 (능력치를 안 탄다) ──")
# ⚠ 색 4 는 흰 젬이라 속성 칸이 **비는 것이 맞다.** 지능으로 찍히면 잘못 읽은 것이다
portal = by_en.get("Portal")
chk("차원문은 속성 칸이 비어 있다", portal is not None and not portal["attr"],
    portal and repr(portal["attr"]))

print()
print("── 변성 젬 ──")
tf = [r for r in rows if r["is_transfigured"]]
chk("변성 젬은 원본 이름을 들고 있다",
    all(r["base_ko"] and r["base_ko"] != r["ko"] for r in tf),
    [r["ko"] for r in tf if not r["base_ko"] or r["base_ko"] == r["ko"]][:3])
chk("  이름이 원본과 다르다", all(r["en"] != r["base_en"] for r in tf))
n_icon = con.execute("SELECT COUNT(*) FROM gem WHERE icon IS NOT NULL").fetchone()[0]
chk("888개 모두 그림이 있다", n_icon == 888, n_icon)
con.close()

print()
print("── 화면 ──")
app = G.App()
app.update_idletasks()
# 🔴 **스킬젬 탭을 골라 둔다** — 안 고르면 표가 그려지지 않아 줄 자리를 못 잰다
app.pick_tab("스킬젬")
app.update()

def row_y(tv, iid):
    """🔴 그 줄이 실제로 몇 y 에 그려졌나를 **물어서** 찾는다.

    `bbox()` 로 y 를 만들면 머리글 높이만큼 어긋나 윗줄이 열린다 (두 번 물렸다).
    창이 쓰는 `identify_row` 에 직접 물어보면 어긋날 일이 없다.
    ⚠ **그 탭을 먼저 골라 둬야 한다** — 안 고르면 표에 높이가 없어(1px) 아무 y 도 안 맞고,
      그러면 y=2 로 떨어져 **맨 윗줄이 열린다** (그래서 검사가 엉뚱하게 통과했다).
    """
    tv.see(iid)
    tv.update_idletasks()
    for y in range(0, tv.winfo_height() + 1, 2):
        if tv.identify_row(y) == iid:
            return y
    return None


chk("메인창이 991px 그대로다", app.winfo_reqwidth() == 991, app.winfo_reqwidth())
w = app.tab_gem.winfo_reqwidth()
chk("젬 탭이 유니크 탭보다 좁다", w <= app.tab_uniq.winfo_reqwidth(),
    "젬 %d · 유니크 %d" % (w, app.tab_uniq.winfo_reqwidth()))
chk("  872개가 다 뜬다", len(app.gem.get_children()) == 872,
    len(app.gem.get_children()))
# ⚠ 맨 앞줄이 「…」 이나 「[DNT] …」 이면 감추기가 안 듣는 것이다 (실제로 그랬다)
first = app.gem.item(app.gem.get_children()[0], "values")[0]
chk("  맨 앞줄이 제대로 된 이름이다", first == "가속", first)

app.gem_kind.set("보조 (270)")
app.gem_refresh()
chk("갈래 거르개가 듣는다", len(app.gem.get_children()) == 270,
    len(app.gem.get_children()))
app.gem_kind.set(G.ALL)
app.gem_attr.set([v for v in app.gem_attr_cb.cget("values") if v.startswith("지능")][0])
app.gem_refresh()
n_int = len(app.gem.get_children())
chk("속성 거르개가 듣는다", n_int > 0 and n_int < 872, n_int)
app.gem_attr.set(G.ALL)
app.gem_tag.set([v for v in app.gem_tag_cb.cget("values") if v.startswith("화염")][0])
app.gem_refresh()
chk("태그 거르개가 듣는다", 0 < len(app.gem.get_children()) < 872,
    len(app.gem.get_children()))
app.gem_tag.set(G.ALL)
app.gem_q.set("화염구")
app.gem_refresh()
names = [app.gem.item(i, "values")[0] for i in app.gem.get_children()]
chk("검색이 듣는다 (화염구)", "화염구" in names, names)
chk("  바알 화염구가 한 번만 뜬다", names.count("바알 화염구") == 1, names)
# 🔴 **지원 문구로도 찾을 수 있어야 한다** — 이 탭에서 제일 자주 찾는 것이 그것이다
app.gem_q.set("투사체 스킬에 적용")
app.gem_refresh()
n_pr = len(app.gem.get_children())
chk("지원 문구로도 검색된다 (투사체 스킬에 적용)", n_pr >= 8, "%d개" % n_pr)
chk("  걸린 것이 다 그 문구를 갖는다",
    all("투사체 스킬에 적용" in (app.gem_rows[int(i)]["support_ko"] or "")
        for i in app.gem.get_children()))
app.gem_q.set("")
app.gem_refresh()

print()
print("── 정보 창 (레벨별 표) ──")
# 🔴 **한 줄만 남게 걸러 놓고 연다.** 정보 창은 `identify_row(event.y)` 로 줄을 찾는데,
#    검사에서 `bbox()` 로 y 를 만들면 머리글 높이만큼 어긋나 **윗줄이 열린다**
#    (바알 화염구가 열려 검사 넷이 헛돌았다). 줄이 하나뿐이면 그럴 일이 없다.
#    ⚠ 검색만으로는 안 된다 — 「화염구」는 바알 화염구에도 걸린다. 갈래로 같이 좁힌다
app.gem_kind.set([v for v in app.gem_kind_cb.cget("values")
                  if v.startswith("스킬")][0])
app.gem_q.set("화염구")
app.gem_refresh()
app.update()
ids = app.gem.get_children()
chk("화염구 한 줄만 남는다", len(ids) == 1,
    [app.gem.item(i, "values")[0] for i in ids])


class _E(object):
    y = 0


ev = _E()
_y = row_y(app.gem, ids[0])
chk("  그 줄이 그려진 자리를 찾았다", _y is not None, _y)
ev.y = _y if _y is not None else 2
app.gem_info(ev)
app.update()
wins = [w for w in app.winfo_children()
        if isinstance(w, tk.Toplevel) and w.winfo_viewable()]
chk("더블클릭하면 창이 뜬다", len(wins) == 1, [w.title() for w in wins])
if wins:
    win = wins[0]
    chk("  화염구 창이다", win.title().startswith("화염구"), win.title())
    texts, trees = [], []

    def walk(w):
        for c in w.winfo_children():
            if isinstance(c, tk.Label):
                texts.append(c.cget("text"))
            if c.winfo_class() == "Treeview":
                trees.append(c)
            walk(c)
    walk(win)
    joined = " / ".join(texts)
    chk("  이름·속성이 있다", "화염구" in texts and "스킬 · 지능" in joined,
        texts[:4])
    chk("  태그가 있다", any("화염" in t for t in texts))
    # 화염구는 퀄리티 줄이 없으므로 **그 줄을 아예 안 그려야** 한다
    chk("  퀄리티 줄이 없는 젬은 그 칸을 안 그린다", "퀄리티 20%" not in joined,
        [t for t in texts if "퀄리티" in t])
    chk("  레벨별 표가 있다", len(trees) == 1, len(trees))
    if trees:
        tv = trees[0]
        kids = tv.get_children()
        chk("  40줄이다", len(kids) == 40, len(kids))
        v1 = tv.item(kids[0], "values")
        chk("  1레벨 줄이 맞다", v1[0] == "1" and "9~14 화염 피해" in v1[6], v1)
        v20 = tv.item(kids[19], "values")
        chk("  20레벨 줄 — 요구 70 · 지능 155 · 마나 20",
            v20[1] == "70" and v20[4] == "155" and v20[5] == "20", v20[:6])
        chk("  20레벨 수치가 찍힌다", "1883~2825 화염 피해" in v20[6], v20[6])
    # ⚠ 화면 글에 문서 문법·이모지가 새면 Tk 가 그대로 찍는다
    bad = [t for t in texts if "**" in t or "🔴" in t or "⚠" in t]
    chk("  🔴 화면 글에 **굵게**·이모지가 안 섞였다", not bad, bad[:2])
    chk("  창이 메인창을 안 끈다 (딴 창이다)", app.winfo_reqwidth() == 991,
        app.winfo_reqwidth())
    # 창이 화면을 넘지 않나 — 레벨 표가 40줄이라 세로가 길다
    chk("  창이 화면 안에 든다",
        win.winfo_reqheight() <= app.winfo_screenheight(),
        "%d / %d" % (win.winfo_reqheight(), app.winfo_screenheight()))
    win.destroy()

print()
print("── 퀄리티 줄이 **있는** 젬의 창 ──")

# 🔴 있는 젬에서는 그 줄이 실제로 그려져야 한다 (없는 젬만 봐서는 반쪽 검사다)
app.gem_kind.set([v for v in app.gem_kind_cb.cget("values")
                  if v.startswith("보조")][0])
app.gem_q.set("화염 피해 추가 보조")
app.gem_refresh()
app.update()
# ⚠ 「각성한 화염 피해 추가 보조」도 같이 걸린다 — 이름이 딱 맞는 줄을 짚는다
ids = [i for i in app.gem.get_children()
       if app.gem.item(i, "values")[0] == "화염 피해 추가 보조"]
chk("화염 피해 추가 보조 줄을 찾았다", len(ids) == 1,
    [app.gem.item(i, "values")[0] for i in app.gem.get_children()])
if len(ids) == 1:
    y = row_y(app.gem, ids[0])
    chk("  그 줄이 그려진 자리를 찾았다", y is not None, y)
    ev.y = y if y is not None else 2
    app.gem_info(ev)
    app.update()
    ws = [w for w in app.winfo_children()
          if isinstance(w, tk.Toplevel) and w.winfo_viewable()]
    if ws:
        texts = []

        def walk3(w):
            for c in w.winfo_children():
                if isinstance(c, tk.Label):
                    texts.append(c.cget("text"))
                walk3(c)
        walk3(ws[0])
        chk("  「무엇을 지원하나」 줄이 뜬다",
            "적을 명중하는 모든 스킬에 적용됩니다." in texts,
            [t for t in texts if "적용" in t])
        chk("  「퀄리티 20%」 칸이 뜬다", "퀄리티 20%" in texts,
            [t for t in texts if "퀄리티" in t])
        chk("  값이 인게임과 같다 (화염 피해 10% 증가)",
            "화염 피해 10% 증가" in texts,
            [t for t in texts if "화염" in t])
        chk("  창이 메인창을 안 끈다", app.winfo_reqwidth() == 991, app.winfo_reqwidth())
        ws[0].destroy()

print()
print("실패 %d개" % n_fail)
sys.exit(1 if n_fail else 0)
