# -*- coding: utf-8 -*-
"""「환율 제안」이 **계산 탭의 「걸 묶음」과 같은 답**을 내나 (BR장).

예전에는 `better_rates` 로 **환율을 0.01씩 올려 훑은** 결과를 내밀고, 고르면 그 값을
**환율표에 써 넣었다.** 두 가지가 틀렸다.

  ① 계산 탭의 「걸 묶음」(`best_bundle`)과 **결론이 다르다** — 저쪽이 더 많이 받는다
  ② **시장 환율 칸에 지어낸 값을 써 넣는다** — poe.ninja 로 갱신하면 사라지고,
     그 전까지는 합계·환산이 그 거짓 값으로 나온다

여기서 보는 것
  🔴 제안의 묶음·받는 값이 `best_bundle` 과 **한 줄도 안 어긋나나**
  🔴 구식(`better_rates`)이 더 많이 받는 줄이 **하나도 없나**
  🔴 제안을 눌러도 **환율표가 안 바뀌나**
  · 「걸 묶음 복사」가 인게임에 붙일 두 숫자를 클립보드에 넣나
  · 화폐 교환소에 없는 줄(웹 거래소)은 흐리게 갈라 두나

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
tmp = tempfile.mkdtemp(prefix="poe_suggest_")
for f in os.listdir(SRC):
    if f.endswith((".py", ".json", ".db")):
        shutil.copy2(os.path.join(SRC, f), tmp)
os.chdir(tmp)
sys.path.insert(0, tmp)
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

import poe_convert_gui_v02 as G                                       # noqa: E402
from poe_convert import settle, best_bundle, better_rates             # noqa: E402

fail = []


def chk(name, ok, note=""):
    print("  %-58s %s %s" % (name, "OK" if ok else "★실패★", note))
    if not ok:
        fail.append(name)


app = G.App()
app.update_idletasks()
app.update()
# 보유량을 넣어야 제안할 것이 생긴다
app.held = {r["name"]: 1000 for r in app.rows}
app.refresh()
app.update()

win = app.suggest()
app.update()
tv, found = app.sug_tv, app.sug_found
chk("제안이 뜬다", len(found) > 50, len(found))
chk("  표 줄 수가 찾은 수와 같다", len(tv.get_children()) == len(found))

# ══ 🔴 계산 탭과 같은 답인가 ═══════════════════════════════════════════
print("── 계산 탭과 견주기 ──")
gap = [row["name"] for _i, row, _c, bb in found
       if (lambda b2: (b2["a"], b2["b"], b2["get"]) != (bb["a"], bb["b"], bb["get"]))(
           best_bundle(row, app.held.get(row["name"], 0)))]
chk("🔴 묶음·받는 값이 `best_bundle` 과 한 줄도 안 어긋난다", not gap, gap[:3])
# 표에 찍힌 글자도 계산 탭의 「걸 묶음」 칸과 같은 꼴이어야 한다
i0, row0, c0, bb0 = found[0]
vals = tv.item("0", "values")
chk("  표에 찍힌 묶음이 「요청 : 보유」다",
    vals[3] == "%s : %s" % (format(bb0["b"], ","), format(bb0["a"], ",")), vals[3])
chk("  「시세대로면」은 `settle` 값이다",
    vals[2].startswith(format(c0["get"], ",")), vals[2])
chk("  「더 받음」이 그 차이다",
    vals[7] == "+%s" % format(bb0["get"] - c0["get"], ","), vals[7])

# ══ 🔴 구식보다 못한 줄이 없나 ═════════════════════════════════════════
print("── 구식(better_rates)과 견주기 ──")
worse, better = [], 0
for _i, row, c, bb in found:
    h = app.held.get(row["name"], 0)
    olds = [x["get"] for x in better_rates(row, h)]
    if olds and max(olds) > bb["get"]:
        worse.append((row["name"], max(olds), bb["get"]))
    if bb["get"] > max(olds or [c["get"]]):
        better += 1
chk("🔴 구식이 더 많이 받는 줄이 하나도 없다", not worse, worse[:3])
chk("  🔴 오히려 걸 묶음이 더 받는 줄이 거의 전부다 (%d / %d)" % (better, len(found)),
    better > len(found) * 0.9, "%d / %d" % (better, len(found)))

# ══ 🔴 환율표를 안 건드리나 ════════════════════════════════════════════
print("── 환율표 ──")
before = [r["rate"] for r in app.rows]


def press(name):
    for w in win.winfo_children():
        for b in w.winfo_children():
            try:
                if b.cget("text") == name:
                    b.invoke()
                    return True
            except Exception:
                pass
    return False


tv.selection_set("0")
app.update()
chk("「걸 묶음 복사」 단추가 있다", press("걸 묶음 복사"))
app.update()
chk("🔴 눌러도 환율이 하나도 안 바뀐다", before == [r["rate"] for r in app.rows])
chk("  인게임에 붙일 두 숫자를 클립보드에 넣는다",
    app.clipboard_get() == "%d:%d" % (bb0["b"], bb0["a"]), app.clipboard_get())
chk("  🔴 환율을 써 넣는 단추가 아예 없다 (지어낸 값이 표에 들어가던 자리다)",
    not press("선택한 환율 적용"))

# ══ 거래처 ═════════════════════════════════════════════════════════════
print("── 거래처 ──")
mk = [k for k, (_i, row, _c, _b) in enumerate(found)
      if app.venue.get(row.get("id") or "") == "market"]
if mk:
    chk("화폐 교환소에 없는 줄은 흐리게 갈라 둔다",
        "market" in tv.item(str(mk[0]), "tags"), tv.item(str(mk[0]), "values")[0])
    chk("  거래처 칸에도 적는다", tv.item(str(mk[0]), "values")[-1] != "화폐 교환소",
        tv.item(str(mk[0]), "values")[-1])
else:
    # ⚠ 지금 환율표는 928줄이 **전부 화폐 교환소**다. 갈라 두는 코드는 그대로 두지만
    #   오늘 자료로는 지날 자리가 없다 — 그렇다고 적어 두어야 「검사했다」로 안 읽힌다
    chk("(오늘 환율표에는 웹 거래소 전용 줄이 없어 못 재 봤다)",
        all(app.venue.get(row.get("id") or "") != "market"
            for _i, row, _c, _b in found), "%d줄 전부 화폐 교환소" % len(found))

# ══ 제안할 것이 없을 때 ════════════════════════════════════════════════
win.destroy()
app.held = {}
app.refresh()
app.update()
win2 = app.suggest()
app.update()
chk("보유량이 없으면 제안도 없다", not app.sug_found, len(app.sug_found))
txt = " ".join(w.cget("text") for w in win2.winfo_children()
               if w.winfo_class() == "TLabel")
chk("  그렇다고 말해 준다", "더 받을 것이 없습니다" in txt, txt[-40:])
win2.destroy()

# ══ 창 ═════════════════════════════════════════════════════════════════
app.update()
chk("메인창은 그대로다 (제안은 딴 창이다)", app.winfo_reqwidth() <= 1024,
    "%dpx" % app.winfo_reqwidth())

app.destroy()
print()
print("실패 %d개 %s" % (len(fail), fail or ""))
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if fail else 0)
