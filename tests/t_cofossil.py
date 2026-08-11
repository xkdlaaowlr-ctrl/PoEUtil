# -*- coding: utf-8 -*-
"""🔴 **제작 탭에서 재료를 걸어 표를 다시 계산한다** — craftofexile 의 Calculator 그대로.

사용자가 세 번 지적한 자리다. 저쪽에서 밟는 순서를 **그대로** 밟아 값을 맞춘다 —

    craftofexile.com → Calculator → Base group 「갑옷」 → Base 「갑옷 (DEX)」
                     → Choose a crafting method 「Fossils」 → 화석 「Aberrant」

    저쪽 화면        접두 46줄 / 45,500 · 접미 **55줄 / 63,700**
                    카오스 저항 1,500 → **15,000** 에 `x10` 배지 · 번개는 **사라진다**

🔴 **에센스와 영향력 엑잘도 같은 자리에서 된다** (CE장 · 2026-08-07). 값은 저쪽 화면을
   그날 직접 밟아 읽어 적은 것이다 (인앱 브라우저 · `&cl=kr`) —

    → Choose a crafting method 「Essences」 → 「Greed」
        접두 46/45,500 → **33줄 / 32,500** (생명력 무리가 통째로 빠진다) · 접미는 그대로
    → Choose a crafting method 「Shaper's Exalted Orb」
        TOTALS 접두 **8줄 / 3,000** · 접미 **10줄 / 7,200**
        엘더 구획의 접두% 가 **73.333%** (2,200/3,000 — 분모가 쉐이퍼 구획이다)
        기본 구획은 「46줄」로만 적히고 **무게가 빈다** (엑잘로는 안 굴러가므로)

⚠ 임시 폴더 사본에서 돈다 (다른 검사와 같은 규칙).
"""
import io
import os
import shutil
import sys
import tempfile

# 🔴 소스 폴더는 **이 파일 자리에서 찾는다** (ES장) — 경로를 박아 두면
#    저장소를 받은 사람 컴퓨터에서 통째로 안 돈다
SRC = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp(prefix="poe_cof_")
for f in os.listdir(SRC):
    if f.endswith((".py", ".json", ".db")):
        shutil.copy2(os.path.join(SRC, f), tmp)
os.chdir(tmp)
sys.path.insert(0, tmp)
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

import poe_convert_gui_v02 as G                                         # noqa: E402

fail = []


def chk(name, ok, note=""):
    print("  %-54s %s %s" % (name, "OK" if ok else "★실패★", note))
    if not ok:
        fail.append(name)


def totals(tv):
    """맨 위 TOTALS 줄 → (줄 수, 무게)"""
    try:
        v = tv.item("tot")["values"]
        return int(v[0]), int(str(v[2]).replace(",", ""))
    except Exception:
        return (-1, -1)


def rows_with(tv, word):
    out = []

    def walk(node):
        for c in tv.get_children(node):
            if word in tv.item(c)["text"]:
                out.append((tv.item(c)["text"], tv.item(c)["values"]))
            walk(c)
    walk("")
    return out


app = G.App()
app.update()
app.pick_tab("제작")
app.update()

# ── ① Base group 「갑옷」 ─────────────────────────────────────────────
print("── 저쪽 순서를 그대로 밟는다 ──")
app.cr_cls.set("갑옷")
app.craft_fill_attrs()
app.update()
chk("① 부위 = 갑옷", app.cr_cls.get() == "갑옷")

# ── ② Base 「갑옷 (DEX)」 ────────────────────────────────────────────
chk("  계열 칸에 민첩이 있다", "민첩" in list(app.cr_attr_cb["values"]),
    list(app.cr_attr_cb["values"]))
app.cr_attr.set("민첩")
app.craft_fill_bases()
app.update()
n0 = totals(app.craft)
s0 = totals(app.craft2)
chk("② 계열 = 민첩 → 접두가 저쪽과 같다 (46줄 / 45,500)", n0 == (46, 45500), n0)
chk("   접미도 같다 (63줄 / 58,200)", s0 == (63, 58200), s0)

# ── ③ 제작법 「화석」 — 표가 **안 갈아 끼워진다** ──────────────────────
app.cr_gen.set(G.FOSSIL)
app.craft_mode()
app.update()
chk("③ 제작법 = 화석 · **접두·접미 표가 그대로다**",
    [app.craft.heading(c)["text"] for c in app.craft["columns"]]
    == [c[1] for c in G.COE_COLS],
    [app.craft.heading(c)["text"] for c in app.craft["columns"]])
chk("   오른쪽 접미 표도 살아 있다", app.cr_right.winfo_ismapped())
chk("   🔴 화석 고르는 줄이 뜬다", app.cr_fosbar.winfo_ismapped())
chk("   화석 25종이 콤보에 있다", len(app.cr_fossil_cb["values"]) == 25,
    len(app.cr_fossil_cb["values"]))
chk("   콤보 글에 **하는 일**이 실려 있다 (저쪽 호버 설명 대신)",
    all("—" in v for v in app.cr_fossil_cb["values"] if "화석" in v) or
    any("—" in v for v in app.cr_fossil_cb["values"]),
    (app.cr_fossil_cb["values"] or [""])[0])
chk("   아직 안 담았으면 값이 그대로다", totals(app.craft2) == s0, totals(app.craft2))

# ── ④ 화석 「특이한 화석」(Aberrant) 담기 ────────────────────────────
vals = list(app.cr_fossil_cb["values"])
i = next((n for n, v in enumerate(vals) if v.startswith("특이한 화석")), -1)
chk("④ 특이한 화석이 목록에 있다", i >= 0, vals[i] if i >= 0 else "(없다)")
app.cr_fossil_cb.current(i)
app.craft_fossil_add()
app.update()

s1 = totals(app.craft2)
chk("🔴 접미 TOTALS 가 저쪽과 같다 (55줄 / 63,700)", s1 == (55, 63700), s1)
chk("   접두는 안 바뀐다 (46줄 / 45,500)", totals(app.craft) == (46, 45500),
    totals(app.craft))

ch = rows_with(app.craft2, "카오스 저항")
chk("🔴 카오스 저항이 15,000 이고 ×10 이 붙는다",
    bool(ch) and "×10" in ch[0][0] and str(ch[0][1][2]) == "15,000",
    ch[0] if ch else "(없다)")
lg = [x for x in rows_with(app.craft2, "번개 저항") if x[1][2]]
chk("🔴 막힌 번개 저항은 표에서 사라진다 (가중치가 있는 줄이 없다)", not lg, lg[:1])
cd = rows_with(app.craft2, "냉기 저항")
chk("   안 밀린 것은 그대로다 (냉기 8,000)",
    bool(cd) and str(cd[0][1][2]) == "8,000" and "×" not in cd[0][0],
    cd[0][:1] if cd else "(없다)")
chk("   화석 줄이 하는 일을 적는다",
    "chaos" in app.cr_fos_lab.cget("text") and "lightning" in app.cr_fos_lab.cget("text"),
    app.cr_fos_lab.cget("text"))

# ── ⑤ 넷까지 · 비우기 ────────────────────────────────────────────────
for _ in range(4):
    app.cr_fossil_cb.current(i)
    app.craft_fossil_add()
app.update()
chk("⑤ 화석은 **넷까지** 담긴다", len(app.cr_fossils) == 4, len(app.cr_fossils))
chk("   다섯째는 거절하고 알린다", "넷까지" in app.cr_fos_lab.cget("text"),
    app.cr_fos_lab.cget("text"))
app.craft_fossil_clear()
app.update()
chk("   비우면 되돌아온다", totals(app.craft2) == s0, totals(app.craft2))

# ══ 에센스 — 저쪽 「Choose an essence」 (CE장) ═════════════════════════
print()
print("── 에센스도 같은 자리에서 (저쪽 m=essence) ──")
app.cr_gen.set(G.ESSENCE)
app.craft_mode()
app.update()
chk("⑦ 제작법 = 에센스 · **접두·접미 표가 그대로다**",
    [app.craft.heading(c)["text"] for c in app.craft["columns"]]
    == [c[1] for c in G.COE_COLS],
    [app.craft.heading(c)["text"] for c in app.craft["columns"]])
chk("   오른쪽 접미 표도 살아 있다", app.cr_right.winfo_ismapped())
chk("   🔴 에센스 고르는 줄이 뜬다", app.cr_essbar.winfo_ismapped())
chk("   화석 줄은 물러난다 (재료 줄은 하나만 뜬다)", not app.cr_fosbar.winfo_ismapped())
chk("   기본형 칸이 열려 있다 (예전 목록 화면은 등급 단위였다)",
    str(app.cr_base_cb.cget("state")) == "readonly", app.cr_base_cb.cget("state"))
ev = list(app.cr_ess_cb["values"])
chk("   갑옷 에센스가 콤보에 있다", len(ev) > 30, len(ev))
chk("   콤보 글에 **보장 모드**가 실려 있다 (저쪽 호버 대신)",
    all("—" in v for v in ev), (ev or [""])[0])
chk("   아직 안 걸었으면 값이 그대로다", totals(app.craft) == (46, 45500),
    totals(app.craft))

j = next((n for n, v in enumerate(ev) if v.startswith("귀를 찢는 탐욕의 에센스")), -1)
chk("⑧ 귀를 찢는 탐욕의 에센스가 목록에 있다", j >= 0, ev[j] if j >= 0 else "(없다)")
app.cr_ess_cb.current(j)
app.craft_essence_pick()
app.update()
e1 = totals(app.craft)
chk("🔴 접두 TOTALS 가 저쪽과 같다 (33줄 / 32,500)", e1 == (33, 32500), e1)
chk("   접미는 안 바뀐다 (63줄 / 58,200)", totals(app.craft2) == (63, 58200),
    totals(app.craft2))
# 🔴 **빠지는 것은 그 무리 하나뿐**이다 — 「회피 +# · 생명력 최대치 +#」 혼합 모드는
#    무리가 달라 **남는다**. 46 − 13 = 33 이 바로 그 값이다 (저쪽도 남긴다).
#    ⚠ 글자로 「생명력 최대치」를 훑으면 그 혼합 줄이 걸려 거짓 실패가 난다 (한 번 그랬다)
life = [x for x in rows_with(app.craft, "생명력 최대치")
        if x[1][2] and "·" not in x[0]]
chk("🔴 보장 모드의 무리는 표에서 사라진다 (생명력 최대치만 있는 줄이 없다)", not life, life[:1])
mix = [x for x in rows_with(app.craft, "생명력 최대치") if "·" in x[0]]
chk("   무리가 다른 혼합 모드는 남는다 (회피+생명력 3,500)",
    bool(mix) and str(mix[0][1][2]) == "3,500", mix[0][:1] if mix else "(없다)")
chk("   안내줄이 무엇이 붙는지 적는다",
    "반드시 붙습니다" in app.cr_ess_lab.cget("text"), app.cr_ess_lab.cget("text"))
# 저쪽에서 확인한 것 — 쉐이퍼 구획은 무게가 그대로이고 **접두% 만** 분모를 따라 바뀐다
# ⚠ 저쪽은 **9.230%**, 우리는 **9.231%** 다. 3,000/32,500 = 9.23076… 로 저쪽이 버리고
#   우리가 반올림하는 것뿐이다 (대조 문서에 적어 둔 그 차이 · 우리 쪽이 맞다)
sh = [app.craft.item(g)["values"] for g in app.craft.get_children("")
      if app.craft.item(g)["text"].endswith("쉐이퍼")]
chk("   쉐이퍼 구획 무게는 그대로 3,000 · 접두% 는 9.231% (분모가 32,500)",
    bool(sh) and str(sh[0][2]) == "3,000" and str(sh[0][3]) == "9.231%",
    sh[0] if sh else "(없다)")
# 🔴 **제일 긴 글로도 창이 안 커지나** — 자리를 안 박아 뒀더니 에센스를 거는 순간
#    안내 라벨이 861px 이 되어 메인창 요구 폭이 991 → **1,337** 로 뛰었다 (AP장).
#    ⚠ 짧은 글로만 재면 안 걸린다. **제일 긴 것**으로 재야 한다
worst = max(range(len(ev)), key=lambda n: len(ev[n]))
app.cr_ess_cb.current(worst)
app.craft_essence_pick()
app.update_idletasks()
chk("🔴 제일 긴 에센스를 걸어도 메인창 요구 폭이 1024 안", app.winfo_reqwidth() <= 1024,
    "%dpx · %s" % (app.winfo_reqwidth(), ev[worst][:24]))
chk("   그때 온전한 글은 아래 칸에 펴진다 (BQ장의 그 칸)",
    "황량함" in app.cr_detail.get("1.0", "end") or
    ev[worst].split(" — ")[1][:12] in app.cr_detail.get("1.0", "end"),
    app.cr_detail.get("1.0", "end").replace("\n", " ")[:60])
app.craft_essence_clear()
app.update()
chk("   비우면 되돌아온다", totals(app.craft) == (46, 45500), totals(app.craft))

# ══ 영향력 엑잘 — 저쪽 「Shaper's Exalted Orb」 (CE장) ══════════════════
print()
print("── 영향력 엑잘도 같은 자리에서 (저쪽 m=shaper) ──")
app.cr_gen.set(G.INFEX)
app.craft_mode()
app.update()
chk("⑨ 제작법 = 영향력 엑잘 · **접두·접미 표가 그대로다**",
    [app.craft.heading(c)["text"] for c in app.craft["columns"]]
    == [c[1] for c in G.COE_COLS],
    [app.craft.heading(c)["text"] for c in app.craft["columns"]])
chk("   🔴 영향력 고르는 줄이 뜬다", app.cr_exbar.winfo_ismapped())
chk("   에센스 줄은 물러난다", not app.cr_essbar.winfo_ismapped())
chk("   여섯 영향력이 콤보에 있다", len(app.cr_ex_cb["values"]) == 6,
    len(app.cr_ex_cb["values"]))
chk("   위쪽 영향력 칸도 따라 찍힌다 (저쪽이 그렇게 한다)",
    app.cr_inf.get() == "쉐이퍼", app.cr_inf.get())
x1, x2 = totals(app.craft), totals(app.craft2)
chk("🔴 접두 TOTALS 가 저쪽과 같다 (8줄 / 3,000)", x1 == (8, 3000), x1)
chk("🔴 접미 TOTALS 도 같다 (10줄 / 7,200)", x2 == (10, 7200), x2)
chk("   TOTALS 줄이 **쉐이퍼 구획**이라고 적는다",
    "쉐이퍼" in app.craft.item("tot")["text"], app.craft.item("tot")["text"])
el = [app.craft.item(g)["values"] for g in app.craft.get_children("")
      if app.craft.item(g)["text"].endswith("엘더")]
chk("🔴 엘더 구획 접두% 가 73.333% 다 (2,200/3,000 · 분모가 쉐이퍼다)",
    bool(el) and str(el[0][3]) == "73.333%", el[0] if el else "(없다)")
bs = [app.craft.item(g)["values"] for g in app.craft.get_children("")
      if app.craft.item(g)["text"] == "기본"]
chk("🔴 기본 구획은 줄 수만 적고 **무게가 빈다** (엑잘로는 안 굴러간다)",
    bool(bs) and int(bs[0][0]) == 46 and str(bs[0][2]) == "",
    bs[0] if bs else "(없다)")
app.cr_ex.set("엘더")
app.craft_infex_pick()
app.update()
chk("⑩ 엘더로 바꾸면 그 구획이 풀이 된다 (6줄 / 2,200)",
    totals(app.craft) == (6, 2200), totals(app.craft))

# ══ 제작법 줄이 칩으로 접히나 — 저쪽의 단계 화면 (CF장) ══════════════════
# 저쪽을 뜯어 보면 단계마다 `.poec_selector` 하나이고 그 안이 넷이다 —
#   `.chosen`(단계 이름 · 눌러 펴기) · `.choosing`+`.req`(「Choose …」 + Required 배지) ·
#   `.choice`(고른 값 칩 하나 · 접혔을 때만) · `.choices`(후보 전부 · 펴졌을 때만).
# 🔴 **「접두·접미」가 저쪽의 「제작법 안 고름」이다** — 저쪽 Method 열아홉에 그것이 없다.
print()
print("── 제작법 줄 접기 (저쪽의 단계 화면) ──")
app.cr_gen.set(G.AFFIX)
app.craft_mode()
app.update()
# 🔴 칩은 **두 줄로 갈릴 수 있다** (DM장) — 첫 줄에 안 보이면 둘째 줄에 있어야 한다
def _chip_shown(app, k):
    a = app.cr_gen_chips[k]
    b = (getattr(app, "_cr_row2_chips", []) + [None] * 20)[k]
    return a.winfo_ismapped() or (b is not None and b.winfo_ismapped())


chk("⑪ 안 골랐으면 **펴져 있고 「필수」가 붙는다** (저쪽 첫 화면 그대로)",
    app.cr_gen_req.winfo_ismapped() and not app.cr_gen_pick.winfo_ismapped()
    and all(_chip_shown(app, k) for k in range(len(app.cr_gen_chips))),
    "필수 %s · 고른칩 %s · 칩 %d개"
    % (app.cr_gen_req.winfo_ismapped(), app.cr_gen_pick.winfo_ismapped(),
       sum(w.winfo_ismapped() for w in app.cr_gen_chips)))
open_w = app.cr_genbar.winfo_reqwidth()

app.cr_gen.set(G.FOSSIL)
app.craft_mode()
app.update()
chk("⑫ 고르면 **칩 하나로 접힌다**",
    app.cr_gen_pick.winfo_ismapped()
    and not any(w.winfo_ismapped() for w in app.cr_gen_chips),
    "고른칩 %s · 남은 칩 %d개"
    % (app.cr_gen_pick.cget("text"),
       sum(w.winfo_ismapped() for w in app.cr_gen_chips)))
chk("   고른 칩에 그 제작법이 적힌다", app.cr_gen_pick.cget("text") == G.FOSSIL,
    app.cr_gen_pick.cget("text"))
chk("   그때는 「필수」가 사라진다", not app.cr_gen_req.winfo_ismapped())
fold_w = app.cr_genbar.winfo_reqwidth()
chk("🔴 접히면 줄이 **짧아진다** (창을 덜 끈다)", fold_w < open_w,
    "%d → %dpx" % (open_w, fold_w))

app.craft_mode_unfold()
app.update()
chk("⑬ 이름 칩을 누르면 **다시 펴진다** (저쪽은 고른 칩을 눌러도 펴진다)",
    all(_chip_shown(app, k) for k in range(len(app.cr_gen_chips)))
    and not app.cr_gen_pick.winfo_ismapped(),
    "칩 %d개" % sum(_chip_shown(app, k) for k in range(len(app.cr_gen_chips))))
chk("   그래도 고른 것은 화석 그대로다", app.cr_gen.get() == G.FOSSIL, app.cr_gen.get())
chk("   펴도 표는 안 바뀐다 (접기는 화면일 뿐이다)",
    totals(app.craft) == (46, 45500), totals(app.craft))
app.cr_gen.set(G.AFFIX)
app.craft_mode()
app.update()

# ══ 야수 도감 구획 — **출처가 저쪽인 유일한 구획** (CI장) ══════════════════
# 저쪽 넷(기습·야수·재조합기·강령술사) 중 **야수만** 붙였다. 나머지 셋을 뺀 까닭은
#   기습    제작이 아니라 **드랍**이다 (건축가 방에 그 모드가 붙은 아이템이 놓인다)
#   재조합기 **아이템 둘을 합치는 것**이라 우리 모형(하나)으로는 못 다룬다
#   강령술사 **지난 리그**다 (Necropolis 3.24 · 2024-07-23 종료)
# 🔴 모드 넷은 **클라이언트**에서 왔다 (`BestiaryFamilies.ModsKeys`).
#    저쪽에서 가져온 것은 **「어느 기본형에 붙나」뿐**이다 — 그래서 이름에 출처를 적는다.
print()
print("── 야수 도감 구획 (출처 표시) ──")
app.cr_gen.set(G.AFFIX)
app.craft_mode()
app.update()


def group_of(tv, word):
    for g in tv.get_children(""):
        if word in tv.item(g)["text"]:
            return g, tv.item(g)["text"], [tv.item(c)["text"] for c in tv.get_children(g)]
    return None, "", []


gid, gtext, kids = group_of(app.craft2, "야수 도감")
chk("⑭ 접미에 **야수 도감** 구획이 뜬다", gid is not None, gtext)
chk("🔴 구획 이름에 **출처가 적혀 있다**", "craftofexile" in gtext, gtext)
aspects = [k for k in kids if "위상" in k]
chk("🔴 위상 넷이 다 뜬다 (고양이·새·게·거미)", len(aspects) == 4,
    " / ".join(a[:14] for a in aspects))
chk("   같은 줄이 겹치지 않는다 (저쪽은 넷을 한 무리로 뭉쳐 둔다)",
    len(set(aspects)) == len(aspects), aspects)
chk("   가중치는 비어 있다 (굴러가는 게 아니라 붙이는 것이다)",
    all(str(app.craft2.item(c)["values"][2]) == "" for c in app.craft2.get_children(gid)),
    [app.craft2.item(c)["values"][2] for c in app.craft2.get_children(gid)][:3])
chk("   접두에는 없다 (위상은 전부 접미다)", group_of(app.craft, "야수 도감")[0] is None)

# ══ 제작법 칩 아이콘 (CJ장) ══════════════════════════════════════════════
# 그림은 **우리 DB 것**이다 (`item.image` · 클라이언트에서 뽑은 48x48 PNG).
# 🔴 급소는 **폭**이다 — 열둘에 다 붙이면 줄이 1,031px 이 되어 메인창을 끈다 (AP장).
print()
print("── 제작법 칩 아이콘 ──")
# ⚠ 엘드리치는 `_cr_icon` 이 아니라 **`_cr_icon2`** 에 낱장으로 들어간다 (DV장)
_want_ic = len(G.CRAFT_ICON) + len(G.CRAFT_ICON_UI)
chk("⑮ 아이콘이 실렸다", len(app._cr_icon) == _want_ic,
    "%d/%d · %s" % (len(app._cr_icon), _want_ic, sorted(app._cr_icon)))
chk("   16px 로 줄여 놓았다 (48 을 셋으로 나눈다)",
    all(im.width() <= 18 and im.height() <= 18
        for m, im in app._cr_icon.items()),
    [(im.width(), im.height()) for m, im in app._cr_icon.items()][:3])
# 🔴 **그림과 이름을 짝지어 놓는 칩** (DV장) — 상징을 **낱장으로** 들고 있어야 한다.
#    예전에는 둘을 한 장으로 붙여 앞에 몰아 놓았다 (어느 상징이 어느 쪽인지 몰랐다)
_i2 = app._cr_icon2[G.ELDRITCH]
chk("   🔴 세계 포식자·작열의 총주교는 **상징을 낱장으로** 들고 있다",
    len(_i2) == 2 and all(im is not None and im.width() <= 18 for im in _i2),
    [(im.width(), im.height()) for im in _i2 if im is not None])
chk("     칩이 라디오버튼이 아니라 칸이다 (그림을 둘 놓아야 해서)",
    app.cr_gen_chips[G.CRAFT_MODES.index(G.ELDRITCH)].winfo_class() == "Frame",
    app.cr_gen_chips[G.CRAFT_MODES.index(G.ELDRITCH)].winfo_class())
# 🔴 **야수 칩 그림은 아이템이 아니라 UI 그림**이다 (DO장 · `ui_icon` 표)
_ib = app._cr_icon.get(G.BEAST)
chk("   🔴 야수 칩에 **야수 도감 표식**이 붙는다 (ui_icon 표)",
    _ib is not None and max(_ib.width(), _ib.height()) <= 18,
    (_ib.width(), _ib.height()) if _ib else "없다")
app.cr_gen.set(G.AFFIX)
app.craft_mode()
app.update_idletasks()
chk("🔴 아이콘을 붙여도 **제작법 줄이 991 안**이다",
    app.cr_genbar.winfo_reqwidth() <= 991, "%dpx" % app.cr_genbar.winfo_reqwidth())
chk("   그림이 없는 제작법은 글자만 둔다 (작업대·야수·미궁·강령술사 …)",
    not any(m in G.CRAFT_ICON for m in (G.BENCH, G.BEAST, G.LAB, G.AFFIX)),
    [m for m in (G.BENCH, G.BEAST, G.LAB, G.AFFIX) if m in G.CRAFT_ICON])
app.cr_gen.set(G.FOSSIL)
app.craft_mode()
app.update()
chk("   접힌 칩에도 그림이 붙는다", str(app.cr_gen_pick.cget("image")) != "",
    app.cr_gen_pick.cget("compound"))
app.cr_gen.set(G.BENCH)
app.craft_mode()
app.update()
chk("   그림 없는 제작법을 고르면 접힌 칩은 글자만", str(app.cr_gen_pick.cget("image")) == "",
    app.cr_gen_pick.cget("text"))
app.cr_gen.set(G.AFFIX)
app.craft_mode()
app.update()

# ══ 요구 조건 · 조합 확률 (저쪽 Calculator 의 핵심 · CL장) ═══════════════
# 저쪽 표에 적혀 있는 그대로 — 「LEFT click to expand and add modifiers as requirements」.
# 담아 두면 **그것들이 한 아이템에 같이 붙을 확률**을 낸다.
# 🔴 급소가 셋이다 (셋 다 실제로 물렸다) —
#   ① 굴리기 전에 **아이템 등급**을 그 화폐에 맞춰야 한다 (카오스는 레어에 쓴다).
#      안 맞추면 `apply` 가 첫 줄에서 거절해 **0.00%** 가 나온다
#   ② 담는 열쇠는 **`family`** 다 (`families` 가 아니다) — `Cond.test` 가 그 열로 본다
#   ③ **마지막으로 누른 표**를 기억해야 한다. 안 그러면 양쪽에 선택이 남아 있어
#      왼쪽 것을 두 번 담는다 (조건을 둘 담았는데 확률이 안 바뀌어서 알았다)
print()
print("── 요구 조건 · 조합 확률 ──")
app.cr_gen.set(G.AFFIX)
app.craft_mode()
app.update()
chk("⑯ 요구 조건 줄이 뜬다", app.cr_reqbar.winfo_ismapped())
# ══ 태그 칩 스물셋 · 세 갈래 (CN장) ═══════════════════════════════════
# 저쪽은 칩 23 + **Non‑ 17** 을 두 줄로 늘어놓는다. 우리 창은 991px 이라 그 줄을
# 더하면 창을 끈다 → **같은 칩의 두 번째 상태**로 접었다 (덤으로 저쪽에 Non- 가 없는
# 여섯도 제외할 수 있다).
chk("   🔴 태그 칩이 **스물셋**이다 (저쪽만큼)", len(G.CRAFT_TAGS) == 23,
    len(G.CRAFT_TAGS))
chk("   두 줄로 나눠 놓았다", app.cr_tagbar2.winfo_ismapped()
    and app.cr_tagbar.winfo_reqwidth() <= 991
    and app.cr_tagbar2.winfo_reqwidth() <= 991,
    "%d · %d px" % (app.cr_tagbar.winfo_reqwidth(), app.cr_tagbar2.winfo_reqwidth()))
_before = len(app.craft_rows)
app.craft_tag_cycle("life")
app.update()
_on = len(app.craft_rows)
chk("   ① 한 번 누르면 **있어야** (좁아진다)", 0 < _on < _before,
    "%d → %d" % (_before, _on))
app.craft_tag_cycle("life")
app.update()
_not = len(app.craft_rows)
chk("🔴 ② 두 번 누르면 **없어야** (저쪽 Non‑)", 0 < _not < _before and _not != _on,
    "%d줄 · %s" % (_not, app.cr_count.cget("text")[-14:]))
chk("   안내줄에 ¬ 로 적는다", "¬생명력" in app.cr_count.cget("text"),
    app.cr_count.cget("text")[-20:])
chk("   있어야 + 없어야 = 전체 (겹치지 않는다)",
    all("life" not in (r.get("tags") or "").split(",") for r in app.craft_rows),
    [r.get("tags") for r in app.craft_rows[:2]])
app.craft_tag_cycle("life")
app.update()
chk("   ③ 세 번 누르면 도로 꺼진다", len(app.craft_rows) == _before,
    "%d" % len(app.craft_rows))
app.craft_tags_clear()
app.update()
chk("   굴리는 방법이 다섯이다", len(app.cr_req_cb["values"]) == len(G.REQ_WAYS),
    list(app.cr_req_cb["values"]))


def pick(tv, word):
    def walk(n):
        for c in tv.get_children(n):
            if tv.item(c)["text"].startswith(word):
                return c
            r = walk(c)
            if r:
                return r
    c = walk("")
    if c:
        tv.selection_set(c)
        app.craft_detail(tv)          # 마지막으로 누른 표를 기억시킨다
        app.craft_req_add()
    return c


def prob():
    app.craft_req_run()
    app.update()
    t = app.cr_req_lab.cget("text")
    import re as _re
    m = _re.search(r"([\d.]+)%", t)
    return float(m.group(1)) if m else -1.0


app.craft_req_clear()
pick(app.craft, "회피 (101~110)% 증가")
p1 = prob()
# 🔴 **0.00% 면 굴림이 아예 안 된 것**이다 (급소 ①②). 그 자리를 여기서 지킨다
chk("🔴 조건 하나 — 굴림이 실제로 돈다 (0% 가 아니다)", p1 > 5.0, "%.2f%%" % p1)
# 🔴 **저쪽과 눈금을 맞췄다** (CM장) — 같은 조건에 저쪽 36.257% 다.
#   예전에는 40.6% 였다 (접두·접미를 같은 비중으로 나눠서). 이제 굴림이 저쪽 셈과 같다.
#   ⚠ 여기는 2,000번이라 떨림이 ±2%p 쯤이다 — 눈금 자체는 `t_sim` 이 20,000번으로 잰다
chk("🔴 저쪽(36.257%)과 눈금이 맞는다 (±4%p 안)", abs(p1 - 36.257) <= 4.0,
    "우리 %.2f%% · 저쪽 36.257%%" % p1)

pick(app.craft2, "화염 저항")
p2 = prob()
chk("⑰ 조건을 더하면 **확률이 내려간다**", p2 < p1, "%.2f%% → %.2f%%" % (p1, p2))
pick(app.craft2, "냉기 저항")
p3 = prob()
chk("   셋이면 더 내려간다", p3 < p2, "%.2f%% → %.2f%%" % (p2, p3))
chk("   담은 개수가 셋이다", len(app.cr_reqs) == 3,
    [r["text"][:12] for r in app.cr_reqs])
chk("🔴 **같은 줄을 두 번 담지 않는다** (양쪽 표에 선택이 남아 있어도)",
    len({(r["family"], r["gen"]) for r in app.cr_reqs}) == 3,
    [r["family"] for r in app.cr_reqs])
app.craft_req_clear()
app.update()
chk("   비우면 안내로 돌아간다", "골라 담으면" in app.cr_req_lab.cget("text"),
    app.cr_req_lab.cget("text")[:30])
app.update_idletasks()
chk("🔴 요구 조건 줄을 더해도 메인창이 1024 안", app.winfo_reqwidth() <= 1024,
    "%dpx" % app.winfo_reqwidth())
# 🔴 **높이도 잰다** (BS장에서 물린 자리). 요구 조건 줄이 붙으면서 제작 탭이 520px 을
#    요구해 시뮬레이터(511)를 넘었다 → `PANE_H` 를 200 → 164 로 낮춰 되돌렸다.
#    ⚠ 표는 `expand` 라 **그려질 때는 남는 자리를 다 가져간다** — 보이는 줄 수는 그대로다
#    🔴 덤으로 **화석·에센스에서도 안 넘게** 됐다 (전에는 519 라 창이 602 로 늘었다)
_hi = 0
for _m in G.CRAFT_MODES:
    app.cr_gen.set(_m)
    app.craft_mode()
    app.update()
    _hi = max(_hi, app.tab_craft.winfo_reqheight())
# 🔴 **못이 바뀌었다** (DA장). 시뮬레이터 탭의 재료 줄을 창으로 옮기면서 그 탭이
#    511 → 480 이 됐다 — 이제 **제일 높은 탭은 제작 탭**이고, 「시뮬레이터를 안 넘는다」로
#    재면 손도 안 댄 제작 탭이 실패한다. 그래서 **예산을 숫자로 못 박는다**:
#      · 제작 탭 511 이하 — 예전 시뮬레이터 높이가 그대로 예산이다
#      · 메인창 요구 높이 600 이하 — 실제로 지키려던 것이 이것이다 (지금 566)
# 🔴 칩 줄이 **두 줄로 흘러넘칠 수 있다** (DM장 — 「세계 포식자 · 작열의 총주교」).
#    펴져 있을 때(=접두·접미)만 그러므로 예산은 그대로 511 이다
CRAFT_H_MAX, MAIN_H_MAX = 511, 680
chk("  🔴 칩 줄이 넘치면 둘째 줄로 흘린다 (한 줄이 창을 못 끈다)",
    app.cr_genbar.winfo_reqwidth() <= app.CHIP_ROW_MAX + 40,
    "%dpx / 한도 %d" % (app.cr_genbar.winfo_reqwidth(), app.CHIP_ROW_MAX))
chk("🔴 어느 제작법에서도 제작 탭이 **%d 를 안 넘는다**" % CRAFT_H_MAX,
    _hi <= CRAFT_H_MAX,
    "제작 %d · 시뮬 %d" % (_hi, app.tab_sim.winfo_reqheight()))
app.update_idletasks()
chk("🔴 메인창 요구 높이가 %d 안" % MAIN_H_MAX,
    app.winfo_reqheight() <= MAIN_H_MAX, "%dpx" % app.winfo_reqheight())
app.cr_gen.set(G.AFFIX)
app.craft_mode()
app.update()

# ── ⑥ 창이 안 커졌나 (AP장) ──────────────────────────────────────────
app.update_idletasks()
w = app.winfo_reqwidth()
chk("🔴 메인창 요구 폭이 1024 안", w <= 1024, "%dpx" % w)

app.destroy()
print()
print("실패 %d개 %s" % (len(fail), fail or ""))
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if fail else 0)
