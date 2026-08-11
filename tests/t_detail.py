# -*- coding: utf-8 -*-
"""제작 탭 — **줄을 누르면 그 모드를 온전히 펴 준다** (BQ장).

효과 열은 잘린다. 좌우 두 표라 991px 에서는 한 쪽이 222px 뿐이고 긴 모드는 1,061px 이라
창을 1,407px 로 넓혀도 안 담긴다. 가로로 밀어 읽을 수는 있지만 **밀 때마다 딴 줄을 읽게**
된다 — 누른 줄 하나만 아래 칸에 편다.

여기서 보는 것
  ① 접두·접미(**나무**) — 계열 줄 · 티어 줄에서 원본을 되짚나
     🔴 **여러 줄짜리 모드가 줄로 펴지나** (표에서는 「 · 」로 눌러 놓은 것이다)
  ② 나머지 제작법(**평평한 표**) — 머리글과 값을 짝지어 읽어 주나
     🔴 긴 글 열을 **열쇠로** 가리나 (글자 수로 가르면 짧은 효과 글이 숫자 사이에 낀다)
  ③ 제작법을 바꾸면 지난 화면 글이 안 남나
  ④ ⚠ 이 칸이 **창을 안 끌고 가나** (AP장 · 접는 글이라 자를 수가 없는 자리다)

⚠ 임시 폴더 사본에서 돈다 (GUI 를 띄우면 refresh() → save() 가 실 데이터를 덮는다).
"""
import io
import os
import shutil
import sys
import tempfile

# 🔴 소스 폴더는 **이 파일 자리에서 찾는다** (ES장) — 경로를 박아 두면
#    저장소를 받은 사람 컴퓨터에서 통째로 안 돈다
SRC = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp(prefix="poe_detail_")
for f in os.listdir(SRC):
    if f.endswith((".py", ".json", ".db")):
        shutil.copy2(os.path.join(SRC, f), tmp)
os.chdir(tmp)
sys.path.insert(0, tmp)
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

import poe_convert_gui_v02 as G                                       # noqa: E402

fail = []


def chk(name, ok, note=""):
    print("  %-58s %s %s" % (name, "OK" if ok else "★실패★", note))
    if not ok:
        fail.append(name)


app = G.App()
app.geometry("1407x700+30+30")
app.update_idletasks()
app.update()
app.pick_tab("제작")
for _ in range(6):
    app.update()
app.cr_cls.set("갑옷")
app.craft_fill_attrs()
for _ in range(6):
    app.update()


def said():
    return app.cr_detail.get("1.0", "end").rstrip()


# ══ ① 접두·접미 (나무) ═════════════════════════════════════════════════
print("── ① 접두·접미 (나무) ──")
tv = app.craft
chk("원본을 되짚을 수 있게 남겨 둔다", bool(getattr(tv, "_row_src", None)),
    len(getattr(tv, "_row_src", {}) or {}))
grp = tv.get_children()[1]                    # 0 = 모든 모드, 1 = 기본 구획
fam = tv.get_children(grp)[0]
tv.selection_set(fam)
app.update()
d = tv._row_src[fam]
say = said()
chk("계열 줄을 누르면 편다", bool(say), say.split("\n")[0])
chk("  이름이 맨 위에 온다", say.split("\n")[0] == (d["mod"].get("name_ko") or "").strip(),
    say.split("\n")[0])
chk("  접두/접미와 구획을 적는다", "접두" in say and "기본" in say)
chk("  티어 수 · 요구 · 가중치를 적는다",
    ("티어 %d개" % d["n_tier"]) in say and "요구 lv" in say and "가중치" in say,
    say.split("\n")[1] if say.count("\n") else say)
chk("  🔴 온전한 글이 들어 있다 (표에서는 잘린다)",
    (d["mod"].get("text_ko") or "").split("\n")[0] in say)

tier = tv.get_children(fam)[0]
tv.selection_set(tier)
app.update()
say = said()
chk("티어 줄은 그 티어를 적는다", "티어 T1 /" in say, say.split("\n")[1])

# 🔴 여러 줄짜리 모드 — 표에서는 「 · 」로 눌러 놓았다
multi = next((f for f in tv.get_children(grp)
              if "\n" in ((tv._row_src.get(f) or {}).get("mod", {}).get("text_ko") or "")),
             None)
chk("여러 줄짜리 모드가 있다", multi is not None)
if multi:
    tv.selection_set(multi)
    app.update()
    say = said()
    lines = (tv._row_src[multi]["mod"]["text_ko"]).split("\n")
    chk("  🔴 줄바꿈을 살려서 편다 (표에서는 한 줄로 눌려 있다)",
        all(l in say for l in lines) and say.endswith(lines[-1]),
        " / ".join(lines))
    chk("    표 쪽은 여전히 한 줄이다 (거기는 자리가 없다)",
        " · " in tv.item(multi, "text"), tv.item(multi, "text")[:40])

tv.selection_set(grp)
app.update()
chk("구획 머리줄은 펼 것이 없다 (이름만 적는다)", said() == tv.item(grp, "text"), said())

# ══ 🔴 「무엇으로 붙이나」 (EJ장 · 사용자 지시) ══════════════════════════
#    구획만으로는 「그래서 무슨 오브를 쓰나」가 안 나왔다. 아는 구획만 적는다.
print("── 🔴 무엇으로 붙이나 (EJ장) ──")


def first_of(tv2, gname):
    for g in tv2.get_children(""):
        if tv2.item(g, "text").replace("◆ ", "").startswith(gname):
            kids = tv2.get_children(g)
            if kids:
                tv2.selection_set(kids[0])
                app.craft_detail(tv2)
                app.update()
                return said()
    return ""


for _g, _want in (("에센스", "에센스"), ("작업대", "오브"), ("쉐이퍼", "쉐이퍼의 엑잘티드 오브"),
                  ("탐광", "화석 (공명기)"), ("장막", "장막의")):
    _s = first_of(tv, _g)
    chk("%s 구획에 「무엇으로」가 뜬다" % _g,
        "무엇으로 — " in _s and _want in _s,
        [l for l in _s.split("\n") if l.startswith("무엇으로")] or _s.split("\n")[:2])
# 🔴 기본 구획은 **안 적는다** — 아무 화폐로나 굴러가는 자리라 적을 것이 없다
_s = first_of(tv, "기본")
chk("  기본 구획에는 안 적는다 (아무 화폐로나 굴린다)", "무엇으로 —" not in _s,
    _s.split("\n")[:2])
# ⚠ 작업대 비용에 영문이 새면 안 된다 — 예전에는 「진화의 오브 x4」였다
_s = first_of(tv, "작업대")
chk("  작업대 비용이 「N개」다 (「x4」가 아니다)",
    "x" not in [l for l in _s.split("\n") if l.startswith("무엇으로")][0],
    [l for l in _s.split("\n") if l.startswith("무엇으로")])

# ══ ② 평평한 표 ════════════════════════════════════════════════════════
print("── ② 나머지 제작법 (평평한 표) ──")
app.cr_cls.set("반지")
app.craft_fill_attrs()
app.cr_gen.set(G.VAAL)
app.craft_mode()
for _ in range(6):
    app.update()
chk("제작법을 바꾸면 지난 글이 안 남는다", "줄을 누르면" in said(), said())
row = app.craft.get_children()[0]
app.craft.selection_set(row)
app.update()
say = said()
vals = app.craft.item(row, "values")
chk("타락 암시 줄을 편다", bool(say), say.split("\n")[0])
chk("  머리글과 값을 짝지어 적는다", "티어" in say and "가중치" in say and "몫" in say)
chk("  🔴 효과 글은 **따로 줄을 갖는다**", say.split("\n")[-1] == vals[-1], say)

# 🔴 작업대는 효과 글이 짧다 — 글자 수로 가르면 숫자 사이에 끼어 안 보인다
app.cr_gen.set(G.BENCH)
app.craft_mode()
for _ in range(6):
    app.update()
row = app.craft.get_children()[0]
app.craft.selection_set(row)
app.update()
say = said()
chk("작업대 줄도 편다", bool(say) and "\n" in say, say.replace("\n", " ▸ "))
chk("  🔴 짧은 효과 글도 제 줄을 갖는다 (열쇠로 가린다 · 글자 수가 아니다)",
    len(say.split("\n")[-1]) < 24 and "비용" not in say.split("\n")[-1],
    say.split("\n")[-1])

for mode in (G.ESSENCE, G.FOSSIL, G.BEAST, G.HARVEST, G.OIL, G.ELDRITCH):
    app.cr_gen.set(mode)
    app.craft_mode()
    for _ in range(4):
        app.update()
    ch = app.craft.get_children()
    if not ch:
        continue
    app.craft.selection_set(ch[0])
    app.update()
    chk("  %s 도 편다" % mode, bool(said()), said().replace("\n", " ▸ ")[:60])

# ══ ③ 창 ═══════════════════════════════════════════════════════════════
print("── ③ 창 ──")
app.cr_gen.set(G.AFFIX)
app.craft_mode()
app.pick_tab("계산")
app.update()
chk("메인창 요구 폭이 1024 안", app.winfo_reqwidth() <= 1024, "%dpx" % app.winfo_reqwidth())
chk("  🔴 접는 글인데도 제작 탭이 안 넓어진다 (요구 폭을 1글자로 뒀다)",
    app.tab_craft.winfo_reqwidth() <= app.tab_uniq.winfo_reqwidth(),
    "%d / %d" % (app.tab_craft.winfo_reqwidth(), app.tab_uniq.winfo_reqwidth()))
# 🔴 예전에는 「시뮬레이터를 안 넘는다」로 쟀다. 시뮬레이터 재료 줄이 창으로 가면서
#    그 탭이 480 이 되어 **제작 탭이 제일 높은 탭**이 됐다 (DA장) — 손도 안 댄 제작 탭이
#    거기서 실패한다. 지키려던 것은 **메인창 높이**였으므로 그것을 바로 잰다
chk("  제작 탭이 511 을 안 넘는다 (예전 시뮬레이터 높이가 예산이다)",
    app.tab_craft.winfo_reqheight() <= 511,
    "%d / 시뮬 %d" % (app.tab_craft.winfo_reqheight(), app.tab_sim.winfo_reqheight()))
chk("  메인창 요구 높이가 680 안", app.winfo_reqheight() <= 680,
    "%dpx" % app.winfo_reqheight())
app.pick_tab("제작")
app.update()
chk("  제작 탭에서는 창 폭만큼 펴진다",
    app.cr_detail.winfo_width() > 1200, app.cr_detail.winfo_width())

app.destroy()
print()
print("실패 %d개 %s" % (len(fail), fail or ""))
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if fail else 0)
