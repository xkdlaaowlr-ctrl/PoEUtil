# -*- coding: utf-8 -*-
"""
PoE 화폐 → 기준 화폐 변환기 (Windows GUI)

화면 두 개.
  [계산]  가지고 있는 화폐 → 실제로 얼마 받는지.  평소엔 이것만 본다.
  [환율]  화폐별 기준 화폐와 시장 비율.  시세가 바뀔 때만.

⚠ 화폐 교환소는 유저 호가라 「카오스 대비」와 「디바인 대비」가 서로 일치하지 않는다.
   그래서 화폐마다 **자기 기준 화폐**를 따로 갖는다. 파생 환산으로 비교하지 않는다.

같은 폴더의 poe_convert.py 를 계산 엔진으로 쓴다. 두 파일을 같이 두십시오.
데이터는 poe_currency.json 에 저장된다.

실행:  python poe_convert_gui.py        (콘솔 없이: pythonw poe_convert_gui.py)
"""
import os
import random
import re
import sys
import tkinter as tk
from tkinter import ttk, messagebox
from tkinter import font as tkfont

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

# 🔴🔴 **늦게 부르는 모듈을 여기서 미리 다 불러 둔다** (DF장 · 2026-08-08).
#    사용자가 제작 순서 탭에서 **「조건 가져오기」**를 눌렀을 때 앱이 통째로 죽었다 —
#
#        Failed to execute script 'poe_convert_gui_v02' due to unhandled exception:
#        Error -3 while decompressing data: incorrect header check
#        Failed to obtain/convert traceback!
#
#    이것은 우리 로직 오류가 아니라 **얼린 exe 의 늦은 불러오기**가 터진 것이다.
#    PyInstaller onefile 은 모듈을 exe 안 PYZ(zlib)에서 **그때그때 풀어서** 읽는데,
#    `_seq_cond_copy()` 의 `import copy` 는 **그 단추를 눌러야 처음** 불린다.
#    거기서 실패하면 Tk 가 오류를 찍으려고 `import traceback` 을 또 하고, 그것마저
#    같은 이유로 실패해서 **「Failed to obtain/convert traceback!」** 이 뜨고 앱이 죽는다.
#    (파이썬으로 돌리면 PYZ 가 없어 이 길이 아예 안 밟힌다 — 그래서 검사에 안 걸렸다.)
#
#    ⚠ 고치는 법은 **늦게 부르지 않는 것**이다. 함수 안의 `import` 는 그대로 둬도 되지만
#      (이미 불러 둔 것은 그냥 지나간다), **처음 부르는 자리가 실행 중이면 안 된다.**
#    ⚠ 새 모듈을 함수 안에서 부르게 되면 **여기에도 같이 적을 것.**
import collections            # noqa: F401  (defaultdict · Counter)
import copy                   # noqa: F401  🔴 조건 가져오기
import json                   # noqa: F401  🔴 카드 보상 색칠 (`card.reward_rich`)
import queue                  # noqa: F401  poe.ninja 진행 창
import random                 # noqa: F401  굴리기
import threading              # noqa: F401  poe.ninja 받기
import time                   # noqa: F401  제작 순서 진행 표시 (DI장)
import webbrowser             # noqa: F401  거래소 열기
try:                          # 자료가 없어도 앱은 떠야 하므로 감싸 둔다
    import poe_craft          # noqa: F401  시뮬레이터·제작 순서 로직
    import poe_db             # noqa: F401  카탈로그
except Exception:
    pass

try:
    import poe_ninja
except ImportError:
    poe_ninja = None

try:
    from poe_picker2 import pick_currency
except ImportError:                      # 피커가 없어도 나머지는 동작하게
    pick_currency = None

try:
    from poe_convert import (settle, best_bundle, load, save,
                             held_get, held_set, held_pop)
except ImportError:
    tk.Tk().withdraw()
    messagebox.showerror("파일 없음",
                         "poe_convert.py 를 찾을 수 없습니다.\n"
                         "이 파일과 같은 폴더에 두십시오.\n\n" + HERE)
    raise SystemExit(1)

FONT = "맑은 고딕"

BASE_CHAOS = "카오스"
BASE_DIV = "디바인"
BASES = [BASE_CHAOS, BASE_DIV]
BASE_ID = {BASE_CHAOS: "chaos", BASE_DIV: "divine"}   # 기준 화폐 → 웹 거래소 id
BASE_RANK = {BASE_DIV: 1, BASE_CHAOS: 2}              # 「요청」 정렬에서 기준끼리 묶는 순서
DIV_FALLBACK = 193.0        # 「디바인」 행이 없을 때만 쓰는 기본값

# 「거래처」 열 — 이 품목을 **어디서 바꾸나**. 둘 중 하나다.
#   화폐 교환소   인게임 목록에 이번 리그도 올라와 있다
#   웹 거래소     화폐 교환소가 안 다루거나 이번 리그에 꺼놓았다 → 웹에서 사람과 직접 거래
#
# 🔴 **둘 다인 품목은 없다.** 화폐 교환소가 생긴 뒤로는 거기서 바뀌는 것은 거기서만 거래된다.
#    (웹 거래소 목록에 이름이 남아 있어도 실제 거래는 화폐 교환소로 간다)
#
# 🔴 용어 — 둘은 서로 다른 곳이다
#   화폐 교환소   인게임. 파우스투스에게 골드 내고 주문을 건다 (클라이언트 표기 「화폐 교환」)
#   웹 거래소     홈페이지. 검색해서 파는 사람에게 귓속말한다
#                 ⚠ 웹 쪽에도 「아이템 대량 교환」이 따로 있다. 그래서 「교환」만으로는 안 갈린다
# 근거는 클라이언트의 CurrencyExchange 표 그 자체다 (poe1_data/build_venue.py → trade_venue).
VENUE_COL = ("venue", "거래처", 92, "w", None)

# 열 폭은 **실제 글자 폭을 재서** 정했다 (맑은 고딕 10 · 머리글은 9 bold).
#   품목        가장 긴 것 「공허의 시초 성유물 보관실 열쇠」 189px
#   받는 값      「123,456 카오스   (시세대로면 123,456)」 227px  ← 여기가 제일 자주 잘렸다
#   걸 묶음      「12,345 : 123,456」 96px · 머리글이 127px 라 머리글이 더 넓다
# 값과 머리글 중 넓은 쪽에 여백 16px 을 더한 값이다.
CALC_COLS = [
    ("name",   "품목",                205, "w", None),
    ("held",   "가지고 있는 화폐",    132, "e", "held"),
    ("bundle", "걸 묶음 (요청:보유)", 143, "e", None),
    ("sell",   "파는 화폐",            92, "e", None),
    ("got",    "받는 값",             243, "e", None),
    VENUE_COL,
]

# 환율 탭
# 보유량 열이 여기에도 있어야 한다. 계산 탭은 「보유한 것만」으로 걸러지므로
# 보유량 0 인 줄은 거기서 안 보이고, 그러면 보유량을 넣을 곳이 사라진다.
RATE_COLS = [
    ("name",        "품목",      205, "w", "name"),
    ("base",        "기준 화폐",   92, "w", "base"),
    ("chaos_ratio", "요청",       72, "e", "chaos"),
    ("rate",        "보유 화폐",   92, "e", "rate"),
    ("per",         "개당 기준",   92, "e", None),
    ("held",        "보유량",      76, "e", "held"),
    VENUE_COL,
]


# 유니크 탭 — poe_items.db 의 unique_item 표를 그대로 보여준다.
# 이 표는 poe1_data/build_unique_db.py 가 게임 클라이언트 + PoB 에서 만든다.
ALL = "전체"
# 0.9·0.10 판 아이템은 리그가 생기기 전 것이라 붙일 이름이 없다. 콤보에서 한 덩어리로 묶는다
PRE_LEAGUE = "리그 이전"
# 제작 탭 — craftofexile·poedb 처럼 「이 기본형·이 아이템 레벨에 무엇이 굴러가나」
# poe1_data/build_craft_mods.py 가 만든 craft_mod · craft_base 를 읽는다
# 🔴 **표 하나가 쓸 수 있는 폭의 상한.** 한 표만 쓰는 제작법(작업대·리그 제작)의
#    열 폭 합은 여기를 넘으면 안 된다 — 넘기면 메인창이 통째로 넓어진다 (AP장).
#    예전 접두·접미 한 표(구분+티어+요구+이름+효과+가중치+확률)의 폭 합에서 온 값이다.
FULL_W = 802

# 접두·접미는 **좌우 두 표**다 (AW장). 한 표를 반으로 접는 것이라 열을 줄였다 —
# 폭은 글자를 실제로 재서 정했다
#   「구분」   표 자체가 접두 아니면 접미다. 열로 또 적을 것이 없다
#   「가중치」 바로 옆 「확률」이 같은 이야기를 더 읽기 쉽게 한다
# ⚠ **효과를 맨 뒤로 옮겼다.** `_set_cols` 는 마지막 열만 늘리는데,
#   반으로 접어서 가장 아쉬워지는 것이 효과 글이기 때문이다 (한 쪽 239px · 전에는 430px).
#   창을 넓히면 양쪽이 같이 늘어난다.
# ⚠ 범위는 **글 안에** 들어 있다 (poedb 와 같은 모양). 숫자만 따로 적으면
#   negate·초당 환산 같은 변환을 안 거쳐 틀린 값이 나온다
# 폭 합 461 + 스크롤 막대 19 = 480. **둘이 960 이라 유니크 탭(967)을 안 넘는다.**
# ⚠ 티어 62 는 **「T10 / 13」이 들어가는 폭**이다. 52 로 잡았더니 화면에서 「T10 / 1」로
#   잘렸다 — 티어가 열 개를 넘는 계열(생명력 13티어)이 흔하다. 확률 61 도 같은 이유로,
#   굴러갈 것이 하나뿐이면 나오는 「100.00%」까지 담는 폭이다 (t_craft 가 잰다).
# ⚠ **「이름」만 일부러 안 담는다.** 가장 긴 것이 「- 아다만타이트 가죽」 119px 인데
#   다 담으려면 효과 글에서 40px 을 더 떼야 한다. 이름은 잘려도 무엇인지 알아볼 수 있어
#   효과 쪽에 폭을 줬다 (95% 는 그대로 담긴다).
SPLIT_COLS = [
    ("tier_s",   "티어", 62,  "center"),
    ("ilvl",     "요구", 36,  "e"),
    ("name_ko",  "이름", 80,  "w"),
    ("chance_s", "확률", 61,  "e"),
    ("text_1",   "효과", 222, "w"),
]
SPLIT_W = sum(c[2] for c in SPLIT_COLS)     # 461

# ── 🔴 접두·접미 화면을 craftofexile 계산기와 같은 모양으로 (BI장) ────────
# 저쪽 화면 (https://www.craftofexile.com/?game=poe1&b=46 … )
#
#   PREFIXES
#     TOTALS   All modifiers   46티어   45,500   43.876%
#     BASE     Tiers iLvl Weight Prefix% Weight%
#       회피 #% 증가        8  86  8000  17.582%  7.714%  ①
#       …
#       Total              46      45500 100.000% 43.876%
#     SHAPER / ELDER / CRUSADER / HUNTER / WARLORD / REDEEMER / VEILED / CRAFTED / DELVE / ESSENCE
#
# 🔴 **계열 하나가 한 줄**이다 (우리는 티어마다 한 줄이었다). 티어는 줄을 펼쳐서 본다 —
#    저쪽에 없는 것이고, 우리가 poedb 쪽 모양으로 갖고 있던 것을 잃지 않으려고 넣었다.
# ⚠ 두 백분율의 **분모가 다르다** (저쪽 화면에서 값을 맞춰 확인했다)
#      접두%  = 가중치 / **기본 구획**의 접두 가중치 합   (그래서 기본 구획 Total 이 100%)
#      전체%  = 가중치 / 기본 구획의 (접두+접미) 합
COE_COLS = [
    ("tiers",  "티어",  40, "center"),
    ("ilvl",   "요구",  40, "e"),
    ("weight", "가중치", 64, "e"),
    ("pct_a",  "접두%", 58, "e"),
    ("pct_w",  "전체%", 58, "e"),
    # 🔴 **같이 못 붙는 묶음에 번호를 매긴다** (저쪽 화면 맨 오른쪽의 그 숫자다).
    #    번호가 같으면 한 아이템에 **하나만** 붙는다. 한 번만 나오는 묶음은 번호가 없다
    # ⚠ 이름은 **「그룹」**이다 (EN장 · 사용자 지시) — 「무리」는 알아듣기 어렵다고 했다.
    #   ⚠ 열 폭은 40 그대로다 (두 글자라 「무리」와 같다)
    ("fam",    "그룹",  40, "center"),
]
COE_W = sum(c[2] for c in COE_COLS)          # 300
# 효과 글이 들어가는 나무 칸(#0)의 기본 폭
COE_TREE_W = 300

# 출처 구획 — 저쪽의 BASE / SHAPER / … / ESSENCE 와 **같은 차례**다.
#   코드 · 한글 이름 · 가중치를 보여주나
# ⚠ 「침입(INCURSION)」은 **우리 자료에 없다.** 지어내지 않고 뺐다
CRAFT_SRC = [
    ("base",        "기본",     True),
    ("shaper",      "쉐이퍼",   True),
    ("elder",       "엘더",     True),
    ("crusader",    "십자군",   True),
    ("basilisk",    "사냥꾼",   True),
    ("adjudicator", "전쟁군주", True),
    ("eyrie",       "대속자",   True),
    ("veiled",      "장막",     True),
    ("bench",       "작업대",   False),
    ("delve",       "탐광",     False),
    ("essence",     "에센스",   False),
    # 🔴 **자료 출처가 우리 클라이언트가 아닌 유일한 구획** (개발기록 CG~CI장).
    #    클라이언트에는 「어느 기본형에 붙나」가 없어 저쪽(craftofexile) 것을 가져왔다.
    #    우리가 검산할 수 없는 값이라 **이름에 출처를 적어 둔다** (사용자 지시).
    ("bestiary",    "야수 도감  ⟨출처 craftofexile⟩", False),
]
CRAFT_SRC_KO = {k: ko for k, ko, _w in CRAFT_SRC}
# 영향력 구획만 (기본 풀에 없는 것만 남기려고 따로 본다) · 저쪽 화면의 차례 그대로
CRAFT_SRC_INF = ["shaper", "elder", "crusader", "basilisk", "adjudicator", "eyrie"]
# 제작 탭에 들어가 있는 동안 쓰는 창 폭 (`_craft_widen` · 나오면 원래대로 되돌린다).
# **효과 글을 한 표였을 때만큼(430px) 되돌려 주는 폭**이다 —
#   효과 430 + 앞 열 239 + 스크롤 19 = 688  ×2 = 1,376  + 창 테두리·여백 31 = 1,407
# 화면이 좁으면 화면 크기에 맞춰 줄인다.
CRAFT_W = 1407
# 재료 줄(화석·에센스·영향력) 안내 라벨의 **못 박은 자리**.
# 🔴 안 박아 뒀더니 에센스를 거는 순간 라벨이 861px 이 되어 메인창 요구 폭이
#    991 → **1,337** 로 뛰었다 (2026-08-07 · AP장의 그 함정을 또 밟았다).
#    460 은 제일 넓은 재료 줄(화석)이 그래도 991 안에 남는 값이다.
MAT_LAB_W = 460

# 🔴 제작법 칩의 **아이콘** — craftofexile 처럼 그림을 같이 놓는다 (사용자 지시).
# 그림은 **우리 DB 것**이다 (`item.image` · 클라이언트에서 뽑아 둔 48x48 PNG 1,324개).
#   저쪽 이미지를 긁어 오지 않는다 — 우리가 이미 가진 자료로 된다.
# ⚠ **아이콘이 있는 제작법에만** 붙인다. 열둘에 다 붙이면 줄이 216px 늘어
#   815 → 1,031px 이 되고 그게 그대로 메인창을 끈다 (AP장). 여섯이면 991 안에 남는다.
# ⚠ 대응하는 화폐가 없는 것은 그냥 글자만 둔다 —
#   접두·접미(제작법이 아니다) · 작업대 · 엘드리치(총주교·포식자 화폐가 DB 에 없다) ·
#   야수 · 미궁 · 강령술사
CRAFT_ICON = {
    "화석":        "그을린 화석",
    "에센스":      "속삭이는 탐욕의 에센스",
    "영향력 엑잘": "쉐이퍼의 엑잘티드 오브",
    "타락 고정 속성": "바알 오브",
    "성유":        "검은빛 성유",
    "수확":        "야생 생기 결정",
}
# 48x48 을 셋으로 나눠 16px. 칩 글씨(9pt)와 키가 맞는다
ICON_DIV = 3

# 🔴 조합 확률을 낼 때 **무엇으로 굴리나** (CL장). `poe_craft.apply` 의 방법 이름이다.
# ⚠ 화석·에센스는 **위 재료 줄에서 고른 것**을 그대로 쓴다 — 여기서 또 고르게 하지 않는다.
#   안 골랐으면 못 굴린다고 적는다 (조용히 카오스로 바꿔치면 거짓말이 된다).
REQ_WAYS = [("chaos", "카오스 오브"), ("alchemy", "연금술의 오브"),
            ("alteration", "변화의 오브"), ("fossil", "화석"), ("essence", "에센스")]
# 🔴 **굴리기 전에 아이템 등급을 그 화폐에 맞춰 둔다** (`poe_craft.RULES` 의 `rarity`).
#    안 맞추면 `apply` 가 첫 줄에서 거절해 **확률이 0.00% 로 나온다** (한 번 그랬다).
#    카오스는 레어에, 변화는 매직에, 연금술·화석·에센스는 일반에 쓴다
REQ_RARITY = {"chaos": "rare", "alteration": "magic"}
# 몇 번 굴려 볼까 — 2,000 이면 1% 짜리도 ±0.4%p 안에 든다. 화면이 안 멎을 만큼이다
REQ_RUNS = 2000

# 장인의 작업대 — 「무엇을 얼마 내고 붙이나」. 굴러가는 게 아니므로 티어·확률·가중치가 없다
# 폭 합은 FULL_W(802)를 안 넘긴다 — 넘기면 메인창이 통째로 넓어진다 (AP장)
# ⚠ 격자 버튼에 들어가는 말이라 **짧아야 한다.** 「장인의 작업대」로 넣었더니 버튼이
#   35px 넓어져 조작 줄이 표보다 넓어졌다(t_mainw 가 잡았다). 온전한 이름은 안내줄에 적는다.
def _domain_of(tags):
    """기본형 태그 → 모드 도메인. 🔴 **기본형마다 굴러가는 모드 묶음이 다르다.**

        플라스크 → flask · 주얼 → jewel · 심연 주얼 → abyss_jewel · 팅크 → tincture

    ⚠ **개수로는 못 가린다.** `default` 태그가 붙은 모드가 어느 도메인에나 있어
      엉뚱한 도메인으로도 100줄쯤 나온다 (갑옷에 jewel 도메인을 물리면 118줄).
      한글 등급 이름이 아니라 **태그**로 가린다 — 이름은 바뀔 수 있고 태그는 클라이언트 값이다.
    """
    if "abyss_jewel" in tags:
        return "abyss_jewel"
    if "jewel" in tags:
        return "jewel"
    if "flask" in tags:
        return "flask"
    if "tincture" in tags:
        return "tincture"
    return "item"


# 제작법 격자 버튼의 첫 칸. **접두·접미를 한 칸으로 묶었다** — 화면이 좌우 두 표라
# 「접두만·접미만」을 따로 고를 일이 없어졌다 (예전 「구분」 콤보의 전체·접두·접미 셋을 대신한다)
AFFIX = "접두·접미"
# 🔴 **엘드리치 고정 속성** — 접두/접미가 아니라 **암시**라 `implicit_mod` 표에 따로 있다
#    (AZ장에서 뽑아 두고 화면에 안 붙이고 있었다).
# 🔴 이름을 **「세계 포식자 · 작열의 총주교」**로 바꿨다 (DM장 · 사용자 지시) —
#    「엘드리치」는 우리가 묶어 부른 말이고, 게임에 뜨는 이름은 그 둘이다
#    (`implicit_mod.force` 가 들고 있는 바로 그 두 낱말이다).
#    ⚠ 글씨가 48 → 151px 이라 **칩 줄이 한 줄에 안 들어간다** — 줄이 넘치면
#      둘째 줄로 흘리게 했다 (`craft_mode_fold` · `cr_gen_row2`)
ELDRITCH = "세계 포식자 · 작열의 총주교"
# 🔴 **엘드리치만 그림이 둘**이다 (DM장) — 세계 포식자 · 작열의 총주교.
#    이름 차례와 그림 차례를 맞춘다.
#    🔴 **그 둘의 상징 그림**을 쓴다 (DP장 · 사용자가 위키 자리를 짚어 줬다) —
#      `ui_icon` 의 `eater`·`exarch` (poewiki 퀘스트 아이콘 · `build_ui_icons.py`).
#      클라이언트에는 낱장이 없고 묶음 그림뿐이라 거기서는 못 잘랐다
# 🔴 **칩 안에서 그림과 이름을 짝지어 놓는다** (DV장 · 사용자 지시) —
#    「(상징) 세계 포식자 · (상징) 작열의 총주교」. 예전에는 상징 둘을 한 장으로 붙여
#    앞에 몰아 놓았는데(「(상징)(상징) 세계 포식자 · 작열의 총주교」) **어느 상징이
#    어느 쪽인지 알 수가 없었다.**
#    ⚠ 이 갈래만 칩이 라디오버튼이 아니라 **칸(Frame)**이다 (`_chip_multi`) —
#      Tk 단추는 그림을 하나만 받기 때문이다.
CRAFT_PARTS = {ELDRITCH: (("eater", "세계 포식자"), ("exarch", "작열의 총주교"))}
# 🔴 **타락 암시** — 바알의 오브가 붙이는 암시 (`vaal_implicit` · 280개).
#    ⚠ 확률은 「붙었을 때 그것이 나올 몫」이다. **바알의 오브를 쓰면 얼마**가 아니다 —
#      결과 갈래(그대로 / 레어로 / 암시 / 소켓)의 확률표가 클라이언트에 없다.
VAAL = "타락 고정 속성"
BENCH = "작업대"
ESSENCE = "에센스"
FOSSIL = "화석"
# 🔴 **영향력 엑잘** — 쉐이퍼의 엑잘티드 오브 … 여섯 (2026-08-07).
#    저쪽은 제작법을 **여섯 칸으로 늘어놓지만**(Shaper's / Elder's / … Exalted Orb)
#    우리는 한 칸 + 콤보로 뒀다 — 격자 줄에 여섯을 더하면 제작 탭 조작 줄이 창을 끈다
#    (AP장). 화석 칩 21개를 콤보로 접은 것과 같은 처리다 (CD장).
INFEX = "영향력 엑잘"
OIL = "성유"
# 접두·접미가 아닌 것들 — 굴러가는 게 아니라 「이걸 쓰면 이게 붙는다」다
BEAST = "야수"
HARVEST = "수확"
# 🔴 **아이템이 아닌 그림** (DO장 · 사용자 지시 — 「야수 버튼에도 이 이미지」).
#    야수 도감의 새 두개골 표식은 **화폐가 아니라 UI 그림**이라 `item` 표에 없다.
#    클라이언트 묶음 그림에서 잘라 `ui_icon` 표에 담아 뒀다 (`build_ui_icons.py`).
CRAFT_ICON_UI = {BEAST: "beast"}
LAB = "미궁"
# ⛔ **강령술사(무덤 제작)는 화면에서 뺐다** (2026-08-07 · CK장 · 사용자 지시).
#    Necropolis 는 **3.24 · 2024-03-29 ~ 2024-07-23** 으로 끝난 리그다 (poewiki).
#    지금은 3.29 「Curse of the Allflame」이라 **무덤 제작을 할 수 없다** —
#    이 프로그램의 제작 탭은 「지금 내가 할 수 있는 것」을 보는 화면이므로 뺀다.
#    ⚠ `necro_mod` 표(189줄)는 **DB 에 그대로 둔다** — 자료가 틀린 게 아니라
#      지금 못 쓰는 것뿐이다. 되살리려면 여기에 상수 한 줄과 `LEAGUE_MODES`·
#      `SEARCH_ONLY`·`CRAFT_MODES`·`craft_refresh` 의 짝만 되돌리면 된다
# 🔴 **화석·에센스도 여기서 빠졌다** (화석 CD장 · 에센스 CE장) — 그쪽은 사정이 다르다.
#    목록을 보여주는 리그 제작이 아니라 craftofexile 의 Calculator 처럼
#    **접두·접미 표를 다시 계산하는** 화면이 됐다
LEAGUE_MODES = (BENCH, OIL, BEAST, HARVEST, LAB)
# 거를 잣대가 아예 없어 **검색만** 쓰는 모드들 (등급 칸까지 잠근다)
SEARCH_ONLY = (OIL, BEAST, HARVEST, LAB)
# 🔴 **기본형까지 골라야 하는 모드** — 접두·접미 · **화석·에센스·영향력 엑잘** ·
#    엘드리치 암시 · 타락 암시.
#    「이 기본형에 무엇이 굴러가나」라서 부위·계열·기본형·아이템 레벨이 다 뜻이 있다.
BASE_MODES = (AFFIX, FOSSIL, ESSENCE, INFEX, ELDRITCH, VAAL)
# 🔴 **접두·접미 표를 쓰는 제작법** — 셋 다 그 표를 **다시 계산할 뿐** 화면은 같다
#    화석    가중치를 바꾼다 (막힌 줄은 사라지고 밀린 줄에는 ×10)
#    에센스  보장 모드의 **무리를 뺀다** (46/45,500 → 33/32,500)
#    영향력 엑잘  **그 영향력 풀만** 굴러간다 (분모가 그 구획이 된다)
AFFIX_LIKE = (AFFIX, FOSSIL, ESSENCE, INFEX)
# 재료를 고르는 줄이 따로 붙는 제작법 (화석 콤보 · 에센스 콤보 · 영향력 콤보)
MAT_MODES = (FOSSIL, ESSENCE, INFEX)
# 제작법 격자 버튼에 놓이는 차례 — 표를 다시 계산하는 것들을 앞에 모으고,
# 그 뒤에 암시 둘(엘드리치·타락), 마지막이 목록을 보여주는 리그 제작이다
CRAFT_MODES = (AFFIX, FOSSIL, ESSENCE, INFEX, ELDRITCH, VAAL) + LEAGUE_MODES

# 태그 칩 — craftofexile 의 그 칩이다. `craft_mod.tags`(ImplicitTagsKeys · AV장)로 거른다.
# 🔴 **한글 이름은 손으로 적은 것이다.** 클라이언트 `Tags` 표에는 Id 만 있고 표시 이름이
#    없다. `SLOT_KO`·`KIND` 와 같은 처리 — 근거가 클라이언트가 아니므로 한 곳에 모아 둔다.
# ⚠ 칩을 여럿 켜면 **다 가진 모드만** 남는다(AND). 「화염+저항」처럼 좁혀 가라고 만든 것이라
#   「화염 아니면 냉기」로는 안 걸린다. 그런 것은 검색어가 낫다.
# 🔴 **저쪽만큼 스물셋으로 늘렸다** (CN장 · 2026-08-07). 예전에는 열넷을 손으로 골랐다.
#    저쪽 차례(영문 가나다) 그대로다 — 자료는 처음부터 다 있었다 (`craft_mod.tags`).
# 🔴 **칩 하나가 세 갈래**다 — 안 씀 / **있어야** / **없어야**(`¬`).
#    저쪽은 「Non-」 칩 열일곱을 **줄 하나에 더** 늘어놓는데, 우리 창은 991px 이라
#    그 줄을 더하면 창을 끈다 (AP장). 같은 칩의 두 번째 상태로 접었다 —
#    덤으로 저쪽에 Non- 가 없는 여섯(상태이상·오라·출혈·피해·젬·저항)도 제외할 수 있다.
CRAFT_TAGS = [
    ("ailment", "상태이상"), ("attack", "공격"), ("attribute", "능력치"),
    ("aura", "오라"), ("bleed", "출혈"), ("caster", "시전"),
    ("chaos", "카오스"), ("cold", "냉기"), ("critical", "치명타"),
    ("damage", "피해"), ("defences", "방어"), ("drop", "획득"),
    ("elemental", "원소"), ("fire", "화염"), ("gem", "젬"),
    ("life", "생명력"), ("lightning", "번개"), ("mana", "마나"),
    ("minion", "소환수"), ("physical", "물리"), ("resistance", "저항"),
    ("speed", "속도"),
    # 영향력(엘더·쉐이퍼 …) 전용 모드만 보기. 「영향력」 콤보로 붙인 것들이 여기 걸린다
    ("influence_mod", "영향력"),
]
# 한 줄에 몇 개까지 놓나 — 스물셋을 한 줄에 두면 1,150px 이라 창을 끈다 (AP장)
TAGS_PER_ROW = 12
# 칩의 세 갈래
TAG_OFF, TAG_ON, TAG_NOT = 0, 1, 2

# 능력치 계열 — 「이 갑옷이 힘 베이스인가 민첩 베이스인가」.
# `craft_base.tags` 의 `str_int_armour` 같은 태그에서 읽는다 (클라이언트 값이다).
# ⚠ **방어구·방패에만 있다** (464종). 무기·장신구는 이런 태그가 없어 빈칸이 된다 —
#   요구 능력치가 태그가 아니라 기본형마다 따로 적혀 있기 때문이다.
ATTR_KO = [("str", "힘"), ("dex", "민첩"), ("int", "지능")]
_ATTR_RX = re.compile(r"^((?:str|dex|int)(?:_(?:str|dex|int))*)_(?:armour|shield)$")

# 영향력 — 엘더·쉐이퍼 … 가 붙은 기본형에만 굴러가는 모드가 따로 있다 (1,670개).
# 🔴 **한글 이름은 지어낸 것이 아니다.** 클라이언트의 모드 이름이 「엘더의」·「대속자의」라
#    거기서 그대로 가져왔다 (내부 태그는 eyrie·basilisk 처럼 한글명과 안 닮았다).
# 모드는 `boots_elder:800,default:0` 처럼 **부위_영향력** 태그로 가려진다 —
# 그 태그를 기본형 태그에 얹으면 굴러가는 것으로 바뀐다 (poe_db.influence_tags).
INF_NONE = "없음"
# 🔴 **여섯을 한꺼번에 얹어 보는 자리.** 태그 칩 「영향력」을 켜면 여기로 자동으로 옮긴다 —
#    영향력을 안 고른 채로 그 칩만 켜면 **표가 통째로 빈다** (그 모드들은 가중치가 0 이다).
#    ⚠ 실제 아이템에는 영향력이 둘까지만 붙는다. 여섯을 얹은 확률은 「무엇이 있나」를
#      보는 값이지 실제 확률이 아니다 — 안내줄에 그렇게 적는다.
INF_ALL = "전체"
INFLUENCES = [("elder", "엘더"), ("shaper", "쉐이퍼"), ("crusader", "십자군"),
              ("eyrie", "대속자"), ("basilisk", "사냥꾼"), ("adjudicator", "전쟁군주")]

# 능력치 계열 콤보에 놓이는 차례 (없는 것은 안 띄운다)
ATTR_ORDER = ["힘", "민첩", "지능", "힘·민첩", "힘·지능", "민첩·지능", "힘·민첩·지능"]

# 엘드리치 암시 — 근원(작열의 총주교 · 세계 포식자) · 요구 레벨 · 확률 · 효과
# 폭 합은 FULL_W(802) 안이다
# 🔴 **티어와 화폐를 같이 적는다** (EJ장 · 사용자 지시) — 「어느 화폐 써서 몇 티어인지」.
#    티어는 `no_tier_N_eldritch_implicit` 태그이고, 화폐 이름은 클라이언트에서 읽는다.
# 🔴 **표가 좌우 둘이 되면서 「근원」 열을 없앴다** (EK장 · 사용자 지시) —
#    왼쪽이 작열의 총주교, 오른쪽이 세계 포식자라 **머리글이 그 말을 한다.**
#    ⚠ 폭 합은 접두·접미 한 쪽(COE 300 + 나무 300 = 600)과 같은 자리에 든다 —
#      40+134+40+56+330 = 600. 효과는 마지막 열이라 창이 넓으면 `_fit_last` 가 늘린다
ELDRITCH_COLS = [
    ("tier_s",   "티어", 40,  "center"),
    ("cur_ko",   "화폐", 134, "w"),
    ("ilvl",     "요구", 40,  "e"),
    ("chance_s", "확률", 56,  "e"),
    ("text_1",   "효과", 330, "w"),
]
# 타락 암시 — 티어 · 요구 레벨 · 가중치 · 몫 · 효과. 폭 합은 FULL_W(802) 안이다
# ⚠ **계열(ModType)은 안 띄운다.** 영문 id 뿐이라 화면에 그대로 내면 영어가 샌다 —
#   티어(「T2 / 3」)가 같은 것을 묶어 주므로 볼 것이 없어지지도 않는다
VAAL_COLS = [
    ("tier_s",   "티어", 62,  "center"),
    ("ilvl",     "요구", 44,  "e"),
    ("weight",   "가중치", 52, "e"),
    ("chance_s", "몫",   56,  "e"),
    ("text_1",   "효과", 566, "w"),
]


# ── 시뮬레이터 탭 (4단계) ──────────────────────────────────────────────
# 🔴 **제작 방법의 한글 이름을 지어내지 않는다.** 여기 적는 것은 **영문 아이템 이름**뿐이고
#    한글은 게임 클라이언트(`client_item.ko`)에서 읽어 온다. 로직(`poe_craft.py`)은
#    영어 id 로만 도므로 이 표가 로직과 화면 사이의 유일한 다리다.
SIM_ITEM_EN = {
    "transmute":    "Orb of Transmutation",
    "alteration":   "Orb of Alteration",
    "augmentation": "Orb of Augmentation",
    "regal":        "Regal Orb",
    "alchemy":      "Orb of Alchemy",
    "chaos":        "Chaos Orb",
    "exalted":      "Exalted Orb",
    "scour":        "Orb of Scouring",
    "annul":        "Orb of Annulment",
    "divine":       "Divine Orb",
    "blessed":      "Blessed Orb",
    "vaal":         "Vaal Orb",
    "fracturing":   "Fracturing Orb",
    "woke":         "Awakener's Orb",
    # 🔴 클라이언트 이름은 **`Orb of Dominance`** 다 (「지배의 오브」 ·
    #    `Metadata/Items/Currency/CurrencyUpgradeInfluenceMod` · CX장).
    #    `Maven's Orb` 는 웹 거래소 쪽 이름이라 `client_item` 에서 못 찾았다 —
    #    그래서 여태 `SIM_ITEM_ID` 우회로 이름을 가져오고 있었다
    "maven":        "Orb of Dominance",
    # 🔴 **각인** (CX장) — 야수 제작으로 뜨는 사본 (`CurrencyImprint` · 「각인」)
    "imprint":      "Imprint",
    "veiled":       "Veiled Exalted Orb",
    "veiledchaos":  "Veiled Chaos Orb",
    # 화석은 **공명기에 넣어** 쓴다. 버튼 이름은 클라이언트 이름의 **마지막 낱말**을 쓴다
    # (「초기형 혼돈 공명기」 → 「공명기」). 지어낸 말이 아니다
    # 🔴 **연금술이 아니라 혼돈이다** (DA장). 연금술 공명기는 3.20 부터 **무자비 전용**이라
    #    지금 리그에서는 안 나온다 — 우리 웹 거래소 `item` 표에도 혼돈 넷만 있다
    "fossil":       "Primitive Chaotic Resonator",
    # 🔴 5단계에서 더한 것 (BJ장). 여기도 **영문 이름만** 적고 한글은 클라이언트에서 읽는다
    "essence":      "Deafening Essence of Woe",     # → 마지막 낱말 「에센스」
    # 🔴 **촉매(기폭제)** — 퀄리티를 올린다. 어느 기폭제냐는 재료 콤보에서 고른다
    "catalyst":     "Turbulent Catalyst",           # → 마지막 낱말 「기폭제」
    "shaper":       "Shaper's Exalted Orb",
    "elder":        "Elder's Exalted Orb",
    "crusader":     "Crusader's Exalted Orb",
    "basilisk":     "Hunter's Exalted Orb",
    "eyrie":        "Redeemer's Exalted Orb",
    "adjudicator":  "Warlord's Exalted Orb",
}
# ⚠ 클라이언트 `BaseItemTypes` 에 한국어가 안 붙은 것이 하나 있다 (지배의 오브).
#   그때는 웹 거래소 표(`item`)에서 받는다 — 둘 다 공식 표기다
SIM_ITEM_ID = {}
# 🔴 아이템이 아니라 **장치·동작**이라 어느 표에도 이름이 없는 둘. 게임 화면의 말을 쓴다
#    (작업대 = 장인의 작업대 · 개봉 = 가려진 모드를 여는 그 동작)
# 🔴 「재조합」은 **화폐가 아니라 기지(Kingsmarch)의 제작대**라 `client_item` 에 없다.
#    이름은 사용자가 찍어 준 인게임 화면에서 옮겨 적은 것이다 (CP·CQ장).
# 🔴 「각인 복구」도 아이템이 아니라 **동작**이다 — 클라이언트 설명 글의 낱말을 그대로 썼다
#    (「원본을 대상으로 각인된 아이템을 **복구**합니다」 · `restore_imprint` · CX장)
SIM_KO_FIXED = {"bench": "작업대", "unveil": "개봉", "recomb": "재조합",
                "restimprint": "각인 복구",
                # 🔴 수확 「〈태그〉 재련」 (DY장) — 화폐 아이템이 아니라 제작대라
                #    클라이언트 이름이 없다. `bench`·`recomb` 와 같은 처리다
                "harvest": "수확"}
# 🔴 `poe_craft.can()` 이 모르는, **화면이 창을 여는** 방법 (CS장).
#    `can()` 은 아이템 하나만 보는 자라 아이템 둘짜리를 물어볼 수가 없다 —
#    그래서 화면이 `can_recomb()` 로 따로 묻는다. 버튼 잠그는 자리도 거기다.
SIM_WINDOW_ONLY = ("recomb",)
# 🔴 **재료를 고르는 창 넷** (DA장 · 사용자 지적 ①③⑥). 단추를 누르면 굴리는 게 아니라
#    **창이 뜬다** — 거기서 무엇을 담을지 고르고 [적용]을 눌러야 굴러간다.
#    ⚠ `SIM_WINDOW_ONLY` 와는 다른 것이다. 저쪽은 「`can()` 이 판정을 못 하는 것」이고
#      이쪽은 「굴리기 전에 **재료를 골라야** 하는 것」이다. 잠그는 규칙도 서로 다르다
SIM_MAT_WIN = ("fossil", "essence", "bench", "catalyst")
# 영향력 엑잘 여섯은 **짧은 이름**으로 적는다. 온전한 이름(「엘더의 엑잘티드 오브」)을
# 여섯 개 늘어놓으면 그 줄만 900px 이 넘어 메인창을 끌고 간다 (AP장 · t_mainw 가 잰다).
SIM_SHORT = dict(INFLUENCES)
# 격자 버튼 — 줄마다 머리말 + 방법들. 줄을 셋으로 나눈 것도 폭 때문이다

# ── 제작 순서 탭 (7단계 · craftofexile Simulator) ──────────────────────
# 🔴 저쪽 화면과 **같은 낱말**을 쓴다. 한글은 게임·클라이언트 말로 옮긴다.
#      Simulation sequence configuration → 순서 짜기
#      Results per step                 → 단계별 결과
#      Costs per success                → 하나 얻는 데 쓰는 재료 (개수만 · DD장)
#      Successfully generated items     → 만들어진 아이템
#      Instructions                     → 사람이 읽는 차례
SEQ_MODES = ("순서", "결과", "아이템", "차례")
# 방법 갈래. 저쪽 METHOD 첫 칸(Basic currency · Essence · Bench crafting …)이다.
# ⚠ **우리 `poe_craft.apply()` 가 실제로 굴리는 것만** 넣는다. 야수·수확은 잠겨 있으므로
#   목록에도 안 올린다 (골라 놓고 못 돌면 그게 거짓말이다)
# 🔴 **지배의 오브·각인은 CX장에서 만들었으니 여기에도 올린다** (CY장 · 사용자가 이 탭에서
#    찾다가 못 찾았다). 시뮬레이터 탭에만 붙이고 이 탭을 안 고친 것이 빠뜨림이었다.
#    ⛔ **각성자의 오브·재조합은 여전히 안 올린다** — 둘 다 **아이템이 둘** 필요해서
#      창에서 짝을 골라야 한다. 순서는 혼자 도는 것이라 넣을 자리가 없다 (CS장)
SEQ_CHECK = "조건 확인"
SEQ_CATS = [
    ("basic",     "기본 화폐", ("transmute", "alteration", "augmentation", "regal",
                              "alchemy", "chaos", "exalted", "scour", "annul",
                              "divine", "blessed", "vaal", "fracturing",
                              "veiled", "veiledchaos", "maven")),
    # 🔴 각인 — 사본을 떠 두고 되돌린다. 순서에서 **「굴려 보고 아니면 되돌리기」**가 된다
    ("imprint",   "각인",     ("imprint", "restimprint")),
    ("influence", "영향력",   ("elder", "shaper", "crusader", "eyrie",
                              "basilisk", "adjudicator")),
    ("fossil",    "화석",     ("fossil",)),
    ("essence",   "에센스",   ("essence",)),
    ("bench",     "작업대",   ("bench",)),
    ("catalyst",  "촉매",     ("catalyst",)),
    ("check",     SEQ_CHECK,  ()),
]
# 세는 조건의 한글 이름. 🔴 `poe_craft.COUNTERS` 의 열쇠와 **하나씩 짝**이다 —
# 로직에 한글을 안 넣기로 해서 여기서 옮긴다 (`SIM_WHY` 와 같은 처리).
SEQ_COUNT_KO = [
    ("open_prefix",   "빈 접두 자리"),
    ("open_suffix",   "빈 접미 자리"),
    ("open_affix",    "빈 자리"),
    ("n_prefix",      "접두 수"),
    ("n_suffix",      "접미 수"),
    ("n_affix",       "모드 수"),
    ("n_inf_prefix",  "영향력 접두 수"),
    ("n_inf_suffix",  "영향력 접미 수"),
    ("n_inf_affix",   "영향력 모드 수"),
    ("n_attack",      "공격 모드 수"),
    ("n_non_attack",  "공격이 아닌 모드 수"),
    ("n_caster",      "시전 모드 수"),
    ("n_non_caster",  "시전이 아닌 모드 수"),
    ("veiled_prefix", "가려진 접두 수"),
    ("veiled_suffix", "가려진 접미 수"),
    ("quality",       "아이템 퀄리티"),
    ("n_crafted",     "작업대 모드 수"),
    ("n_fractured",   "굳은 모드 수"),
]
# 🔴 **조건 묶음을 몇 겹까지 겹칠 수 있나** (화면 쪽 사정이다).
#    로직(`poe_craft.Cond.test`)은 되짚어 부르므로 깊이 제한이 없다. 막는 것은 폭 때문이다 —
#    한 겹 들어갈 때마다 줄이 22px 밀리고 조건 콤보를 3글자씩 줄여 메운다. 넷을 넘기면
#    콤보가 읽을 수 없이 좁아진다 (AP장 · `t_seqsim` 이 제일 깊은 줄의 폭을 잰다).
SEQ_MAX_DEPTH = 4
SEQ_OK_KO = [("continue", "다음 단계"), ("end", "끝낸다"), ("goto", "몇 단계로")]
SEQ_FAIL_KO = [("loop", "되풀이"), ("restart", "처음부터"), ("goto", "몇 단계로")]
# 단계별 결과 표 · 비용 표. 폭 합은 FULL_W(802) 안이다
SEQ_STEP_COLS = [
    ("no",     "단계", 44,  "center"),
    ("method", "방법", 190, "w"),
    ("tried",  "돌린 수", 66, "e"),
    ("passed", "통과", 60,  "e"),
    ("pct",    "비율", 62,  "e"),
    ("ratio",  "몇 번에 한 번", 84, "e"),
    ("cond",   "조건", 280, "w"),
]
# 🔴 **카오스·디바인 두 열은 뺐다** (DD장 · 사용자 지적) — 화폐 시세는 리그 내내
#    움직여서 숫자로 박아 두면 곧 거짓이 된다. **몇 개 쓰나**만 남긴다
SEQ_COST_COLS = [
    ("name",   "쓴 것", 300, "w"),
    ("used",   "하나 얻는 데 (평균 개수)", 150, "e"),
    ("total",  "전체에서 쓴 개수", 130, "e"),
]
SEQ_ITEM_COLS = [
    ("no",     "번호", 44,  "center"),
    ("gen_ko", "구분", 52,  "center"),
    ("tier_s", "티어", 62,  "center"),
    ("name_ko", "이름", 108, "w"),
    ("text_1", "효과", 430, "w"),
]

SIM_ROWS = [
    ("기본",   ("transmute", "alteration", "augmentation", "regal",
                "alchemy", "chaos", "exalted")),
    ("그 밖",  ("scour", "annul", "divine", "blessed", "vaal",
                "fracturing", "woke", "maven")),
    # 굴리는 게 아니라 **재료를 골라** 쓰는 것들 (5단계 · BJ장)
    # 🔴 「재조합」도 여기다 (8단계 · CS장) — 굴리는 화폐가 아니라 **골드·마법 가루를 쓰는
    #    제작대**다. 저쪽도 화폐 줄이 아니라 구획(actions) 쪽에 뒀다 (`acode=recombinate`).
    #    ⚠ 이 줄은 603px 이라 여덟째 단추를 놓아도 위 조작 줄(902)을 안 넘는다 (AP장 · 재 봤다)
    ("재료",   ("fossil", "essence", "bench", "catalyst", "veiled", "veiledchaos",
                "unveil", "recomb", "imprint", "restimprint",
                # 🔴 **수확** (DY장) — 「〈태그〉 속성을 포함하는 재련」 열일곱
                "harvest")),
    ("영향력", ("elder", "shaper", "crusader", "eyrie", "basilisk", "adjudicator")),
]
# 🔴 **못 쓰는 이유를 한글로 옮기는 표는 화면 쪽에 있다.** `poe_craft.can()` 은 영어 코드만
#    돌려준다 (`need_rarity_magic` · `no_open_any` …) — 로직에 한글을 안 넣기로 했기 때문이다.
#    ⚠ 뒤에 값이 붙는 것들(`need_ilvl_68` · `class_cannot_influence`)은 `sim_why()` 가 쪼갠다.
SIM_WHY = {
    "unknown_method": "모르는 방법입니다",
    "corrupted":      "타락한 아이템에는 못 씁니다",
    "unique":         "유니크에는 못 씁니다",
    "need_affixes_1": "붙어 있는 모드가 없습니다",
    "no_rollable_implicits": "굴릴 고정 속성이 없습니다",
    "not_implemented": "아직 안 만들었습니다 (5단계)",
    "no_fossil": "화석을 먼저 담으십시오",
    # 5단계 (BJ장)
    "no_essence": "에센스를 먼저 고르십시오",
    # 🔴 수확 (DY장)
    "no_harvest_tag": "수확 재련의 갈래를 고르십시오",
    # 🔴 맞바꾸기가 물러나는 자리 셋 (ED장) — 조용히 아무 일도 안 하면 안 된다
    "no_harvest_swap": "맞바꿀 원소를 고르십시오",
    "no_swap_source": "바꿀 속성이 이 아이템에 없습니다",
    "no_swap_target": "바꿔 넣을 같은 등급의 속성이 없습니다",
    "no_mod_with_tag": "이 기본형에는 그 갈래로 굴러갈 모드가 없습니다"
                       " (그래서 인게임에서도 그 재련을 못 씁니다)",
    "no_bench_mod": "작업대 제조법을 먼저 고르십시오",
    "no_unveil_choice": "고른 것이 없습니다",
    # 🔴 다중 제작(메타모드)을 걸면 셋까지다 (DX장)
    "already_crafted": "작업대 모드가 한도까지 찼습니다"
                       " (「제작 속성 부여 최대 3개 보유 가능」을 걸면 셋까지입니다)",
    # 🔴 메타모드가 붙어 있으면 화석·에센스를 못 쓴다 (DX장 · craftofexile /metamods)
    "metamod_blocks": "메타모드가 붙어 있으면 화석·에센스를 못 씁니다"
                      " (접두어/접미어 변경 불가 · 공격/시전 속성 부여 불가)",
    "no_veiled": "가려진 모드가 없습니다",
    "same_family": "같은 그룹이 이미 붙어 있습니다",
    "no_mod_to_fracture": "굳힐 모드가 없습니다",
    "nothing_to_annul": "지울 수 있는 모드가 없습니다 (굳은 것은 안 지워집니다)",
    # 촉매 (BP장) — 공식 문구는 「반지나 목걸이, 허리띠에」 · 「중첩 개수 1/20」이다
    "no_catalyst": "촉매를 먼저 고르십시오",
    "catalyst_needs_jewellery": "촉매는 반지·목걸이·허리띠에만 씁니다",
    "quality_full": "퀄리티가 이미 20%입니다",
    # 8단계 — **아이템 둘** (CO·CQ·CS장)
    "no_other_item": "파괴할 아이템을 고르십시오",
    "other_class_differs": "아이템 종류가 같아야 합니다",
    "other_not_influenced": "제물에 영향력이 없습니다",
    "same_influence": "두 아이템의 영향력이 같습니다",
    # 재조합기 (CQ·CS장) — 등급 목록은 클라이언트 `RecombinableClasses` 26개다
    "class_not_recombinable": "이 부위는 재조합이 안 됩니다"
                              " (정해진 스물여섯 등급만 됩니다)",
    "no_recomb_class_data": "재조합 가능 등급 표가 없습니다 —"
                            " poe1_data/build_recomb_classes.py 로 만드십시오",
    "class_differs": "두 아이템의 부위가 같아야 합니다",
    "no_mods_at_all": "두 아이템 다 붙어 있는 모드가 없습니다",
    # 9단계 — 지배의 오브 · 각인 (CX장 · 클라이언트 설명 글이 근거다)
    "class_not_allowed": "갑옷·장화·장갑·투구에만 쓸 수 있습니다",
    "need_inf_affixes_2": "영향을 받은 속성이 2개 이상 부여된 아이템에만 씁니다",
    "no_imprint": "먼저 「각인」으로 사본을 떠 두십시오",
    # `apply` 가 **성공하면서** 돌려주는 이유 (막힌 게 아니라 알려 주는 것이다)
    "maven_reroll_only": "영향을 받은 속성 1개를 제거했습니다."
                         " 올릴 속성이 이미 고양된 것이라 수치만 무작위로 바뀝니다"
                         " (우리 모형은 값을 안 굴립니다)",
    "maven_no_upgrade": "영향을 받은 속성 1개를 제거했습니다."
                        " 올릴 자리를 못 찾아 승급은 안 했습니다",
}
SIM_RARITY_KO = {"normal": "일반", "magic": "매직", "rare": "레어", "unique": "유니크"}
SIM_FLAG_KO = {"influence": "영향력", "upgrade": "레어로 올리기", "veiled": "장막",
               "corrupt": "타락", "fracture": "분열", "aspect": "상(aspect)"}
SIM_STATE_KO = {"influenced": "영향력", "eldritched": "엘드리치", "fractured": "분열",
                "corrupted": "타락", "woke": "영향력 하나", "dominance": "엘드리치",
                "dualeldritch": "엘드리치 둘"}
SIM_OPEN_KO = {"any": "빈 자리", "prefix": "빈 접두 자리", "suffix": "빈 접미 자리"}
# 시뮬레이터 표 — 지금 붙어 있는 모드. 폭 합 716 (+스크롤 19) 로 FULL_W(802) 안이다
# 🔴 「구분」이 52 → **116** 이 됐다 (DA장 · 사용자 지적 ⑦) — 이 열이 이제 **출처**까지
#    적는다 (「접두 · 쉐이퍼」·「접미 작업대」). 52 로 두면 「접두 작」에서 잘린다.
#    ⚠ 늘린 만큼 표의 요구 폭이 커진다 — 그래도 802 안이고, 넘치는 것은 `_fit_last` 가
#      맡는 마지막 열(효과)뿐이라 탭 폭은 안 바뀐다 (t_simui 가 946 을 잰다)
SIM_COLS = [
    ("gen_ko",  "구분", 116, "center"),
    ("tier_s",  "티어", 62,  "center"),
    ("name_ko", "이름", 108, "w"),
    ("text_1",  "효과", 430, "w"),
]
# 희귀도마다 글자 색이 다르다 — 인게임과 같은 색이라 한눈에 갈린다
SIM_RARITY_FG = {"normal": "#000000", "magic": "#3C64FF", "rare": "#9A8A00",
                 "unique": "#AF6025"}


def _attr_of(tags):
    """기본형 태그 → 「힘·지능」. 해당 없으면 빈 글자."""
    ko = dict(ATTR_KO)
    for t in tags:
        m = _ATTR_RX.match(t)
        if m:
            return "·".join(ko[a] for a in m.group(1).split("_"))
    return ""

# ⛔ **`ESSENCE_COLS` 는 없앴다** (2026-08-07 · CE장) — 에센스는 이제 목록 표가 아니라
#    접두·접미 표를 다시 계산하는 제작법이다 (`FOSSIL_COLS` 와 같은 처리 · CD장).
#    보장 모드 글은 고르는 콤보와 안내줄에 실려 있다 (`craft_essence_load`).
# ⛔ **화석 목록 표는 없앴다** (2026-08-07) — 제작법 「화석」이 이제 craftofexile 의
#    Calculator 처럼 **접두·접미 표를 다시 계산**한다. 화석이 하는 일은 고르는 콤보 글에
#    실려 있고(`craft_fossil_load`), 담은 뒤에는 화석 줄이 「더 chaos×10 / 막음 lightning」
#    으로 적어 준다. 열 정의만 남겨 두면 「아직 그 화면이 있다」로 읽히므로 지운다.
# ⚠ **긴 글은 반드시 마지막 열로.** 마지막 열만 창을 따라 늘어나므로,
#   긴 값이 앞에 오면 잘리기만 하고 창을 넓혀도 안 는다 (t_league 가 잡는다).
# 🔴 **조건(note) 을 결과 칸에 이어 붙였다** (2026-08-07) — 36줄에 「희귀 아이템에만 적용」·
#    「현재 플라스크에 접미어가 없어야 함」처럼 **쓸 수 있나를 가르는 말**이 들어 있는데
#    화면에 없어서 자료에만 잠겨 있었다.
#    ⚠ **열을 따로 못 둔다.** 앞 열들은 값을 다 담아야 하는데(잘리면 무엇인지 모른다)
#      무엇을 252 + 넣는 야수 260 + 결과 370 만 해도 882 로 FULL_W(802)를 넘는다 —
#      넘기면 메인창이 통째로 넓어진다 (AP장). 그래서 **마지막 열 안에** 넣는다.
BEAST_COLS = [
    ("cat_ko",   "무엇을",   252, "w"),
    ("beasts",   "넣는 야수", 260, "w"),
    ("result_1", "결과",    288, "w"),
]
# 결과 뒤에 조건을 붙일 때 쓰는 표시 — 눈으로 갈리게 꺾쇠로 감싼다
BEAST_NOTE = "   ⟨%s⟩"
HARVEST_COLS = [
    ("tier",    "등급",  56,  "w"),
    ("cost",    "비용",  108, "w"),
    ("text_ko", "효과",  636, "w"),
]
LAB_COLS = [
    ("tier",    "등급",  56,  "w"),
    ("text_ko", "각인",  744, "w"),
]
# ⛔ **`NECRO_COLS` 는 없앴다** (2026-08-07 · CK장) — 강령술사는 지난 리그라
#    화면에서 뺐다. `FOSSIL_COLS`·`ESSENCE_COLS` 와 같은 처리다.
#    자료(`necro_mod` 189줄)는 DB 에 그대로 있다 (`poe_db.necro_mods`).

# 🔴 **노터블 이름만으로는 무슨 효과인지 알 수 없다** (사용자 지적 · 2026-08-07).
#    「역전 용사」 옆에 「지속 물리 피해 배율 +15% · 생명력 최대치 +25」를 같이 적는다.
#    폭은 재서 정했다 — 노터블 이름은 제일 긴 것이 158px(불순한 의도) 라 176 이면 다 담긴다.
#    효과는 제일 긴 것이 1,238px 이라 **마지막 열로 두고** `_fit_last` 가 늘리게 한다.
#    ⚠ 반지·지도 성유는 노터블이 아니라 **부여**다 — 이름 칸이 비고 효과 칸에 글이 온다
OIL_COLS = [
    ("kind",       "갈래",     92,  "w"),
    ("oils_ko",    "성유 조합", 236, "w"),
    ("result_ko",  "노터블",    176, "w"),
    ("effect_ko",  "효과",     296, "w"),
]

BENCH_COLS = [
    ("name_ko", "이름",  76,  "w"),
    # ⚠ 비용이 **148** 이다 (EJ장) — 「x8」을 「8개」로 고치면서 제일 긴 값이
    #   「방어구 장인의 고철 8개」 139px 이 됐다. 132 로는 잘린다 (t_bench 가 잡았다).
    #   합은 802 안이라야 하므로 효과에서 그만큼 뺐다 (576 + 148 + 76 = 800)
    ("text_1",  "효과",  576, "w"),
    ("cost",    "비용",  148, "w"),
]
# ⚠ 「적용(어느 등급에 쓰나)」 열은 **뺐다.** 등급으로 이미 거른 뒤라 군더더기이고,
#   140px 로는 732줄 중 182줄이 넘쳤다 (가장 긴 값 568px — 다 담으려면 표가 창을 넘긴다).
#   자료는 표에 남아 있고 **검색어가 거기까지 걸린다** (poe_db.bench_recipes 의 q).

UNIQ_COLS = [
    ("ko",        "유니크",   170, "w"),
    ("base_ko",   "기본형",   150, "w"),
    # 「3.4 탐광」 — 어느 판·리그에 들어왔나. 폭은 t_uniq_w.py 로 재서 정했다
    # (가장 긴 값이 「1.0 Domination·Nemesis」 156px)
    ("added",     "리그",     158, "w"),
    ("source_ko", "획득처",   300, "w"),
    ("en",        "영문명",   170, "w"),
]

# 🔴 **카드 탭·젬 탭의 열 폭은 재서 정했다** (AP장의 그 함정).
#    메인창은 991px 이고 **제일 넓은 탭이 유니크 967** 이다 (열 합 948 + 스크롤 막대 19).
#    새 탭이 그보다 넓으면 **메인창이 통째로 늘어난다** — 그래서 둘 다 그 아래로 맞췄다.
#      카드 936 + 19 = 955   ·   젬 854 + 19 = 873
CARD_COLS = [
    ("ko",         "카드",    150, "w"),
    ("stack",      "장수",     52, "center"),
    ("reward_ko",  "보상",    334, "w"),
    # 🔴 `drop_areas` 가 아니라 **`drop_show`** 다 (EH장) — 지역이 없으면 몬스터,
    #    그것도 없으면 산문을 적는다. 지역만 보던 탓에 「13 공포증」처럼
    #    **정보 창에는 드랍처가 있는데 목록만 비어 있는** 카드가 89장이나 됐다
    ("drop_show",  "드랍처",   230, "w"),
    ("en",         "영문명",   170, "w"),
]

GEM_COLS = [
    ("ko",       "젬",      190, "w"),
    ("attr",     "속성",     52, "center"),
    ("kind",     "갈래",     76, "center"),
    ("tags_ko",  "태그",    300, "w"),
    ("max_level", "최대",    56, "center"),
    ("en",       "영문명",  180, "w"),
]


def fmt(key, v):
    if key in ("name", "base"):
        return v
    if key == "raw":
        return f"{v:,.2f}"
    if key == "per":
        if v >= 1:
            return f"{v:,.6g}"
        return f"{v:.4f}" if v >= 0.01 else f"{v:.6f}"
    if key in ("rate", "chaos_ratio"):
        return f"{v:g}"
    return f"{v:,}"


class SearchCombo(ttk.Combobox):
    """🔴 **치면 걸러지는 콤보** — 목록이 길어 굴려서는 못 찾는 자리에만 쓴다.

    쓰는 자리 (항목이 많은 것만 · 2026-08-07)

        기본형 123 · 작업대 147~193 · 에센스 105 · 등급 35 · 화석 25 ·
        제작 순서의 **재료**(105~193)와 **조건**(200 넘는다)

    짧은 것(능력치 8 · 영향력 7 · 촉매 12)은 **그대로 둔다** — 굴려서 찾는 게 더 빠르고,
    편집이 되면 오타로 엉뚱한 값이 들어갈 자리만 는다.

    🔴🔴 **급소는 `current()` 다.** 바깥 코드가 그 값을 **자료 목록의 첨자**로 쓴다
       (`self.sm_ess_all[i]` · `_seq_set(ii, "mat", c.current())` …). 걸러 놓은 목록
       기준으로 돌려주면 **엉뚱한 에센스·작업대 제조법이 골라진다.** 그래서
       `current()` 는 언제나 **원래 목록에서의 자리**를 준다.

    ⚠ `values` 를 바꿔 끼우는 코드가 곳곳에 있다 (`cb["values"] = […]`). 그때마다
      원본을 다시 붙들어야 해서 `configure` 를 가로챈다. **거를 때는 원본을 안 건드린다**
      (`ttk.Combobox.configure` 를 직접 부른다).
    ⚠ 고르지 않고 아무 글이나 남긴 채 칸을 떠나면 **직전 값으로 되돌린다.**
      안 그러면 `get()` 이 목록에 없는 글을 주고, 그걸 첨자로 찾다가 조용히 틀린다.

    🔴 **치는 동안 목록을 저절로 펼치지 않는다** — 그렇게 만들어 봤다가 접었다.
       ttk 의 `ttk::combobox::Post` 는 **포커스를 목록으로 뺏고 전역 grab 을 건다.**
       그러면 ㉠ 다음 글자가 목록으로 들어가 안 쳐지고 ㉡ 콤보에 `<FocusOut>` 이 돌아
       거른 목록이 그 자리에서 통째로 되돌려진다. 서로 싸우는 구조라 이길 수 없다.
       그래서 **치면 걸러만 두고**, 펼치는 것은 사람이 한다 —
         ↓(Down) · 화살표 클릭 → 걸러진 목록이 펼쳐진다
         Enter                → 걸러진 것이 하나면 그것으로 정한다
    """

    # 걸러도 소용없는 키 (움직이거나 고르는 키)
    _SKIP = frozenset((
        "Up", "Down", "Left", "Right", "Return", "KP_Enter", "Escape", "Tab",
        "Shift_L", "Shift_R", "Control_L", "Control_R", "Alt_L", "Alt_R",
        "Home", "End", "Prior", "Next", "Caps_Lock", "Win_L", "Win_R"))

    def __init__(self, master=None, **kw):
        self._all = list(kw.pop("values", None) or ())
        self._last = ""
        self._busy = False
        self._typed = False               # 이번 차례에 사람이 쳤나 (DI장)
        self._enter_val = ""              # 들어올 때의 값 (바뀌었나를 잰다)
        kw.pop("state", None)               # 늘 편집할 수 있다 (readonly 로 오면 무시)
        var = kw.get("textvariable")
        ttk.Combobox.__init__(self, master, values=self._all, **kw)
        self.bind("<KeyRelease>", self._on_key, add="+")
        self.bind("<Return>", self._on_enter, add="+")
        self.bind("<KP_Enter>", self._on_enter, add="+")
        self.bind("<FocusIn>", self._on_focus, add="+")
        self.bind("<FocusOut>", self._on_leave, add="+")
        self.bind("<<ComboboxSelected>>", self._on_pick, add="+")
        # 🔴 값을 **StringVar 로** 갈아 끼우는 코드가 많다 (`self.sm_base.set(x)`).
        #    그때는 우리 `set()` 을 안 거치므로 「직전 값」이 낡는다 → 지켜본다
        if var is not None:
            try:
                var.trace_add("write", lambda *_a: self._note())
            except AttributeError:          # 옛 tkinter
                var.trace("w", lambda *_a: self._note())

    # ── 원본 목록을 붙든다 ────────────────────────────────────────────
    def configure(self, cnf=None, **kw):
        if not self._busy:
            if isinstance(cnf, dict) and "values" in cnf:
                self._all = list(cnf["values"] or ())
            if "values" in kw:
                self._all = list(kw["values"] or ())
        return ttk.Combobox.configure(self, cnf, **kw)

    config = configure

    def _show(self, vals):
        """거른 목록만 갈아 끼운다 — 원본(`_all`)은 그대로."""
        self._busy = True
        try:
            ttk.Combobox.configure(self, values=vals)
        finally:
            self._busy = False

    # ── 자리 (언제나 **원래 목록** 기준) ──────────────────────────────
    def current(self, newindex=None):
        if newindex is None:
            try:
                return self._all.index(self.get())
            except ValueError:
                return -1
        if 0 <= newindex < len(self._all):
            self._show(self._all)
            self.set(self._all[newindex])
            self._last = self._all[newindex]
        return None

    def set(self, value):
        ttk.Combobox.set(self, value)
        if value in self._all or not self._all:
            self._last = value

    # ── 치면 거른다 (펼치지는 않는다 · 위 설명 참고) ──────────────────
    def _on_key(self, e):
        if e.keysym in self._SKIP or (e.state & 0x4):      # Ctrl 조합은 뺀다
            return
        # 🔴 **이번에 사람이 쳤다**고 적어 둔다 (DI장) — 떠날 때 「고른 것과 같이」
        #    쳐 주려면, 친 것인지 밖에서 값만 갈아 끼운 것인지 갈라야 한다
        self._typed = True
        self.filter(self.get())

    def filter(self, txt):
        """`txt` 가 든 것만 목록에 남긴다. 빈 글이면 통째로 되돌린다."""
        txt = (txt or "").strip().lower()
        if not txt:
            self._show(self._all)
            return len(self._all)
        vals = [v for v in self._all if txt in v.lower()]
        if not vals:
            return 0                        # 안 맞으면 목록을 안 건드린다 (지우면 돌아온다)
        self._show(vals)
        return len(vals)

    def _on_enter(self, _e=None):
        """🔴 **Enter — 친 값이 목록에 있으면 그 자리에서 「고른 것」으로 친다** (DJ장).

        사용자 지시 — 「부위에 목걸이 치고 **엔터** 누르면 기본형에 onchange 가 발동되게.
        focus out 이 아니고」. 칸을 떠나야 먹히던 것을 **엔터에서 바로** 먹게 한다.

        ⚠ 예전에는 「걸러진 것이 **하나뿐이고** 지금 값과 **다를 때**」만 쳤다.
          그래서 「목걸이」처럼 **친 글이 이미 그 하나와 같으면 아무 일도 안 났다** —
          사용자가 물린 자리가 정확히 거기다.
        ⚠ 그냥 엔터만 눌렀을 때는 안 친다 (`_typed` 도 아니고 값도 그대로면) —
          안 그러면 엔터 한 번에 **골라 둔 기본형이 처음 것으로 되돌아간다.**
        """
        vals = list(self["values"])
        cur = self.get()
        if len(vals) == 1 and cur != vals[0]:     # 하나만 남았으면 그것으로 채운다
            self.set(vals[0])
            cur = vals[0]
        if cur in self._all and (self._typed or cur != self._enter_val):
            self._show(self._all)                 # 고른 뒤에는 목록을 통째로 돌려 놓는다
            self._last = cur
            self._enter_val = cur
            self._typed = False
            self.event_generate("<<ComboboxSelected>>")
        return "break"

    def _note(self):
        """지금 값이 목록에 있는 것이면 「직전 값」으로 적어 둔다."""
        try:
            v = self.get()
        except tk.TclError:
            return
        if v in self._all:
            self._last = v

    def _on_focus(self, _e=None):
        self._note()
        # 들어올 때 값을 적어 둔다 — 떠날 때 **바뀌었나**를 이것으로 잰다
        self._typed = False
        self._enter_val = self.get()

    def _on_pick(self, _e=None):
        self._show(self._all)               # 고른 뒤에는 통째로 돌려 놓는다
        self._last = self.get()
        self._typed = False
        self._enter_val = self._last

    def _popped(self):
        """지금 목록이 펼쳐져 있나."""
        try:
            pd = self.tk.call("ttk::combobox::PopdownWindow", self)
            return bool(int(self.tk.call("winfo", "ismapped", pd)))
        except (tk.TclError, ValueError):
            return False

    def _on_leave(self, _e=None):
        """목록에 없는 글이 남았으면 **직전 값으로 되돌린다.**

        🔴 **목록을 펼친 것도 `<FocusOut>` 이다** — ttk 가 포커스를 목록으로 옮기기
           때문이다. 그때 되돌려 버리면 **거른 목록이 펼쳐지는 그 순간 통째로 되살아난다.**
           (처음에 이걸 몰라서 「걸러지지 않는다」로 보였다.) 펼쳐져 있으면 손대지 않는다.
        """
        if self._popped():
            return
        self._show(self._all)
        cur = self.get()
        if self._all and cur not in self._all:
            ttk.Combobox.set(self, self._last if self._last in self._all
                             else self._all[0])
            self._typed = False
            self._enter_val = self.get()
            return
        # 🔴🔴 **쳐서 맞는 값을 남기고 떠났으면 「고른 것」과 똑같이 친다** (DI장 · 사용자 지적).
        #    「부위 칸에 목걸이라고 치면 기본형이 바뀌어야 하는데 안 바뀐다」 —
        #    값은 남았지만 `<<ComboboxSelected>>` 가 안 나서 **딸린 칸이 안 따라왔다.**
        #    ⚠ **사람이 친 경우만** 친다. 밖에서 `StringVar.set()` 으로 갈아 끼운 뒤
        #      손잡이를 직접 부르는 코드가 많은데, 거기서도 치면 **두 번 돈다.**
        if self._typed and cur in self._all and cur != self._enter_val:
            self._last = cur
            self._enter_val = cur
            self._typed = False
            self.event_generate("<<ComboboxSelected>>")


# 🔴 **앱 판번호.** 제목줄과 exe 이름이 이것을 따른다 (CV장에서 0.2 → 0.3).
#    ⚠ 이 파일 이름의 `_v02` 는 **판번호가 아니라 「두 번째 GUI」**라는 뜻이다
#      (v0.1 의 GUI 는 `poe_convert_gui.py` 다). GUI 세대가 바뀐 것이 아니라서 안 바꿨다
#      — 사용자가 그렇게 정했다. 검사 스물다섯이 이 이름으로 `import` 한다.
VERSION = "1.0"
# 🔴 **창 제목** (ER장 · 사용자 지시) — 「PoE 유틸 v1.0 (올플레임의 저주 리그 3.29)」.
#    ⚠ 리그 이름은 **인게임 표기**다 — 「올플레임의 저주」. 사용자가 적어 준
#      「올플레임 저주리그」를 인게임에 나오는 표기에 맞춰 적었다.
LEAGUE = "올플레임의 저주 리그 3.29"
TITLE = "PoE 유틸 v%s (%s)" % (VERSION, LEAGUE)


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(TITLE)
        self.rows, self.held = load()   # 환율표 · 보유량(품목→기준→개수) 분리
        self._dup_names = {}            # 기준별로 여러 줄인 품목 (EQ장 · refresh 가 채운다)
        for r in self.rows:                    # 옛 데이터 호환
            r.setdefault("base", BASE_CHAOS)
        self._editor = None
        self._commit = None
        self._note_job = None
        self._sort = {}                 # 탭이름 → (열 키, 내림차순) · None 이면 원래 순서
        # 제작 탭에 들어가기 전 창 크기·자리. 나올 때 이대로 되돌린다 (`_craft_widen`)
        self._geo_before_craft = None
        # 🔴 재료 옆칸을 열기 전 창 크기·자리 (`_mat_widen` · DB장). **따로 둔다** —
        #    제작 탭 폭과 한 통에 넣으면 탭을 옮길 때 서로 덮어써서 폭이 어긋난다
        self._geo_before_dock = None
        # 표 글씨 폭을 재는 자 (`_fit_last`). 표의 글씨는 Treeview 스타일과 같아야 한다
        self._f10 = tkfont.Font(family=FONT, size=10)
        # ⚠ `_clip` 은 기본으로 10pt 로 잰다. 9pt 로 그리는 줄(제작·시뮬레이터의 수치·암시)은
        #   이 자를 넘겨야 제 폭까지 담는다 — 10pt 로 재면 **덜 담는 쪽으로** 틀린다
        self._f9 = tkfont.Font(family=FONT, size=9)
        self._f9b = tkfont.Font(family=FONT, size=9, weight="bold")
        self._f10b = tkfont.Font(family=FONT, size=10, weight="bold")
        self.venue = self._load_venue()  # 웹 거래소 id → 'exchange' | 'market'
        self._build()
        self.refresh()

        self.update_idletasks()
        need_w = max(self.winfo_reqwidth(), 640)
        need_h = self.winfo_reqheight()
        self.minsize(need_w, need_h)
        self.geometry(f"{need_w}x{need_h}")

        # 🔴 아이콘·최상위 고정·트레이 (ER장 · 사용자 지시) — **창을 다 만든 뒤**에 건다
        self._set_icon()
        self._build_ontop()
        self._tray_start()

    # ── UI ────────────────────────────────────────────────────────────
    def _build(self):
        style = ttk.Style(self)
        try:
            style.theme_use("vista")
        except tk.TclError:
            pass
        style.configure("Treeview", rowheight=27, font=(FONT, 10))
        style.configure("Treeview.Heading", font=(FONT, 9, "bold"))
        style.configure("TNotebook.Tab", font=(FONT, 10), padding=(18, 6))
        # ⚠ 제작 탭의 격자 버튼·태그 칩은 **ttk 가 아니다** — `_chip` 을 볼 것.
        #   ttk 스타일로는 눌러야 테두리가 생겨 「누를 수 있는 것」으로 안 보였다 (AW장)

        nb = ttk.Notebook(self)

        # ── 맨 아래 고정: 안내줄 ──
        foot = ttk.Frame(self, padding=(12, 0, 12, 8))
        foot.pack(side="bottom", fill="x")
        self.msg = ttk.Label(foot, text="", font=(FONT, 9), foreground="#1F7A1F")
        self.msg.pack(side="left")
        ttk.Button(foot, text="도움말", command=self.help).pack(side="right")

        # ── 결과 패널 ──
        box = tk.Frame(self, bg="#1F3864", padx=14, pady=10)
        box.pack(side="bottom", fill="x", padx=10, pady=(10, 4))
        tk.Label(box, text="전부 팔면", bg="#1F3864", fg="#BDD7EE",
                 font=(FONT, 10)).pack(side="left")
        self.big = tk.Label(box, text="", bg="#1F3864", fg="white",
                            font=(FONT, 18, "bold"), justify="left")
        self.big.pack(side="left", padx=(10, 8))
        # 🔴🔴 **이 라벨이 메인창 폭을 끌고 있었다** (1,625px · CT장 · AP장의 그 함정).
        #    「전부 팔면」 줄은 여러 줄짜리 안내인데 자리를 안 박아 둬서, 화폐 자료가
        #    길어지는 만큼 그대로 창 폭이 됐다 (★ 걸 묶음 줄 하나가 1,199px 이었다).
        #    ⚠ 이 줄은 탭 밖이라 `t_width`·탭별 검사가 아무도 안 보던 자리다.
        # 고치는 길은 AP장의 ③ — **요구 폭을 한 글자로 두고 `fill="x"` 로 남는 자리를 받는다.**
        #    ㉠ `width=1`      → 이 라벨은 이제 창 폭을 **못 끈다** (요구 폭이 한 글자다)
        #    ㉡ `fill/expand`  → 남는 자리를 다 받아 실제로는 넓게 그려진다
        #    ㉢ `<Configure>`  → 받은 폭에 맞춰 `wraplength` 를 다시 잡는다.
        #                       그래서 긴 줄이 창을 미는 대신 **접힌다**
        self.sub = tk.Label(box, text="", bg="#1F3864", fg="#BDD7EE",
                            font=(FONT, 9), justify="left", anchor="w", width=1)
        self.sub.pack(side="left", fill="x", expand=True)
        self.sub.bind("<Configure>", self._sub_wrap)

        nb.pack(side="top", fill="both", expand=True, padx=10, pady=(10, 0))
        self.nbw = nb                      # 결과 패널을 넣었다 뺐다 할 때 기준으로 쓴다
        self.box = box
        self.tab_calc = ttk.Frame(nb, padding=(0, 8))
        self.tab_rate = ttk.Frame(nb, padding=(0, 8))
        self.tab_uniq = ttk.Frame(nb, padding=(0, 8))
        # 🔴 카드·젬은 **유니크와 제작 사이**다 (사용자 지시). 셋 다 「자료를 찾아보는」
        #    화면이라 한데 모으고, 제작부터는 「만드는」 화면이 이어진다
        self.tab_card = ttk.Frame(nb, padding=(0, 8))
        self.tab_gem = ttk.Frame(nb, padding=(0, 8))
        self.tab_craft = ttk.Frame(nb, padding=(0, 8))
        self.tab_sim = ttk.Frame(nb, padding=(0, 8))
        self.tab_seq = ttk.Frame(nb, padding=(0, 8))
        nb.add(self.tab_calc, text="계산")
        nb.add(self.tab_rate, text="환율")
        nb.add(self.tab_uniq, text="유니크")
        nb.add(self.tab_card, text="카드")
        nb.add(self.tab_gem, text="스킬젬")
        nb.add(self.tab_craft, text="제작")
        nb.add(self.tab_sim, text="시뮬레이터")
        nb.add(self.tab_seq, text="제작 순서")
        nb.bind("<<NotebookTabChanged>>", self.on_tab)

        # ── 계산 탭 ──
        # 안내 문구는 맨 아래 줄로 내린다 (도구 줄이 길어졌다)
        chint = ttk.Frame(self.tab_calc, padding=(4, 2, 4, 0))
        chint.pack(side="bottom", fill="x")
        ttk.Label(chint, foreground="#666", font=(FONT, 9),
                  text="「가지고 있는 화폐」를 더블클릭해서 고치십시오."
                  ).pack(side="left")

        cbar = ttk.Frame(self.tab_calc, padding=(4, 6, 4, 0))
        cbar.pack(side="bottom", fill="x")
        # 환율 탭과 같은 필터. 「보유한 것만」을 풀면 계산 탭도 900줄이 된다.
        ttk.Label(cbar, text="검색", font=(FONT, 9)).pack(side="left", padx=(0, 4))
        self.calc_q = tk.StringVar()
        ce = ttk.Entry(cbar, textvariable=self.calc_q, width=14, font=(FONT, 10))
        ce.pack(side="left")
        ce.bind("<Return>", lambda _ev: self.refresh())
        ttk.Button(cbar, text="필터", width=5, command=self.refresh).pack(side="left", padx=3)
        ttk.Button(cbar, text="✕", width=3,
                   command=lambda: (self.calc_q.set(""), self.refresh())).pack(side="left")
        self.calc_count = ttk.Label(cbar, text="", font=(FONT, 9), foreground="#666")
        self.calc_count.pack(side="left", padx=8)
        # 값이 이상한 걸 발견하는 곳이 여기라서, 고치는 버튼도 여기 둔다.
        # 인게임 Ctrl 과 같이 품목↔기준 화폐까지 통째로 맞바꾼다.
        ttk.Button(cbar, text="요청↔보유 뒤집기 ⇄",
                   command=self.swap_row).pack(side="right")
        # 환율표를 poe.ninja 로 초기화하면 900줄이 넘는다. 계산 탭은 보유한 것만 본다.
        self.only_held = tk.BooleanVar(value=True)
        ttk.Checkbutton(cbar, text="보유한 것만", variable=self.only_held,
                        command=self.refresh).pack(side="left", padx=(16, 0))
        self._venue_combo(cbar, "calc")
        ttk.Label(cbar, text="합계 단위").pack(side="left", padx=(16, 4))
        self.unit_var = tk.StringVar(value=BASE_CHAOS)
        cb = ttk.Combobox(cbar, textvariable=self.unit_var, values=BASES,
                          state="readonly", width=8)
        cb.pack(side="left")
        cb.bind("<<ComboboxSelected>>", lambda _: self.refresh())
        self.calc = self._make_tree(self.tab_calc, CALC_COLS, "calc")

        # ── 환율 탭 ──
        add = ttk.LabelFrame(self.tab_rate, text="화폐 추가", padding=8)
        add.pack(side="bottom", fill="x", pady=(8, 0))
        self.e_name = self._field(add, "품목", 10)
        ttk.Button(add, text="…", width=3,
                   command=self.pick_into_entry).pack(side="left", padx=(2, 0))
        ttk.Label(add, text="  기준").pack(side="left", padx=(4, 3))
        self.add_base = tk.StringVar(value=BASE_CHAOS)
        ttk.Combobox(add, textvariable=self.add_base, values=BASES,
                     state="readonly", width=7).pack(side="left")
        ttk.Label(add, text="   시장 비율  요청").pack(side="left", padx=(6, 3))
        self.e_chaos = ttk.Entry(add, width=7, justify="right")
        self.e_chaos.pack(side="left")
        ttk.Label(add, text=" : 보유").pack(side="left", padx=3)
        self.e_rate = ttk.Entry(add, width=7, justify="right")
        self.e_rate.pack(side="left")
        ttk.Button(add, text="⇄", width=3, command=self.swap_input).pack(side="left", padx=4)
        self.e_held = self._field(add, " 보유량", 8, "0")
        ttk.Button(add, text="추가", command=self.add).pack(side="left", padx=(8, 0))

        rbar = ttk.Frame(self.tab_rate, padding=(4, 8, 4, 0))
        rbar.pack(side="bottom", fill="x")
        # poe.ninja 로 초기화하면 900줄이 넘는다. 찾아서 고치려면 필터가 필요하다.
        ttk.Label(rbar, text="검색", font=(FONT, 9)).pack(side="left", padx=(0, 4))
        self.rate_q = tk.StringVar()
        e = ttk.Entry(rbar, textvariable=self.rate_q, width=16, font=(FONT, 10))
        e.pack(side="left")
        e.bind("<Return>", lambda _ev: self.refresh())
        ttk.Button(rbar, text="필터", width=5, command=self.refresh).pack(side="left", padx=3)
        ttk.Button(rbar, text="✕", width=3,
                   command=lambda: (self.rate_q.set(""), self.refresh())).pack(side="left")
        self.rate_count = ttk.Label(rbar, text="", font=(FONT, 9), foreground="#666")
        self.rate_count.pack(side="left", padx=8)
        self._venue_combo(rbar, "rate")
        ttk.Button(rbar, text="삭제", command=self.remove).pack(side="right")
        ttk.Button(rbar, text="환율 제안", command=self.suggest).pack(side="right", padx=6)
        ttk.Button(rbar, text="poe.ninja 시세",
                   command=self.from_ninja).pack(side="right", padx=(0, 6))
        ttk.Button(rbar, text="환율 적용", command=self.apply_now).pack(side="right")
        self.rate = self._make_tree(self.tab_rate, RATE_COLS, "rate")

        # ── 유니크 탭 ──
        ubar = ttk.Frame(self.tab_uniq, padding=(4, 6, 4, 0))
        ubar.pack(side="bottom", fill="x")
        ttk.Label(ubar, text="검색", font=(FONT, 9)).pack(side="left", padx=(0, 4))
        self.uniq_q = tk.StringVar()
        ue = ttk.Entry(ubar, textvariable=self.uniq_q, width=20, font=(FONT, 10))
        ue.pack(side="left")
        ue.bind("<Return>", lambda _e: self.uniq_refresh())
        ttk.Button(ubar, text="필터", width=5, command=self.uniq_refresh).pack(side="left", padx=3)
        ttk.Button(ubar, text="✕", width=3,
                   command=lambda: (self.uniq_q.set(""), self.uniq_refresh())).pack(side="left")
        # 분류(투구·갑옷 …)와 획득 상태를 따로 고른다.
        # 🔴 「획득처 있음」을 한 덩어리로 두면 안 된다 —
        #    「더 이상 획득 불가」는 지금 못 구하는 것이고 「일반 드랍」은 아무 데서나 나온다.
        ttk.Label(ubar, text="분류", font=(FONT, 9)).pack(side="left", padx=(14, 3))
        self.uniq_cat = tk.StringVar(value=ALL)
        self.uniq_cat_cb = ttk.Combobox(ubar, textvariable=self.uniq_cat, values=[ALL],
                                        state="readonly", width=12, font=(FONT, 9))
        self.uniq_cat_cb.pack(side="left")
        self.uniq_cat_cb.bind("<<ComboboxSelected>>", lambda _e: self.uniq_refresh())
        ttk.Label(ubar, text="획득", font=(FONT, 9)).pack(side="left", padx=(10, 3))
        self.uniq_avail = tk.StringVar(value=ALL)
        self.uniq_av_cb = ttk.Combobox(ubar, textvariable=self.uniq_avail, values=[ALL],
                                       state="readonly", width=14, font=(FONT, 9))
        self.uniq_av_cb.pack(side="left")
        self.uniq_av_cb.bind("<<ComboboxSelected>>", lambda _e: self.uniq_refresh())
        # 어느 판·리그에 들어온 것인가. 최신 리그부터 내려온다 (판번호 역순)
        ttk.Label(ubar, text="리그", font=(FONT, 9)).pack(side="left", padx=(10, 3))
        self.uniq_league = tk.StringVar(value=ALL)
        self.uniq_lg_cb = ttk.Combobox(ubar, textvariable=self.uniq_league, values=[ALL],
                                       state="readonly", width=17, font=(FONT, 9))
        self.uniq_lg_cb.pack(side="left")
        self.uniq_lg_cb.bind("<<ComboboxSelected>>", lambda _e: self.uniq_refresh())
        self.uniq_count = ttk.Label(ubar, text="", font=(FONT, 9), foreground="#666")
        self.uniq_count.pack(side="left", padx=8)
        # 🔴 안내 글씨를 **조작 줄에 같이 붙이면 창 폭을 그게 끈다.**
        #    창 크기는 `winfo_reqwidth()` 로 정하는데(=제일 넓은 탭), 이 한 줄이 453px 라
        #    표가 950px 인데도 유니크 탭이 1,278px 을 요구했다. 줄을 나누면 안 끌려간다.
        #    피커에서 같은 이유로 아래를 두 줄로 나눴다 (개발기록 O장).
        uhint = ttk.Frame(self.tab_uniq, padding=(6, 0, 6, 4))
        uhint.pack(fill="x")
        ttk.Label(uhint, foreground="#666", font=(FONT, 9),
                  text="더블클릭 = 정보 보기  ·  Ctrl+클릭 = 한글명 복사"
                       "  ·  Ctrl+Shift+클릭 = 영문명 복사").pack(side="left")

        self.uniq = self._make_tree(self.tab_uniq,
                                    [(k, l, w, a, None) for k, l, w, a in UNIQ_COLS], "uniq")
        # 더블클릭 = 정보 창 · Ctrl+클릭 = 한글명 · Ctrl+Shift+클릭 = 영문명
        # ⚠ Shift 쪽을 **먼저** 매어도 소용없다. tkinter 는 수식키 조합이 정확히 맞는 바인딩을
        #   고르므로 둘을 따로 매면 된다. 다만 Control-Button-1 이 Shift 까지 삼키지 않도록
        #   두 콜백 모두 "break" 를 돌려준다.
        self.uniq.bind("<Double-1>", self.uniq_info)
        self.uniq.bind("<Control-Button-1>", self.uniq_copy)
        self.uniq.bind("<Control-Shift-Button-1>", self.uniq_copy_en)
        self.uniq_rows = []
        self.uniq_load()

        # ── 카드 탭 · 스킬젬 탭 ──
        self.build_card_tab()
        self.build_gem_tab()

        # ── 제작 탭 ──
        self.craft_rows = []
        self.build_craft_tab()

        # ── 시뮬레이터 탭 ──
        self.build_sim_tab()

        # ── 제작 순서 탭 (7단계) ──
        self.build_seq_tab()

    # ── 제작 탭 ────────────────────────────────────────────────────────
    def build_craft_tab(self):
        """기본형과 아이템 레벨을 고르면 굴러가는 접두·접미를 티어별로 보여준다."""
        bar = ttk.Frame(self.tab_craft, padding=(4, 6, 4, 0))
        bar.pack(side="top", fill="x")
        # 🔴 **부위 → 계열 → 기본형 차례로 좁혀 간다** (사용자 지시).
        #    예전에는 등급·기본형 콤보 둘뿐이라 「장갑」을 고르면 힘·민첩·지능 베이스가
        #    한 목록에 섞여 나왔다 — 무엇을 고르는 중인지 알 수 없었다.
        ttk.Label(bar, text="부위", font=(FONT, 9)).pack(side="left", padx=(0, 3))
        self.cr_cls = tk.StringVar(value=ALL)
        self.cr_cls_cb = SearchCombo(bar, textvariable=self.cr_cls, values=[ALL],
                                     width=12, font=(FONT, 9))
        self.cr_cls_cb.pack(side="left")
        # 부위를 바꾸면 계열 → 기본형을 다시 채운다. 에센스 모드에서는 **부위**가 바뀌는
        # 것이므로 그냥 다시 그리면 된다 (기본형은 잠겨 있다)
        self.cr_cls_cb.bind("<<ComboboxSelected>>", lambda _e: (
            self.craft_refresh() if self.cr_gen.get() in LEAGUE_MODES
            else self.craft_fill_attrs()))

        # 🔴 계열 — 「힘 베이스인가 민첩 베이스인가」. 예전에는 **읽기만 하는 라벨**이었다.
        #    같은 부위 안에서 계열이 갈리는데(전신 사슬 갑옷 = 힘·지능) 이름만 봐서는 모르고,
        #    고를 수도 없어서 목록을 눈으로 훑어야 했다. 이제 **고르는 칸**이다.
        #    ⚠ 무기·장신구에는 이런 태그가 없다 → 「전체」 하나만 두고 잠근다
        ttk.Label(bar, text="계열", font=(FONT, 9)).pack(side="left", padx=(8, 3))
        self.cr_attr = tk.StringVar(value=ALL)
        self.cr_attr_cb = ttk.Combobox(bar, textvariable=self.cr_attr, values=[ALL],
                                       state="readonly", width=8, font=(FONT, 9))
        self.cr_attr_cb.pack(side="left")
        self.cr_attr_cb.bind("<<ComboboxSelected>>", lambda _e: self.craft_fill_bases())

        ttk.Label(bar, text="기본형", font=(FONT, 9)).pack(side="left", padx=(8, 3))
        self.cr_base = tk.StringVar()
        self.cr_base_cb = SearchCombo(bar, textvariable=self.cr_base, values=[],
                                      width=24, font=(FONT, 9))
        self.cr_base_cb.pack(side="left")
        self.cr_base_cb.bind("<<ComboboxSelected>>", lambda _e: self.craft_refresh())

        ttk.Label(bar, text="아이템 레벨", font=(FONT, 9)).pack(side="left", padx=(8, 3))
        self.cr_ilvl = tk.StringVar(value="100")
        ie = self.cr_ilvl_e = ttk.Entry(bar, textvariable=self.cr_ilvl, width=5,
                                        font=(FONT, 10))
        ie.pack(side="left")
        ie.bind("<Return>", lambda _e: self.craft_refresh())
        ie.bind("<FocusOut>", lambda _e: self.craft_refresh())

        ttk.Label(bar, text="검색", font=(FONT, 9)).pack(side="left", padx=(8, 3))
        self.cr_q = tk.StringVar()
        # ⚠ 폭 18. 계열 칸이 늘어난 만큼 여기서 덜어 냈다 — 조작 줄이 1,024px 을 넘으면
        #   메인창이 통째로 커진다 (AP장 · t_mainw 가 잰다)
        qe = ttk.Entry(bar, textvariable=self.cr_q, width=18, font=(FONT, 10))
        qe.pack(side="left")
        qe.bind("<Return>", lambda _e: self.craft_refresh())
        qe.bind("<KeyRelease>", self.craft_search_later)     # 치는 대로 걸린다
        # 「필터」 버튼은 뺐다 — 치는 대로 걸리므로 누를 일이 없다 (자리는 검색 칸에 준다)
        ttk.Button(bar, text="✕", width=3,
                   command=lambda: (self.cr_q.set(""), self.craft_refresh())).pack(side="left",
                                                                                   padx=3)

        # ── 2줄: 제작법 격자 버튼 ──
        # 예전에는 「구분」 콤보 하나에 아홉 갈래가 들어 있어서 **열어 봐야 무엇이 있는지**
        # 알 수 있었다. craftofexile 처럼 늘어놓으면 한눈에 보이고 한 번에 옮겨 간다.
        # 🔴 **고르면 칩 하나로 접힌다** (CF장 · 2026-08-07). 저쪽을 뜯어 보니 단계마다
        #    `.poec_selector` 하나이고, 그 안이 셋이다 —
        #      `.label > .chosen`   단계 이름 (「Method」) · **누르면 다시 펴진다**
        #      `.label > .choosing` 「Choose a crafting method」 + `.req` 배지
        #                            (`.req::after { content:"Required" }` 라 글씨가 「Required」다)
        #      `.choice`            **고른 값 칩 하나** (접혔을 때만 보인다 · 눌러도 펴진다)
        #      `.choices`           후보 전부 (펴졌을 때만 보인다)
        #    고른 것을 **지우는 길은 없다** — 다시 펴서 딴 것을 고르는 것뿐이다 (눌러 확인).
        self.cr_gen = tk.StringVar(value=AFFIX)
        gbar = self.cr_genbar = ttk.Frame(self.tab_craft, padding=(4, 4, 4, 0))
        gbar.pack(side="top", fill="x")
        # 단계 이름 — 저쪽 `.chosen` 이다. 누르면 펴진다
        nm = self.cr_gen_name = ttk.Label(gbar, text="제작법", font=(FONT, 9))
        nm.pack(side="left", padx=(0, 6))
        nm.bind("<Button-1>", lambda _e: self.craft_mode_unfold())
        # 🔴 「필수」 — 저쪽 `.req` 배지. **아직 안 골랐을 때만** 뜬다
        self.cr_gen_req = tk.Label(gbar, text="필수", font=(FONT, 8), bg="#B4453C",
                                   fg="white", padx=5, pady=1)
        # 접혔을 때 보이는 **고른 값 칩** (저쪽 `.choice` · 눌러도 펴진다)
        self.cr_gen_pick = tk.Button(gbar, text="", font=(FONT, 9), bd=1, relief="raised",
                                     padx=7, pady=2, bg="#CDE0F5",
                                     activebackground="#E8F0FB",
                                     command=self.craft_mode_unfold)
        self._craft_icons_load()
        # 🔴 **넘치면 흘려 담을 둘째 줄** (DM장) — 「세계 포식자 · 작열의 총주교」로
        #    이름이 길어지면서 칩 열둘이 한 줄(883 → 1,022px)에 안 들어가게 됐다.
        #    ⚠ 이 줄은 **펴져 있을 때만** 붙는다 (접히면 칩이 하나뿐이라 자리가 남는다).
        #      그래서 탭이 높아지는 것도 「접두·접미」일 때뿐이다 (483 → 510 · 예산 511)
        self.cr_gen_row2 = ttk.Frame(self.tab_craft, padding=(4, 0, 4, 0))
        self.cr_gen_chips = [self._make_chip(gbar, m) for m in CRAFT_MODES]
        # 둘째 줄에 놓을 칩은 **같은 부모로 못 옮긴다** (Tk 는 부모를 못 바꾼다) —
        # 그래서 칩을 **두 벌** 만들지 않고, 흘릴 것만 둘째 줄 부모로 미리 만든다
        self._cr_gen_open = False
        self.craft_mode_fold()          # 첫 화면 = 안 고름 → 펴짐 + 「필수」

        # ── 3줄: 영향력 (접두·접미에서만 뜬다) ──
        # 🔴 **영향력은 아이템 하나에 둘까지 붙는다** (각성자의 오브로 합친다).
        #    엘더+쉐이퍼 갑옷이면 두 쪽 모드가 다 굴러간다 — craftofexile 의 `i=|3|2|` 가 그것이다.
        #    처음에는 칸을 하나만 뒀다가 사용자 지적으로 둘로 늘렸다.
        # ⚠ **줄을 따로 뺀 것은 폭 때문이다.** 조작 줄에 두 칸을 더 넣으면 1,048px 이 되어
        #   메인창을 끌고 간다 (AP장). 높이는 시뮬레이터 탭이 더 높아서 공짜다.
        self.cr_infbar = ttk.Frame(self.tab_craft, padding=(4, 4, 4, 0))
        self.cr_infbar.pack(side="top", fill="x")
        ttk.Label(self.cr_infbar, text="영향력", font=(FONT, 9), width=8).pack(side="left")
        self.cr_inf = tk.StringVar(value=INF_NONE)
        self.cr_inf_cb = ttk.Combobox(self.cr_infbar, textvariable=self.cr_inf,
                                      state="readonly", width=8, font=(FONT, 9),
                                      values=[INF_NONE, INF_ALL]
                                             + [ko for _t, ko in INFLUENCES])
        self.cr_inf_cb.pack(side="left")
        self.cr_inf_cb.bind("<<ComboboxSelected>>", lambda _e: self.craft_inf_changed())
        ttk.Label(self.cr_infbar, text="+", font=(FONT, 10)).pack(side="left", padx=4)
        self.cr_inf2 = tk.StringVar(value=INF_NONE)
        self.cr_inf2_cb = ttk.Combobox(self.cr_infbar, textvariable=self.cr_inf2,
                                       state="disabled", width=8, font=(FONT, 9),
                                       values=[INF_NONE] + [ko for _t, ko in INFLUENCES])
        self.cr_inf2_cb.pack(side="left")
        self.cr_inf2_cb.bind("<<ComboboxSelected>>", lambda _e: self.craft_refresh())
        ttk.Label(self.cr_infbar, foreground="#666", font=(FONT, 9),
                  text="아이템 하나에 둘까지 붙습니다 (인게임에서는 각성자의 오브로 합칩니다)"
                  ).pack(side="left", padx=10)

        # ── 3.5줄: 🔴 **화석 (제작법이 「화석」일 때만 뜬다)** ────────────────
        # 사용자 지적 (2026-08-07) — craftofexile 의 Calculator 는
        #   무리(갑옷) → 계열(DEX) → **제작법(Fossils)** → **화석 1~4개**
        # 를 고르면 **접두·접미 표가 그 자리에서 다시 계산**된다. 우리는 「화석」을 누르면
        # 표가 **화석 목록으로 갈아 끼워져** 접두·접미가 사라졌다 — 저쪽과 아예 다른 화면이었다.
        # 계산은 시뮬레이터가 이미 정확히 했고(BY장에서 덧셈까지 고쳤다) **화면만 없었다.**
        # ⚠ 칩 21개를 늘어놓으면 줄이 두세 겹이 되어 창 높이를 끈다 (AP장) →
        #   시뮬레이터와 같은 **콤보 + 담기/비우기** 한 줄로 둔다. 콤보 글에 「하는 일」을
        #   같이 실어서 저쪽의 **호버 설명**을 대신한다 (검색 콤보라 쳐서 찾을 수도 있다).
        self.cr_fosbar = ttk.Frame(self.tab_craft, padding=(4, 4, 4, 0))
        ttk.Label(self.cr_fosbar, text="화석", font=(FONT, 9), width=8).pack(side="left")
        self.cr_fossil = tk.StringVar()
        self.cr_fossil_cb = SearchCombo(self.cr_fosbar, textvariable=self.cr_fossil,
                                        values=[], width=34, font=(FONT, 9))
        self.cr_fossil_cb.pack(side="left")
        self._wide_list(self.cr_fossil_cb, 560)
        ttk.Button(self.cr_fosbar, text="담기", width=5,
                   command=self.craft_fossil_add).pack(side="left", padx=3)
        ttk.Button(self.cr_fosbar, text="비우기", width=6,
                   command=self.craft_fossil_clear).pack(side="left")
        self.cr_fossils = []                   # 담은 화석 (dict 목록 · 최대 4)
        self.cr_fos_lab = self._mat_label(self.cr_fosbar)

        # ── 3.6줄: 🔴 **에센스 (제작법이 「에센스」일 때만 뜬다 · CE장)** ──────
        # 저쪽을 그대로 밟아 보고 만들었다 (2026-08-07) —
        #   무리(갑옷) → 기본형(DEX) → 제작법(Essences) → **「Choose an essence」 24종**
        # 을 고르면 접두·접미 표가 그 자리에서 다시 계산된다. 갑옷에 탐욕을 걸면
        # 접두가 **46줄/45,500 → 33줄/32,500** 이 된다 (저쪽 `m=essence&e=1233`).
        # ⚠ 저쪽은 칩 24개를 늘어놓고 **호버하면 부위별 보장 모드**를 띄운다.
        #   우리는 화석과 같은 콤보 한 줄이고, 콤보 글에 「지금 이 부위에서 무엇을
        #   보장하나」를 실어서 그 호버를 대신한다.
        # ⚠ **하나만 고른다** — 저쪽도 하나다 (화석만 넷까지다).
        self.cr_essbar = ttk.Frame(self.tab_craft, padding=(4, 4, 4, 0))
        ttk.Label(self.cr_essbar, text="에센스", font=(FONT, 9), width=8).pack(side="left")
        self.cr_ess = tk.StringVar()
        self.cr_ess_cb = SearchCombo(self.cr_essbar, textvariable=self.cr_ess,
                                     values=[], width=34, font=(FONT, 9))
        self.cr_ess_cb.pack(side="left")
        self._wide_list(self.cr_ess_cb, 560)
        self.cr_ess_cb.bind("<<ComboboxSelected>>", lambda _e: self.craft_essence_pick())
        ttk.Button(self.cr_essbar, text="걸기", width=5,
                   command=self.craft_essence_pick).pack(side="left", padx=3)
        ttk.Button(self.cr_essbar, text="비우기", width=6,
                   command=self.craft_essence_clear).pack(side="left")
        self.cr_essence = None                 # 건 에센스 한 줄 (dict) · 없으면 None
        self._cr_ess_all = []                  # 이 부위에 쓸 수 있는 에센스 전량
        self._cr_ess_cls = None                # 그 목록이 어느 등급 것인가
        self.cr_ess_lab = self._mat_label(self.cr_essbar)

        # ── 3.7줄: 🔴 **영향력 엑잘 (제작법이 「영향력 엑잘」일 때만 뜬다 · CE장)** ──
        # 저쪽에서는 제작법 칸이 여섯으로 나뉘어 있다 —
        #   Shaper's / Elder's / Crusader's / Hunter's / Redeemer's / Warlord's Exalted Orb
        # 고르면 **그 영향력 풀만** 굴러간다. 갑옷(DEX) + 쉐이퍼면 접두가
        # **8줄 / 3,000** 이고 백분율의 분모도 그 3,000 이 된다 (BX장에서 맞춰 둔 값이다).
        # ⚠ 저쪽은 고른 순간 위쪽 **Influence(s) 칸에도 그 영향력이 자동으로 찍힌다.**
        #   우리도 같이 맞춘다 (`craft_influences` 가 그 값을 쓰므로 ◆ 표시가 따라온다).
        self.cr_exbar = ttk.Frame(self.tab_craft, padding=(4, 4, 4, 0))
        # ⚠ 이름표는 **「엑잘」**이다. 「영향력」이라고 적었더니 바로 윗줄(아이템이 가진
        #   영향력)과 글자가 겹쳐 무엇이 무엇인지 알 수가 없었다 (띄워 보고 고쳤다)
        ttk.Label(self.cr_exbar, text="엑잘", font=(FONT, 9), width=8).pack(side="left")
        self.cr_ex = tk.StringVar(value=INFLUENCES[1][1])          # 쉐이퍼
        self.cr_ex_cb = ttk.Combobox(self.cr_exbar, textvariable=self.cr_ex,
                                     state="readonly", width=10, font=(FONT, 9),
                                     values=[ko for _t, ko in INFLUENCES])
        self.cr_ex_cb.pack(side="left")
        self.cr_ex_cb.bind("<<ComboboxSelected>>", lambda _e: self.craft_infex_pick())
        self.cr_ex_lab = self._mat_label(self.cr_exbar)

        # ── 3.8줄: 🔴 **요구 조건 — 조합 확률** (CL장) ──────────────────────
        # 저쪽 Calculator 의 핵심이다. 표에 적혀 있는 그대로 —
        #   「LEFT click to expand and add modifiers as requirements」
        # 담아 두면 **그것들이 한 아이템에 같이 붙을 확률**을 낸다. 저쪽 화면은 이렇다 —
        #   ITEM REQUIREMENTS / G1 PREFIXES / P1 회피 (15-26)% 증가  <=8  ...  Avg.tries 13
        #   FINAL CALCULATION  36.257%  ~3      AVG. SPENDING PER SUCCESS  3 Chaos Orbs
        # 🔴 **모드 하나의 몫**을 보러 오는 게 아니라 이걸 보러 오는 것이다 —
        #    「생명력 T1 과 화염 저항 T2 를 같이 뽑을 확률」.
        # ⚠ 저쪽은 왼쪽 클릭이 담기인데 우리는 그게 이미 **펴기**다 (BQ장) →
        #   표에서 줄을 고르고 **「담기」**를 누른다.
        self.cr_reqbar = ttk.Frame(self.tab_craft, padding=(4, 4, 4, 0))
        # ⚠ **만들 때 바로 붙인다** (영향력 줄·태그 줄과 같이). 안 붙여 뒀더니 첫 화면에
        #   요구 조건 줄이 없다가 **제작법을 한 번 눌러야** 나타났다 (찍어 보고 알았다)
        self.cr_reqbar.pack(side="top", fill="x")
        ttk.Label(self.cr_reqbar, text="요구 조건", font=(FONT, 9),
                  width=8).pack(side="left")
        ttk.Button(self.cr_reqbar, text="담기", width=5,
                   command=self.craft_req_add).pack(side="left", padx=3)
        ttk.Button(self.cr_reqbar, text="비우기", width=6,
                   command=self.craft_req_clear).pack(side="left")
        ttk.Label(self.cr_reqbar, text="굴리기", font=(FONT, 9)).pack(side="left",
                                                                   padx=(10, 3))
        self.cr_req_way = tk.StringVar(value=REQ_WAYS[0][1])
        self.cr_req_cb = ttk.Combobox(self.cr_reqbar, textvariable=self.cr_req_way,
                                      state="readonly", width=12, font=(FONT, 9),
                                      values=[ko for _m, ko in REQ_WAYS])
        self.cr_req_cb.pack(side="left")
        ttk.Button(self.cr_reqbar, text="굴려 보기", width=9,
                   command=self.craft_req_run).pack(side="left", padx=3)
        self.cr_reqs = []                      # 담은 조건 [{family,gen,tier,text}]
        self.cr_req_lab = self._mat_label(self.cr_reqbar)

        # ── 4줄: 태그 칩 (접두·접미에서만 뜬다) ──
        self.cr_tagbar = ttk.Frame(self.tab_craft, padding=(4, 4, 4, 0))
        self.cr_tagbar.pack(side="top", fill="x")
        self.cr_tagbar2 = ttk.Frame(self.tab_craft, padding=(4, 0, 4, 0))
        self.cr_tagbar2.pack(side="top", fill="x")
        ttk.Label(self.cr_tagbar, text="태그", font=(FONT, 9)).pack(side="left", padx=(0, 6))
        ttk.Label(self.cr_tagbar2, text="", font=(FONT, 9),
                  width=4).pack(side="left", padx=(0, 6))
        self.cr_tag, self.cr_tag_btn = {}, {}
        for n, (tag, ko) in enumerate(CRAFT_TAGS):
            bar = self.cr_tagbar if n < TAGS_PER_ROW else self.cr_tagbar2
            v = tk.IntVar(value=TAG_OFF)
            self.cr_tag[tag] = v
            b = tk.Button(bar, text=ko, font=(FONT, 9), bd=1, relief="raised",
                          padx=7, pady=2, bg="#FCFCFC", activebackground="#E8F0FB",
                          command=lambda t=tag: self.craft_tag_cycle(t))
            b.pack(side="left", padx=1)
            self.cr_tag_btn[tag] = (b, ko)
        ttk.Button(self.cr_tagbar2, text="태그 ✕", width=6,
                   command=self.craft_tags_clear).pack(side="left", padx=(8, 0))
        # 🔴 「무엇이 몇 개」와 안내 글씨를 조작 줄에 같이 두면 **그게 창 폭을 끈다.**
        #    둘이 223 + 256px 라 표가 804px 인데도 제작 탭이 1,354px 을 요구했다 —
        #    창 크기는 제일 넓은 탭을 따르므로 메인창이 통째로 1,378px 이 됐다.
        #    줄을 나눠 아래로 내린다 (유니크 탭·피커와 같은 처리 · 개발기록 O장).
        chint = self.cr_chint = ttk.Frame(self.tab_craft, padding=(6, 0, 6, 4))
        chint.pack(fill="x")
        self.cr_count = ttk.Label(chint, text="", font=(FONT, 9), foreground="#666")
        self.cr_count.pack(side="left")
        # ⚠ 확률은 **접두·접미 전용** 이야기다. 작업대는 굴러가는 게 아니라 돈 내고 붙이는
        #   것이라 확률이 없다 — 그 모드에서는 이 줄을 숨긴다 (craft_mode).
        # 🔴 **요구 폭을 한 글자로 둔다** (EN장 · AP·CT장의 그 수법) — 안 그러면
        #    이 줄이 길어진 만큼 **메인창이 그대로 넓어진다.** 「그룹 번호가 …」를
        #    더했더니 요구 폭이 489 → 721 이 되어 메인창이 1,054 가 됐다 (못은 1,024).
        #    ㉠ `width=1`  → 창을 못 끈다   ㉡ `fill/expand` → 남는 자리를 다 받아 넓게 그린다
        self.cr_hint = ttk.Label(chint, foreground="#666", font=(FONT, 9), width=1,
                                 anchor="w",
                                 text="접두% 는 기본 구획 안에서의 몫 · 전체% 는 접두+접미 중의 몫"
                                      " · 줄을 펼치면 티어"
                                      " · 그룹 번호가 같으면 한 아이템에 하나만 붙습니다")
        self.cr_hint.pack(side="left", fill="x", expand=True, padx=12)

        # ── 5줄: 기본형이 원래 갖고 있는 것 — **수치**와 **암시** ──
        # 수치  방어도·회피·보호막·수호·막기 · 물리 피해·치명타·공속·사거리 + 퀄리티 20%
        #       자료는 `craft_base.stat_ko`·`stat_q20` (poe1_data/build_base_stats.py · BS장)
        # 암시  🔴 **기본형이 원래 갖고 있는 것**이라 접두·접미와 함께 봐야 뜻이 있다.
        #       자료는 AZ장에서 뽑아 뒀는데(`craft_base.implicit_ko` 588종) 화면이 없었다.
        #
        # ⚠ **자리를 픽셀로 못 박는다.** 여기에 그냥 라벨을 놓으면 긴 글(암흑의 반지 암시는
        #   두 줄이고, 방패 수치는 한 줄에 55자다)이 제작 탭의 요구 폭을 끌어올려
        #   메인창이 통째로 벌어진다 — AP장의 그 함정이고 이미 세 번 물렸다.
        #   넘치면 `_clip` 으로 잘라 적는다.
        # 🔴 **줄 두 개를 한 칸에 넣는다.** 수치를 따로 한 줄로 두었더니 제작 탭이 503px 이
        #   되어 **시뮬레이터 탭(488)을 넘어섰다** — 그러면 메인창이 통째로 15px 높아진다
        #   (t_detail 의 「제일 높은 탭도 아니다」가 잡아 줬다). 칸을 합치면 테두리·여백이
        #   한 벌 줄어 482px 이 된다. 폭도 700 → 900 으로 넓어져 암시가 덜 잘린다
        IMP_W = 900
        # 🔴 **여기는 두 줄 그대로다** (DR장). 요구 사항 줄을 따로 놓으면 탭이 509 → 528 이
        #    되어 못(511)과 메인창 못(680 · 677 → 696)을 둘 다 깬다. 그래서 **요구 사항을
        #    암시 줄과 한 칸에 나눠 쓴다** — BS장이 수치 줄에 쓴 것과 똑같은 수다.
        #    ⚠ 나눠 써도 되는 근거는 **재 봤기 때문**이다 — 요구+암시가 제일 넓은 것이
        #      「어둑한 반지」 887px (칸 894). 암시가 긴 것은 반지·목걸이인데 그것들은
        #      요구 능력치가 없어 「요구 사항 레벨 N」뿐이라 짧다. 넘치는 것 0 / 588
        two = self._line_h(10) + self._line_h()
        self.cr_impbar = ttk.Frame(self.tab_craft, padding=(6, 0, 6, 4))
        self.cr_impbar.pack(fill="x")
        # ⚠ 이름표 둘도 **같은 높이로 못 박는다.** 안 그러면 라벨 기본 여백만큼 칸보다
        #   커지고 그 차이가 그대로 탭 높이가 된다
        cap = ttk.Frame(self.cr_impbar, width=30, height=two)
        cap.pack(side="left", anchor="n")
        cap.pack_propagate(False)
        # ⚠ 이름표는 **둘째 줄의 맨 앞엣것**을 적는다. 찍어 보니 「요구」로 바꿨더니 뒤에
        #   붙은 고정 속성이 요구 사항의 일부로 읽혔다. 요구 사항 글은 **제 이름을 달고
        #   있어**(「요구 사항 …」) 이름표가 없어도 갈리지만, 고정 속성은 안 그렇다
        # 🔴 「암시」가 아니라 **「고정 속성」**이다 (DT장) — 클라이언트 공식 낱말이고
        #   (`ModDescriptionLineImplicit` = 「고정 속성 부여」) 거래소 그룹 이름도 「고정」이다.
        #   「암시」는 implicit 을 직역한 **우리가 지어낸 말**이었다 (사용자 지적)
        for t in ("수치", "고정"):
            ttk.Label(cap, text=t, font=(FONT, 9), foreground="#666").pack(anchor="w")
        impbox = ttk.Frame(self.cr_impbar, width=IMP_W, height=two)
        impbox.pack(side="left", padx=(6, 0))
        impbox.pack_propagate(False)
        self.cr_imp_w = self.cr_stat_w = IMP_W
        # 수치는 **값(굵게)과 퀄리티(흐리게)를 라벨 둘로** 나눈다 — 한 색으로 적었더니
        # 안내줄과 구별이 안 됐다 (`_stat_note` 머리말)
        srow = ttk.Frame(impbox)
        srow.pack(side="top", fill="x")
        self.cr_stat = ttk.Label(srow, text="", font=(FONT, 10, "bold"))
        self.cr_stat.pack(side="left")
        self.cr_stat_q = ttk.Label(srow, text="", font=(FONT, 9))
        self.cr_stat_q.pack(side="left")
        # 둘째 줄 — **고정 속성(초록) · 인챈트(보라) · 요구 사항(회색)**.
        # ⚠ 자리는 **요구 사항이 먼저 챙긴다** (`craft_imp_note`) — 잘려서 사라지면
        #   안 되는 쪽은 나중에 붙인 것들이다. 재 보면 넘치는 것은 0 / 588 이다
        irow = ttk.Frame(impbox)
        irow.pack(side="top", fill="x")
        self.cr_imp = ttk.Label(irow, text="", font=(FONT, 9), foreground="#33582F")
        self.cr_imp.pack(side="left")
        # 🔴 인챈트는 **부적 43종만** 갖고 있다 (DT장). 없으면 빈 라벨이라 자리를 안 먹는다
        self.cr_ench = ttk.Label(irow, text="", font=(FONT, 9), foreground="#6A4FA3")
        self.cr_ench.pack(side="left")
        self.cr_stat_r = ttk.Label(irow, text="", font=(FONT, 9))
        self.cr_stat_r.pack(side="left")

        # ── 6줄: 표 ──
        # 접두·접미는 **좌우 두 개**, 나머지 제작법은 왼쪽 하나만 쓰고 오른쪽을 뗀다.
        # 🔴 `self.craft` 가 그 「왼쪽 하나」다 — 작업대·리그 제작 화면이 전부 이것을 쓴다.
        # ── 6줄: 눌린 줄의 **온전한 글** (BQ장) ──
        # 🔴 효과 열이 잘린다. 좌우 두 표라 991px 에서는 한 쪽이 222px 뿐이고 긴 모드는
        #    1,061px 이다 — 창을 1,407px 로 넓혀도 안 담긴다. 가로로 밀어 읽을 수는 있지만
        #    **밀 때마다 딴 줄을 읽게** 된다. 누른 줄 하나만 여기 펴 준다.
        # ⚠ **글자를 접어서** 보여준다 (`wrap="word"`). 자리를 픽셀로 못 박고 잘라 적는
        #   다른 자리들과 다른 처리인데, 여기는 **다 읽는 것이 목적**이라 자를 수가 없다.
        #   대신 `width=1` 로 두어 **요구 폭을 1글자**로 만든다 — 창을 안 끌고 가면서
        #   실제로는 `fill="x"` 로 창 폭만큼 펴진다 (AP장을 비켜 가는 길).
        # ⚠ **다섯 줄이다.** 셋으로 뒀더니 스탯이 둘인 모드에서 넷째 줄이 잘렸다
        #   (이름 + 숫자 줄 + 스탯들). 스탯이 여섯인 모드도 있어 **세로 막대**를 같이 단다 —
        #   높이는 여기서 멈춘다 (더 키우면 이 탭이 시뮬레이터 탭보다 높아진다)
        dt = ttk.Frame(self.tab_craft, padding=(4, 2, 4, 2))
        dt.pack(side="bottom", fill="x")
        dsb = ttk.Scrollbar(dt, orient="vertical")
        dsb.pack(side="right", fill="y")
        self.cr_detail = tk.Text(dt, height=5, width=1, wrap="word", font=(FONT, 10),
                                 bd=1, relief="solid", bg="#FCFCFC", state="disabled",
                                 yscrollcommand=dsb.set)
        self.cr_detail.pack(side="left", fill="x", expand=True)
        dsb.configure(command=self.cr_detail.yview)
        self.cr_detail.tag_configure("head", font=(FONT, 10, "bold"))
        self.cr_detail.tag_configure("num", foreground="#1F5C8B")
        self.cr_detail.tag_configure("dim", foreground="#888")

        self.cr_body = ttk.Frame(self.tab_craft)
        self.cr_body.pack(side="top", fill="both", expand=True)
        self.cr_left, self.cr_left_t, self.craft = self._craft_pane("craft")
        self.cr_right, self.cr_right_t, self.craft2 = self._craft_pane("craft2")
        self.cr_left.pack(side="left", fill="both", expand=True)
        self.cr_right.pack(side="left", fill="both", expand=True)
        # 줄을 고르면 아래 칸에 편다 (좌우 두 표 다)
        for _tv in (self.craft, self.craft2):
            _tv.bind("<<TreeviewSelect>>",
                     lambda _e, t=_tv: self.craft_detail(t), add="+")
        # 접미 쪽은 옅은 배경으로 갈라 둔다 (한 표였을 때부터 쓰던 표시)
        self.craft2.tag_configure("suffix", background="#F6F6FA")
        self.cr_bases = []
        self.craft_load()

    # 🔴 **칩 하나 안에 「그림+이름」을 여럿 놓는다** (DV장 · 사용자 지시) —
    #    「(상징) 세계 포식자 · (상징) 작열의 총주교」.
    #    ⚠ `tk.Radiobutton` 은 **그림을 하나만** 받는다 (`compound` 는 그림 한 장과 글
    #      한 덩이를 놓는 자리다). 그래서 이것만 **칸(Frame)으로 칩 모양을 흉내 낸다** —
    #      테두리·바탕·눌린 모양을 손으로 맞추고, 안의 라벨을 다 누를 수 있게 묶는다.
    #    ⚠ 그림은 **부르는 쪽이 붙들어야** 한다 (`_cr_icon`) — 안 그러면 회수돼 빈 칸이 된다
    CHIP_BG, CHIP_ON, CHIP_HOT = "#FCFCFC", "#CDE0F5", "#E8F0FB"

    def _make_chip(self, parent, m):
        """제작법 칩 하나 — **갈래에 따라 라디오버튼이거나 칸이다** (DV장).

        `CRAFT_PARTS` 에 적힌 것만 칸이 된다 (그림·이름을 짝지어 놓아야 해서다).
        둘 다 `pack`·`winfo_reqwidth` 가 되므로 **줄 흘리기(DM장)는 그대로 돈다.**
        """
        parts = CRAFT_PARTS.get(m)
        if parts:
            imgs = getattr(self, "_cr_icon2", {}).get(m) or [None] * len(parts)
            return self._chip_multi(
                parent, [(img, txt) for img, (_k, txt) in zip(imgs, parts)],
                m, self.cr_gen, self.craft_mode)
        return self._chip(parent, tk.Radiobutton, text=m, value=m,
                          variable=self.cr_gen, command=self.craft_mode,
                          **self._icon_kw(m))

    def _chip_multi(self, parent, parts, value, variable, command, sep=" · "):
        """칩 모양의 칸 하나. `parts` 는 `[(그림, 글), …]` — 그림은 없어도 된다.

        고른 값이 되면 **눌린 모양**으로 바뀐다 (`variable` 을 지켜본다).
        ⚠ `_chip` 이 만드는 라디오버튼과 **같아 보여야** 한다 — 테두리 1 · 도드라짐 ·
          padx 7 · pady 2 · 같은 색 셋. 여기 숫자를 바꾸면 저쪽도 같이 바꿀 것.
        """
        box = tk.Frame(parent, bd=1, relief="raised", bg=self.CHIP_BG,
                       padx=7, pady=2)
        kids = []
        for i, (img, txt) in enumerate(parts):
            if i:
                kids.append(tk.Label(box, text=sep, font=(FONT, 9), bg=self.CHIP_BG))
            if img is not None:
                kids.append(tk.Label(box, image=img, bg=self.CHIP_BG))
            kids.append(tk.Label(box, text=txt, font=(FONT, 9), bg=self.CHIP_BG))
        for w in kids:
            w.pack(side="left")

        def paint(*_a):
            on = variable.get() == value
            bg = self.CHIP_ON if on else self.CHIP_BG
            box.config(relief="sunken" if on else "raised", bg=bg)
            for w in kids:
                w.config(bg=bg)

        def hit(_e=None):
            variable.set(value)
            paint()
            command()

        for w in [box] + kids:
            w.bind("<Button-1>", hit)
        variable.trace_add("write", paint)
        paint()
        box.pack(side="left", padx=1)
        # 🔴 **한 번 재게 만든다.** 칸은 그려 보기 전까지 `winfo_reqwidth()` 가 **1** 이라,
        #    줄 흘리기(DM장)가 이 칩을 「폭 1」로 보고 안 흘렸다 — 제작 탭이 960 → 1,086 이
        #    되어 못(967)을 깼다. 라디오버튼은 글로 바로 재지므로 이 함정이 없었다
        box.update_idletasks()
        return box

    @staticmethod
    def _chip(parent, cls, **kw):
        """제작법 격자 버튼·태그 칩 하나. `cls` 는 `tk.Radiobutton` 아니면 `tk.Checkbutton`.

        🔴 **ttk 의 `Toolbutton` 을 쓰면 안 된다.** 윈도우 테마에서는 눌리기 전까지
           테두리를 안 그려서 **그냥 적어 둔 글씨로 보인다** (누를 수 있는 줄 모른다).
           옛 tk 위젯에 `indicatoron=False` 를 주면 튀어나온 테두리가 그려지고
           고른 것은 눌린 채로 남는다 — craftofexile 의 칩과 같은 모양이다.
        """
        w = cls(parent, indicatoron=False, font=(FONT, 9), bd=1, relief="raised",
                padx=7, pady=2, bg="#FCFCFC", selectcolor="#CDE0F5",
                activebackground="#E8F0FB", **kw)
        w.pack(side="left", padx=1)
        return w

    # 표 한 짝이 **스스로 주장하는 크기**. 아래 `pack_propagate(False)` 와 한 벌이다
    # ⚠ 236 이었는데 **200 으로 줄였다.** 아래에 「눌린 줄을 펴는 칸」이 생기면서(BQ장)
    #   제작 탭이 505px 을 요구해 시뮬레이터 탭(488)보다 높아졌다 — 메인창이 세로로 커진다.
    #   표가 스스로 주장하는 높이만 줄인 것이고, `expand` 라 **그려질 때는** 남는 자리를
    #   다 가져가므로 보이는 줄 수는 그대로다
    # ⚠ 200 → **188**. 요구 조건 줄(CL장)이 붙으면서 제작 탭이 **520px** 을 요구해
    #   시뮬레이터 탭(511)을 넘었다 — 그러면 메인창이 통째로 세로로 커진다.
    #   표는 `expand` 라 **그려질 때는 남는 자리를 다 가져가므로** 보이는 줄 수는 그대로다
    PANE_W, PANE_H = SPLIT_W + 19, 136

    def _craft_pane(self, name):
        """제작 탭의 표 한 짝 — 머리글 + 표. 좌우 두 짝을 같은 것으로 만든다.

        머리글에 「접두 62」처럼 개수까지 적는다. 두 표가 나란히 서면
        **어느 쪽이 접두인지**가 안내줄 한 줄로는 안 보이기 때문이다.

        🔴 **크기를 못 키우게 막아 둔다(`pack_propagate(False)`).** 안 막으면
           `_fit_last` 가 효과 열을 글자에 맞춰 늘릴 때 **표의 요구 폭이 따라 커져서**
           - 메인창이 991 → 1,235px 로 벌어지고
           - 좌우 두 짝의 요구 폭이 서로 달라져 한쪽이 넓게 잡힌다
           - 심하면 둘이 안 들어가 오른쪽이 통째로 사라진다 (AW장과 같은 꼴)
           여기서 잡아 두면 표는 안에서 얼마든지 넓어지고 **넘치는 만큼 가로로 밀린다.**
           ⚠ 막으면 높이도 스스로 못 잡으므로 `PANE_H` 를 같이 적어 줘야 한다 (안 그러면 0).
        """
        outer = ttk.Frame(self.cr_body, width=self.PANE_W, height=self.PANE_H)
        outer.pack_propagate(False)
        title = ttk.Label(outer, text="", font=(FONT, 9, "bold"), foreground="#333")
        title.pack(side="top", anchor="w", padx=4)
        # 아래에서 만드는 표는 **나무**로도 쓴다 (`craft_fill` 이 `show` 를 갈아 끼운다)
        # 🔴 가로 스크롤 막대를 단다 — 좌우 두 표라 긴 모드 글은 창을 넓혀도 안 담긴다
        #    (가장 긴 것 1,061px). 맨 끝 열을 **글자에 맞춰 늘리고**(`_fit_last`)
        #    나머지는 옆으로 밀어 읽는다 (poedb 의 표와 같은 방식).
        tv = self._make_tree(outer, [(k, l, w, a, None) for k, l, w, a in SPLIT_COLS], name,
                             hscroll=True)
        return outer, title, tv

    def craft_inf_changed(self):
        """첫 칸을 바꿨다 — **둘째 칸을 열지 잠글지** 정한다.

        ⚠ 「없음」이나 「전체(여섯)」일 때는 둘째 칸이 뜻이 없다. 잠그고 비운다.
        ⚠ 같은 것을 두 번 고르면 아무 일도 안 일어나므로 그때도 둘째를 비운다.
        """
        first = self.cr_inf.get()
        ok = first not in (INF_NONE, INF_ALL)
        if not ok or self.cr_inf2.get() == first:
            self.cr_inf2.set(INF_NONE)
        self.cr_inf2_cb.config(state="readonly" if ok else "disabled")
        self.craft_refresh()

    def craft_influences(self):
        """지금 고른 영향력 → 내부 태그 목록. 「전체」면 여섯 다."""
        ko2tag = dict((ko, t) for t, ko in INFLUENCES)
        first = self.cr_inf.get()
        if first == INF_ALL:
            return [t for _t, t in sorted(ko2tag.items())]
        out = []
        for v in (first, self.cr_inf2.get()):
            t = ko2tag.get(v)
            if t and t not in out:
                out.append(t)
        return out

    def craft_tag_cycle(self, tag):
        """칩을 누르면 **안 씀 → 있어야 → 없어야 → 안 씀** 으로 돈다 (CN장)."""
        v = self.cr_tag[tag]
        v.set((int(v.get() or 0) + 1) % 3)
        self._craft_tag_paint(tag)
        self.craft_refresh()

    def _craft_tag_paint(self, tag):
        """칩 모양을 상태에 맞춘다. **없어야**는 글 앞에 `¬` 를 붙이고 붉게 눌러 둔다."""
        b, ko = self.cr_tag_btn[tag]
        st = int(self.cr_tag[tag].get() or 0)
        if st == TAG_ON:
            b.config(text=ko, relief="sunken", bg="#CDE0F5", fg="black")
        elif st == TAG_NOT:
            b.config(text="¬" + ko, relief="sunken", bg="#F3D3D0", fg="#8A2F27")
        else:
            b.config(text=ko, relief="raised", bg="#FCFCFC", fg="black")

    def craft_tags_clear(self):
        for t, v in self.cr_tag.items():
            v.set(TAG_OFF)
            self._craft_tag_paint(t)
        self.craft_refresh()

    def craft_tags_on(self):
        """**있어야** 하는 태그. 적어 둔 차례대로 준다 (안내줄 순서가 안 흔들리게).

        ⚠ 밖(검사)에서 `cr_tag["life"].set(True)` 로 켜기도 한다 — `IntVar` 라
          참은 1 로 들어가므로 그대로 돈다 (칩 모양만 다시 칠해 주면 된다).
        """
        return [t for t, _ko in CRAFT_TAGS if int(self.cr_tag[t].get() or 0) == TAG_ON]

    def craft_tags_off(self):
        """🔴 **없어야** 하는 태그 (저쪽의 `Non-` 칩)."""
        return [t for t, _ko in CRAFT_TAGS if int(self.cr_tag[t].get() or 0) == TAG_NOT]

    def bench_refresh(self):
        """장인의 작업대 — 고른 **등급**에 쓸 수 있는 제조법을 비용과 함께.

        ⚠ 기본형·아이템 레벨은 안 쓴다. 작업대는 등급 단위이고 굴러가는 게 아니라
          돈을 내고 붙이는 것이라 티어·확률·가중치가 없다.
        """
        tv = self.craft
        self._set_cols(tv, BENCH_COLS)
        tv.delete(*tv.get_children())
        cls = self.cr_cls.get()
        try:
            import poe_db as PDB
            con = PDB.connect()
            rows = PDB.bench_recipes(con, None if cls == ALL else cls,
                                     q=self.cr_q.get().strip() or None)
            con.close()
        except Exception as e:
            self.cr_count.config(text="읽지 못했습니다: %s" % type(e).__name__)
            return
        st = self._sort.get("craft")
        if st:
            # 비용은 글자가 아니라 **개수**로 정렬한다 (「x10」이 「x2」보다 크다)
            k = "cost_key" if st[0] == "cost" else st[0]
            rows.sort(key=lambda x, k=k: x.get(k) if k == "cost_key" else str(x.get(k) or ""),
                      reverse=st[1])
        self._mark_headers(tv)
        wide = 0
        for n, x in enumerate(rows):
            x["text_1"] = (x["text_ko"] or "").replace("\n", " · ")
            vals = [x.get(k) or "" for k, _l, _w, _a in BENCH_COLS]
            wide = max(wide, self._f10.measure(str(vals[-1])))
            tv.insert("", "end", iid=str(n), values=vals)
        self._fit_last(tv, BENCH_COLS, wide)
        self.craft_rows = rows
        self.cr_count.config(
            text="장인의 작업대 · %s · 제조법 %d"
                 % (cls if cls != ALL else "모든 등급", len(rows)))

    def _league_rows(self, cols, rows, note):
        """리그 제작 세 화면이 같은 모양이라 그리는 일을 하나로 모은다."""
        tv = self.craft
        self._set_cols(tv, cols)
        tv.delete(*tv.get_children())
        st = self._sort.get("craft")
        if st:
            rows.sort(key=lambda x, k=st[0]: str(x.get(k) or ""), reverse=st[1])
        self._mark_headers(tv)
        wide = 0
        for n, x in enumerate(rows):
            vals = [x.get(k) or "" for k, _l, _w, _a in cols]
            wide = max(wide, self._f10.measure(str(vals[-1])))
            tv.insert("", "end", iid=str(n), values=vals)
        self._fit_last(tv, cols, wide)
        self.craft_rows = rows
        self.cr_count.config(text=note)

    # ⛔ **`fossil_refresh`·`essence_refresh` 는 없앴다** (2026-08-07 · CD·CE장) —
    #    화석과 에센스는 이제 목록 화면이 아니라 **접두·접미 표를 다시 계산하는**
    #    제작법이다 (craftofexile 의 Calculator 와 같다). 무엇을 하는 재료인가는
    #    고르는 콤보 글에 실려 있다 (`craft_fossil_load`·`craft_essence_load`).
    #    ⚠ 남겨 두면 「아직 그 화면이 있다」로 읽힌다 — 열 목록도 같이 지웠다.

    def oil_refresh(self):
        """성유 — 갈래로 안 거른다. **검색이 갈래에도 걸리므로** 「반지」로 치면 반지 것만 뜬다."""
        try:
            import poe_db as PDB
            con = PDB.connect()
            rows = PDB.oil_recipes(con, None, self.cr_q.get().strip() or None)
            con.close()
        except Exception as e:
            self.cr_count.config(text="읽지 못했습니다: %s" % type(e).__name__)
            return
        self._league_rows(OIL_COLS, rows, "성유 제조법 %d줄" % len(rows))

    def _simple_refresh(self, fn, cols, label):
        """야수·수확·미궁·강령술사 — 넷 다 **검색만** 쓰므로 그리는 일이 같다."""
        try:
            import poe_db as PDB
            con = PDB.connect()
            rows = fn(con, self.cr_q.get().strip() or None)
            con.close()
        except Exception as e:
            self.cr_count.config(text="읽지 못했습니다: %s" % type(e).__name__)
            return
        for x in rows:
            for k in ("text_ko", "beasts", "note"):
                if k in x:
                    x[k] = " · ".join((x[k] or "").splitlines())
            # 🔴 야수는 **조건**을 결과 뒤에 이어 붙인다 (열을 따로 못 둔다 · BEAST_COLS)
            if "note" in x:
                x["result_1"] = (x["text_ko"] or "") + (
                    BEAST_NOTE % x["note"] if (x["note"] or "").strip() else "")
        self._league_rows(cols, rows, "%s %d줄" % (label, len(rows)))

    def beast_refresh(self):
        import poe_db as PDB
        self._simple_refresh(PDB.bestiary_recipes, BEAST_COLS, "야수 제조법")

    def harvest_refresh(self):
        import poe_db as PDB
        self._simple_refresh(PDB.harvest_crafts, HARVEST_COLS, "수확 제작")

    def lab_refresh(self):
        import poe_db as PDB
        self._simple_refresh(PDB.lab_crafts, LAB_COLS, "미궁 각인")

    # ⛔ **`necro_refresh` 는 없앴다** (2026-08-07 · CK장) — 강령술사(무덤 제작)는
    #    **지난 리그**다 (Necropolis 3.24 · 2024-07-23 종료 · poewiki). 지금 리그에서
    #    할 수 없는 것을 제작법 칸에 두면 **할 수 있는 일로 읽힌다**.
    #    ⚠ 자료는 안 지웠다 — `necro_mod` 189줄과 `poe_db.necro_mods` 는 그대로다.

    def craft_load(self):
        """등급 목록을 채우고 첫 기본형을 고른다."""
        self.cr_bases = []
        try:
            import poe_db as PDB
            con = PDB.connect()
            if not PDB.has_craft(con):
                con.close()
                self.cr_count.config(
                    text="craft_mod 표가 없습니다 — poe1_data/build_craft_mods.py 로 만드십시오")
                return
            cls = [r[0] for r in con.execute(
                "SELECT cls_ko FROM craft_base WHERE cls_ko<>'' GROUP BY cls_ko"
                " ORDER BY COUNT(*) DESC")]
            con.close()
        except Exception:
            return
        self.cr_cls_cb.configure(values=[ALL] + cls)
        if cls:
            self.cr_cls.set(cls[0])
        self.craft_fill_attrs()

    def _load_bases(self, cls_ko):
        """그 부위의 기본형 전부 (계열로 거르기 **전**)."""
        try:
            import poe_db as PDB
            con = PDB.connect()
            rows = [dict(r) for r in PDB.craft_bases(con, None if cls_ko == ALL else cls_ko)]
            con.close()
            return rows
        except Exception:
            return []

    @staticmethod
    def _attrs_of(rows):
        """이 부위에 실제로 있는 능력치 계열만 **적어 둔 차례대로**."""
        have = {_attr_of([t for t in (b["tags"] or "").split(",") if t]) for b in rows}
        return [a for a in ATTR_ORDER if a in have]

    def craft_fill_attrs(self):
        """부위를 골랐다 → **계열 칸을 그 부위에 있는 것만으로** 채운다.

        ⚠ 무기·장신구는 계열 태그가 아예 없다 (요구 능력치가 기본형마다 따로 적혀 있다).
          그때는 「전체」 하나만 두고 **칸을 잠근다** — 고를 것이 없는데 열리면 헷갈린다.
        """
        self._cr_all = self._load_bases(self.cr_cls.get())
        attrs = self._attrs_of(self._cr_all)
        self.cr_attr_cb.configure(values=[ALL] + attrs,
                                  state="readonly" if attrs else "disabled")
        if self.cr_attr.get() not in ([ALL] + attrs):
            self.cr_attr.set(ALL)
        self.craft_fill_bases()

    def craft_fill_bases(self):
        """계열까지 골랐다 → **기본형 칸**. 레벨을 앞에 적어 낮은 것부터 올라간다.

        ⚠ 밖에서 `cr_cls` 만 바꾸고 이 함수를 바로 부르는 곳이 있다 (검사·옛 코드).
          그때 계열 값이 지난 부위 것으로 남아 있으면 목록이 통째로 비므로,
          **없는 계열이면 조용히 「전체」로 되돌린다.**
        """
        if getattr(self, "_cr_all", None) is None or \
                getattr(self, "_cr_all_cls", None) != self.cr_cls.get():
            self._cr_all = self._load_bases(self.cr_cls.get())
        self._cr_all_cls = self.cr_cls.get()
        attrs = self._attrs_of(self._cr_all)
        if self.cr_attr.get() not in ([ALL] + attrs):
            self.cr_attr.set(ALL)
            self.cr_attr_cb.configure(values=[ALL] + attrs,
                                      state="readonly" if attrs else "disabled")
        want = self.cr_attr.get()
        self.cr_bases = [b for b in self._cr_all
                         if want == ALL
                         or _attr_of([t for t in (b["tags"] or "").split(",") if t]) == want]
        vals = [self._base_txt(b) for b in self.cr_bases]
        self.cr_base_cb.configure(values=vals)
        if vals:
            self.cr_base.set(vals[-1])          # 같은 계열이면 보통 높은 것이 쓰인다
        else:
            self.cr_base.set("")
        self.craft_refresh()

    def _set_cols(self, tv, cols):
        """표의 열을 통째로 바꿔 끼운다. 모드가 다르면 보여줄 것이 다르기 때문이다.

        ⚠ 열을 바꾸면 정렬 상태가 뜻을 잃는다 (없는 열 이름이 남는다). 같이 푼다.

        🔴 **같은 열이면 손대지 않고 나간다.** 예전에는 볼 때마다 열을 다시 끼웠는데,
           그때마다 바로 아래 `self._sort.pop` 이 돌아 **머리글 정렬이 매번 풀렸다**
           (`is` 로 견주다 보니 같은 열인 줄을 못 알아봤다 — 넘겨받는 목록이 늘 새것이다).

        🔴 **`-columns` 를 다시 주면 표의 「요구 폭」이 열 하나당 200px 로 굳는다.**
           그 뒤에 폭을 제대로 넣어도 요구 폭은 안 돌아온다 (ttk 가 그때 다시 안 잰다).
           좌우 두 표에서는 이것이 곧바로 드러났다 — 요구 폭 1,019 x 2 가 967px 자리에
           안 들어가서 **오른쪽 표가 통째로 사라졌다.** 폭을 다 넣은 **뒤에**
           `displaycolumns` 를 한 번 주면 그때 다시 잰다.
        """
        if getattr(tv, "_cols_src", None) == list(cols):
            return
        tv.delete(*tv.get_children())
        # ⚠ 접두·접미 화면은 이 표를 **나무**로 쓴다 (`_coe_setup`). 돌아올 때 되돌린다
        tv.configure(show="headings")
        tv._coe_ready = None
        tv._row_src = None              # 나무에서 남긴 원본은 여기서 뜻을 잃는다 (BQ장)
        tv.configure(columns=[c[0] for c in cols])
        for i, c in enumerate(cols):
            key, label, wd, anc = c[0], c[1], c[2], c[3]
            tv.heading(key, text=label, command=lambda k=key, t=tv: self.sort_by(t, k))
            # ⚠ **마지막 열만 늘어나게 둔다.** 모드 글은 660px 짜리도 있어 991px 창에는
            #   애초에 안 들어간다 — 창을 넓히면 그만큼 더 보이게 하는 것이 최선이다.
            #   (앞 열까지 늘리면 이름·부위가 쓸데없이 벌어져 읽기 나빠진다)
            tv.column(key, width=wd, anchor=anc, stretch=(i == len(cols) - 1))
        # ⚠ 열 **이름**을 적어 넣으면 안 된다. 다음번에 다른 열로 갈아 끼울 때
        #   여기 남아 있는 옛 이름 때문에 「Invalid column index」 로 죽는다. `#all` 이면
        #   언제나 맞고, 값이 같아도 다시 재 준다 (재게 하는 것이 목적이다)
        tv.configure(displaycolumns="#all")                 # 요구 폭을 다시 재게 한다
        # 🔴 **창이 이미 넓으면 마지막 열을 여기서 채워 준다.** Tk 는 창 크기가 바뀔 때만
        #    늘리므로(`<Configure>`), 넓은 창에서 열을 갈아 끼우면 마지막 열만 좁은 채로
        #    남고 표 오른쪽에 빈 자리가 생긴다. 제작 탭은 들어갈 때 창을 넓히니
        #    **늘 이 상황이다** (AX장). `<Configure>` 를 억지로 일으켜도 안 늘어난다.
        #    아직 안 그려진 표는 폭이 1 이라 아래 조건에 안 걸린다.
        room = tv.winfo_width() - 2 - sum(c[2] for c in cols[:-1])
        if room > cols[-1][2]:
            tv.column(cols[-1][0], width=room)
        tv._cols_src = list(cols)
        tv._cols = [(c[0], c[1], c[2], c[3], None) for c in cols]
        self._sort.pop(tv._name, None)

    def craft_mode(self):
        """제작법을 바꿨다 — 열을 갈아 끼우고 **그 제작법에서 뜻이 없는 칸을 잠근다.**

        칸을 지우지 않고 잠그는 이유는 자리가 움직이면 눈이 헤매기 때문이다.
        무엇으로 거를 수 있는지가 한눈에 보인다.

            접두·접미  등급 · 기본형 · 아이템 레벨 · 태그 · 검색   ← 표가 좌우 둘
            작업대     등급 · 검색                 (등급 단위라 기본형·레벨은 뜻이 없다)
            에센스     등급 · 검색                 (부위 단위 — 등급으로 부위를 찾는다)
            화석·성유  검색만                      (거를 잣대가 없다)

        ⚠ 태그 칩과 오른쪽 표는 **떼었다 붙인다.** 접두·접미 말고는 태그가 없고
          (작업대·에센스에는 `tags` 자체가 없다) 접두/접미로 갈릴 것도 없다.
          `pack` 은 다시 붙이면 맨 끝으로 가므로 `before=` 로 제자리에 넣는다.
        """
        m = self.cr_gen.get()
        # 🔴 고른 순간 **줄이 칩 하나로 접힌다** (CF장 · 저쪽 그대로)
        self._cr_gen_open = False
        self.craft_mode_fold()
        # 🔴 **화석도 접두·접미 화면이다** (2026-08-07) — craftofexile 의 Calculator 처럼
        #    화석을 걸면 **그 표가 다시 계산**된다. 예전에는 화석 목록으로 갈아 끼웠다
        affix = m in AFFIX_LIKE
        # 🔴 **표를 좌우 둘로 쓰는 제작법** (EK장) — 접두·접미와 **엘드리치**다.
        #    엘드리치는 총주교 하나 · 포식자 하나가 **자리를 따로** 차지한다
        #    (한 표에 섞으면 「이 중 하나가 붙는다」로 읽힌다 · 사용자 지시)
        two = affix or m == ELDRITCH
        need_base = m in BASE_MODES           # 접두·접미 · 화석 · 엘드리치
        use_cls = m not in SEARCH_ONLY
        self.cr_base_cb.config(state="readonly" if need_base else "disabled")
        self.cr_ilvl_e.config(state="normal" if need_base else "disabled")
        self.cr_cls_cb.config(state="readonly" if use_cls else "disabled")
        # 계열은 **기본형을 고를 때만** 뜻이 있다. 그 부위에 계열이 없으면 그때도 잠근다
        self.cr_attr_cb.config(
            state="readonly" if (need_base and len(self.cr_attr_cb.cget("values")) > 1)
            else "disabled")
        if affix:
            self.cr_infbar.pack(side="top", fill="x", before=self.cr_chint)
            # 🔴 요구 조건 줄도 **접두·접미 표를 쓰는 제작법에서만** 뜬다 (CL장)
            self.cr_reqbar.pack(side="top", fill="x", before=self.cr_chint)
            self.cr_tagbar.pack(side="top", fill="x", before=self.cr_chint)
            self.cr_tagbar2.pack(side="top", fill="x", before=self.cr_chint)
            # ⚠ `fill/expand` 를 여기서도 똑같이 줘야 한다 (안 주면 한 글자로 그려진다)
            self.cr_hint.pack(side="left", fill="x", expand=True, padx=12)
        else:
            self.cr_infbar.pack_forget()
            self.cr_reqbar.pack_forget()
            self.cr_tagbar.pack_forget()
            self.cr_tagbar2.pack_forget()
            self.cr_hint.pack_forget()
        if two:
            self.cr_right.pack(side="left", fill="both", expand=True)
            # 「접두 62」 머리글도 두 표일 때만 뜻이 있다. 창 높이가 500px 뿐이라
            # 한 줄이라도 표에 준다
            # 🔴 `before` 는 **형제**라야 한다 — `craft.master` 는 가로 막대 때문에
            #    한 겹 더 깊어서, 그걸로 주면 라벨이 표 안으로 들어가 **깔려 안 보인다**
            #    (EL장 · 사용자가 「여기에 label 로 표기해 달라」고 짚어 줘서 알았다)
            self.cr_left_t.pack(side="top", anchor="w", padx=4, before=self.craft._pane)
            self.cr_right_t.pack(side="top", anchor="w", padx=4, before=self.craft2._pane)
        else:
            self.cr_right.pack_forget()
            self.cr_left_t.pack_forget()
            self.cr_right_t.pack_forget()
        # 재료 고르는 줄은 **그 제작법에서만** 뜬다 (저쪽의 「Choose one to four fossils」·
        # 「Choose an essence」). 늘 띄워 두면 줄이 셋 늘어 제작 탭이 메인창을 끈다 (AP장)
        if m == FOSSIL:
            self.cr_fosbar.pack(side="top", fill="x", before=self.cr_chint)
            self.craft_fossil_load()
        else:
            self.cr_fosbar.pack_forget()
        if m == ESSENCE:
            self.cr_essbar.pack(side="top", fill="x", before=self.cr_chint)
            self.craft_essence_load()
        else:
            self.cr_essbar.pack_forget()
        if m == INFEX:
            self.cr_exbar.pack(side="top", fill="x", before=self.cr_chint)
            self.craft_infex_pick(refresh=False)
        else:
            self.cr_exbar.pack_forget()
        # 수치·암시 줄은 **기본형을 고르는 제작법에서만** 뜻이 있다 (작업대·에센스는 등급
        # 단위라 기본형 칸 자체가 잠긴다). 안 그러면 지난 기본형의 것이 그대로 남는다
        if need_base:
            self.cr_impbar.pack(fill="x", before=self.cr_body)
        else:
            self.cr_impbar.pack_forget()
        # 제작법이 바뀌면 아래 칸에 남아 있던 글은 딴 화면 것이다 — 비운다
        self._cr_say(("줄을 누르면 그 모드를 여기에 온전히 폅니다", "dim"))
        self.craft_refresh()

    # ── 🔴 요구 조건 · 조합 확률 (저쪽 Calculator 의 핵심 · CL장) ────────────
    def craft_req_add(self):
        """표에서 **고른 줄**을 요구 조건에 담는다 (저쪽은 왼쪽 클릭이다).

        🔴 담는 것은 **계열과 티어**다 — id 가 아니다. 티어가 다르면 id 도 달라서
           「생명력 최대치가 T2 이상」이라는 말을 id 로는 적을 수가 없다 (`Cond` 주석).
        ⚠ 티어 줄을 고르면 **그 티어 이상**, 계열 줄을 고르면 **티어를 안 본다**.
          저쪽도 그렇다 (`<= 8` 처럼 상한으로 적는다 · 티어는 작을수록 좋다).
        """
        last = getattr(self, "_cr_last_tv", None)
        order = ([last] if last is not None else []) + [self.craft, self.craft2]
        for tv in order:
            sel = tv.selection()
            if not sel:
                continue
            src = getattr(tv, "_row_src", {}).get(sel[0])
            if not src:
                continue
            m = src["mod"]
            # 🔴 **`family` 다** (`families` 가 아니다). `Cond.test` 가 그 열로 본다 —
            #    넓은 쪽을 넣었더니 「회피 % 증가」가 한 번도 안 맞아 0.00% 가 나왔다.
            #    ⚠ BI·CI장에서도 이 둘을 헷갈렸다. **쓰는 쪽에 맞춰 고를 것**
            fam = m.get("family") or m.get("families") or m.get("id") or ""
            if not fam:
                continue
            self.cr_reqs.append({
                "family": fam, "gen": m.get("gen") or "prefix",
                "tier": src.get("tier"),          # 티어 줄이면 숫자 · 계열 줄이면 None
                "text": (m.get("text_ko") or "").replace("\n", " · ")})
            self._craft_req_note()
            return
        self._mat_say(self.cr_req_lab, "표에서 줄을 먼저 고르십시오")

    def craft_req_clear(self):
        self.cr_reqs = []
        self._craft_req_note()

    def _craft_req_note(self, extra=""):
        if not self.cr_reqs:
            self._mat_say(self.cr_req_lab, "표에서 줄을 골라 담으면 **같이 붙을 확률**을 냅니다")
            return
        bits = []
        for r in self.cr_reqs:
            t = "T%d↑" % r["tier"] if r["tier"] else "티어 무관"
            bits.append("%s(%s)" % (r["text"][:14], t))
        self._mat_say(self.cr_req_lab, extra or ("%d개 — %s" % (len(bits), " + ".join(bits))))

    def craft_req_run(self):
        """담은 조건이 **한 아이템에 같이 붙을 확률**을 굴려서 잰다.

        🔴 셈이 아니라 **굴림**이다 — 조합 확률은 곱셈이 아니기 때문이다.
           같은 자리(접두 셋)를 다투고, 같은 무리는 둘이 못 붙고, 굴리는 개수도 그때그때
           다르다. 제작 순서 탭이 쓰는 그 기계(`run_many`)를 그대로 쓴다.
        ⚠ 한 단계짜리 순서다 — 성공하면 끝(`end`), 실패해도 끝. 그러면 `tried`/`passed`
          가 **한 번 굴렸을 때의 성공률**이 된다 (`run_sequence` 는 「end」를 늘 성공으로
          세므로 `ok` 를 쓰면 안 된다 · 한 번 헷갈릴 뻔했다).
        """
        if not self.cr_reqs:
            self._mat_say(self.cr_req_lab, "담은 조건이 없습니다")
            return
        b = self._cr_base_row()
        if b is None:
            self._mat_say(self.cr_req_lab, "기본형이 없습니다")
            return
        way = next((m for m, ko in REQ_WAYS if ko == self.cr_req_way.get()), "chaos")
        opt = None
        if way == "fossil" and not self.cr_fossils:
            self._mat_say(self.cr_req_lab, "화석을 먼저 담으십시오 (제작법 「화석」)")
            return
        if way == "essence":
            if not self.cr_essence:
                self._mat_say(self.cr_req_lab, "에센스를 먼저 거십시오 (제작법 「에센스」)")
                return
        try:
            import poe_craft as C
            import poe_db as PDB
            con = PDB.connect()
            rules = C.load_rules(con)
            try:
                ilvl = max(1, min(100, int(self.cr_ilvl.get())))
            except ValueError:
                ilvl = 100
            if way == "essence":
                opt = {"mod": PDB.mod_row(con, self.cr_essence["mod_id"])}
            want = REQ_RARITY.get(way)
            rar = {"rare": C.RARE, "magic": C.MAGIC}.get(want, C.NORMAL)

            def fresh():
                it = C.make_item(con, b["en"], rules, ilvl=ilvl)
                if it is not None:
                    it.rarity = rar
                return it

            item0 = fresh()
            if item0 is None:
                con.close()
                self._mat_say(self.cr_req_lab, "이 기본형으로는 못 굴립니다")
                return
            pool = C.Pool(con, item0, influence=self.craft_influences() or None,
                          fossils=self.cr_fossils if way == "fossil" else None)
            conds = [C.Cond(kind="mod", key=r["family"],
                            gen=C.PREFIX if r["gen"] == "prefix" else C.SUFFIX,
                            tier=r["tier"]) for r in self.cr_reqs]
            step = C.Step(method=way, opt=opt, conds=conds, auto=False,
                          on_ok="end", on_fail="end", label=way)
            rng = random.Random(20260807)
            out = C.run_many([step], fresh, pool, rng, runs=REQ_RUNS)
            con.close()
        except Exception as e:
            self._mat_say(self.cr_req_lab, "못 굴렸습니다: %s" % type(e).__name__)
            return
        tried = out["tried"].get(0, 0)
        ok = out["passed"].get(0, 0)
        if not tried:
            self._mat_say(self.cr_req_lab, "못 굴렸습니다 (그 화폐를 못 씁니다)")
            return
        p = 100.0 * ok / tried
        avg = ("평균 %.0f번" % (tried / ok)) if ok else "%d번 굴려 한 번도 못 봤습니다" % tried
        self._craft_req_note("%s %d번 → **%.2f%%** · %s"
                             % (self.cr_req_way.get(), tried, p, avg))

    # ── 🔴 제작법 칩의 아이콘 (CJ장) ────────────────────────────────────
    def _craft_icons_load(self):
        """제작법 아이콘을 **한 번만** 읽어 둔다 (`CRAFT_ICON` 에 적은 것만).

        🔴 `PhotoImage` 는 **참조를 붙들지 않으면 사라진다** — 지역 변수로만 두면
           그 자리에서 회수돼 칩이 빈 칸이 된다. 앱에 매달아 둔다 (유니크 창과 같은 함정).
        ⚠ 못 읽어도 **그냥 넘어간다** — 그림이 없을 뿐 칩은 글자로 멀쩡히 뜬다.
        """
        self._cr_icon = {}
        try:
            import poe_db as PDB
            con = PDB.connect()
            rows = {n: b for n, b in con.execute(
                "SELECT name, image FROM item WHERE name IN (%s)"
                % ",".join("?" * len(CRAFT_ICON)), list(CRAFT_ICON.values()))}
            con.close()
        except Exception:
            return
        for mode, name in CRAFT_ICON.items():
            blob = rows.get(name)
            if not blob:
                continue
            try:
                img = tk.PhotoImage(data=bytes(blob)).subsample(ICON_DIV, ICON_DIV)
            except tk.TclError:
                continue                     # PNG 를 못 읽는 Tk 면 건너뛴다
            self._cr_icon[mode] = img        # ← 참조 유지
        # 🔴 **그림과 이름을 짝지어 놓는 칩** (DM → DV장) — 상징을 **낱장으로** 들고 있다.
        #    예전에는 둘을 한 장으로 붙였는데(`_two_icons`) 그러면 앞에 몰려 나와서
        #    어느 상징이 어느 쪽인지 알 수가 없었다.
        #    ⚠ 못 읽어도 그냥 넘어간다 (그 자리는 글자만 나온다)
        self._cr_icon2 = {}
        for mode, parts in CRAFT_PARTS.items():
            imgs = []
            for key, _txt in parts:
                try:
                    imgs.append(self._ui_icon(key))
                except Exception:
                    imgs.append(None)
            self._cr_icon2[mode] = imgs      # ← 참조 유지
        # 🔴 **UI 그림** (DO장) — `ui_icon` 표에서 온다 (아이템이 아니라 게임 화면 그림).
        #    ⚠ 크기가 제각각이라 `ICON_DIV` 로 나누지 않고 **16px 에 맞춰 줄인다**
        for mode, key in CRAFT_ICON_UI.items():
            try:
                self._cr_icon[mode] = self._ui_icon(key)
            except Exception:
                pass

    ICON_PX = 16                     # 칩에 놓는 그림 한 변 (px)
    ICON2_GAP = 2                    # 두 그림 사이 틈 (px)

    def _ui_icon(self, key):
        """`ui_icon` 표의 그림 하나를 **16px 로 맞춰** 돌려준다 (DO장).

        ⚠ 아이템 그림(48x48)과 달리 크기가 제각각이라 **셋으로 나누면 안 된다** —
          긴 쪽을 16 에 맞춰 줄인다 (가로세로 비를 지킨다).
        """
        from PIL import Image, ImageTk
        import io as _io
        import poe_db as PDB
        con = PDB.connect()
        r = con.execute("SELECT image FROM ui_icon WHERE key=?", (key,)).fetchone()
        con.close()
        if not r or not r[0]:
            raise ValueError("ui_icon 에 %s 가 없다" % key)
        im = Image.open(_io.BytesIO(bytes(r[0]))).convert("RGBA")
        k = self.ICON_PX / float(max(im.width, im.height))
        return ImageTk.PhotoImage(
            im.resize((max(1, int(im.width * k)), max(1, int(im.height * k))),
                      Image.LANCZOS))

    def _two_icons(self, keys):
        """**상징 둘을 가로로 이어 붙여** 한 장으로 만든다 (DM·DP장).

        `keys` 는 `ui_icon` 의 열쇠다 (`eater`·`exarch`).
        ⚠ `tk.PhotoImage` 는 이어 붙이기가 없다 — Pillow 로 붙이고 되돌린다
          (exe 에 Pillow 가 들어 있다 · v0.2 부터).
        ⚠ 돌려준 그림은 **부르는 쪽이 붙들어야** 한다 (`_cr_icon` 에 넣는다) —
          안 붙들면 그 자리에서 회수돼 칩이 빈 칸이 된다.
        """
        from PIL import Image, ImageTk
        import io as _io
        import poe_db as PDB
        con = PDB.connect()
        blobs = [con.execute("SELECT image FROM ui_icon WHERE key=?", (k,)).fetchone()
                 for k in keys]
        con.close()
        ims = [Image.open(_io.BytesIO(bytes(b[0]))).convert("RGBA")
               for b in blobs if b and b[0]]
        if len(ims) != len(keys):
            raise ValueError("상징을 못 찾았다")
        side = self.ICON_PX                              # 낱장 크기 (16px)
        ims = [im.resize((side, side), Image.LANCZOS) for im in ims]
        w = side * len(ims) + self.ICON2_GAP * (len(ims) - 1)
        out = Image.new("RGBA", (w, side), (0, 0, 0, 0))
        for k, im in enumerate(ims):
            out.paste(im, (k * (side + self.ICON2_GAP), 0), im)
        return ImageTk.PhotoImage(out)

    def _icon_kw(self, mode):
        """칩에 넘길 그림 인자. 없으면 빈 dict (글자만 나온다)."""
        img = getattr(self, "_cr_icon", {}).get(mode)
        return {"image": img, "compound": "left"} if img else {}

    # 🔴 **칩 한 줄이 쓸 수 있는 폭** (DM장). 제작 탭이 요구하는 폭은 960 이고, 칩 줄은
    #    883 이라 여유가 77px 뿐이었다 — 이름이 길어지면 그 줄이 곧바로 창을 끈다 (AP장).
    #    한도를 넘는 칩부터 **둘째 줄**로 흘린다.
    CHIP_ROW_MAX = 900

    def _chip_x0(self, unchosen):
        """칩이 시작되는 x — 앞에 「제작법」 이름표와 (안 골랐으면) 「필수」 배지가 있다."""
        x = self.cr_gen_name.winfo_reqwidth() + 6
        if unchosen:
            x += self.cr_gen_req.winfo_reqwidth() + 6
        return x

    def _chip_row2(self, k):
        """둘째 줄에 놓을 칩 — **처음 쓸 때 만든다** (Tk 는 부모를 못 바꾼다).

        ⚠ 첫 줄 칩과 **같은 변수**(`cr_gen`)를 본다 — 그래서 어느 줄에서 눌러도 같다.
        """
        self._cr_row2_chips = getattr(self, "_cr_row2_chips", [])
        while len(self._cr_row2_chips) <= k:
            self._cr_row2_chips.append(None)
        if self._cr_row2_chips[k] is None:
            self._cr_row2_chips[k] = self._make_chip(self.cr_gen_row2, CRAFT_MODES[k])
        return self._cr_row2_chips[k]

    # ── 🔴 제작법 줄 접기·펴기 (저쪽의 그 단계 화면 · CF장) ──────────────────
    def craft_mode_unfold(self, _e=None):
        """이름 칩이나 고른 칩을 누르면 **다시 펴진다** (저쪽도 둘 다 펴진다)."""
        self._cr_gen_open = True
        self.craft_mode_fold()

    def craft_mode_fold(self):
        """제작법 줄을 저쪽 모양으로 맞춘다.

        🔴 **「접두·접미」가 저쪽의 「제작법 안 고름」이다.** 저쪽 Method 목록 열아홉에
           접두·접미가 없는 까닭이 그것이다 — 아무것도 안 고르면 기본 풀이 그대로 보인다.
           그래서 그때는 저쪽 첫 화면처럼 **줄이 펴져 있고 「필수」 배지가 붙는다.**
        ⚠ `pack` 은 붙인 차례로 놓인다 → 접었다 펼 때마다 **이름 · 필수 · 칩** 차례로
          다시 붙인다. 안 그러면 고른 칩이 맨 뒤로 밀린다.
        """
        m = self.cr_gen.get()
        unchosen = (m == AFFIX)
        self.cr_gen_req.pack_forget()
        self.cr_gen_pick.pack_forget()
        for w in getattr(self, "_cr_pick_multi", {}).values():
            w.pack_forget()             # 접힘용 칸도 같이 뗀다 (DV장)
        for w in self.cr_gen_chips:
            w.pack_forget()
        self.cr_gen_row2.pack_forget()
        for w in getattr(self, "_cr_row2_chips", ()):
            if w is not None:            # 아직 안 만든 자리는 None 이다
                w.pack_forget()
        if unchosen or self._cr_gen_open:
            if unchosen:
                self.cr_gen_req.pack(side="left", padx=(0, 6))
            # 🔴 **넘치면 둘째 줄로 흘린다** (DM장) — 줄이 창을 끌지 않게 하는 길이다.
            #    쓴 폭을 재 가며 담고, 한도를 넘으면 그때부터 둘째 줄에 담는다
            x, spill = self._chip_x0(unchosen), False
            self._cr_row2_chips = getattr(self, "_cr_row2_chips", [])
            for k, w in enumerate(self.cr_gen_chips):
                need = w.winfo_reqwidth() + 2
                if not spill and x + need > self.CHIP_ROW_MAX:
                    spill = True
                if not spill:
                    x += need
                    w.pack(side="left", padx=1)
                else:
                    self._chip_row2(k).pack(side="left", padx=1)
            if spill:
                self.cr_gen_row2.pack(side="top", fill="x", after=self.cr_genbar)
        else:
            # 🔴 **접힌 칩도 펴진 칩과 같은 모양이어야 한다** (DV장) — 그림·이름이
            #    짝지어 놓이는 갈래면 접었을 때도 그렇게 보여야 한다.
            #    ⚠ 단추는 그림을 하나만 받으므로 그 갈래만 **칸을 따로** 만들어 둔다
            pick = self._pick_multi(m)
            if pick is not None:
                pick.pack(side="left", padx=1)
                return
            # 접힌 칩에도 그 제작법의 그림을 같이 놓는다 (없으면 글자만)
            kw = self._icon_kw(m)
            self.cr_gen_pick.config(text=m, image=kw.get("image", ""),
                                    compound=kw.get("compound", "none"))
            self.cr_gen_pick.pack(side="left", padx=1)

    def _pick_multi(self, m):
        """접혔을 때 쓸 **칸 모양 칩** — `CRAFT_PARTS` 갈래만 있고 나머지는 None.

        ⚠ 눌리면 **다시 펴진다** (`craft_mode_unfold`) — 고르는 것이 아니다.
          그래서 `_chip_multi` 를 쓰되 `command` 가 펴기이고, 늘 눌린 색이다.
        """
        parts = CRAFT_PARTS.get(m)
        if not parts:
            return None
        self._cr_pick_multi = getattr(self, "_cr_pick_multi", {})
        if m not in self._cr_pick_multi:
            imgs = getattr(self, "_cr_icon2", {}).get(m) or [None] * len(parts)
            self._cr_pick_multi[m] = self._chip_multi(
                self.cr_genbar, [(img, txt) for img, (_k, txt) in zip(imgs, parts)],
                m, self.cr_gen, self.craft_mode_unfold)
        w = self._cr_pick_multi[m]
        w.pack_forget()
        return w

    # ── 🔴 화석 고르기 (craftofexile 의 「Choose one to four fossils」) ──────
    def craft_fossil_load(self):
        """콤보를 채운다 — **「이름 · 하는 일」**로 실어 저쪽의 호버 설명을 대신한다."""
        if getattr(self, "_cr_fos_all", None) is None:
            try:
                import poe_db as PDB
                con = PDB.connect()
                self._cr_fos_all = PDB.fossils(con)
                con.close()
            except Exception:
                self._cr_fos_all = []
        vals = []
        for f in self._cr_fos_all:
            bits = " · ".join((f["desc_ko"] or "").splitlines())
            vals.append("%s — %s" % (f["ko"] or f["en"], bits) if bits
                        else (f["ko"] or f["en"]))
        if list(self.cr_fossil_cb["values"]) != vals:
            self.cr_fossil_cb["values"] = vals
            if vals and not self.cr_fossil.get():
                self.cr_fossil_cb.current(0)
        self._craft_fossil_note()

    def craft_fossil_add(self):
        """담는다 — **넷까지** (공명기 소켓이 넷이다)."""
        i = self.cr_fossil_cb.current()
        if not (0 <= i < len(self._cr_fos_all or ())):
            return
        if len(self.cr_fossils) >= 4:
            self._mat_say(self.cr_fos_lab, "공명기 소켓은 넷까지입니다")
            return
        self.cr_fossils.append(self._cr_fos_all[i])
        self._craft_fossil_note()
        self._cr_src_key = None                 # 가중치가 바뀐다 → 자료를 다시 읽는다
        self.craft_refresh()

    def craft_fossil_clear(self):
        self.cr_fossils = []
        self._craft_fossil_note()
        self._cr_src_key = None
        self.craft_refresh()

    def _craft_fossil_note(self):
        if not self.cr_fossils:
            self._mat_say(self.cr_fos_lab, "담으면 아래 표가 그 가중치로 다시 계산됩니다")
            return
        import poe_craft as C
        pos, neg, blocks = C.fossil_spec(self.cr_fossils)
        bits = []
        if pos:
            bits.append("더 " + "·".join("%s×%g" % (k, v) for k, v in sorted(pos.items())))
        if neg:
            bits.append("덜 " + "·".join("%s×%g" % (k, v) for k, v in sorted(neg.items())))
        if blocks:
            bits.append("막음 " + "·".join(sorted(blocks)))
        self._mat_say(
            self.cr_fos_lab,
            "%s   [%s]" % (" + ".join(f["ko"] or f["en"] for f in self.cr_fossils),
                           " / ".join(bits) or "가중치 그대로"))

    @staticmethod
    def _fossil_apply(src, fossils):
        """구획별 줄들에 **화석 가중치를 먹인다** → 새 `{구획: [줄…]}`.

        🔴 셈법은 `poe_craft` 것을 그대로 쓴다 (시뮬레이터와 **한 곳에서** 나온다).
           덧셈이 기본이고 깎는 쪽은 곱셈이다 (BY장 · 저쪽 `l=a`).
        ⚠ 막힌 모드는 **줄을 지운다** — 저쪽도 표에서 빠진다.
        ⚠ 곱해진 줄에는 글 뒤에 `×10` 을 붙인다 (저쪽의 그 배지다).
        """
        import poe_craft as C
        spec = C.fossil_spec(fossils)
        out = {}
        for k, rows in src.items():
            got = []
            for r in rows:
                w0 = r.get("weight") or 0
                if not w0:                       # 작업대·에센스처럼 가중치가 없는 구획
                    got.append(r)
                    continue
                mult = C.fossil_mult(
                    [t for t in (r.get("tags") or "").split(",") if t], spec)
                if mult <= 0:
                    continue                     # 막혔다 — 안 굴러간다
                x = dict(r, weight=int(w0 * mult))
                if mult != 1:
                    x["text_ko"] = (r.get("text_ko") or "") + "   ×%g" % round(mult, 4)
                got.append(x)
            out[k] = got
        return out

    # ── 🔴 에센스 고르기 (저쪽의 「Choose an essence」 · CE장) ────────────────
    def craft_essence_load(self):
        """콤보를 채운다 — **「이름 · 보장하는 모드」**로 실어 저쪽의 호버를 대신한다.

        🔴 목록은 **고른 기본형의 등급**에 달렸다 (`essence_list`). 갑옷과 반지는 같은
           에센스라도 보장 모드가 다르다 — 그래서 기본형을 바꾸면 다시 채운다.
        ⚠ 에센스 하나에 줄 하나다. 무기는 부위가 셋~넷이라 안 접으면 같은 에센스가
          두 번 나온다 (`essence_list` 가 좁은 부위 쪽을 골라 접어 준다).
        """
        b = self._cr_base_row()
        cls = (b or {}).get("cls_ko") or ""
        if getattr(self, "_cr_ess_cls", None) != cls:
            try:
                import poe_db as PDB
                con = PDB.connect()
                self._cr_ess_all = PDB.essence_list(con, cls)
                con.close()
            except Exception:
                self._cr_ess_all = []
            self._cr_ess_cls = cls
            # 등급이 바뀌면 걸어 둔 에센스는 딴 부위 것이다 — 내려놓는다
            self.cr_essence = None
            vals = ["%s — %s" % (e["essence_ko"] or e["essence_en"],
                                 " · ".join((e["text_ko"] or "").splitlines()))
                    for e in self._cr_ess_all]
            self.cr_ess_cb["values"] = vals
            if vals:
                self.cr_ess_cb.current(0)
            else:
                self.cr_ess.set("")
        self._craft_essence_note()

    def craft_essence_pick(self, refresh=True):
        """고른 에센스를 건다 (저쪽은 칩을 누르면 바로 표가 바뀐다)."""
        i = self.cr_ess_cb.current()
        all_ = self._cr_ess_all or ()
        if not (0 <= i < len(all_)):
            return
        self.cr_essence = all_[i]
        self._craft_essence_note()
        # 🔴 **온전한 글은 아래 칸에 편다** (BQ장의 그 칸이다). 안내줄은 자리가 못 박혀
        #    있어 긴 모드가 잘린다 — 제일 긴 것이 50자다 (「황량함의 에센스」)
        e = self.cr_essence
        self._cr_say((e["essence_ko"] or e["essence_en"], "head"),
                     ("   반드시 붙습니다 (그 그룹은 표에서 빠집니다)\n", "dim"),
                     ("\n".join((e["text_ko"] or "").splitlines()), None))
        self._cr_src_key = None
        if refresh:
            self.craft_refresh()

    def craft_essence_clear(self):
        self.cr_essence = None
        self._craft_essence_note()
        self._cr_src_key = None
        self.craft_refresh()

    def _craft_essence_note(self):
        if not self._cr_ess_all:
            self._mat_say(self.cr_ess_lab, "이 부위에는 에센스를 쓸 수 없습니다")
            return
        e = self.cr_essence
        if e is None:
            self._mat_say(self.cr_ess_lab, "걸면 보장 모드의 그룹이 아래 표에서 빠집니다")
            return
        # ⚠ **중요한 말을 앞에 둔다.** 자리가 못 박혀 있어 뒤는 잘리는데, 에센스 이름은
        #   고르는 콤보에 이미 있고 모드 글은 길다 (제일 긴 것이 50자다)
        self._mat_say(
            self.cr_ess_lab,
            "반드시 붙습니다 (그 그룹은 표에서 빠집니다) — %s"
            % " · ".join((e["text_ko"] or "").splitlines()))

    def _essence_apply(self, src):
        """건 에센스의 **보장 모드가 속한 무리를 모든 구획에서 뺀다** → 새 `{구획: [줄…]}`.

        🔴 셈법은 시뮬레이터와 같다 (`Pool.candidates` 가 `families` 로 거른다 · BY장).
           갑옷 + 탐욕이면 생명력 13줄/13,000 이 빠져 **46/45,500 → 33/32,500** 이다.
        ⚠ 무리는 **`families`** 다 (줄을 접는 열쇠 `family` 와 다르다 · BI장).
        ⚠ **모든 구획에서** 뺀다 — 저쪽도 CRAFTED 66→61 · ESSENCE 33→26 으로 같이 준다.
        ⚠ `families` 가 비어 있으면 뺄 것이 없다 (그 모드는 무리가 없다).
        """
        e = self.cr_essence
        if not e:
            return src
        try:
            import poe_db as PDB
            con = PDB.connect()
            m = PDB.mod_row(con, e["mod_id"])
            con.close()
        except Exception:
            return src
        fam = (m or {}).get("families") or ""
        if not fam:
            return src
        return {k: [r for r in rows if (r.get("families") or "") != fam]
                for k, rows in src.items()}

    # ── 🔴 영향력 엑잘 (저쪽의 Shaper's / Elder's / … Exalted Orb · CE장) ─────
    def craft_infex_key(self):
        """고른 영향력의 구획 코드 (`shaper`·`elder` …)."""
        ko = self.cr_ex.get()
        return next((t for t, k in INFLUENCES if k == ko), "shaper")

    def craft_infex_pick(self, refresh=True):
        """영향력을 고르면 **위쪽 영향력 칸도 같이 맞춘다** (저쪽이 그렇게 한다)."""
        ko = self.cr_ex.get()
        self.cr_inf.set(ko)
        self.cr_inf2.set(INF_NONE)
        # 엑잘 하나가 얹는 영향력은 하나다 — 둘째 칸은 잠근다
        self.cr_inf2_cb.config(state="disabled")
        self._mat_say(self.cr_ex_lab,
                      "%s의 엑잘티드 오브 — %s 모드만 굴러갑니다 (분모도 그 구획입니다)"
                      % (ko, ko))
        self._cr_src_key = None
        if refresh:
            self.craft_refresh()

    def craft_search_later(self, _e=None):
        """🔴 **치는 대로 걸린다.** 예전에는 Enter 나 「필터」를 눌러야 했다.

        키를 뗄 때마다 다시 그리면 926줄에서 버벅이므로 0.25초 뒤에 한 번만 그린다
        (그 사이에 또 치면 앞의 예약을 취소한다).
        """
        if getattr(self, "_cr_job", None):
            self.after_cancel(self._cr_job)
        self._cr_job = self.after(250, self.craft_refresh)

    def _craft_imp_note(self, b):
        """고른 기본형의 **고정 속성·인챈트**를 둘째 줄에 적는다.

        자료는 `craft_base.implicit_ko`(build_implicits.py) 와
        **`enchant_ko`**(build_base_enchants.py · DT장).

        🔴 **고정 속성과 인챈트는 다른 것이다.** 물렁이 부적의 「모든 스킬 젬 레벨 +1」은
           인챈트라 `Implicit_ModsKeys` 에 없다 — 그래서 여태 아무 데도 안 보였다
           (PoB `enchant` · poedb `enchantMod` · 거래소 `enchant.` 셋이 다 그렇게 가른다).
        ⚠ 1,106 기본형 중 고정 속성이 있는 것은 588 · 인챈트는 **43**(전부 부적)뿐이다.
          고정 속성은 없으면 **없다고 적고**(비워 두면 「아직 안 읽었나」와 구별이 안 된다),
          인챈트는 **없으면 아무것도 안 적는다** (거의 다 없는 것이라 늘 적으면 잔소리다).
        ⚠ 자리가 못 박혀 있으므로 넘치면 잘라 적는다 (`_clip` · 위의 AP장 설명).
        🔴 이 줄은 **셋이 한 칸을 나눠 쓴다** (DR·DT장). 화면 차례는 고정 속성 → 인챈트 →
           요구 사항인데 **자리는 거꾸로 챙긴다** — 요구 사항과 인챈트를 먼저 재고 남는
           만큼만 고정 속성에 준다. 차례를 바꾸면 긴 고정 속성이 칸을 다 먹고 나중에
           붙인 것들이 소리 없이 밀려난다.
        """
        self._stat_note(self.cr_stat, self.cr_stat_r, self.cr_stat_q,
                        self.cr_stat_w, b, req_sep="   ·   ")
        # ⚠ **낱말을 앞에 붙인다.** 찍어 보니 색만으로는 앞 문장에 이어 붙어 읽혔다
        #   (이름표는 「고정」 하나뿐이라 이 줄에 셋이 섞여 있다는 것을 알 길이 없다)
        ench = (b or {}).get("enchant_ko") or ""
        self.cr_ench.config(
            text=("   ·   인챈트 " + self._clip(ench.replace("\n", "   ·   "),
                                             self.cr_imp_w - 6, self._f9)) if ench else "")
        txt = (b or {}).get("implicit_ko") or ""
        room = (self.cr_imp_w - 6 - self._f9.measure(self.cr_stat_r.cget("text"))
                - self._f9.measure(self.cr_ench.cget("text")))
        self.cr_imp.config(
            text=self._clip(txt.replace("\n", "   ·   ") if txt
                            else "이 기본형에는 고정 속성이 없습니다", room),
            foreground="#33582F" if txt else "#999")

    def _cr_base_row(self):
        """지금 고른 기본형 한 줄. 없으면 None."""
        if not self.cr_bases:
            return None
        i = self.cr_base_cb.current()
        return self.cr_bases[i if 0 <= i < len(self.cr_bases) else 0]

    def craft_refresh(self):
        m = self.cr_gen.get()
        if m in LEAGUE_MODES:
            return {BENCH: self.bench_refresh,
                    OIL: self.oil_refresh,
                    BEAST: self.beast_refresh, HARVEST: self.harvest_refresh,
                    LAB: self.lab_refresh}[m]()
        if m == ELDRITCH:
            return self.eldritch_refresh()
        if m == VAAL:
            return self.vaal_refresh()
        b = self._cr_base_row()
        self._craft_imp_note(b)
        if b is None:
            self.cr_count.config(text="기본형이 없습니다")
            return
        try:
            ilvl = max(1, min(100, int(self.cr_ilvl.get())))
        except ValueError:
            ilvl = 100
        tags = [t for t in (b["tags"] or "").split(",") if t]
        on = self.craft_tags_on()
        off = self.craft_tags_off()
        q = self.cr_q.get().strip().lower()
        # 🔴 **자료는 (기본형·아이템 레벨)마다 한 번만 읽는다.** 열한 구획을 다 훑으므로
        #    검색어를 칠 때마다 다시 읽으면 기어간다 (거르기는 아래에서 한다).
        key = (b["en"], ilvl)
        if getattr(self, "_cr_src_key", None) != key:
            try:
                import poe_db as PDB
                con = PDB.connect()
                self._cr_src = PDB.craft_sources(con, tags, b["cls_ko"], ilvl=ilvl,
                                                 domain=_domain_of(tags),
                                                 base_en=b["en"])
                con.close()
                self._cr_src_key = key
            except Exception as e:
                self.cr_count.config(text="읽지 못했습니다: %s" % type(e).__name__)
                return
        src = self._cr_src
        # 🔴 **화석을 담았으면 여기서 가중치를 먹인다** — 저쪽 Calculator 가 하는 그 일이다.
        #    막힌 모드는 사라지고, 밀린 모드는 글 뒤에 `×10` 이 붙는다. 아래 백분율의
        #    분모(`den_pre`·`den_suf`)도 자연히 새 값으로 잡힌다
        if m == FOSSIL and self.cr_fossils:
            src = self._fossil_apply(src, self.cr_fossils)
        # 🔴 **에센스를 걸었으면 보장 모드의 무리를 뺀다** (CE장 · 저쪽과 같은 자리다)
        if m == ESSENCE:
            self.craft_essence_load()            # 기본형이 바뀌면 목록도 바뀐다
            src = self._essence_apply(src)

        # ── 검색어·태그로 거른다 (확률을 낸 뒤에 거르는 규칙은 그대로다) ──
        def keep(r):
            if q and not (q in (r.get("text_ko") or "").lower()
                          or q in (r.get("name_ko") or "").lower()
                          or q in (r.get("id") or "").lower()):
                return False
            have = set(t for t in (r.get("tags") or "").split(",") if t)
            if on and not set(on) <= have:
                return False
            # 🔴 **없어야 하는 태그** (저쪽 `Non-` · CN장) — 하나라도 가지면 뺀다
            if off and (set(off) & have):
                return False
            return True

        groups = {k: [r for r in v if keep(r)] for k, v in src.items()}

        # ── 백분율의 분모는 **굴러가는 풀**이다 (저쪽 화면에서 맞춰 확인했다) ──
        # 보통은 **기본 구획**이고, 🔴 영향력 엑잘일 때는 **그 영향력 구획**이다 —
        # 저쪽에서 쉐이퍼 엑잘을 고르면 TOTALS 가 8줄/3,000 이 되고 엘더 구획의
        # 접두% 가 2,200/3,000 = 73.333% 로 찍힌다 (2026-08-07 직접 밟아 확인 · CE장)
        pool = self.craft_infex_key() if m == INFEX else "base"
        base_all = src.get(pool, [])
        den_pre = sum(r["weight"] or 0 for r in base_all if r["gen"] == "prefix")
        den_suf = sum(r["weight"] or 0 for r in base_all if r["gen"] == "suffix")
        den_w = den_pre + den_suf

        # ── 무리 번호 ──
        # 🔴 **번호가 같으면 한 아이템에 하나만 붙는다** (`Mods.Families`).
        #    저쪽처럼 **두 줄 이상이 걸리는 무리에만** 번호를 준다 — 한 줄뿐이면 알려 줄
        #    것이 없다. 「줄」은 접은 뒤 기준이므로 (구획, 계열) 짝으로 센다.
        #    ⚠ 열쇠가 둘이다. 줄을 접는 것은 `family`, 무리는 `families` —
        #      섞으면 번호가 통째로 사라진다 (한 번 그랬다).
        seen_pairs = {}
        for k, _ko, _w in CRAFT_SRC:
            for r in src.get(k, []):
                fam = r["families"] or ""
                if not fam:
                    continue
                seen_pairs.setdefault(fam, set()).add((k, r["family"] or r["id"]))
        fam_no, nxt = {}, 1
        for k, _ko, _w in CRAFT_SRC:
            for r in src.get(k, []):
                fam = r["families"] or ""
                if fam and len(seen_pairs.get(fam, ())) > 1 and fam not in fam_no:
                    fam_no[fam] = nxt
                    nxt += 1

        mine = self.craft_influences()
        n_pre, _ = self._affix_fill(self.craft, groups, "prefix", "접두",
                                    den_pre, den_w, fam_no, mine, pool)
        n_suf, _ = self._affix_fill(self.craft2, groups, "suffix", "접미",
                                    den_suf, den_w, fam_no, mine, pool)
        self.cr_left_t.config(text="접두 %d" % n_pre)
        self.cr_right_t.config(text="접미 %d" % n_suf)
        # 🔴 `craft_rows` 는 **모든 구획을 이은 것**이다. 밖(검사·다른 화면)에서는
        #    「이 기본형에 무엇이 붙을 수 있나」를 한 묶음으로 본다
        self.craft_rows = [r for k, _ko, _w in CRAFT_SRC for r in groups.get(k, [])]
        attr = _attr_of(tags)
        picked = "+".join(x for x in (self.cr_inf.get(), self.cr_inf2.get())
                          if x not in (INF_NONE,))
        note = "%s%s · lv%d → 접두 %d · 접미 %d" % (
            b["ko"] or b["en"], " (%s)" % attr if attr else "", ilvl, n_pre, n_suf)
        if picked:
            note += "   [이 아이템: %s]" % picked
        if on or off:
            ko = {t: k for t, k in CRAFT_TAGS}
            bits = [ko[t] for t in on] + ["¬" + ko[t] for t in off]
            note += "   [태그 %s]" % "·".join(bits)
        self.cr_count.config(text=note)

    def eldritch_refresh(self):
        """**엘드리치 고정 속성** — 작열의 총주교 · 세계 포식자 (`implicit_mod`).

        🔴 **표가 둘이다** (EK장 · 사용자 지시) — 접두·접미와 같은 좌우 두 표다.
           둘은 **아이템에서 자리가 서로 다르다.** 총주교 하나와 포식자 하나가
           **같이 붙는다** (갈등의 오브가 둘 다 있어야 쓰인다는 것이 그 증거다).
           한 표에 섞어 놓으면 「이 중에 하나가 붙는다」로 읽혀 뜻이 어긋난다.
        ⚠ 그래서 근원 열은 **없앴다** — 머리글이 그 말을 한다 (열 하나를 벌어 효과에 준다).
        """
        b = self._cr_base_row()
        self._craft_imp_note(b)
        for tv in (self.craft, self.craft2):
            self._set_cols(tv, ELDRITCH_COLS)
            tv.delete(*tv.get_children())
        if b is None:
            self.cr_count.config(text="기본형이 없습니다")
            return
        try:
            ilvl = max(1, min(100, int(self.cr_ilvl.get())))
        except ValueError:
            ilvl = 100
        tags = [t for t in (b["tags"] or "").split(",") if t]
        try:
            import poe_db as PDB
            con = PDB.connect()
            if not PDB.has_implicit(con):
                con.close()
                self.cr_count.config(
                    text="implicit_mod 표가 없습니다 — poe1_data/build_implicits.py 로 만드십시오")
                return
            rows = PDB.eldritch_implicits(con, tags, ilvl=ilvl,
                                          q=self.cr_q.get().strip() or None)
            con.close()
        except Exception as e:
            self.cr_count.config(text="읽지 못했습니다: %s" % type(e).__name__)
            return
        # 🔴 왼쪽이 **작열의 총주교**, 오른쪽이 **세계 포식자**다 — 제작법 칩의 상징
        #    차례(eater · exarch)와 반대지만, 화면은 안내줄·머리글이 이름을 적으므로
        #    헷갈리지 않는다. 늘 같은 자리에 있는 것이 눈에 낫다
        n = {}
        for tv, force in ((self.craft, "작열의 총주교"), (self.craft2, "세계 포식자")):
            wide, mine = 0, [x for x in rows if x["force"] == force]
            for i, x in enumerate(mine):
                x["text_1"] = (x["text_ko"] or "").replace("\n", " · ")
                x["chance_s"] = "%.2f%%" % x["chance"]
                vals = [x[k] for k, _l, _w, _a in ELDRITCH_COLS]
                wide = max(wide, self._f10.measure(str(vals[-1])))
                tv.insert("", "end", iid=str(i), values=vals)
            self._fit_last(tv, ELDRITCH_COLS, wide)
            n[force] = len(mine)
        self.cr_left_t.config(text="작열의 총주교 %d" % n["작열의 총주교"])
        self.cr_right_t.config(text="세계 포식자 %d" % n["세계 포식자"])
        # 🔴 `craft_rows` 는 둘을 이은 것이다 (접두·접미와 같은 처리)
        self.craft_rows = rows
        # 🔴 확률의 분모가 **(근원 · 티어)**라는 것을 적어 준다 (EJ장) — 안 적으면
        #    「포식자 속성 아무거나 중의 몫」으로 읽힌다
        self.cr_count.config(
            text="%s · lv%d → 작열의 총주교 %d · 세계 포식자 %d"
                 "   ·   둘은 자리가 달라 하나씩 같이 붙습니다"
                 "   ·   확률은 같은 근원·같은 티어끼리의 몫입니다"
                 % (b["ko"] or b["en"], ilvl,
                    n["작열의 총주교"], n["세계 포식자"]))

    def vaal_refresh(self):
        """**타락 고정 속성** — 바알의 오브가 붙일 수 있는 고정 속성 (`vaal_implicit`).

        엘드리치와 같은 모양이다. 다른 것은 **근원이 없어** 계열을 앞에 놓고,
        분모가 하나뿐이라 확률을 「몫」이라 적는 것뿐이다.

        🔴 **주얼은 도메인이 다르다** (`jewel`·`abyss_jewel`). 장비 것만 보여 주면
           주얼을 골랐을 때 표가 통째로 빈다 — `_domain_of` 로 갈라 준다.
        ⚠ 「이 오브를 쓰면 얼마나 나오나」가 **아니다.** 그 갈래 확률은 자료에 없다 —
          안내줄에 그렇게 적어 둔다 (안 적으면 읽는 사람이 실제 확률로 읽는다).
        """
        tv = self.craft
        self._set_cols(tv, VAAL_COLS)
        tv.delete(*tv.get_children())
        b = self._cr_base_row()
        self._craft_imp_note(b)
        if b is None:
            self.cr_count.config(text="기본형이 없습니다")
            return
        try:
            ilvl = max(1, min(100, int(self.cr_ilvl.get())))
        except ValueError:
            ilvl = 100
        tags = [t for t in (b["tags"] or "").split(",") if t]
        try:
            import poe_db as PDB
            con = PDB.connect()
            if not PDB.has_vaal_implicit(con):
                con.close()
                self.cr_count.config(
                    text="vaal_implicit 표가 없습니다 —"
                         " poe1_data/build_vaal_implicits.py 로 만드십시오")
                return
            rows = PDB.vaal_implicits(con, tags, ilvl=ilvl, domain=_domain_of(tags),
                                      q=self.cr_q.get().strip() or None)
            con.close()
        except Exception as e:
            self.cr_count.config(text="읽지 못했습니다: %s" % type(e).__name__)
            return
        wide = 0
        for n, x in enumerate(rows):
            x["text_1"] = (x["text_ko"] or "").replace("\n", " · ")
            x["chance_s"] = "%.2f%%" % x["chance"]
            x["tier_s"] = "T%d / %d" % (x["tier"], x["tier_max"])
            vals = [x[k] for k, _l, _w, _a in VAAL_COLS]
            wide = max(wide, self._f10.measure(str(vals[-1])))
            tv.insert("", "end", iid=str(n), values=vals)
        self._fit_last(tv, VAAL_COLS, wide)
        self.craft_rows = rows
        self.cr_count.config(
            text="%s · lv%d → 타락 고정 속성 %d개 (붙었을 때의 몫입니다 ·"
                 " 바알의 오브가 고정 속성을 줄 확률은 자료에 없습니다)"
                 % (b["ko"] or b["en"], ilvl, len(rows)))

    def _fit_last(self, tv, cols, wide=None):
        """맨 끝 열을 **글자에 맞춘다** — 길면 늘려 가로로 밀어 읽고, 짧으면 자리를 채운다.

        🔴 **`stretch` 를 껐다 켰다 해야 한다.** 켜 두면 Tk 가 마지막 열을 창에 **딱 맞게
           줄여** 버려서 가로로 밀 것이 없어진다 (스크롤 막대가 있으나 마나가 된다).
           글이 자리보다 길 때만 끄고 그만큼 넓혀 둔다.

        ⚠ 창 크기가 바뀌면 다시 재야 한다 → 표의 `<Configure>` 에 매어 두었다.
          그때 쓸 글자 폭은 `tv._wide` 에 남겨 둔다.
        ⚠ 이러면 표의 **요구 폭이 커진다.** 창을 끌고 가지 못하게 표 짝을
          `pack_propagate(False)` 로 막아 두었다 (`_craft_pane`).
        """
        if wide is None:
            wide = getattr(tv, "_wide", 0)
        tv._wide = wide
        key, cfg = cols[-1][0], cols[-1][2]
        room = tv.winfo_width() - 2 - sum(c[2] for c in cols[:-1])
        want = min(wide + 14, 1600)
        new, stretch = (want, False) if want > room else (max(cfg, room), True)
        if tv.column(key, "width") != new or bool(tv.column(key, "stretch")) != stretch:
            tv.column(key, width=new, stretch=stretch)

    # ── craftofexile 계산기와 같은 모양으로 그리기 (BI장) ────────────────
    def _coe_setup(self, tv, gen_ko):
        """표를 **나무**로 갈아 끼운다 — 구획 ▸ 계열 ▸ 티어 세 겹이다.

        ⚠ `_set_cols` 는 `show="headings"` 짜리 표를 다룬다. 여기는 `#0`(나무 칸)을
          쓰므로 따로 잡는다. 열이 같으면 손대지 않는다 (요구 폭이 굳는 함정 · AW장).
        """
        want = ["coe"] + [c[0] for c in COE_COLS]
        if getattr(tv, "_coe_ready", None) != want:
            tv.delete(*tv.get_children())
            tv.configure(columns=[c[0] for c in COE_COLS], show="tree headings")
            tv.heading("#0", text="효과")
            tv.column("#0", width=COE_TREE_W, anchor="w", stretch=False)
            # ⚠ 머리글에 정렬을 안 매단다. 구획 ▸ 계열 ▸ 티어 세 겹이라 열 하나로 줄을
            #   세우면 뜻이 없다 — 계열은 **가중치 큰 것부터**로 늘 세워 둔다
            for key, label, wd, anc in COE_COLS:
                tv.heading(key, text=label)
                tv.column(key, width=wd, anchor=anc, stretch=False)
            tv._cols = [(c[0], c[1], c[2], c[3], None) for c in COE_COLS]
            tv.configure(displaycolumns="#all")
            tv.tag_configure("grp", background="#E8EEF7", font=(FONT, 9, "bold"))
            tv.tag_configure("tot", foreground="#555")
            tv.tag_configure("tier", foreground="#444")
            tv._coe_ready = want
            tv._cols_src = None                 # 「다른 열」이 됐다고 알려 둔다
        tv.heading("pct_a", text=gen_ko + "%")

    @staticmethod
    def _coe_group(rows, want_weight):
        """줄들을 **계열별로 접는다** → [(열쇠, 티어수, 최고 요구레벨, 가중치합, 대표줄)]

        대표줄은 **요구 레벨이 가장 높은 티어**다 (저쪽이 적는 iLvl 이 그 값이다).
        """
        # 🔴 **줄을 접는 열쇠는 `family`(ModType) 다** — 저쪽의 한 줄이 이것이다.
        #    `families`(ModFamily) 로 접으면 「물리 피해를 냉기로 / 번개로 받음」처럼
        #    **서로 다른 모드가 한 줄로 뭉친다** (그 둘은 같이 못 붙을 뿐 다른 모드다).
        #    무리는 줄을 접는 단위가 아니라 **번호로 표시**한다 (맨 오른쪽 칸).
        from collections import defaultdict
        g = defaultdict(list)
        for r in rows:
            g[(r["family"] or r["families"] or r["id"])].append(r)
        out = []
        for key, v in g.items():
            v.sort(key=lambda x: (x["ilvl"] or 0))
            w = sum(x["weight"] or 0 for x in v) if want_weight else None
            out.append((key, len(v), v[-1]["ilvl"] or 0, w, v[-1], v))
        # 굴러갈 만한 것부터 — 가중치가 없으면 이름 차례
        out.sort(key=lambda x: (-(x[3] or 0), str(x[4].get("text_ko") or "")))
        return out

    def _affix_fill(self, tv, groups, gen, gen_ko, denom_a, denom_w, fam_no, picked,
                    pool="base"):
        """접두 또는 접미 한 짝을 **저쪽 화면 그대로** 그린다.

        `groups`  {구획코드: [줄…]} · `denom_a`·`denom_w` 는 백분율의 분모다
        `fam_no`  무리 → 번호 (여러 곳에 나오는 무리만 번호가 있다)
        `pool`    🔴 **실제로 굴러가는 구획.** 맨 위 TOTALS 가 세는 곳이고 분모의 출처다.
                  보통은 `base` 이고 **영향력 엑잘**에서는 그 영향력 구획이다 (CE장).
                  ⚠ 그때 기본 구획은 **가중치를 안 적는다** — 엑잘로는 안 굴러가기
                    때문이다. 저쪽도 BASE 를 「46줄」로만 적고 무게를 비운다
        """
        self._coe_setup(tv, gen_ko)
        tv.delete(*tv.get_children())
        # 🔴 **눌린 줄에서 원본으로 되짚을 수 있게** 남겨 둔다 (BQ장). 표에 그린 글은
        #    이미 잘린 것이라 거기서는 온전한 글을 되살릴 수가 없다
        tv._row_src = {}
        wide = 0
        n_all = sum(len([r for r in groups.get(k, []) if r["gen"] == gen])
                    for k, _ko, _w in CRAFT_SRC)
        # ── 맨 위 TOTALS — 저쪽의 「All modifiers」다. **기본 구획만** 센다
        #    (거기가 실제로 굴러가는 풀이고, 아래 백분율의 분모이기도 하다)
        base_rows = [r for r in groups.get(pool, []) if r["gen"] == gen]
        tv.insert("", "end", iid="tot",
                  text="모든 모드 (%s 구획)" % CRAFT_SRC_KO.get(pool, pool),
                  open=True, tags=("grp",),
                  values=(len(base_rows), "", format(denom_a, ","), "",
                          "%.3f%%" % (100.0 * denom_a / denom_w if denom_w else 0), ""))
        for src, ko, want_w in CRAFT_SRC:
            rows = [r for r in groups.get(src, []) if r["gen"] == gen]
            if not rows:
                continue
            # 🔴 굴러가는 풀이 아닌 **기본 구획**은 무게를 비운다 (영향력 엑잘 · CE장)
            want_w = want_w and not (pool != "base" and src == "base")
            folded = self._coe_group(rows, want_w)
            tot_w = sum(f[3] or 0 for f in folded)
            # 🔴 **여섯 영향력은 늘 다 보여준다** (저쪽 계산기와 같다). 「이 아이템이 가진
            #    영향력」으로 고른 것은 **◆ 를 붙이고 펼쳐** 둔다 — 고른 것이 눈에 띈다
            mine = src in (picked or ())
            gid = tv.insert("", "end", text=("◆ " + ko) if mine else ko,
                            open=(src == "base" or mine), tags=("grp",),
                            values=(sum(f[1] for f in folded), "",  # noqa: E128
                                    format(tot_w, ",") if want_w else "",
                                    "%.3f%%" % (100.0 * tot_w / denom_a)
                                    if want_w and denom_a else "",
                                    "%.3f%%" % (100.0 * tot_w / denom_w)
                                    if want_w and denom_w else "", ""))
            for key, n_t, ilvl, w, top, tiers in folded:
                text = (top.get("text_ko") or "").replace("\n", " · ")
                wide = max(wide, self._f10.measure(text))
                fid = tv.insert(gid, "end", text=text,
                                values=(n_t, ilvl,
                                        format(w, ",") if w else "",
                                        "%.3f%%" % (100.0 * w / denom_a)
                                        if w and denom_a else "",
                                        "%.3f%%" % (100.0 * w / denom_w)
                                        if w and denom_w else "",
                                        # ⚠ 무리 번호는 **대표줄의 `families`** 로 찾는다
                                        #   (줄을 접은 열쇠는 `family` 라 서로 다르다)
                                        fam_no.get(top.get("families") or "", "")))
                tv._row_src[fid] = {"mod": top, "n_tier": n_t, "gen_ko": gen_ko,
                                    "src_ko": ko, "src": src,
                                    "no": fam_no.get(top.get("families") or "", "")}
                # 🔴 티어는 **펼쳐서** 본다 — 저쪽에 없는 것이고 우리가 갖고 있던 값이다
                for i, x in enumerate(reversed(tiers), 1):
                    tt = (x.get("text_ko") or "").replace("\n", " · ")
                    xw = x.get("weight") if want_w else None
                    xid = tv.insert(fid, "end", text="T%d  %s" % (i, tt), tags=("tier",),
                                    values=("", x["ilvl"] or 0,
                                            format(xw, ",") if xw else "",
                                            "%.3f%%" % (100.0 * xw / denom_a)
                                            if xw and denom_a else "", "", ""))
                    tv._row_src[xid] = {"mod": x, "tier": i, "n_tier": n_t,
                                        "gen_ko": gen_ko, "src_ko": ko, "src": src,
                                        "no": fam_no.get(top.get("families") or "", "")}
            tv.insert(gid, "end", text="합계", tags=("tot",),
                      values=(sum(f[1] for f in folded), "",
                              format(tot_w, ",") if want_w else "",
                              "%.3f%%" % (100.0 * tot_w / denom_a)
                              if want_w and denom_a else "",
                              "%.3f%%" % (100.0 * tot_w / denom_w)
                              if want_w and denom_w else "", ""))
        # 나무 칸은 마지막 열이 아니라 **첫 칸**이라 따로 넓힌다
        self._coe_fit(tv, wide)
        return n_all, len(base_rows)

    # ── 눌린 줄의 온전한 글 (BQ장) ─────────────────────────────────────
    def _cr_say(self, *parts):
        """아래 칸에 글을 쓴다. `parts` 는 (글, 꾸밈) 짝이다."""
        t = self.cr_detail
        t.configure(state="normal")
        t.delete("1.0", "end")
        for txt, tag in parts:
            t.insert("end", txt, tag or ())
        t.configure(state="disabled")
        t.see("1.0")

    def craft_detail(self, tv):
        # 🔴 **마지막으로 누른 표**를 기억해 둔다 (CL장). 요구 조건에 담을 때 이게 없으면
        #    양쪽 표에 선택이 남아 있어 **왼쪽 것을 두 번 담는다** (한 번 그랬다 —
        #    조건을 둘 담았는데 확률이 안 바뀌어서 알았다)
        self._cr_last_tv = tv
        return self._craft_detail(tv)

    def _craft_detail(self, tv):
        """표에서 고른 줄을 **온전히** 아래에 편다.

        🔴 표는 두 갈래다 — 접두·접미는 **나무**(구획 ▸ 계열 ▸ 티어)이고 나머지 제작법은
           **평평한 표**다. 나무는 `_row_src` 로 원본을 되짚고, 평평한 표는 **머리글과
           값을 짝지어** 그대로 읽어 준다 (제작법마다 열이 달라 한 벌로 못 적는다).
        ⚠ 여러 줄짜리 모드(스탯이 둘 이상)는 **줄바꿈을 살려서** 적는다. 표에서는
          「 · 」로 이어 붙여 한 줄로 눌러 놓은 것이라 거기서는 안 보인다.
        """
        sel = tv.selection()
        if not sel:
            return
        iid = sel[0]
        src = getattr(tv, "_row_src", None)
        if src is not None and iid in src:
            return self._cr_say_mod(src[iid])
        if src is not None and getattr(tv, "_coe_ready", None):
            # 구획 머리줄·합계줄 — 펼 것이 없다
            return self._cr_say((tv.item(iid, "text") or "", "dim"))
        # ── 평평한 표 (엘드리치 · 타락 암시 · 작업대 · 리그 제작) ──
        cols = getattr(tv, "_cols_src", None) or []
        vals = tv.item(iid, "values")
        head, body = [], []
        for (key, label, _w, _a), v in zip(cols, vals):
            v = ("%s" % v).strip()
            if not v:
                continue
            # 🔴 **긴 글 열은 열쇠로 가린다** (`text…`·`desc…`·`block…`·`result…`).
            #    글자 수로 가르면 짧은 효과 글이 숫자들 사이에 끼어 안 보인다 —
            #    작업대에서 실제로 그랬다 (「시전 속성 부여 불가」가 한 줄에 눌려 있었다)
            long_col = key.split("_")[0] in ("text", "desc", "block", "result", "beasts")
            (body if long_col else head).append((label, v))
        self._cr_say(
            (" · ".join("%s %s" % (l, v) for l, v in head), "num"),
            ("\n" if head and body else "", None),
            # ⚠ 표에서 「 · 」로 이어 붙여 한 줄로 눌러 놓은 것을 **다시 줄로 편다**
            ("\n".join("%s%s" % (("%s — " % l) if len(body) > 1 else "",
                                 v.replace(" · ", "\n"))
                       for l, v in body), "head"))

    def _cr_say_mod(self, d):
        """접두·접미 나무에서 고른 줄 — 모드 하나를 온전히."""
        m = d["mod"]
        name = (m.get("name_ko") or "").strip()
        txt = (m.get("text_ko") or "").strip() or "(글이 없습니다)"
        bits = ["%s · %s" % (d["gen_ko"], d["src_ko"])]
        if d.get("tier"):
            bits.append("티어 T%d / %d" % (d["tier"], d["n_tier"]))
        else:
            bits.append("티어 %d개" % d["n_tier"])
        bits.append("요구 lv%d" % (m.get("ilvl") or 0))
        if m.get("weight"):
            bits.append("가중치 %s" % format(m["weight"], ","))
        if d.get("no"):
            bits.append("그룹 %s" % d["no"])
        # 태그는 **한글이 있는 것만** 적는다 (칩에 있는 그 열넷). 나머지는 영문 id 뿐이라
        # 그대로 내면 화면에 영어가 샌다 — 몇 개가 더 있는지만 알려 준다
        ko = dict(CRAFT_TAGS)
        tags = [t for t in (m.get("tags") or "").split(",") if t]
        named = [ko[t] for t in tags if t in ko]
        if named:
            bits.append("태그 " + "·".join(named)
                        + ("(외 %d)" % (len(tags) - len(named))
                           if len(tags) > len(named) else ""))
        # 🔴 **무엇으로 붙이나** (EJ장 · 사용자 지시) — 구획만으로는 「그래서 무슨 오브」가
        #    안 나왔다. 아는 구획만 적는다 (화석은 어느 화석인지 자료가 없다 · poe_db 머리말)
        cur = ""
        try:
            import poe_db as PDB
            con = PDB.connect()
            cur = PDB.mod_currency(con, d.get("src") or "", m.get("id") or "")
            con.close()
        except Exception:
            cur = ""
        self._cr_say((("%s\n" % name) if name else "", "head"),
                     (" · ".join(bits) + "\n", "num"),
                     (("무엇으로 — %s\n" % cur) if cur else "", "dim"),
                     (txt, None))

    def _coe_fit(self, tv, wide=None):
        """나무 칸(#0)을 글자에 맞춘다 — `_fit_last` 의 나무판이다.

        🔴 **짧으면 남는 자리를 채우고, 길면 넘겨서 가로로 밀어 읽는다.**
           둘 중 하나만 하면 넓은 창에서 오른쪽이 비거나(t_mainw 가 잡는다)
           긴 글을 밀어 읽을 수 없게 된다.
        """
        if wide is None:
            wide = getattr(tv, "_coe_wide", 0)
        tv._coe_wide = wide
        room = tv.winfo_width() - 2 - COE_W
        want = wide + 40
        tv.column("#0", width=max(COE_TREE_W, want if want > room else room))

    # ═══ 시뮬레이터 탭 (4단계) ═════════════════════════════════════════
    # 로직은 전부 `poe_craft.py` 에 있다. 여기는 **보여주고 눌러 주는 일만** 한다.
    # 🔴 로직이 돌려주는 이유 코드는 영어다 — `sim_why()` 가 한글로 옮긴다.

    def build_sim_tab(self):
        """기본형을 고르고 화폐를 눌러 **실제로 굴려 보는** 화면 (craftofexile 의 그것)."""
        self.sim_item = None                 # poe_craft.Item
        self.sim_pool = None                 # poe_craft.Pool  (기본형·레벨·영향력이 열쇠)
        self.sim_pool_key = None
        self.sim_rules = None
        self.sim_n = 0                       # 몇 번 굴렸나
        self.sim_btn = {}                    # 방법 id → 버튼
        self.sim_ko = {}                     # 방법 id → 한글 이름 (클라이언트에서 읽는다)
        self.sim_ko_full = {}                # 방법 id → **온전한** 한글 이름 (시세를 찾을 때)
        # ⛔ **시세로 값을 세지 않는다** (DD장 · 사용자 지적) — 화폐의 카오스·디바인
        #    값은 리그 내내 움직이는 값이라, 제작 화면에 숫자로 박으면 곧 거짓이 된다.
        #    `sim_price`·`sim_spent`·`sim_unknown` 과 `sim_cost_of()` 를 다 걷어냈다

        bar = ttk.Frame(self.tab_sim, padding=(4, 6, 4, 0))
        bar.pack(side="top", fill="x")
        # 🔴 제작 탭과 **똑같이 부위 → 계열 → 기본형** 차례로 좁혀 간다 (사용자 지시)
        ttk.Label(bar, text="부위", font=(FONT, 9)).pack(side="left", padx=(0, 3))
        self.sm_cls = tk.StringVar(value=ALL)
        self.sm_cls_cb = SearchCombo(bar, textvariable=self.sm_cls, values=[ALL],
                                     width=12, font=(FONT, 9))
        self.sm_cls_cb.pack(side="left")
        self.sm_cls_cb.bind("<<ComboboxSelected>>", lambda _e: self.sim_fill_attrs())

        ttk.Label(bar, text="계열", font=(FONT, 9)).pack(side="left", padx=(8, 3))
        self.sm_attr = tk.StringVar(value=ALL)
        self.sm_attr_cb = ttk.Combobox(bar, textvariable=self.sm_attr, values=[ALL],
                                       state="readonly", width=8, font=(FONT, 9))
        self.sm_attr_cb.pack(side="left")
        self.sm_attr_cb.bind("<<ComboboxSelected>>", lambda _e: self.sim_fill_bases())

        ttk.Label(bar, text="기본형", font=(FONT, 9)).pack(side="left", padx=(8, 3))
        self.sm_base = tk.StringVar()
        self.sm_base_cb = SearchCombo(bar, textvariable=self.sm_base, values=[],
                                      width=22, font=(FONT, 9))
        self.sm_base_cb.pack(side="left")
        self.sm_base_cb.bind("<<ComboboxSelected>>", lambda _e: self.sim_new())

        ttk.Label(bar, text="아이템 레벨", font=(FONT, 9)).pack(side="left", padx=(8, 3))
        self.sm_ilvl = tk.StringVar(value="100")
        ie = ttk.Entry(bar, textvariable=self.sm_ilvl, width=5, font=(FONT, 10))
        ie.pack(side="left")
        ie.bind("<Return>", lambda _e: self.sim_new())
        ie.bind("<FocusOut>", lambda _e: self.sim_new())

        # 영향력은 **모드 풀**을 바꾼다. 영향력 엑잘을 누르면 여기도 따라 바뀐다.
        # 🔴 **둘까지 붙는다** (엘더+쉐이퍼). 인게임에서는 각성자의 오브로 합친다
        ttk.Label(bar, text="영향력", font=(FONT, 9)).pack(side="left", padx=(8, 3))
        self.sm_inf = tk.StringVar(value=INF_NONE)
        self.sm_inf_cb = ttk.Combobox(bar, textvariable=self.sm_inf, state="readonly",
                                      width=7, font=(FONT, 9),
                                      values=[INF_NONE] + [ko for _t, ko in INFLUENCES])
        self.sm_inf_cb.pack(side="left")
        self.sm_inf_cb.bind("<<ComboboxSelected>>", lambda _e: self.sim_inf_changed())
        ttk.Label(bar, text="+", font=(FONT, 10)).pack(side="left", padx=3)
        self.sm_inf2 = tk.StringVar(value=INF_NONE)
        self.sm_inf2_cb = ttk.Combobox(bar, textvariable=self.sm_inf2, state="disabled",
                                       width=7, font=(FONT, 9),
                                       values=[INF_NONE] + [ko for _t, ko in INFLUENCES])
        self.sm_inf2_cb.pack(side="left")
        self.sm_inf2_cb.bind("<<ComboboxSelected>>", lambda _e: self.sim_new())
        # 🔴 **`sim_new` 를 바로 걸면 안 된다** (DE장 · 사용자 지적) — 그것은 「아이템만
        #    새로 만드는」 자이고, 영향력 칸은 그대로 남는다. 처음부터는 `sim_reset` 이다
        ttk.Button(bar, text="처음부터", width=8,
                   command=self.sim_reset).pack(side="left", padx=(10, 0))

        # ── 격자 버튼 세 줄 ──
        # 🔴 **줄을 셋으로 나눈 것은 폭 때문이다.** 스물셋을 한 줄에 늘어놓으면 그 줄이
        #    1,700px 을 요구해 메인창을 통째로 끌고 간다 (AP장 · t_mainw 가 잰다).
        self._sim_load_names()
        self._sim_icons_load()
        for head, ids in SIM_ROWS:
            row = ttk.Frame(self.tab_sim, padding=(4, 4, 4, 0))
            row.pack(side="top", fill="x")
            ttk.Label(row, text=head, font=(FONT, 9), width=8).pack(side="left")
            for mid in ids:
                # 🔴 그림이 붙으면 단추가 **2px 낮아진다** (28 → 26). 그대로 두면
                #    시뮬레이터 탭이 511 → 505 가 되어 **제작 탭(510)이 제일 높은 탭이 된다** —
                #    「제작 탭이 시뮬레이터를 안 넘는다」는 못(t_cofossil · CL장)이 거기서 풀린다.
                #    창이 작아지는 것 자체는 괜찮지만 **그 못은 지키는 편이 낫다** (제작 탭이
                #    앞으로 커질 때 곧바로 메인창을 끌게 되기 때문이다). `pady` 로 되돌린다
                b = tk.Button(row, text=self.sim_ko.get(mid, mid), font=(FONT, 9),
                              bd=1, relief="raised", padx=6,
                              pady=2 if self._sim_icon_kw(mid) else 1, bg="#FCFCFC",
                              activebackground="#E8F0FB",
                              command=lambda m=mid: self.sim_do(m),
                              **self._sim_icon_kw(mid))
                b.pack(side="left", padx=1)
                self.sim_btn[mid] = b

        # ── 🔴 재료 줄은 **없앴다** (DA장 · 사용자 지적 ①③⑥) ────────────────
        # 예전에는 여기에 「화석 · 에센스 · 작업대 · 촉매 · 퀄리티」가 한 줄로 늘어서
        # 있었다. 재료를 **쓰는 단추**는 위 격자에 있는데 **고르는 칸**은 아래에 따로
        # 있어서 짝이 안 보였고 (「난잡하다」), 기폭제는 이름만 떠서 무슨 효과인지
        # 알 수가 없었다.
        # → 이제 **단추 넷이 각각 창을 연다** (`SIM_MAT_WIN` · `sim_mat_win`).
        #   각성자의 오브·재조합 창과 같은 결이다 (`_two_win` 을 그대로 쓴다 · CS장).
        # ⚠ 화면에서 없앴을 뿐 **자료와 고른 값은 그대로 앱이 들고 있다** —
        #   창은 열 때마다 새로 그리고, 고른 자리는 `sm_*_i` 가 기억한다.
        self.sm_fossils = []                 # 공명기에 담은 화석 (dict 목록)
        self.sm_reso = None                  # 고른 공명기 한 줄 (`resonator`)
        self.sm_ess_i = -1                   # 고른 에센스 자리 (`sm_ess_all` 첨자)
        self.sm_bench_i = -1                 # 고른 작업대 제조법 자리
        self.sm_cat_i = -1                   # 고른 기폭제 자리
        self.sm_dock = None                  # 지금 열려 있는 재료 옆칸 (하나뿐이다)
        self.sm_mat_open = None              # 그 옆칸이 어느 방법 것인가
        # ⚠ 퀄리티 칸도 없앴다 (지적 ③ — 「의미 없어 보인다」). 값 자체는 남는다:
        #   기폭제 창에서 고쳐 넣을 수 있고, 새 아이템을 만들 때 이 값으로 시작한다
        self.sm_qual = tk.StringVar(value="0")

        # ── 아이템 상태 ──
        st = ttk.Frame(self.tab_sim, padding=(6, 8, 6, 2))
        st.pack(side="top", fill="x")
        self.sm_title = tk.Label(st, text="", font=(FONT, 11, "bold"), anchor="w")
        self.sm_title.pack(side="left")
        self.sm_state = ttk.Label(st, text="", font=(FONT, 9), foreground="#444")
        self.sm_state.pack(side="left", padx=12)

        # ── 기본형이 원래 갖고 있는 **수치** (BS장) ──
        # 이름 바로 아래 — 인게임과 같은 차례다. 자료는 `craft_base.stat_ko`·`stat_q20`.
        # ⚠ 자리를 픽셀로 못 박고 넘치면 `_clip` (제작 탭과 같은 처리 · AP장).
        # 🔴 **이 줄 때문에 메인창이 21px 높아진다** — 시뮬레이터가 원래 제일 높은 탭이라
        #    (488) 여기서 늘리면 창이 바로 따라 커진다. 제작 탭에서는 암시와 칸을 합쳐
        #    막았는데 여기는 합칠 짝이 없다 (암시는 아래 표 안에 있다).
        #    표를 여섯 줄에서 줄이거나 다른 줄의 여백을 깎는 길도 있었지만, 여섯 줄은
        #    「레어가 가득 찼을 때」라 못 줄인다 — **창이 커지는 쪽을 골랐다.** 기록해 둔다
        sb = ttk.Frame(self.tab_sim, padding=(6, 0, 6, 2))
        sb.pack(side="top", fill="x")
        # 🔴 DR장에서 **요구 사항 줄이 붙어 두 줄이 됐다** (제작 탭과 같은 차례).
        #    이름표도 둘이라 칸에 못 박는다 — 안 그러면 라벨 여백이 탭 높이가 된다
        cap2 = ttk.Frame(sb, width=28, height=self._line_h(10) + self._line_h())
        cap2.pack(side="left", anchor="n")
        cap2.pack_propagate(False)
        for t in ("수치", "요구"):
            ttk.Label(cap2, text=t, font=(FONT, 9), foreground="#666").pack(anchor="w")
        sbox = ttk.Frame(sb, width=900, height=self._line_h(10) + self._line_h())
        sbox.pack(side="left", padx=(6, 0))
        sbox.pack_propagate(False)
        self.sm_stat_w = 900
        srow2 = ttk.Frame(sbox)
        srow2.pack(side="top", fill="x")
        self.sm_stat = ttk.Label(srow2, text="", font=(FONT, 10, "bold"))
        self.sm_stat.pack(side="left")
        self.sm_stat_q = ttk.Label(srow2, text="", font=(FONT, 9))
        self.sm_stat_q.pack(side="left")
        self.sm_stat_r = ttk.Label(sbox, text="", font=(FONT, 9))
        self.sm_stat_r.pack(side="top", anchor="w")

        # ── 확률 · 안내 (아래 두 줄) ──
        # ⚠ 긴 안내 글씨를 조작 줄 끝에 붙이면 **그게 창 폭을 끈다** (AP장). 아래로 내린다
        pb = ttk.Frame(self.tab_sim, padding=(6, 2, 6, 0))
        pb.pack(side="bottom", fill="x")
        ttk.Label(pb, text="원하는 모드", font=(FONT, 9)).pack(side="left", padx=(0, 4))
        self.sm_want = tk.StringVar()
        we = ttk.Entry(pb, textvariable=self.sm_want, width=18, font=(FONT, 10))
        we.pack(side="left")
        we.bind("<Return>", lambda _e: self.sim_chance())
        ttk.Button(pb, text="확률", width=5, command=self.sim_chance).pack(side="left", padx=4)
        # 🔴 **비용까지 적으면 글이 길어져 이 줄이 창을 끈다** (6단계에서 954px 까지 갔다).
        #    자리를 픽셀로 못 박고 넘치면 잘라 적는다 — AP장의 그 함정이다
        CH_W = 640
        chbox = ttk.Frame(pb, width=CH_W, height=20)
        chbox.pack(side="left", padx=8)
        chbox.pack_propagate(False)
        self.sm_chance_w = CH_W
        self.sm_chance = ttk.Label(chbox, text="", font=(FONT, 9), foreground="#1F5C8B")
        self.sm_chance.pack(side="left")

        hb = ttk.Frame(self.tab_sim, padding=(6, 2, 6, 4))
        hb.pack(side="bottom", fill="x")
        self.sm_note = ttk.Label(hb, text="", font=(FONT, 9), foreground="#666")
        self.sm_note.pack(side="left")

        # ── 붙어 있는 모드 ──
        # 🔴 **표가 창을 끌고 가지 못하게 막는다** (`_craft_pane` 과 같은 처리).
        #    `_fit_last` 가 효과 열을 글자에 맞춰 늘리면 **표의 요구 폭이 따라 커진다** —
        #    긴 모드가 붙으면 시뮬레이터 탭이 1,383px 을 요구해 메인창이 통째로 벌어졌다
        #    (t_seq 가 잡았다). 막아 두면 안에서 얼마든지 넓어지고 넘치는 만큼 가로로 밀린다.
        #    ⚠ 막으면 높이도 스스로 못 잡으므로 같이 적어 줘야 한다 (안 그러면 0).
        simbox = ttk.Frame(self.tab_sim,
                           width=sum(c[2] for c in SIM_COLS) + 19, height=210)
        simbox.pack(side="top", fill="both", expand=True)
        simbox.pack_propagate(False)
        self.sim = self._make_tree(simbox,
                                   [(k, l, w, a, None) for k, l, w, a in SIM_COLS],
                                   "sim", hscroll=True)
        self.sim.tag_configure("suffix", background="#F6F6FA")
        self.sim.tag_configure("frac", background="#FFF3D6")     # 굳은 모드 (분열)
        self.sim.tag_configure("veiled", background="#EDE6F7", foreground="#5B3E8E")
        # 암시 — 인게임에서도 접두·접미와 **줄로 갈려** 있다. 자리를 안 차지한다는 것이
        # 한눈에 보여야 해서 색을 따로 준다
        self.sim.tag_configure("implicit", background="#E8F1E4", foreground="#33582F")
        # 여섯 줄 — **레어가 가득 찼을 때가 정확히 여섯 개**다. 일곱 줄로 두면 이 탭이
        # 제일 높은 탭이 되어 메인창이 통째로 27px 더 커진다 (다른 탭에는 빈 자리다)
        self.sim.configure(height=6)
        # 🔴 열은 `_make_tree` 가 이미 제대로 넣었다. **여기서 미리 적어 두면**
        #    `_set_cols` 가 「같은 열」이라 보고 그냥 나간다 — `-columns` 를 다시 주는 순간
        #    표의 요구 폭이 열 하나당 200px(=800)로 굳는 함정을 아예 안 밟는다 (AW장).
        self.sim._cols_src = list(SIM_COLS)
        self.sm_bases = []
        self.sm_ess_all = []
        self.sm_cat_all = []
        self.sm_bench_all = []
        self._sm_fossil_txt = ""
        self.sim_fossil_load()
        self.sim_load()

    # ⛔ **6단계 비용(BK장)의 시세 셈은 다 걷어냈다** (DD장 · 2026-08-08 · 사용자 지적).
    #    「해당 화폐들의 카오스 값과 디바인 값은 **실시간으로 계속 변하는 시세**라
    #      의미가 없다 — 시즌 초, 시즌 중반 계속 바뀐다」.
    #    맞는 말이다. 환율표는 **poe.ninja 를 받은 그 시점**의 값이라, 제작 화면에
    #    숫자로 박아 두면 시즌 초에 맞던 값이 중반에는 조용히 거짓이 된다.
    #    → 없앤 것: `sim_price`·`sim_price_load()`·`sim_price_of()`·`sim_cost_of()`·
    #      `sim_money()`·`sim_spent`·`sim_unknown`·`seq_cost_of()`·`_seq_run_costs()`
    #    → 남긴 것: **몇 번 굴리나 · 하나 얻는 데 몇 개** (시세와 상관없는 값이다) ·
    #      작업대의 **「신성한 오브 1개」**(인게임에 정해진 제작 비용이지 시세가 아니다)
    #    ⚠ 계산·환율 탭은 **안 건드렸다** — 거기가 시세를 다루는 자리다 (이 앱의 본업).

    # ── 🔴 오브 단추의 아이콘 (CY장 · 사용자 요청) ──────────────────────
    # 제작법 칩(CJ장)과 **같은 방식**이다 — 우리 DB 의 48x48 을 `ICON_DIV` 로 줄여 쓴다.
    # ⚠ 그림은 `item` 표에 **한글 이름**으로 들어 있다. 버튼에 적는 짧은 이름이 아니라
    #   `sim_ko_full`(온전한 이름)로 찾아야 걸린다.
    # 🔴 **폭을 재고 정했다** (AP장). 그림 하나가 줄을 19px 씩 늘리는데, 네 줄에 다 붙여도
    #    제일 넓은 줄이 **900px** 이라 탭(946)을 안 넘는다 — 그래서 **네 줄에 다 붙였다.**
    #      기본 687→820 · 그 밖 748→900 · 재료 778→854 · 영향력 410→524
    #    ⚠ 「그 밖」이 900 이라 **여유가 46px 뿐**이다. 이 줄에 단추를 더 놓을 때는 다시 잰다.
    #    ⚠ 단추가 오히려 **2px 낮아진다** (28 → 26) — 탭이 511 → 505 로 줄었다. 그건 괜찮다
    SIM_ICON_ROWS = ("기본", "그 밖", "재료", "영향력")
    # ⚠ 우리가 쓰는 이름 그대로는 `item` 표에 없는 것 — **같은 갈래의 그림**으로 대신한다.
    #   「초기형 연금술 공명기」는 표에 없고 「초기형 혼돈 공명기」는 있다. 단추 글자가
    #   그냥 「공명기」라 갈래 그림으로 충분하다 (지어낸 그림이 아니라 같은 물건의 다른 판이다)
    SIM_ICON_ALT = {"fossil": "초기형 혼돈 공명기"}

    def _sim_icons_load(self):
        """오브 아이콘을 **한 번만** 읽어 둔다.

        🔴 `PhotoImage` 는 **참조를 붙들지 않으면 사라진다** — 앱에 매달아 둔다
           (제작법 칩·유니크 창에서 이미 두 번 물린 함정이다).
        ⚠ 못 읽어도 **그냥 넘어간다** — 그림이 없을 뿐 단추는 글자로 멀쩡히 뜬다.
        """
        self._sim_icon = {}
        want = {m: self.SIM_ICON_ALT.get(m) or self.sim_ko_full.get(m)
                for head, ids in SIM_ROWS
                if head in self.SIM_ICON_ROWS for m in ids}
        want = {m: n for m, n in want.items() if n}
        if not want:
            return
        try:
            import poe_db as PDB
            con = PDB.connect()
            rows = {n: b for n, b in con.execute(
                "SELECT name, image FROM item WHERE name IN (%s)"
                % ",".join("?" * len(want)), list(want.values()))}
            con.close()
        except Exception:
            return
        for mid, name in want.items():
            blob = rows.get(name)
            if not blob:
                continue
            try:
                img = tk.PhotoImage(data=bytes(blob)).subsample(ICON_DIV, ICON_DIV)
            except tk.TclError:
                continue                     # PNG 를 못 읽는 Tk 면 건너뛴다
            self._sim_icon[mid] = img        # ← 참조 유지

    def _sim_icon_kw(self, mid):
        """단추에 넘길 그림 인자. 없으면 빈 dict (글자만 나온다)."""
        img = getattr(self, "_sim_icon", {}).get(mid)
        return {"image": img, "compound": "left"} if img else {}

    def _sim_load_names(self):
        """제작 방법의 **한글 이름을 클라이언트에서 읽는다.** 지어내지 않는다.

        ⚠ 못 찾으면 영문 이름을 그대로 쓴다 — 틀린 한글보다 낫다.
        """
        try:
            import poe_db as PDB
            con = PDB.connect()
        except Exception:
            self.sim_ko = dict(SIM_ITEM_EN, **SIM_KO_FIXED)
            return
        # 표에 없는 둘(작업대·개봉)을 먼저 넣어 둔다 — 아래 되풀이가 안 훑는 자리다
        self.sim_ko.update(SIM_KO_FIXED)
        for mid, en in SIM_ITEM_EN.items():
            ko = None
            try:
                r = con.execute("SELECT ko FROM client_item WHERE en=? AND ko<>''",
                                (en,)).fetchone()
                ko = r[0] if r else None
                if not ko and mid in SIM_ITEM_ID:     # 클라이언트에 한국어가 없는 것
                    r = con.execute("SELECT name FROM item WHERE id=?",
                                    (SIM_ITEM_ID[mid],)).fetchone()
                    ko = r[0] if r else None
            except Exception:
                ko = None
            # 🔴 **온전한 이름을 따로 남긴다** — 시세를 찾을 때 쓴다 (6단계 · BK장).
            #    버튼에 적는 이름은 짧게 줄이므로 그것으로는 환율표를 못 찾는다
            self.sim_ko_full[mid] = ko or en
            # 공명기·에센스는 **마지막 낱말만** 쓴다 — 온전한 이름은 버튼에 안 담긴다
            #   「초기형 연금술 공명기」 → 「공명기」 · 「귀를 찢는 비애의 에센스」 → 「에센스」
        #   · 「격동의 기폭제」 → 「기폭제」
            if mid in ("fossil", "essence", "catalyst") and ko:
                ko = ko.split()[-1]
            self.sim_ko[mid] = SIM_KO_FIXED.get(mid) or SIM_SHORT.get(mid) or ko or en
        con.close()

    def sim_why(self, code):
        """`poe_craft.can()` 이 돌려준 **영어 이유 코드**를 한글로 옮긴다.

        🔴 옮기는 표를 여기(화면)에 두는 이유 — 로직 파일에는 한글을 한 글자도 안 넣기로
           했기 때문이다 (`t_sim` 이 검사로 막고 있다).
        """
        if code in SIM_WHY:
            return SIM_WHY[code]
        if code.startswith("need_rarity_"):
            return "%s 아이템에만 씁니다" % SIM_RARITY_KO.get(code[12:], code[12:])
        if code.startswith("bad_rarity_"):
            return "%s 아이템에는 못 씁니다" % SIM_RARITY_KO.get(code[11:], code[11:])
        if code.startswith("need_ilvl_"):
            return "아이템 레벨 %s 이상이어야 합니다" % code[10:]
        if code.startswith("need_affixes_"):
            return "붙어 있는 모드가 %s개 이상이어야 합니다" % code[13:]
        if code.startswith("class_cannot_"):
            return "이 등급은 %s이 안 됩니다" % SIM_FLAG_KO.get(code[13:], code[13:])
        if code.startswith("no_open_"):
            return "%s가 없습니다" % SIM_OPEN_KO.get(code[8:], code[8:])
        if code.startswith("pool_without_"):
            return "영향력을 %s로 맞춰야 합니다" % SIM_SHORT.get(code[13:], code[13:])
        if code.startswith("need_"):
            return "%s 상태가 아닙니다" % SIM_STATE_KO.get(code[5:], code[5:])
        if code.startswith("is_"):
            return "이미 %s 상태입니다" % SIM_STATE_KO.get(code[3:], code[3:])
        return code

    def sim_load(self):
        """등급 목록을 채우고 첫 아이템을 만든다 (제작 탭의 `craft_load` 와 같은 틀)."""
        try:
            import poe_db as PDB
            con = PDB.connect()
            if not PDB.has_craft(con):
                con.close()
                self.sm_note.config(text="craft_mod 표가 없습니다 —"
                                         " poe1_data/build_craft_mods.py 로 만드십시오")
                return
            import poe_craft as C
            self.sim_rules = C.load_rules(con)
            cls = [r[0] for r in con.execute(
                "SELECT cls_ko FROM craft_base WHERE cls_ko<>'' GROUP BY cls_ko"
                " ORDER BY COUNT(*) DESC")]
            con.close()
        except Exception as e:
            self.sm_note.config(text="읽지 못했습니다: %s" % type(e).__name__)
            return
        self.sm_cls_cb.configure(values=[ALL] + cls)
        if cls:
            self.sm_cls.set(cls[0])
        self.sim_fill_attrs()

    def sim_fill_attrs(self):
        """부위를 골랐다 → 계열 칸 (제작 탭의 `craft_fill_attrs` 와 같은 규칙)."""
        self._sm_all = self._load_bases(self.sm_cls.get())
        attrs = self._attrs_of(self._sm_all)
        self.sm_attr_cb.configure(values=[ALL] + attrs,
                                  state="readonly" if attrs else "disabled")
        if self.sm_attr.get() not in ([ALL] + attrs):
            self.sm_attr.set(ALL)
        self.sim_fill_bases()

    def sim_fill_bases(self):
        """계열까지 골랐다 → 기본형 칸. ⚠ 밖에서 부위만 바꾸고 부르는 곳이 있어
        없는 계열이면 조용히 「전체」로 되돌린다 (제작 탭과 같은 처리)."""
        if getattr(self, "_sm_all", None) is None or \
                getattr(self, "_sm_all_cls", None) != self.sm_cls.get():
            self._sm_all = self._load_bases(self.sm_cls.get())
        self._sm_all_cls = self.sm_cls.get()
        attrs = self._attrs_of(self._sm_all)
        if self.sm_attr.get() not in ([ALL] + attrs):
            self.sm_attr.set(ALL)
            self.sm_attr_cb.configure(values=[ALL] + attrs,
                                      state="readonly" if attrs else "disabled")
        want = self.sm_attr.get()
        self.sm_bases = [b for b in self._sm_all
                         if want == ALL
                         or _attr_of([t for t in (b["tags"] or "").split(",") if t]) == want]
        vals = [self._base_txt(b) for b in self.sm_bases]
        self.sm_base_cb.configure(values=vals)
        self.sm_base.set(vals[-1] if vals else "")
        self.sim_new()

    def sim_fossil_load(self):
        """화석 스물다섯과 **공명기 넷**을 읽어 둔다 (한글 이름은 다 클라이언트 것이다).

        ⚠ 화면은 **공명기 창**이 그린다 (DA장) — 여기서는 자료만 들고 있는다.
        """
        try:
            import poe_db as PDB
            con = PDB.connect()
            self.sm_fossil_all = [dict(r) for r in PDB.fossils(con)]
            self.sm_reso_all = PDB.resonators(con)
            con.close()
        except Exception:
            self.sm_fossil_all, self.sm_reso_all = [], []
        # 🔴 처음에는 **최종형**(소켓 넷)으로 둔다 — 여태 앱이 「넷까지」로 돌던 그 자리다
        if self.sm_reso is None and self.sm_reso_all:
            self.sm_reso = self.sm_reso_all[-1]

    def sim_mats_load(self):
        """**부위가 바뀌면** 에센스·작업대 목록도 바뀐다 (둘 다 등급 단위다).

        ⚠ 에센스는 부위가 여럿인 등급(한손 검 = 무기·근접 무기·한손 무기)에서 모드가
          둘 나올 수 있다. **좁은 부위가 이긴다** — `poe_db.slot_rank` 가 자료에서 센다.
        """
        b = self._sim_base() or {}
        cls = b.get("cls_ko") or ""
        try:
            import poe_db as PDB
            con = PDB.connect()
            self.sm_ess_all = PDB.essence_list(con, cls)
            self.sm_bench_all = [dict(r) for r in PDB.bench_recipes(con, cls or None)]
            con.close()
        except Exception:
            self.sm_ess_all, self.sm_bench_all = [], []
        # 고른 자리는 목록이 바뀌면 다시 잡는다 (첨자로 들고 있어서다)
        self.sm_ess_i = len(self.sm_ess_all) - 1 if self.sm_ess_all else -1  # 가장 높은 등급
        self.sm_bench_i = 0 if self.sm_bench_all else -1
        # 🔴 **촉매는 부위와 상관없이 목록이 같다** (반지·목걸이·허리띠 공용) — 한 번만 읽는다.
        #    ⚠ 「더럽혀진 기폭제」는 안 넣는다 (`poe_db.catalysts` 가 뺀다 · BP장)
        if not self.sm_cat_all:
            try:
                import poe_db as PDB
                con = PDB.connect()
                self.sm_cat_all = PDB.catalysts(con)
                con.close()
            except Exception:
                self.sm_cat_all = []
            self.sm_cat_i = 0 if self.sm_cat_all else -1

    def _sim_quality(self):
        """시작 퀄리티. ⚠ 0~30 — 저쪽과 같은 범위다 (촉매는 20 까지지만 무기·방어구는
        완벽의 화석·장인의 오브로 그 위도 된다)."""
        try:
            return max(0, min(30, int(self.sm_qual.get())))
        except ValueError:
            return 0

    def _cat_slot(self, item):
        """이 아이템에 **촉매를 바를 수 있나** (CY장).

        🔴 공식 문구는 「퀄리티를 추가하여 **반지나 목걸이, 허리띠**에 부여된 …」이다
           (poedb `/kr/Catalysts` · `poe_craft.CATALYST_SLOTS`).
           ⚠ **허리띠도 된다** — 반지·목걸이 둘만이 아니다.
        """
        import poe_craft as C
        return bool(item is not None and getattr(self, "sm_cat_all", None)
                    and any(t in item.tags for t in C.CATALYST_SLOTS))

    # ⛔ `_cat_show()` 는 **없앴다** (DA장). 촉매 칸 자체가 사라졌으니 넣었다 뺐다 할
    #    것도 없다 — 못 쓰는 부위에서는 **기폭제 단추가 잠긴다** (CY장이 하려던 일과
    #    같은 결과다. 가르는 규칙은 그때처럼 `_cat_slot()` 하나가 낸다)

    def _sim_pick_cat(self):
        """고른 촉매 한 줄. 못 고르면 None — `apply` 에는 **갈래(en)**를 넘긴다."""
        rows, i = getattr(self, "sm_cat_all", []), getattr(self, "sm_cat_i", -1)
        return rows[i] if 0 <= i < len(rows) else None

    def _sim_pick_mod(self, which):
        """고른 에센스·작업대가 **박을 모드** 한 줄. 못 찾으면 None."""
        rows, i = ((self.sm_ess_all, self.sm_ess_i) if which == "essence"
                   else (self.sm_bench_all, self.sm_bench_i))
        if i < 0 or i >= len(rows):
            return None
        try:
            import poe_db as PDB
            con = PDB.connect()
            m = PDB.mod_row(con, rows[i]["mod_id"])
            con.close()
            return m
        except Exception:
            return None

    def sim_harvest(self):
        """수확 — **「〈태그〉 재련」 열일곱 중 하나를 고른다** (DY장).

        저쪽 글 그대로 「희귀 아이템을 재련해 화염 속성을 포함하는 무작위 신규 속성 부여」
        를 그대로 늘어놓는다. 자료는 `harvest_craft`(text_ko · cost · **tag**) 다.

        ⚠ 나머지 쉰일곱(퀄리티 인챈트 · 중첩 화폐 바꾸기 …)은 **여기 안 뜬다** —
          시뮬레이터가 할 일이 아니다. 그것들은 제작 탭의 목록에서 읽는다.
        ⚠ 개봉 창과 같은 차례를 지킨다 (`withdraw → 채우기 → 자리 → deiconify`).
        """
        it = self.sim_item
        if it is None:
            return
        rows = self._harvest_rows()
        if not rows:
            self.note("수확 자료가 없습니다 (build_harvest_tags.py 를 돌리십시오)",
                      warn=True)
            return
        w = tk.Toplevel(self)
        w.withdraw()
        w.title("수확 — 무엇을 할까")
        w.transient(self)
        # 🔴 이제 두 갈래다 — 재련 열일곱 + 맞바꾸기 열둘 (ED장)
        ttk.Label(w, text="위 열일곱은 재련하며 그 갈래를 보장하고,"
                          " 아래 열둘은 붙어 있는 속성 하나를 같은 등급의 다른 원소로 바꿉니다.",
                  font=(FONT, 10, "bold"), padding=(12, 10, 12, 4)).pack(anchor="w")
        # 🔴 **줄이 열일곱 → 스물아홉이 되면서 창이 1,062px 이 됐다** (ED장).
        #    1080p 화면에서는 작업 표시줄에 걸린다 — 글꼴·여백을 줄여 **900 아래**로 맞췄다.
        #    ⚠ 검사가 이 높이를 못 박는다. 줄이 더 늘면 여기서 걸린다
        for r in rows:
            txt = "%s   —   %s" % ((r["text_ko"] or "").replace("\n", " "), r["cost"] or "")
            b = tk.Button(w, text=self._clip(txt, 640), font=(FONT, 9), anchor="w",
                          bd=1, relief="raised", padx=8, pady=1, bg="#FCFCFC",
                          activebackground="#E8F0FB",
                          command=lambda rr=r, ww=w: self._sim_harvest_pick(rr, ww))
            b.pack(fill="x", padx=12, pady=0)
        ttk.Button(w, text="닫기", command=w.destroy).pack(anchor="e", padx=12, pady=(6, 10))
        w.update_idletasks()
        w.geometry("+%d+%d" % (self.winfo_rootx() + 60, self.winfo_rooty() + 80))
        w.deiconify()
        w.grab_set()

    def _harvest_rows(self):
        """`harvest_craft` 중 **굴릴 수 있는 스물아홉** (한 번만 읽어 둔다).

        🔴 **재련 열일곱**(`tag`) + **저항·피해 맞바꾸기 열둘**(`swap_from`) 이다 (ED장).
        ⚠ 나머지 마흔다섯(퀄리티 인챈트 · 중첩 화폐 바꾸기 …)은 안 읽는다 —
          시뮬레이터가 할 일이 아니다. 그것들은 제작 탭 목록에서 읽는다.
        ⚠ 옛 DB 에는 `swap_*` 열이 없다 — 없으면 재련만 읽는다 (앱은 그대로 돈다)
        """
        if getattr(self, "_sm_harvest", None) is None:
            try:
                import poe_db as PDB
                con = PDB.connect()
                cols = {r[1] for r in con.execute("PRAGMA table_info(harvest_craft)")}
                if "swap_from" in cols:
                    sql = ("SELECT text_ko, cost, tag, swap_from, swap_to, swap_kind"
                           " FROM harvest_craft WHERE (tag IS NOT NULL AND tag<>'')"
                           " OR (swap_from IS NOT NULL AND swap_from<>'') ORDER BY rowid")
                else:
                    sql = ("SELECT text_ko, cost, tag FROM harvest_craft"
                           " WHERE tag IS NOT NULL AND tag<>'' ORDER BY rowid")
                self._sm_harvest = [dict(r) for r in con.execute(sql)]
                con.close()
            except Exception:
                self._sm_harvest = []
        return self._sm_harvest

    def _sim_harvest_pick(self, row, win):
        import poe_craft as C
        import random
        win.destroy()
        # 🔴 **두 갈래다** — 「〈태그〉 재련」이거나 「저항·피해 맞바꾸기」다 (ED장).
        #    맞바꾸기는 재련이 아니라 **한 자리만 갈아 끼운다**
        if row.get("swap_from"):
            ok, why = C.apply("harvest_swap", self.sim_item, self.sim_pool,
                              random.Random(),
                              {"from": row["swap_from"], "to": row["swap_to"],
                               "kind": row["swap_kind"]})
        else:
            ok, why = C.apply("harvest", self.sim_item, self.sim_pool, random.Random(),
                              {"tag": row["tag"]})
        name = (row["text_ko"] or "").replace("\n", " ")
        if ok:
            self.sim_n += 1
            self.note("수확 — %s" % self._clip_txt(name, 46))
        else:
            self.note("수확 — %s" % self.sim_why(why), warn=True)
        self.sim_refresh()

    @staticmethod
    def _clip_txt(s, n):
        return s if len(s) <= n else s[:n - 1] + "…"

    def sim_unveil(self):
        """개봉 — **셋 중 하나를 고른다** (인게임과 같다).

        ⚠ 작은 창을 띄운다. `withdraw → 채우기 → 자리 → deiconify` 순서를 지킨다
          (안 그러면 창이 두 번 뜨는 것처럼 보인다 · 「6. 배운 것」).
        """
        import poe_craft as C
        import random
        it, pool = self.sim_item, self.sim_pool
        if it is None or pool is None or not it.veiled:
            return
        ch = C.veiled_choices(pool, it, random.Random())
        if not ch:
            self.note("개봉할 수 있는 것이 없습니다", warn=True)
            return
        w = tk.Toplevel(self)
        w.withdraw()
        w.title("개봉 — 셋 중 하나")
        w.transient(self)
        ttk.Label(w, text="가려진 모드를 고르십시오", font=(FONT, 10, "bold"),
                  padding=(12, 10, 12, 4)).pack(anchor="w")
        for m in ch:
            txt = (m["text_ko"] or "").replace("\n", " · ")
            b = tk.Button(w, text=self._clip(txt, 560), font=(FONT, 10), anchor="w",
                          bd=1, relief="raised", padx=10, pady=4, bg="#FCFCFC",
                          activebackground="#E8F0FB",
                          command=lambda mm=m, ww=w: self._sim_unveil_pick(mm, ww))
            b.pack(fill="x", padx=12, pady=2)
        ttk.Button(w, text="닫기", command=w.destroy).pack(anchor="e", padx=12, pady=(6, 10))
        w.update_idletasks()
        w.geometry("+%d+%d" % (self.winfo_rootx() + 60, self.winfo_rooty() + 120))
        w.deiconify()
        w.grab_set()

    def _sim_unveil_pick(self, mod, win):
        import poe_craft as C
        import random
        win.destroy()
        ok, why = C.apply("unveil", self.sim_item, self.sim_pool, random.Random(),
                          {"mod": mod})
        if ok:
            self.sim_n += 1
            self.note("개봉 — %s" % (mod["text_ko"] or "").replace("\n", " · ")[:40])
        else:
            self.note("개봉 — %s" % self.sim_why(why), warn=True)
        self.sim_refresh()

    # ── 화석을 공명기에 담고 빼기 (DA장 · 화면은 공명기 창이다) ───────────
    def sim_sockets(self):
        """지금 고른 공명기의 **소켓 수** (못 고르면 넷 — 여태 앱이 돌던 값)."""
        r = getattr(self, "sm_reso", None)
        return int(r["sockets"]) if r else 4

    def sim_fossil_add(self, i):
        """`sm_fossil_all[i]` 를 담는다 → `(됐나, 할 말)`.

        🔴 인게임 규칙 둘을 여기서 지킨다 (poewiki `Resonator`) —
           ① **소켓 수만큼만** 담긴다 (초기형 1 … 최종형 4)
           ② **같은 화석을 둘 담을 수 없다** ("cannot be socketed with multiple of
             the same fossil")
        ⚠ 담아도 **아이템은 그대로 둔다** — 풀만 다시 짓는다 (지적 ⑧ · `_sim_pool_rebuild`)
        """
        rows = getattr(self, "sm_fossil_all", [])
        if not (0 <= i < len(rows)):
            return False, ""
        n = self.sim_sockets()
        if len(self.sm_fossils) >= n:
            r = getattr(self, "sm_reso", None)
            return False, ("%s 소켓은 %d개입니다"
                           % ((r["ko"] or r["en"]) if r else "공명기", n))
        f = rows[i]
        if any(x["en"] == f["en"] for x in self.sm_fossils):
            return False, "이미 담겨 있습니다 (같은 화석은 둘 못 담습니다)"
        self.sm_fossils.append(f)
        self._sim_pool_rebuild()
        return True, ""

    def sim_fossil_drop(self, i):
        """담은 것 중 i 번째를 뺀다.

        ⚠ 인게임에서도 **소켓이 다 차기 전까지는** 화석을 도로 뺄 수 있다
          ("Fossils can be removed from a partially-socketed resonator" · poewiki).
          우리는 「적용」을 눌러야 실제로 쓰는 것이라 언제든 뺄 수 있게 둔다
        """
        if 0 <= i < len(self.sm_fossils):
            self.sm_fossils.pop(i)
            self._sim_pool_rebuild()

    def sim_fossil_clear(self):
        """🔴 **화석만 비운다 — 아이템은 안 건드린다** (DA장 · 사용자가 짚은 버그 ⑧).

        예전에는 `sim_new(keep_fossils=True)` 를 불렀는데 그 함수는 이름과 달리
        **아이템을 새로 만든다.** 그래서 바알 오브로 굳혀 놓은 아이템을 두고
        「비우기」를 누르면 **굳힌 아이템이 사라졌다.**
        """
        self.sm_fossils = []
        self._sim_pool_rebuild()

    def _sim_pool_rebuild(self):
        """**풀만** 다시 짓는다 (아이템은 그대로).

        화석은 굴러가는 것을 바꾸는 게 아니라 **얼마나 자주 굴러가나**를 바꾼다 —
        그러니 아이템을 새로 만들 까닭이 없다. 열쇠는 `sim_new` 와 같은 것을 쓴다.
        """
        it = getattr(self, "sim_item", None)
        b = self._sim_base()
        if it is None or b is None:
            return
        try:
            import poe_craft as C
            import poe_db as PDB
            con = PDB.connect()
            inf = self.sim_influences()
            self.sim_pool = C.Pool(con, it, influence=inf,
                                   fossils=self.sm_fossils or None)
            self.sim_pool_key = (b["en"], self._sim_ilvl(), tuple(inf),
                                 tuple(f["en"] for f in self.sm_fossils))
            con.close()
        except Exception as e:
            self.sm_note.config(text="읽지 못했습니다: %s" % type(e).__name__)
            return
        self._sim_fossil_note()
        self.sim_refresh()

    # 수치 줄의 색 — 값은 **굵고 진하게**, 계산값(퀄리티)은 흐리게.
    # 🔴 처음에는 둘 다 9pt 보통 글씨 한 색으로 적었더니 **한눈에 안 들어온다**는
    #    지적을 받았다. 아이템 이름(11pt 굵게) 옆에서 안내줄과 구별이 안 됐다.
    # 값은 **표 글씨와 같은 10pt 굵게·거의 검정** — 안내줄(9pt 흐림)과 층이 갈린다.
    STAT_FG, STAT_NONE_FG = "#1C1C1C", "#999999"

    # 🔴 **요구 사항은 제 줄이다** (DR장). 처음에는 수치 줄 끝에 이어 붙였는데 **안 들어갔다** —
    #    재 보니 방패가 수치 479 + 요구 211 + 퀄리티 328 = **1,018px** (칸은 894).
    #    글을 줄여도(「요구 68 · 85 힘」) 967px 이라 여전히 넘쳤다. 줄을 하나 더 놓는 값이
    #    탭 높이 19px 이고, 세 탭 다 못(제작 511 · 메인창 680) 안에 들어와서 그렇게 했다.
    #    ⚠ 이어 붙이면 **퀄리티 20% 가 조용히 잘린다** — 그건 BS장이 일부러 넣은 줄이다
    STAT_REQ_FG = "#6B6B6B"

    def _stat_note(self, lab, lab_r, lab_q, px, b, req_sep=""):
        """고른 기본형의 **수치와 요구 사항**을 적는다 — 제작·시뮬레이터·제작 순서 공용.

        자료는 `craft_base.stat_ko`·`stat_q20` (build_base_stats.py · BS장) 과
        **`req_txt`** (build_base_reqs.py · DR장 — 「요구 사항 레벨 62, 180 힘」).

        ⚠ 이 값은 **기본형의 것**이지 다 만든 아이템의 값이 아니다. 접두·접미로 붙는
          「방어도 % 증가」는 표에 있다.
        ⚠ 퀄리티 20% 는 **뽑은 값이 아니라 계산한 값**이다 — 유니크가 원래 몇 퀄리티로
          나오는지는 어느 자료에도 없다 (build_flavour.py 머리말).
          그래서 **라벨을 따로 두고 흐리게** 적는다 — 뽑은 값과 눈으로 갈리게.
        ⚠ 1,106 기본형 중 수치가 있는 것은 834 뿐이다. 없는 것은 **없다고 적는다** —
          비워 두면 「아직 안 읽었나」와 구별이 안 된다 (암시 줄과 같은 이유).
        🔴 자리가 모자라면 **퀄리티 쪽을 먼저 자른다.** 뽑은 값을 지키는 쪽이 맞다.
           요구 사항은 시뮬레이터·제작 순서에서는 **제 줄이라 안 다툰다**.
           ⚠ 제작 탭만 **둘째 줄을 고정 속성·인챈트와 나눠 쓴다** (DR·DT장 ·
             `_craft_imp_note` 가 그 차례를 정한다). 거기 높이가 없어서 그렇다.
        ⚠ 요구 사항이 없는 기본형이 141종 있다 (요구 레벨 1 짜리). 그때는 **빈 줄**이다 —
          수치와 달리 「없습니다」를 안 적는다. 인게임도 그 줄을 아예 안 띄운다.
        """
        txt = (b or {}).get("stat_ko") or ""
        q20 = (b or {}).get("stat_q20") or ""
        req = (b or {}).get("req_txt") or ""
        main = txt or "이 기본형에는 수치가 없습니다"
        lab.config(text=self._clip(main, px - 6, self._f10b),
                   foreground=self.STAT_FG if txt else self.STAT_NONE_FG)
        room = px - 6 - self._f10b.measure(lab.cget("text"))
        lab_q.config(text=self._clip("   ·   " + q20, room, self._f9)
                     if (txt and q20 and room > 40) else "",
                     foreground="#9A9A9A")
        # `req_sep` 은 **제작 탭에서만** 쓴다 — 거기서는 이 라벨이 암시 뒤에 붙으므로
        # 사이를 띄워야 한 문장으로 안 읽힌다 (`craft_imp_note`)
        lab_r.config(text=(req_sep + self._clip(req, px - 6, self._f9)) if req else "",
                     foreground=self.STAT_REQ_FG)

    # 🔴 Tk 는 펼친 목록을 **콤보 칸 폭에 맞춰 다시 잡는다** (`PlacePopdown` 의
    #    `set w [winfo width $cb]`). 그래서 리스트박스에 `-width` 를 줘도 소용이 없다.
    #    그 한 줄만 **둘 중 넓은 쪽**을 쓰게 고친다 — 리스트박스가 더 넓게 달라고 할 때만
    #    달라지므로, `-width` 를 안 준 다른 콤보는 예전 그대로다.
    #    ⚠ 넓어진 목록이 화면 밖으로 나가지 않게 오른쪽 끝에서 되민다 (원래 것에 없다).
    _POPDOWN_TCL = """
    proc ::ttk::combobox::PlacePopdown {cb popdown} {
        set x [winfo rootx $cb]; set y [winfo rooty $cb]
        set w [winfo width $cb]; set h [winfo height $cb]
        set style [$cb cget -style]
        if {$style eq {}} { set style TCombobox }
        set postoffset [ttk::style lookup $style -postoffset {} {0 0 0 0}]
        foreach var {x y w h} delta $postoffset { incr $var $delta }
        set W [winfo reqwidth $popdown]
        if {$W > $w} { set w $W }
        set H [winfo reqheight $popdown]
        if {$y + $h + $H > [winfo screenheight $popdown]} {
            set Y [expr {$y - $H}]
        } else {
            set Y [expr {$y + $h}]
        }
        if {$x + $w > [winfo screenwidth $popdown]} {
            set x [expr {[winfo screenwidth $popdown] - $w}]
        }
        if {$x < 0} { set x 0 }
        wm geometry $popdown ${w}x${H}+${x}+${Y}
    }
    """

    def _wide_list(self, cb, px, rows=20):
        """콤보의 **펼친 목록만** 넓힌다 (칸 자체는 그대로). `px` 는 목록 폭(픽셀).

        🔴 자리가 좁아 콤보를 13칸까지 줄여 놨더니(AP장 · 이 줄이 한 번 창을 끌었다)
           **「귀를 찢는 불안의」에서 잘려** 무슨 에센스인지 알 수가 없었다.
           칸을 넓히면 그 줄이 다시 창을 끈다 — 그래서 **목록 쪽만** 넓힌다.
           고르는 동안 보는 것은 펼친 목록이지 칸이 아니다.

        ⚠ 리스트박스의 `-width` 는 **글자 수**인데 그 「글자」는 `0` 한 자 폭이다.
          한글은 그 두 배라 칸 수로 잡으면 늘 모자란다 — 픽셀로 받아 여기서 나눈다.
        ⚠ 못 하면 **조용히 넘어간다** — 목록이 좁을 뿐 동작은 그대로다.
        rows — 한 번에 보이는 줄 수. 에센스는 43개인데 기본 10줄이라 네 번 굴려야 했다.
        """
        cb.configure(height=rows)
        try:
            if not getattr(self, "_popdown_patched", False):
                cb.tk.eval(self._POPDOWN_TCL)
                self._popdown_patched = True
            pd = cb.tk.call("ttk::combobox::PopdownWindow", cb)
            cb.tk.call("%s.f.l" % pd, "configure", "-width",
                       max(20, px // max(1, self._f9.measure("0"))))
        except tk.TclError:
            pass

    def _line_h(self, size=9):
        """그 크기 라벨 **한 줄**이 실제로 먹는 높이 (px).

        🔴 글꼴 높이(`linespace`)로 어림잡으면 안 된다. `ttk.Label` 은 테마가 주는
           제 여백이 더 붙어서 9pt 는 15가 아니라 **19px** 이다. 15로 보고 칸을 32 로
           잡았더니 **둘째 줄 아래가 잘려 나갔다** (사용자가 잡아 줬다 · BS장).
           라벨을 하나 만들어 재 보고 버린다 — 글꼴·테마·DPI 가 달라도 따라간다.
        """
        key = "_lh%d" % size
        if not hasattr(self, key):
            probe = ttk.Label(self, text="가", font=(FONT, size))
            setattr(self, key, probe.winfo_reqheight())
            probe.destroy()
        return getattr(self, key)

    def _clip(self, text, px, font=None):
        """자리에 안 담기면 **꼬리를 잘라 「…」로** 적는다 (글자 폭을 재서 자른다).

        font — 재는 자. 안 주면 10pt (`_f10`). 9pt 로 그리는 줄은 `_f9` 를 넘겨야
               제 폭까지 담는다 (10pt 로 재면 덜 담는 쪽으로 틀린다).
        """
        f = font or self._f10
        if f.measure(text) <= px:
            return text
        while text and f.measure(text + "…") > px:
            text = text[:-1]
        return text + "…"

    def _mat_label(self, bar):
        """재료 줄(화석·에센스·영향력)의 안내 라벨 — **자리를 못 박아** 창을 못 끌게 한다.

        🔴 안 박아 두면 글이 긴 순간 그게 그대로 메인창 폭이 된다 (AP장 · `MAT_LAB_W`).
        ⚠ 막으면 **높이도 적어 줘야** 한다. 9pt 한 줄은 15 가 아니라 `_line_h()` 다.
        """
        box = ttk.Frame(bar, width=MAT_LAB_W, height=self._line_h())
        box.pack(side="left", padx=10)
        box.pack_propagate(False)
        lab = ttk.Label(box, text="", font=(FONT, 9), foreground="#666")
        lab.pack(side="left", anchor="w")
        return lab

    def _mat_say(self, lab, text):
        """재료 줄 안내를 적는다 — 넘치면 잘라 적는다 (9pt 로 재야 제 폭까지 담는다)."""
        lab.config(text=self._clip(text, MAT_LAB_W - 6, self._f9))

    def _sim_fossil_note(self):
        """담은 화석과 **그것이 하는 일**을 글로. 안내줄(`sm_note`)에 이어 붙인다."""
        if not self.sm_fossils:
            self._sm_fossil_txt = ""
            return
        names = " + ".join(f["ko"] or f["en"] for f in self.sm_fossils)
        import poe_craft as C
        pos, neg, blocks = C.fossil_spec(self.sm_fossils)
        # 🔴 태그를 **한글로** 적는다 (DA장) — 여태 「더 critical×10·mana×10」처럼 영어
        #    태그가 그대로 나왔다. 로직은 영어 id 로만 도니 옮기는 것은 화면 일이다.
        #    ⚠ 표에 없는 태그는 **영문 그대로** 둔다 (한글 이름을 지어내지 않는다)
        ko = dict(CRAFT_TAGS, **self.CAT_TAG_KO)
        bits = []
        if pos:
            bits.append("더 %s" % "·".join("%s×%g" % (ko.get(k, k), v)
                                          for k, v in sorted(pos.items())))
        if neg:
            bits.append("덜 %s" % "·".join("%s×%g" % (ko.get(k, k), v)
                                          for k, v in sorted(neg.items())))
        if blocks:
            bits.append("막음 %s" % "·".join(ko.get(b, b) for b in sorted(blocks)))
        self._sm_fossil_txt = "   [화석 %s · %s]" % (names, " / ".join(bits) or "효과 없음")

    def sim_reset(self):
        """🔴 **처음부터** — 아이템에 붙어 있던 것을 **다 떼고** 빈 일반 아이템으로 돌아간다.

        사용자 지적 (DE장) — 「영향력을 고른 뒤 바알 오브를 바르면 더 진행이 안 되니
        처음부터를 누르는데, **영향력은 남아 있다**」.

        🔴 **영향력 칸은 「굴림 설정」이 아니라 「이 아이템에 걸린 영향력」이다.**
           상태줄에도 아이템 속성으로 찍히고(「영향력 쉐이퍼」), 영향력 엑잘을 누르면
           그 칸이 따라 움직인다 (`sim_do`). 그러니 아이템을 새로 만들 때 같이 풀려야 한다.

        ⚠ **`sim_new()` 안에서 풀면 안 된다.** 그 함수는 영향력 칸을 바꾼 뒤에도 불리고
          (`sim_inf_changed`·`sim_do` 의 엑잘), 거기서 풀어 버리면 **영향력을 고를 수가
          없어진다.** 그래서 단추가 부르는 길을 따로 둔다.
        🔴 **재료도 같이 비운다** (사용자 지시 · DE장) — 공명기에 담은 화석을 다 빼고,
           공명기·에센스·작업대·기폭제 고른 자리를 **처음 값**으로 되돌린다.
           처음에는 「재료는 들고 있는 것이니 남긴다」로 뒀는데, **「처음부터」는 말 그대로
           처음부터**라는 것이 사용자 뜻이다.
        ⚠ 재료 옆칸이 열려 있으면 **그 화면도 다시 그린다** — 안 그리면 담은 화석 칸에
          방금 지운 것이 그대로 남아 화면이 거짓말을 한다.
        """
        self.sm_inf.set(INF_NONE)
        self.sm_inf2.set(INF_NONE)
        self.sm_inf2_cb.config(state="disabled")
        # ── 재료 ──
        self.sm_fossils = []
        if getattr(self, "sm_reso_all", None):
            self.sm_reso = self.sm_reso_all[-1]        # 최종형 (처음 값과 같다)
            if getattr(self, "sm_reso_v", None) is not None:
                try:
                    self.sm_reso_v.set(self.sm_reso["meta"])
                except tk.TclError:                    # 옆칸이 닫혀 위젯이 없어졌다
                    pass
        # 고른 자리도 `sim_mats_load` 가 처음에 잡는 값으로 되돌린다
        self.sm_ess_i = len(getattr(self, "sm_ess_all", [])) - 1 \
            if getattr(self, "sm_ess_all", None) else -1        # 가장 높은 등급
        self.sm_bench_i = 0 if getattr(self, "sm_bench_all", None) else -1
        self.sm_cat_i = 0 if getattr(self, "sm_cat_all", None) else -1
        # 퀄리티는 **시작 퀄리티**(만들 때 쓰는 값)라 그대로 둔다 — 기폭제로 올린 값은
        # 새 아이템을 만드는 순간 어차피 그 시작값으로 돌아간다
        self.sim_new()
        self._mat_redraw()

    def _mat_redraw(self):
        """열려 있는 재료 옆칸을 지금 값으로 다시 그린다 (닫혀 있으면 아무 일도 안 한다)."""
        m = getattr(self, "sm_mat_open", None)
        if m is None:
            return
        if m == "fossil":
            self._mat_fossil_show()
        elif m == "catalyst":
            tv = getattr(self, "_mat_tv", {}).get("catalyst")
            if tv is not None and tv.winfo_exists() and 0 <= self.sm_cat_i:
                tv.selection_set(str(self.sm_cat_i))
                tv.see(str(self.sm_cat_i))
            self._mat_qual_sync()
        else:
            self._mat_filter_clear(m)

    def sim_inf_changed(self):
        """첫 칸을 바꿨다 — 둘째 칸을 열지 잠글지 (제작 탭과 같은 규칙)."""
        first = self.sm_inf.get()
        ok = first != INF_NONE
        if not ok or self.sm_inf2.get() == first:
            self.sm_inf2.set(INF_NONE)
        self.sm_inf2_cb.config(state="readonly" if ok else "disabled")
        self.sim_new()

    def sim_influences(self):
        """지금 고른 영향력 → 내부 태그 목록 (최대 둘)."""
        ko2tag = dict((ko, t) for t, ko in INFLUENCES)
        out = []
        for v in (self.sm_inf.get(), self.sm_inf2.get()):
            t = ko2tag.get(v)
            if t and t not in out:
                out.append(t)
        return out

    def _sim_base(self):
        i = self.sm_base_cb.current()
        if not self.sm_bases:
            return None
        return self.sm_bases[i if i >= 0 else 0]

    def _sim_ess_txt(self):
        """고른 에센스를 **온전히** 적을 글. 콤보 칸이 좁아 잘리는 것을 여기서 메운다.

        ⚠ 그 부위에 에센스가 있을 때만 적는다 — 없는데 지난 것이 남으면 헷갈린다.
        """
        rows = getattr(self, "sm_ess_all", None)
        if not rows:
            return ""
        i = self.sm_ess_i
        if not (0 <= i < len(rows)):
            return ""
        e = rows[i]
        return "   에센스 %s → %s" % (e["essence_ko"],
                                   (e["text_ko"] or "").replace("\n", " · "))

    def _sim_ilvl(self):
        try:
            return max(1, min(100, int(self.sm_ilvl.get())))
        except ValueError:
            return 100

    def sim_new(self, influence=None, keep_fossils=False):
        """**빈 일반 아이템**을 새로 만든다. 모드 풀도 같이 맞춘다.

        ⚠ 풀은 (기본형 · 아이템 레벨 · 영향력 · **화석**)이 열쇠다. 같은 열쇠면 다시 안
          만든다 — `craft_mods` 는 도메인 전체를 훑어서 굴릴 때마다 부르면 기어간다 (BD장).
        ⚠ `keep_fossils` 는 화석만 바꿔 넣을 때 쓴다 (아이템을 새로 만드는 것은 같다).
        """
        b = self._sim_base()
        self._stat_note(self.sm_stat, self.sm_stat_r, self.sm_stat_q,
                        self.sm_stat_w, b)
        if b is None:
            self.sm_note.config(text="기본형이 없습니다")
            return
        if influence is not None:
            self.sm_inf.set(dict(INFLUENCES).get(influence, INF_NONE))
            self.sm_inf2.set(INF_NONE)
            self.sm_inf2_cb.config(state="readonly")
        inf = self.sim_influences()
        ilvl = self._sim_ilvl()
        try:
            import poe_craft as C
            import poe_db as PDB
            con = PDB.connect()
            if self.sim_rules is None:
                self.sim_rules = C.load_rules(con)
            self.sim_item = C.make_item(con, b["en"], self.sim_rules,
                                        ilvl=ilvl, rarity=C.NORMAL,
                                        quality=self._sim_quality())
            key = (b["en"], ilvl, tuple(inf),
                   tuple(f["en"] for f in getattr(self, "sm_fossils", [])))
            if self.sim_item is not None and key != self.sim_pool_key:
                self.sim_pool = C.Pool(con, self.sim_item, influence=inf,
                                       fossils=getattr(self, "sm_fossils", None))
                self.sim_pool_key = key
            con.close()
        except Exception as e:
            self.sm_note.config(text="읽지 못했습니다: %s" % type(e).__name__)
            return
        self.sim_n = 0
        self.sm_chance.config(text="")
        self._sim_fossil_note()
        # 부위가 바뀌면 에센스·작업대 목록도 바뀐다 (둘 다 등급 단위다)
        if getattr(self, "_sm_mats_cls", None) != (b.get("cls_ko") or ""):
            self._sm_mats_cls = b.get("cls_ko") or ""
            self.sim_mats_load()
        self.sim_refresh()

    def sim_do(self, method, force=False):
        """화폐 하나를 실제로 쓴다.

        🔴 **영향력 엑잘은 풀을 그 영향력으로 바꿔야 굴러간다** (BD장). 눌렀을 때
           영향력 콤보까지 같이 옮겨 준다 — 게임에서도 그 오브가 영향력을 붙이기 때문이다.

        ⚠ `force=True` 는 **창이 부르는 길**이다 (DA장). 재료 넷은 단추를 누르면 창을
          여는데, 그 창의 [적용]이 다시 이 함수를 부르면 창이 또 뜬다 — 그 고리를 끊는다.
        """
        if self.sim_item is None:
            return
        import poe_craft as C
        import random
        if method in C.INFLUENCES and self.sim_pool is not None \
                and not self.sim_pool.has_influence(method):
            # 아이템 상태는 그대로 두고 **풀만** 갈아 끼운다 (굴리던 것을 잃지 않는다).
            # 🔴 이미 붙어 있는 영향력은 **살려 둔다** — 둘까지 붙기 때문이다
            keep = self.sim_item
            want = list(keep.influences) + [method]
            want = [x for i, x in enumerate(want) if x not in want[:i]][-2:]
            try:
                import poe_db as PDB
                con = PDB.connect()
                self.sim_pool = C.Pool(con, keep, influence=want)
                self.sim_pool_key = (self._sim_base()["en"], self._sim_ilvl(), tuple(want))
                con.close()
                ko = dict(INFLUENCES)
                self.sm_inf.set(ko.get(want[0], INF_NONE))
                self.sm_inf2.set(ko.get(want[1], INF_NONE) if len(want) > 1 else INF_NONE)
                self.sm_inf2_cb.config(state="readonly")
            except Exception:
                pass
        # 개봉은 **고르는 창**을 띄운다 (굴리는 게 아니다)
        if method == "unveil":
            return self.sim_unveil()
        # 🔴 **아이템 둘을 쓰는 것**도 창을 띄운다 (CS장). 여기서 `apply` 를 그냥 부르면
        #    제물이 없어 늘 "no_other_item" 으로 물린다 — 여태 그러고 있었다
        if method == "woke":
            return self.sim_woke()
        if method == "recomb":
            return self.sim_recomb()
        # 🔴 **수확도 고르는 창이다** (DY장) — 열일곱 중 어느 갈래로 재련할지 고른다
        if method == "harvest" and not force:
            return self.sim_harvest()
        # 🔴 **재료를 쓰는 넷도 창이다** (DA장) — 무엇을 담아 무엇을 바르는지 고르고
        #    거기서 [적용]을 눌러야 굴러간다. 실제로 굴리는 것은 `_sim_mat_go()` 다
        if method in SIM_MAT_WIN and not force:
            return self.sim_mat_win(method)
        # 에센스·작업대는 **고른 것**을 넘겨 준다
        opt = None
        if method in ("essence", "bench"):
            m = self._sim_pick_mod(method)
            if m is None:
                self.note("%s — 고를 것이 없습니다" % self.sim_ko.get(method, method),
                          warn=True)
                return
            opt = {"mod": m}
        # 촉매는 모드를 박는 게 아니라 **갈래**를 넘긴다 (퀄리티 유형)
        if method == "catalyst":
            cat = self._sim_pick_cat()
            if cat is None:
                self.note("촉매를 먼저 고르십시오", warn=True)
                return
            opt = {"kind": cat["en"]}
        ok, why = C.apply(method, self.sim_item, self.sim_pool,
                          random.Random(), opt)
        name = self.sim_ko.get(method, method)
        if ok:
            self.sim_n += 1
            if method in C.NO_VALUE_ROLL:
                # 🔴 **값 굴리기는 우리 모형에 없다** — 범위를 글 안에 담고 있어서다 (BD장).
                #    아무 일도 안 일어난 것을 「됐다」고만 하면 거짓말이 된다
                self.note("%s — 값 범위를 글 안에 담고 있어 굴릴 값이 없습니다" % name,
                          warn=True)
            elif method == "vaal":
                # 🔴 **타락 암시는 굴리지 않는다.** 바알의 오브가 어느 갈래로 갈리는지
                #    (그대로 / 레어로 / 암시 / 소켓)의 확률표가 클라이언트에 없어서
                #    지어내지 않기로 했다. 무엇이 붙을 수 있나는 제작 탭 「타락 암시」에서
                #    본다 — 여기서 그렇다고 말해 주지 않으면 「아무 일도 안 났네」가 된다
                self.note("%s — 굳혔습니다. 타락 고정 속성은 굴리지 않습니다"
                          " (제작 탭 「타락 고정 속성」에서 볼 수 있습니다)" % name, warn=True)
            elif method == "imprint":
                # 🔴 인게임 각인은 **한 번 쓰면 없어진다.** 우리 것은 「그 자리로 돌아가기」라
                #    여러 번 쓸 수 있다 — 다른 자리이므로 그렇다고 적어 준다 (CX장)
                self.note("%s — 지금 아이템을 사본으로 떠 뒀습니다."
                          " 「각인 복구」로 언제든 이 자리로 돌아옵니다"
                          " (인게임 각인은 한 번 쓰면 없어집니다)" % name)
            elif method == "restimprint":
                self.note("%s — 떠 둔 자리로 되돌렸습니다" % name)
            elif why:
                # 🔴 **성공했는데 할 말이 남은 것** (지배의 오브 · CX장).
                #    「됐다」로만 끝내면 무엇이 안 일어났는지 알 수가 없다
                self.note("%s — %s" % (name, self.sim_why(why)), warn=True)
            else:
                self.note("%s 사용 (%d번째)" % (name, self.sim_n))
        else:
            self.note("%s — %s" % (name, self.sim_why(why)), warn=True)
        self.sim_refresh()

    def sim_refresh(self):
        """아이템 상태 · 붙은 모드 · 쓸 수 있는 버튼을 다시 그린다."""
        it = self.sim_item
        tv = self.sim
        self._set_cols(tv, SIM_COLS)
        tv.delete(*tv.get_children())
        if it is None:
            return
        import poe_craft as C
        b = self._sim_base() or {}
        ko = b.get("ko") or b.get("en") or ""
        self.sm_title.config(text="%s  [%s]" % (ko, SIM_RARITY_KO.get(it.rarity, it.rarity)),
                             fg=SIM_RARITY_FG.get(it.rarity, "#000000"))
        bits = ["접두 %d/%d" % (len(it.prefixes), it.cap(C.PREFIX)),
                "접미 %d/%d" % (len(it.suffixes), it.cap(C.SUFFIX))]
        if it.influences:
            bits.append("영향력 " + "·".join(dict(INFLUENCES).get(x, x) for x in it.influences))
        if it.corrupted:
            bits.append("타락")
        if it.fractured:
            bits.append("분열 %d" % len(it.fractured))
        if it.veiled:
            bits.append("가려진 %d" % it.veiled)
        if it.crafted:
            bits.append("작업대 1")
        # 🔴 **고양된 속성**이 붙어 있나 (지배의 오브 · CX장)
        n_hi = sum(1 for m in it.mods() if C.is_elevated(m))
        if n_hi:
            bits.append("고양 %d" % n_hi)
        if getattr(it, "imprint", None) is not None:
            bits.append("각인 있음")
        if it.quality:
            # 촉매를 발랐으면 **어느 갈래인지**까지 적는다 (「기존 퀄리티 유형을 대체」한다)
            ko = next((c["ko"] or c["en"] for c in getattr(self, "sm_cat_all", [])
                       if c["en"] == it.qual_kind), "")
            bits.append("퀄리티 %d%%%s" % (it.quality, (" · " + ko) if ko else ""))
        bits.append("%d번 굴림" % self.sim_n)
        # ⛔ **「쓴 값 N 카오스」는 뺐다** (DD장 · 사용자 지적) — 화폐의 카오스·디바인
        #    값은 **리그 내내 움직이는 시세**라, 굴리는 화면에 숫자로 박아 두면
        #    시즌 초에 맞던 값이 중반에는 거짓이 된다. 굴린 **횟수**만 남긴다
        self.sm_state.config(text="   ".join(bits))

        wide = 0
        # 🔴 **암시(implicit)를 맨 위에.** 인게임과 같은 차례다 (암시 → 접두 → 접미).
        #    ⚠ 암시는 **접두·접미 자리를 안 차지한다** — `n_affixes()` 와 아무 상관이 없다.
        #      그래서 위의 「접두 n/3」 셈에 섞지 않고 표에만 얹는다. `Item.implicits` 는
        #      글 목록이라(모드 dict 가 아니다) 티어가 없다.
        #    → 「축복의 오브」가 왜 잠겨 있는지도 이제 보인다: 범위 `(a~b)` 가 없으면
        #      굴릴 값이 없다는 뜻이다 (`rollable_implicits`).
        # 🔴 **인챈트가 고정 속성보다 위다** — 인게임 차례가 그렇다 (DT장).
        #    부적 43종만 갖고 있고, 그것들은 고정 속성이 없어서 실제로는 안 겹친다
        for n, t in enumerate(it.enchants):
            txt = (t or "").replace("\n", " · ")
            wide = max(wide, self._f10.measure(txt))
            tv.insert("", "end", iid="ench%d" % n, tags=("implicit",),
                      values=["인챈트", "", "기본형", txt])
        for n, t in enumerate(it.implicits):
            txt = (t or "").replace("\n", " · ")
            wide = max(wide, self._f10.measure(txt))
            tv.insert("", "end", iid="imp%d" % n, tags=("implicit",),
                      values=["고정 속성", "굴림" if "~" in txt else "", "기본형", txt])
        rows = [(C.PREFIX, m) for m in it.prefixes] + [(C.SUFFIX, m) for m in it.suffixes]
        crafted = {id(m) for m in it.crafted}
        for n, (gen, m) in enumerate(rows):
            veiled = m.get("id") == C.VEILED_ID
            # 🔴 가려진 자리는 **글이 비어 있다** — 로직에 한글을 안 넣기로 해서
            #    화면이 채운다 (개봉해야 무엇인지 정해진다)
            text = ("가려진 모드 — 「개봉」을 누르십시오" if veiled
                    else (m.get("text_ko") or "").replace("\n", " · "))
            tier = ("T%d / %d" % (m["tier"], m["tier_max"])) if m.get("tier") else ""
            mark = ""
            # 🔴 **가려진 자리도 구분에 적는다** (DW장 · 사용자 지시) — 장막의 카오스·
            #    엑잘티드 오브를 누르면 어느 줄이 그것인지 한눈에 보여야 한다.
            #    ⚠ 이 줄은 **효과 칸이 안내글**이라(「개봉을 누르십시오」) 구분에 안 적으면
            #      무엇 때문에 생긴 자리인지 알 길이 없다
            if veiled:
                mark = " 장막"
            elif m.get("id") in it.fractured:
                mark = " 분열"                    # 다시 굴려도 남는 모드
            elif id(m) in crafted:
                mark = " 작업대"
            # 🔴 **어디서 온 모드인가** (DA장 · 사용자 지적 ⑦) — 영향력 엑잘을 여러 번
            #    바르고 나면 「무엇을 발라서 이게 들어왔나」를 알 수가 없었다.
            #    `mod_influence()` 는 가중치 태그(`body_armour_shaper:400`)를 보고 가른다.
            #    고양된 것은 지배의 오브가 올린 자리라 따로 적는다 (CX장)
            elif C.mod_influence(m):
                mark = " · " + SIM_SHORT.get(C.mod_influence(m), C.mod_influence(m))
                if C.is_elevated(m):
                    mark += " 고양"
            vals = [("접두" if gen == C.PREFIX else "접미") + mark, tier,
                    m.get("name_ko") or "", text]
            wide = max(wide, self._f10.measure(text))
            tg = ("veiled",) if veiled else (
                ("frac",) if m.get("id") in it.fractured else
                (("suffix",) if gen == C.SUFFIX else ()))
            tv.insert("", "end", iid=str(n), tags=tg, values=vals)
        self._fit_last(tv, SIM_COLS, wide)

        # 버튼 — 쓸 수 있는 것만 살린다. 못 쓰는 이유는 눌러 보면 안내줄에 뜬다
        for mid, btn in self.sim_btn.items():
            # 🔴 **재조합은 `can()` 이 모른다** — 아이템 둘을 보는 판정이라 따로 묻는다 (CS장)
            if mid in SIM_WINDOW_ONLY:
                btn.config(state="normal" if C.can_recomb(it)[0] else "disabled")
                continue
            ok = C.can(mid, it)[0] and mid in C.IMPLEMENTED
            # 🔴 **신성한 오브·축복의 오브는 잠근다** (DA장 · 사용자 지적 ⑤).
            #    `NO_VALUE_ROLL` — 우리 모형은 값 범위를 **글 안에** 담고 있어서 굴릴
            #    값이 없다 (BD장). 눌리기는 하는데 아무 일도 안 나던 둘이다.
            #    「쓸 수 있는 것만 살린다」가 이 탭의 원칙인데 이 둘만 예외로 살아 있었다
            if mid in C.NO_VALUE_ROLL:
                ok = False
            # 🔴 재료 넷은 **창을 여는 단추**다 (DA장). 무엇을 담을지는 창에서 고르므로
            #    「아직 안 골랐다」로 잠그면 안 된다 — 그러면 고를 길이 없어진다.
            #    ⚠ 다만 **그 부위에 쓸 것이 아예 없으면** 열어도 빈 창이라 잠근다
            if mid == "essence" and not getattr(self, "sm_ess_all", None):
                ok = False
            if mid == "bench" and not getattr(self, "sm_bench_all", None):
                ok = False
            if mid == "fossil" and not getattr(self, "sm_fossil_all", None):
                ok = False
            # 촉매는 **반지·목걸이·허리띠에만** 붙는다 (공식 문구). 아닌 부위면 잠근다
            if mid == "catalyst" and not self._cat_slot(it):
                ok = False
            btn.config(state="normal" if ok else "disabled")
        n_pre = len(self.sim_pool.by_gen[C.PREFIX]) if self.sim_pool else 0
        n_suf = len(self.sim_pool.by_gen[C.SUFFIX]) if self.sim_pool else 0
        picked = "+".join(x for x in (self.sm_inf.get(), self.sm_inf2.get())
                          if x != INF_NONE)
        # ⚠ 담은 화석 글도 여기 붙는다 (그 줄에 두면 넷 담았을 때 창을 끈다 · AP장).
        #   넘치면 **잘라 적는다** — 이 줄도 자리가 못 박혀 있지 않다
        # 🔴 **고른 에센스도 여기 적는다.** 콤보 칸이 13칸뿐이라 「귀를 찢는 불안의」에서
        #    잘려 무엇을 골랐는지 알 수가 없었다. 칸을 넓히면 그 줄이 창을 끄니
        #    (`_wide_list` 머리말) 온전한 글은 이 줄이 맡는다
        self.sm_note.config(
            text=self._clip(
                "이 기본형에 굴러갈 수 있는 것 — 접두 %d · 접미 %d%s%s%s"
                % (n_pre, n_suf, ("   [%s 영향력 풀]" % picked) if picked else "",
                   getattr(self, "_sm_fossil_txt", ""), self._sim_ess_txt()), 900))

    def sim_chance(self):
        """**다음 하나에서** 원하는 모드가 나올 확률 (계산 · 굴리지 않는다).

        찾는 말은 모드 글·이름·id 어디에 있어도 걸린다 (제작 탭 검색과 같은 규칙).
        """
        it, pool = self.sim_item, self.sim_pool
        if it is None or pool is None:
            return
        q = self.sm_want.get().strip().lower()
        if not q:
            self.sm_chance.config(text="찾을 말을 적으십시오")
            return
        import poe_craft as C

        def want(m):
            return (q in (m.get("text_ko") or "").lower()
                    or q in (m.get("name_ko") or "").lower()
                    or q in (m.get("id") or "").lower())

        p = C.chance_add(pool, it, want)
        n = len([m for m in pool.mods if want(m)])
        if p <= 0:
            # 🔴 **왜 0 인지 말해 준다.** 그냥 0% 만 찍으면 찾는 말이 틀린 것인지
            #    자리가 없는 것인지 무리가 겹친 것인지 알 수가 없다
            if n == 0:
                why = "이 기본형에 그런 모드가 없습니다"
                more = ""
            else:
                opens = [g for g in (C.PREFIX, C.SUFFIX) if it.open_slots(g) > 0]
                in_open = [m for m in pool.mods if want(m) and m["gen"] in opens]
                ko = {C.PREFIX: "접두", C.SUFFIX: "접미"}
                if not opens:
                    why = "빈 자리가 없습니다"
                elif not in_open:
                    why = "%s 자리만 남았는데 그 모드는 %s 입니다" % (
                        "·".join(ko[g] for g in opens),
                        "·".join(sorted({ko[m["gen"]] for m in pool.mods if want(m)})))
                else:
                    why = "같은 그룹이 이미 붙어 있습니다"
                more = "   " + self._sim_reroll_cost(want)
            self.sm_chance.config(
                text=self._clip("0.00%% — 해당 모드 %d개 · %s%s" % (n, why, more),
                                self.sm_chance_w - 6))
            return
        # 🔴 **평균 몇 번**에 **얼마**인가 (6단계). 하나 더 붙이는 방법은 엑잘티드 오브다
        txt = "%.3f%% (평균 %.1f번) — 해당 모드 %d개" % (p * 100, 1.0 / p, n)
        # ⛔ 「엑잘티드 오브 9.0 카오스」는 뺐다 (DD장) — 시세는 계속 바뀐다.
        #    **몇 번 굴려야 하나**는 시세와 상관없는 값이라 그대로 둔다
        r = self._sim_reroll_cost(want)
        if r:
            txt += "   " + r
        self.sm_chance.config(text=self._clip(txt, self.sm_chance_w - 6))

    def _sim_reroll_cost(self, want):
        """🔴 **다시 굴려서** 원하는 것이 나오기까지 평균 얼마인가 (6단계).

        「하나 더 붙이기」와 셈법이 다르다 — 카오스 오브는 통째로 다시 굴리므로
        계산으로 못 낸다. **굴려서 센다** (`simulate`). 800번이면 눈금이 충분하다.
        """
        import poe_craft as C
        import random
        it, pool = self.sim_item, self.sim_pool
        if it is None or pool is None:
            return ""
        meth = "chaos" if C.can("chaos", it)[0] else (
            "alchemy" if C.can("alchemy", it)[0] else "")
        if not meth:
            return ""
        b = self._sim_base()
        if b is None:
            return ""

        def fresh():
            import poe_db as PDB
            con = PDB.connect()
            x = C.make_item(con, b["en"], self.sim_rules, ilvl=self._sim_ilvl(),
                            rarity=it.rarity)
            con.close()
            return x

        hit = C.simulate(meth, it, pool, lambda x: any(want(m) for m in x.mods()),
                         n=800, rng=random.Random(), copy_item=fresh)
        name = self.sim_ko.get(meth, meth)
        if hit <= 0:
            return "· %s 로 800번 굴려 한 번도 안 나왔습니다" % name
        # ⛔ 값은 안 붙인다 (DD장) — 시세가 계속 바뀐다. **몇 번**만 적는다
        return "· %s 재굴림 %.2f%% (평균 %.1f번)" % (name, hit * 100, 1.0 / hit)

    # ═══ 8단계 · **아이템 둘** 화면 (CS장) ═══════════════════════════════
    # 로직은 CO·CQ장에서 다 만들어 놓고 **놓을 자리가 없어** 여태 못 쓰던 것들이다 —
    # `apply("woke")` · `recombine()` · `recombine_pick()` · `recomb_chance()`.
    #
    # 🔴 **왜 딴 창인가.** 시뮬레이터 탭은 511px 로 이미 제일 높은 탭이고 메인창(679)이
    #    거기에 물려 있다 (AP장). 아이템 둘을 탭 안에 놓으면 창이 통째로 커진다.
    #    → 그런데 그것이 **저쪽이 하는 것과도 같다.** craftofexile 은 각성자의 오브를
    #      누르면 `poec_simShowItemImporter("woker")` 가 **막을 덮고 모달 창**을 띄운다:
    #
    #        제목        Awakener's Orb / Recombinator
    #        안내        "Use the export function to get the item to be destroyed's data"
    #        둘째 아이템  <textarea> 에 **자료를 붙여 넣는다**
    #        단추        [Awaken] 초록 · [Cancel] 빨강
    #        오류        그 칸에 그대로 적는다 ("Items have the same influence" …)
    #
    #    우리는 한 프로그램 안이라 자료를 주고받을 까닭이 없다 — **그 자리에서 만든다.**
    #    차례(제목 → 안내 → 둘째 아이템 → 초록/빨강 두 단추)와 **오류를 창 안에 적는 것**은
    #    저쪽 그대로다.
    #
    # ⚠ 인게임 문구는 **사용자가 찍어 준 화면에서 옮겨 적은 것**이다 (CP·CQ장) —
    #   「재조합」·「재조합하기」·「예측 불가능한 재조합 사용」·「성공 확률」·
    #   「재조합 실패」·「분열된 속성은 선택할 수 없습니다.」 지어낸 글이 아니다.
    WOKE_DESC = ("아이템을 파괴하여 해당 아이템에 적용된 영향력을 아이템 종류가 동일한"
                 " 다른 아이템에 적용하십시오. 영향력을 적용받은 아이템은 두 종류의"
                 " 영향력과 신규 속성 부여가 적용된 희귀 아이템으로 재련됩니다.")
    RECOMB_DESC = ("예측 불가능한 재조합은 항상 성공하지만 그 결과로 만들어지는 아이템에"
                   " 붙을 속성을 선택할 수는 없습니다.")
    # 저쪽 단추 색 그대로 (green / red)
    GO_BG, GO_FG = "#2E7D32", "#FFFFFF"
    CANCEL_BG = "#F3E3E3"

    def _two_win(self, title, note, w=None):
        """아이템 둘을 쓰는 **모달 창**의 껍데기 — 제목 · 안내 · 몸통 · 알림줄.

        저쪽 `poec_simShowItemImporter` 와 같은 차례다. 돌려주는 것은
        `(창, 몸통 프레임, 알림 라벨)` — 오류는 **창 안 알림줄**에 적는다 (저쪽도 그렇다).

        ⚠ `withdraw → 채우기 → 자리 → deiconify` 를 지킨다 (개봉 창과 같은 함정).
        ⚠ 안내 글은 **`wraplength` 로 붙들어** 둔다. 안 붙들면 긴 한 줄이 창 폭을 끈다
          (AP장의 그 함정이 딴 창에서도 똑같이 난다).
        """
        win = tk.Toplevel(self)
        win.withdraw()
        win.title(title)
        win.transient(self)
        head = ttk.Frame(win, padding=(14, 12, 14, 0))
        head.pack(side="top", fill="x")
        tk.Label(head, text=title, font=(FONT, 12, "bold"), anchor="w").pack(anchor="w")
        if note:
            ttk.Label(head, text=note, font=(FONT, 9), foreground="#555",
                      wraplength=(w or 640) - 30, justify="left").pack(anchor="w",
                                                                      pady=(4, 0))
        body = ttk.Frame(win, padding=(14, 8, 14, 0))
        body.pack(side="top", fill="both", expand=True)
        say = ttk.Label(win, text="", font=(FONT, 9), foreground="#C00000",
                        wraplength=(w or 640) - 30, justify="left")
        say.pack(side="top", anchor="w", padx=14, pady=(6, 0))
        return win, body, say

    def _two_buttons(self, win, go_text, go_cmd):
        """[실행 초록] · [취소 빨강] — 저쪽 `mcui-button green/red` 그대로."""
        bar = ttk.Frame(win, padding=(14, 10, 14, 12))
        bar.pack(side="top", fill="x")
        go = tk.Button(bar, text=go_text, font=(FONT, 10, "bold"), bd=1,
                       relief="raised", padx=14, pady=3,
                       bg=self.GO_BG, fg=self.GO_FG,
                       activebackground="#1B5E20", activeforeground="#FFFFFF",
                       command=go_cmd)
        go.pack(side="left")
        # 일이 끝나고 나면 「취소」가 거짓말이 된다 (되돌릴 것이 없다) → 「닫기」로 바꾼다
        win._cancel_btn = tk.Button(bar, text="취소", font=(FONT, 10), bd=1,
                                    relief="raised", padx=14, pady=3,
                                    bg=self.CANCEL_BG, command=win.destroy)
        win._cancel_btn.pack(side="left", padx=8)
        return go

    def _two_show(self, win, dx=70, dy=70):
        win.update_idletasks()
        win.geometry("+%d+%d" % (self.winfo_rootx() + dx, self.winfo_rooty() + dy))
        win.deiconify()
        win.grab_set()

    def _two_bases(self, cls_ko):
        """제물·짝이 될 수 있는 기본형 — **같은 부위**만 (인게임도 등급이 같아야 한다).

        ⚠ 계열(힘·민첩 …)로는 **안 거른다.** 인게임에서 갑옷(민첩)과 갑옷(힘)은 같이
          넣을 수 있다 — 등급(`ItemClasses.Id`)만 같으면 된다.
        """
        rows = self._load_bases(cls_ko)
        return [b for b in rows if (b.get("ko") or b.get("en"))]

    # 🔴 **기본형 콤보 글은 여기 하나가 낸다** (DA장 · 사용자 지적 ④).
    #    예전에는 여섯 자리에서 `"lv%-3d %s"` 를 따로 적고 있었는데, 그 `lv` 를
    #    **아이템 레벨로 읽는다**는 지적을 받았다 (옆 칸이 「아이템 레벨」이라 더 그렇다).
    #    이 값은 `craft_base.req_lvl` — **그 기본형을 끼는 데 필요한 캐릭터 레벨**이다.
    #    → 글을 「요구 84」로 바꾸고, 여섯 자리가 다 이 함수를 쓰게 모았다
    BASE_TXT = "요구 %-3d %s"

    @staticmethod
    def _base_txt(b):
        return App.BASE_TXT % (b["req_lvl"], b["ko"] or b["en"])

    def _sim_point_at(self, base_en):
        """기본형 콤보를 이 기본형으로 옮긴다 — **굴리던 아이템은 안 건드린다.**

        🔴 재조합은 바탕을 **50 : 50 으로 고른다.** 오른쪽 것이 뽑히면 결과의 기본형이
           바뀌는데, 그때 콤보를 그대로 두면 `_sim_base()` 가 **딴 기본형**을 돌려줘
           제목·수치·풀이 다 어긋난다 (조용히 틀리는 자리다).

        ⚠ `sim_fill_bases()` 를 부르면 안 된다 — 그 끝에 `sim_new()` 가 있어 방금 만든
          아이템이 날아간다. 그래서 목록만 여기서 다시 짓는다.
        ⚠ 계열이 달라 목록에 없을 수 있다 (갑옷(민첩) + 갑옷(힘)). 그때는 계열을
          「전체」로 넓힌다.
        """
        if not any(b["en"] == base_en for b in self.sm_bases):
            self.sm_attr.set(ALL)
            if getattr(self, "_sm_all", None) is None:
                self._sm_all = self._load_bases(self.sm_cls.get())
            self.sm_bases = list(self._sm_all)
            self.sm_base_cb.configure(values=[self._base_txt(b) for b in self.sm_bases])
        for b in self.sm_bases:
            if b["en"] == base_en:
                self.sm_base.set(self._base_txt(b))
                return True
        return False

    # ═══ 🔴 재료를 고르는 **옆칸** 넷 (DA·DB장) ═══════════════════════════
    # 사용자 지적 ①③⑥ — 「재료 줄이 난잡하다」·「퀄리티 칸은 의미가 없다」·
    # 「기폭제는 이름만 뜨고 무슨 효과인지 확인하기 어렵다」.
    #
    # 급소는 **쓰는 단추와 고르는 칸이 떨어져 있던 것**이었다. 재료 단추는 위 격자에
    # 있는데 무엇을 담을지는 아래 줄에서 골라야 해서 짝이 안 보였다.
    # → **단추가 곧 재료 칸을 연다.**
    #
    # 🔴 **처음에는 딴 창(모달)으로 만들었다가 옆칸으로 바꿨다** (DB장 · 사용자 지적) —
    #    「팝업으로 띄우지 말고 메인창 오른쪽에 붙어 있는 게 좋겠다 · 닫기를 누르면
    #      완전히 없어지는 것으로」. 재료를 고르는 일은 **아이템을 보면서** 하는 일이라
    #    막을 덮는 모달이 맞지 않았다 — 이제 표를 보면서 담고 굴릴 수 있다.
    #    ⚠ 각성자의 오브·재조합 창은 **그대로 딴 창**이다. 저쪽은 아이템 둘을 놓고
    #      한 번에 끝내는 일이라 모달이 맞다 (CS장).
    # 🔴 단추도 **[적용] · [닫기]** 다. 「취소」는 되돌린다는 말인데 되돌릴 것이 없다 —
    #    안 누르고 닫는 것뿐이다 (사용자 지적).
    #
    # ⚠ 옆칸은 **메인창을 그만큼 넓힌다** (닫으면 그대로 되돌린다 · `_mat_widen`).
    #   높이는 안 건드린다 — 탭보다 낮게 잡고 남는 자리를 받는다.
    # ⚠ 여기 글은 **Tk 라벨에 그대로 찍힌다** — `**굵게**` 같은 표시는 별표가 그냥 보인다.
    #   문서 문법을 쓰지 말 것 (한 번 그렇게 적었다가 화면에서 별표를 봤다)
    #
    # 옆칸 폭 — 창이었을 때 띄워 보고 잡은 값 그대로다 (열 폭을 안 건드리려고).
    MAT_DOCK_W = {"fossil": 1050, "essence": 900, "bench": 900, "catalyst": 940}
    MAT_NOTE = {
        "fossil": ("화석을 공명기에 담아 씁니다. 담은 화석은 무엇이 굴러가나가 아니라"
                   " 얼마나 자주 굴러가나를 바꿉니다."
                   " 인게임과 같이 소켓을 다 채워야 쓸 수 있고, 희귀 아이템에만 씁니다."),
        "essence": ("에센스는 정해진 속성 하나를 반드시 붙이고 나머지를 굴립니다."
                    " 그 속성과 같은 그룹은 다른 자리에서 안 나옵니다."),
        "bench": ("장인의 작업대는 굴리는 것이 아니라 골라 붙이는 것입니다."
                  " 아이템 하나에 작업대 속성은 하나뿐입니다."),
        "catalyst": ("기폭제는 퀄리티를 1 올리고, 그 퀄리티가 어느 갈래 속성을 키우나를"
                     " 정합니다. 열둘 다 「기존 퀄리티 유형을 대체합니다」 (최대 20)."),
    }

    def sim_mat_win(self, method):
        """재료 **옆칸**을 연다 (`fossil` · `essence` · `bench` · `catalyst`).

        🔴 **한 번에 하나만** 열린다. 딴 재료를 누르면 지금 것을 닫고 그것을 연다 —
           옆칸은 자리가 하나뿐이고, 둘이 같은 `sm_*_i` 를 서로 다르게 잡으면
           무엇을 고른 것인지 알 수 없다.
        ⚠ 돌려주는 것은 **옆칸 프레임**이다 (예전에는 `Toplevel` 이었다 · DB장).
        """
        if self.sm_mat_open == method and self.sm_dock is not None:
            return self.sm_dock                      # 이미 열려 있다
        self._mat_close()
        dock = ttk.Frame(self, padding=(12, 10, 12, 8), relief="groove", borderwidth=1)
        wide = self.MAT_DOCK_W.get(method, 900)
        dock.configure(width=wide)
        # 🔴 **폭을 못 박는다** — 안 박으면 안의 표가 자라는 만큼 옆칸이 넓어지고
        #    그게 그대로 메인창을 끈다 (AP장의 그 함정이 여기서도 똑같다)
        dock.pack_propagate(False)
        # ⚠ **노트북보다 먼저** 자리를 잡아야 한다 (`before=`). 뒤에 붙이면 노트북이
        #   `expand=True` 로 남는 자리를 이미 다 가져가 옆칸이 0px 이 된다
        dock.pack(side="right", fill="y", before=self.nbw, padx=(0, 10), pady=(10, 0))
        self.sm_dock, self.sm_mat_open = dock, method

        name = self.sim_ko.get(method, method)
        head = ttk.Frame(dock)
        head.pack(side="top", fill="x")
        tk.Label(head, text=name, font=(FONT, 12, "bold"), anchor="w").pack(side="left")
        # 오른쪽 위 ✕ — 창 닫기와 같은 자리에 있어야 손이 먼저 간다
        tk.Button(head, text="✕", font=(FONT, 9), bd=0, relief="flat", padx=6,
                  bg="#F0F0F0", command=self._mat_close).pack(side="right")
        ttk.Label(dock, text=self.MAT_NOTE.get(method, ""), font=(FONT, 9),
                  foreground="#555", wraplength=wide - 34,
                  justify="left").pack(side="top", anchor="w", pady=(4, 0))

        # 단추는 **아래에 먼저** 붙인다 (몸통이 `expand` 라 나중에 붙이면 자리가 없다)
        bar = ttk.Frame(dock, padding=(0, 8, 0, 0))
        bar.pack(side="bottom", fill="x")
        tk.Button(bar, text="적용", font=(FONT, 10, "bold"), bd=1, relief="raised",
                  padx=14, pady=3, bg=self.GO_BG, fg=self.GO_FG,
                  activebackground="#1B5E20", activeforeground="#FFFFFF",
                  command=lambda m=method: self._sim_mat_go(m)).pack(side="left")
        # 🔴 「취소」가 아니라 **「닫기」**다 (DB장 · 사용자 지적) — 되돌리는 것이 아니라
        #    안 누르고 접는 것뿐이다. 닫으면 옆칸이 통째로 없어진다
        tk.Button(bar, text="닫기", font=(FONT, 10), bd=1, relief="raised",
                  padx=14, pady=3, bg=self.CANCEL_BG,
                  command=self._mat_close).pack(side="left", padx=8)
        say = ttk.Label(dock, text="", font=(FONT, 9), foreground="#444",
                        wraplength=wide - 34, justify="left")
        say.pack(side="bottom", anchor="w", pady=(6, 0))

        body = ttk.Frame(dock, padding=(0, 8, 0, 0))
        body.pack(side="top", fill="both", expand=True)
        self._mat_say_lab = getattr(self, "_mat_say_lab", {})
        self._mat_say_lab[method] = say
        if method == "fossil":
            self._mat_fossil_body(body, say)
        elif method == "catalyst":
            self._mat_catalyst_body(body, say)
        else:
            self._mat_list_body(body, say, method)
        self._mat_widen(wide)
        return dock

    def _mat_close(self, method=None):
        """옆칸을 **통째로 없앤다** (사용자 지적 — 「닫기 누르면 완전 없어지는 걸로」).

        ⚠ `method` 는 안 본다. 옆칸은 하나뿐이라 무엇을 닫든 같은 일이다 —
          받기만 하는 것은 검사·손잡이가 방법 id 를 넘겨 주기 때문이다.
        """
        dock, self.sm_dock, self.sm_mat_open = self.sm_dock, None, None
        if dock is not None and dock.winfo_exists():
            dock.destroy()
        self._mat_say_lab = {}
        self._mat_tv = {}
        self._mat_widen(0)

    def _mat_widen(self, wide):
        """옆칸을 연 만큼 메인창을 넓히고, 닫으면 **그대로 되돌린다.**

        ⚠ `_craft_widen`(제작 탭 폭)과 **다른 기억통**을 쓴다. 하나로 묶으면 탭을
          옮기다가 옆칸이 열린 채로 폭이 어긋난다.
        ⚠ 화면 밖으로 나가지 않게 자른다 (`_craft_widen` 과 같은 처리).
        """
        self.update_idletasks()
        if wide:
            if self._geo_before_dock:
                return
            self._geo_before_dock = self.geometry()
            want = min(self.winfo_width() + wide + 24, self.winfo_screenwidth() - 40)
            x = max(0, min(self.winfo_x(), self.winfo_screenwidth() - want - 10))
            self.geometry("%dx%d+%d+%d" % (want, self.winfo_height(), x, self.winfo_y()))
        elif self._geo_before_dock:
            self.geometry(self._geo_before_dock)
            self._geo_before_dock = None

    # ── 목록만 있는 창 둘 (에센스 · 작업대) ─────────────────────────────
    # ⛔ 「값」(카오스) 열은 **에센스에서 뺐다** (DD장) — 시세라 곧 거짓이 된다.
    #    작업대는 **「신성한 오브 1개」**라 남긴다 (인게임에 정해진 제작 비용이다)
    MAT_COLS = {
        "essence": [("a", "에센스", 220, "w"), ("b", "반드시 붙는 속성", 590, "w")],
        "bench":   [("a", "제조법", 190, "w"), ("b", "효과", 470, "w"),
                    ("c", "값", 150, "w")],
    }

    def _mat_rows(self, method):
        """창 표에 그릴 줄 — `(자료 첨자, [칸, 칸, 칸])` 목록."""
        out = []
        if method == "essence":
            for i, e in enumerate(getattr(self, "sm_ess_all", [])):
                out.append((i, [e["essence_ko"],
                                (e["text_ko"] or "").replace("\n", " · ")]))
        elif method == "bench":
            for i, r in enumerate(getattr(self, "sm_bench_all", [])):
                out.append((i, [(r["name_ko"] or "").lstrip("- "),
                                (r["text_ko"] or "").replace("\n", " · "),
                                "%s %s" % (r["cost_key"] or "", r["cost"] or "")]))
        return out

    # ── 🔴 에센스 걸러 보기 (DC장 · 사용자 지적) ────────────────────────
    # 「105줄에서 원하는 것을 한 번에 찾기가 힘들다」 — 맞는 말이다. 에센스는
    # **등급(속삭이는 … 귀를 찢는)** 과 **갈래(증오·비애·탐욕 …)** 두 축으로 갈리는데
    # 표는 이름 한 덩어리로만 보여주고 있었다.
    # → 콤보 둘(등급·갈래) + 검색 한 칸. 셋은 **AND** 로 걸린다.
    MAT_ALL = "모두"
    # 등급 낱말이 **아예 없는** 에센스 다섯 (경악·광기·발작·섬망·황량함 · `lvl` 8).
    # 게임이 이것들에 붙인 등급 이름이 없으므로 **화면에서 쓰는 말**을 따로 둔다 —
    # 지어낸 게임 용어가 아니라 「그 칸이 비었다」는 뜻의 우리 말이다
    NO_TIER = "등급 없음"

    @staticmethod
    def _ess_split(ko):
        """「귀를 찢는 탐욕의 에센스」 → `("귀를 찢는", "탐욕의")`.

        ⚠ 등급 낱말이 **두 어절**인 것이 있다 (「귀를 찢는」·「악을 쓰는」) — 그래서
          앞에서 자르지 않고 **뒤에서** 자른다. 「황량함의 에센스」처럼 등급이 없는 것은
          앞이 빈 글자가 된다.
        """
        bits = (ko or "").split()
        if len(bits) < 2:
            return "", ko or ""
        return " ".join(bits[:-2]), bits[-2]

    def _mat_ess_filters(self, bar, method):
        """등급·갈래 콤보와 검색 칸. 돌려주는 것은 **다시 그리는 함수**가 쓸 변수들."""
        f = self._mat_filter = {"tier": tk.StringVar(value=self.MAT_ALL),
                                "kind": tk.StringVar(value=self.MAT_ALL),
                                "q": tk.StringVar(value="")}
        if method == "essence":
            rows = getattr(self, "sm_ess_all", [])
            # 등급은 **`lvl` 차례**로 준다 (속삭이는 1 … 귀를 찢는 7 · 등급 없음 8).
            # 이름 순으로 주면 게임이 세운 차례가 무너진다
            tiers, kinds = {}, set()
            for e in rows:
                t, k = self._ess_split(e["essence_ko"])
                tiers.setdefault(t or self.NO_TIER, e["lvl"] or 0)
                kinds.add(k)
            ttl = [self.MAT_ALL] + [t for t, _l in sorted(tiers.items(),
                                                          key=lambda x: x[1])]
            # 🔴 **치면 걸러지는 콤보**(`SearchCombo`)를 쓴다 (DC장 · 사용자 지적 —
            #    「직접 입력 + 드롭다운 선택으로」). 기본형·재료 칸에 쓰던 그것이다 (CA장).
            #    ⚠ 여기서는 `current()`(자료 첨자)를 안 쓰고 **글자 값**만 본다 —
            #      그래서 치는 도중의 어중간한 글자가 그대로 걸림돌이 될 수 있다.
            #      `_mat_keep` 이 **목록에 없는 값은 「모두」로 친다** (아래).
            ttk.Label(bar, text="등급", font=(FONT, 9)).pack(side="left")
            cb = SearchCombo(bar, textvariable=f["tier"], values=ttl, width=10,
                             font=(FONT, 9))
            cb.pack(side="left", padx=(4, 10))
            ttk.Label(bar, text="에센스", font=(FONT, 9)).pack(side="left")
            cb2 = SearchCombo(bar, textvariable=f["kind"],
                              values=[self.MAT_ALL] + sorted(kinds), width=10,
                              font=(FONT, 9))
            cb2.pack(side="left", padx=(4, 10))
            for c in (cb, cb2):
                # 고르는 것 · 치는 것 · 되돌아가는 것 셋 다에서 표를 다시 그린다
                c.bind("<<ComboboxSelected>>", lambda _e: self._mat_refill(method),
                       add="+")
                c.bind("<KeyRelease>", lambda _e: self._mat_refill(method), add="+")
                c.bind("<FocusOut>", lambda _e: self.after(1,
                                                           lambda: self._mat_refill(method)),
                       add="+")
            f["tier_cb"], f["kind_cb"] = cb, cb2
            f["tier_all"], f["kind_all"] = ttl, [self.MAT_ALL] + sorted(kinds)
            f["kind_full"] = list(f["kind_all"])      # 등급을 안 고를 때 쓰는 온 목록
        ttk.Label(bar, text="검색", font=(FONT, 9)).pack(side="left")
        e = ttk.Entry(bar, textvariable=f["q"], width=16, font=(FONT, 10))
        e.pack(side="left", padx=(4, 6))
        # 치는 대로 걸린다 (Enter 를 안 눌러도 된다 — 목록이 짧아 값이 안 비싸다)
        e.bind("<KeyRelease>", lambda _e: self._mat_refill(method))
        f["q_entry"] = e
        ttk.Button(bar, text="비우기", width=6,
                   command=lambda: self._mat_filter_clear(method)).pack(side="left")
        f["count"] = ttk.Label(bar, text="", font=(FONT, 9), foreground="#666")
        f["count"].pack(side="left", padx=(10, 0))
        return f

    def _mat_kind_sync(self):
        """🔴 **등급을 고르면 갈래 콤보도 그 등급 것만** 남는다 (DC장 · 사용자 지적).

        「등급 없음」을 골랐는데 갈래에 스물다섯이 다 있으면, 있지도 않은 짝을 고르고
        **빈 표**를 보게 된다 (경악·광기·발작·섬망·황량함 다섯뿐인 등급이다).

        ⚠ 등급이 **바뀌었을 때만** 갈아 끼운다 — 갈래 콤보를 치고 있는 중에 `values` 를
          갈아 끼우면 거르던 목록이 그 자리에서 통째로 되돌아간다 (`SearchCombo` 사정 · CA장).
        ⚠ 고른 갈래가 새 목록에 없으면 **「모두」로 되돌린다.** 안 그러면 표가 비고
          사람은 왜 빈지 알 수가 없다.
        """
        f = getattr(self, "_mat_filter", None)
        if not f or "kind_cb" not in f:
            return
        tier = f["tier"].get()
        if tier == f.get("_tier_shown"):
            return
        f["_tier_shown"] = tier
        if tier in f.get("tier_all", ()) and tier != self.MAT_ALL:
            kinds = sorted({self._ess_split(e["essence_ko"])[1]
                            for e in getattr(self, "sm_ess_all", [])
                            if (self._ess_split(e["essence_ko"])[0] or self.NO_TIER) == tier})
            vals = [self.MAT_ALL] + kinds
        else:
            vals = list(f.get("kind_full", f["kind_all"]))
        if vals == f.get("kind_all"):
            return
        f["kind_all"] = vals
        if f["kind_cb"].winfo_exists():
            f["kind_cb"].configure(values=vals)
        if f["kind"].get() not in vals:
            f["kind"].set(self.MAT_ALL)

    def _mat_filter_clear(self, method):
        f = getattr(self, "_mat_filter", None)
        if not f:
            return
        f["tier"].set(self.MAT_ALL)
        f["kind"].set(self.MAT_ALL)
        f["q"].set("")
        self._mat_kind_sync()
        self._mat_refill(method)

    def _mat_keep(self, method, i):
        """이 줄이 걸러 보기를 통과하나 (등급 · 갈래 · 검색 셋 다 AND)."""
        f = getattr(self, "_mat_filter", None)
        if not f:
            return True
        q = (f["q"].get() or "").strip().lower()
        if method == "essence":
            e = self.sm_ess_all[i]
            t, k = self._ess_split(e["essence_ko"])
            # ⚠ **목록에 없는 글은 「모두」로 친다.** 콤보가 편집되는 칸이라 치는 도중에
            #   「귀를」 같은 어중간한 값이 들어온다 — 그때 빈 표를 보여주면
            #   「걸러 보기가 고장 났다」로 보인다 (다 치면 그때 걸린다)
            tier, kind = f["tier"].get(), f["kind"].get()
            if tier in f.get("tier_all", ()) and tier != self.MAT_ALL \
                    and (t or self.NO_TIER) != tier:
                return False
            if kind in f.get("kind_all", ()) and kind != self.MAT_ALL and k != kind:
                return False
            hay = "%s %s %s" % (e["essence_ko"], e["text_ko"] or "", e["name_ko"] or "")
        else:
            r = self.sm_bench_all[i]
            hay = "%s %s %s" % (r["name_ko"] or "", r["text_ko"] or "", r["cost"] or "")
        return q in hay.lower() if q else True

    def _mat_refill(self, method):
        """표를 걸러 다시 그린다.

        🔴 **iid 는 늘 `sm_*_all` 의 첨자**다 (걸러진 목록의 자리가 아니다). 이것이
           `t_scombo` 가 지키는 그 급소와 같은 자리다 — 걸러 놓고 자리를 다시 매기면
           **엉뚱한 에센스로 굴리고도 화면은 멀쩡해 보인다.**
        ⚠ 고른 줄이 걸러져 사라져도 **고른 값은 안 바꾼다** (검색을 지우면 그대로 돌아온다).
        """
        tv = getattr(self, "_mat_tv", {}).get(method)
        if tv is None or not tv.winfo_exists():
            return
        if method == "essence":
            self._mat_kind_sync()       # 등급이 바뀌었으면 갈래 목록도 따라 좁힌다
        tv.delete(*tv.get_children())
        rows = [(i, v) for i, v in self._mat_rows(method) if self._mat_keep(method, i)]
        for i, vals in rows:
            tv.insert("", "end", iid=str(i), values=vals)
        cur = self.sm_ess_i if method == "essence" else self.sm_bench_i
        if rows:
            pick = str(cur) if any(i == cur for i, _v in rows) else str(rows[0][0])
            tv.selection_set(pick)
            tv.see(pick)
            self._mat_pick(method, tv)
        f = getattr(self, "_mat_filter", None)
        if f and f.get("count") is not None and f["count"].winfo_exists():
            n_all = len(self.sm_ess_all if method == "essence" else self.sm_bench_all)
            f["count"].config(text="%d / %d" % (len(rows), n_all))

    def _mat_list_body(self, body, say, method):
        bar = ttk.Frame(body)
        bar.pack(side="top", fill="x", pady=(0, 6))
        self._mat_ess_filters(bar, method)
        tv = self._make_tree(body, [(k, l, w, a, None)
                                    for k, l, w, a in self.MAT_COLS[method]], "mat")
        tv.configure(height=14)
        tv.bind("<<TreeviewSelect>>",
                lambda _e, m=method, t=tv: self._mat_pick(m, t))
        tv.bind("<Double-1>", lambda _e, m=method: self._sim_mat_go(m))
        self._mat_tv = getattr(self, "_mat_tv", {})
        self._mat_tv[method] = tv
        say.config(foreground="#444")
        self._mat_refill(method)

    def _mat_pick(self, method, tv):
        """표에서 고른 줄을 **자료 첨자로** 기억한다 (창을 닫아도 남는다)."""
        sel = tv.selection()
        if not sel:
            return
        i = int(sel[0])
        if method == "essence":
            self.sm_ess_i = i
            r = self.sm_ess_all[i]
            txt = "%s → %s" % (r["essence_ko"], (r["text_ko"] or "").replace("\n", " · "))
        elif method == "bench":
            self.sm_bench_i = i
            r = self.sm_bench_all[i]
            txt = "%s → %s   (값 %s %s)" % ((r["name_ko"] or "").lstrip("- "),
                                            (r["text_ko"] or "").replace("\n", " · "),
                                            r["cost_key"] or "", r["cost"] or "")
        else:
            self.sm_cat_i = i
            r = self.sm_cat_all[i]
            txt = "%s — %s" % (r["ko"] or r["en"],
                              (r["desc_ko"] or "").replace("\n", " "))
        lab = getattr(self, "_mat_say_lab", {}).get(method)
        if lab is not None:
            lab.config(text="고른 것 — " + txt, foreground="#444")

    # 🔴 **`CRAFT_TAGS` 에 없는 태그의 한글 이름** (DA장). 지어낸 말이 아니라 그 기폭제의
    #    **클라이언트 설명 글에서 그대로 따온 낱말**이다 —
    #      resource  「… 부여된 **생명력 및 마나** 속성을 향상합니다」
    #      좌측·우측  `kind='special'` 이라 태그가 아예 없다. 설명 글이 「**접두어**
    #                속성」·「**접미어** 속성」이라 그것을 적는다 (BP장의 좌=접두·우=접미)
    #    ⚠ 제작 탭의 태그 칩(`CRAFT_TAGS` 스물셋)은 **안 건드린다** — 저쪽과 맞춰 둔
    #      목록이고 검사가 개수를 못 박고 있다 (CN장)
    CAT_TAG_KO = {"resource": "생명력·마나",
                  "Sinistral Catalyst": "접두어", "Dextral Catalyst": "접미어",
                  "Tainted Catalyst": "무작위"}

    # ── 기폭제 창 (지적 ⑥ — 무슨 효과인지 보여 준다) ──────────────────
    def _mat_catalyst_body(self, body, say):
        """기폭제 열둘 + **클라이언트 설명 글** + 지금 퀄리티.

        🔴 설명은 지어낸 것이 아니라 클라이언트 `CurrencyItems.Description` 한국어판이다
           (`catalyst.desc_ko` · `poe1_data/build_matdesc.py`). 「어느 갈래를 키우나」는
           `catalyst.tags` 인데, 그 태그의 한글 이름은 제작 탭의 `CRAFT_TAGS` 것을 쓴다.
        """
        cols = [("a", "기폭제", 140, "w"), ("b", "키우는 갈래", 130, "w"),
                ("c", "무슨 일을 하나", 560, "w")]
        tv = self._make_tree(body, [(k, l, w, a, None) for k, l, w, a in cols], "mat")
        tv.configure(height=12)
        ko = dict(CRAFT_TAGS, **self.CAT_TAG_KO)
        for i, c in enumerate(getattr(self, "sm_cat_all", [])):
            tags = [t for t in (c["tags"] or "").split(",") if t]
            # ⚠ 설명은 **두 문장**이다. 뒷문장(「기존 퀄리티 유형을 대체합니다」)은
            #   열둘이 다 같아서 열에 넣으면 앞이 잘린다 → 위 안내에 한 번만 적는다
            head = (c["desc_ko"] or "").split("\n")[0]
            tv.insert("", "end", iid=str(i),
                      values=[c["ko"] or c["en"],
                              "·".join(ko.get(t, t) for t in tags)
                              or self.CAT_TAG_KO.get(c["en"], ""),
                              head])
        rows = getattr(self, "sm_cat_all", [])
        if rows:
            i = self.sm_cat_i if 0 <= self.sm_cat_i < len(rows) else 0
            tv.selection_set(str(i))
            tv.see(str(i))
        tv.bind("<<TreeviewSelect>>", lambda _e, t=tv: self._mat_pick("catalyst", t))
        tv.bind("<Double-1>", lambda _e: self._sim_mat_go("catalyst"))
        self._mat_tv = getattr(self, "_mat_tv", {})
        self._mat_tv["catalyst"] = tv

        # 🔴 **퀄리티는 여기로 옮겼다** (지적 ③). 재료 줄에 있던 칸은 없앴지만 값 자체는
        #    쓸모가 있다 — 기폭제가 바꾸는 것이 바로 이 값이라 같은 창에 둔다.
        #    ⚠ 여기서 고치면 **아이템을 새로 만든다** (시작 퀄리티라서 그렇다)
        q = ttk.Frame(body, padding=(0, 8, 0, 0))
        q.pack(side="top", fill="x")
        it = getattr(self, "sim_item", None)
        ttk.Label(q, text="지금 퀄리티", font=(FONT, 9)).pack(side="left")
        self._mat_qual_now = ttk.Label(q, font=(FONT, 10, "bold"),
                                       text="%d%%" % (getattr(it, "quality", 0) or 0))
        self._mat_qual_now.pack(side="left", padx=(6, 16))
        ttk.Label(q, text="시작 퀄리티로 다시 만들기", font=(FONT, 9)).pack(side="left")
        e = ttk.Entry(q, textvariable=self.sm_qual, width=4, font=(FONT, 10))
        e.pack(side="left", padx=(6, 3))
        ttk.Button(q, text="새로", width=5,
                   command=lambda: (self.sim_new(), self._mat_qual_sync())).pack(side="left")
        ttk.Label(q, text="(0~30 · 기폭제는 20까지 올립니다)", font=(FONT, 9),
                  foreground="#666").pack(side="left", padx=(8, 0))
        self._mat_pick("catalyst", tv)

    def _mat_qual_sync(self):
        lab = getattr(self, "_mat_qual_now", None)
        if lab is not None and lab.winfo_exists():
            lab.config(text="%d%%" % (getattr(self.sim_item, "quality", 0) or 0))

    # ── 공명기 창 (지적 ② — 사용자가 낸 설계 그대로) ────────────────────
    def _mat_fossil_body(self, body, say):
        """**공명기를 고르고 → 화석을 담고 → [적용]**.

        🔴 공명기 넷은 클라이언트 것이다 (`resonator` · `build_matdesc.py`) —
           초기형(1) · 강화형(2) · 강력(3) · 최종형(4) **혼돈 공명기**.
           연금술 공명기는 3.20 부터 **무자비 전용**이라 목록에 없다.
        ⚠ 소켓 수를 줄이면 **넘치는 화석은 뒤에서부터 뺀다** — 안 그러면 「소켓 하나짜리에
          화석 넷이 담긴」 상태가 남는다.
        """
        top = ttk.Frame(body)
        top.pack(side="top", fill="x")
        ttk.Label(top, text="공명기", font=(FONT, 9, "bold")).pack(side="left",
                                                                 padx=(0, 8))
        self.sm_reso_v = tk.StringVar(
            value=(self.sm_reso or {}).get("meta", ""))
        for r in getattr(self, "sm_reso_all", []):
            ttk.Radiobutton(top, text="%s (소켓 %d)" % (r["ko"] or r["en"], r["sockets"]),
                            value=r["meta"], variable=self.sm_reso_v,
                            command=lambda rr=r: self._mat_reso_pick(rr)).pack(side="left",
                                                                              padx=(0, 10))
        # 클라이언트 설명 + **우리가 저쪽과 갈린 자리**를 밝혀 적는다 (DA장)
        ttk.Label(body, font=(FONT, 9), foreground="#666", justify="left",
                  text=("인게임 설명 — 「%s」 · 「%s」"
                        % ((getattr(self, "sm_reso_all", [{}])[0] or {}).get("desc_ko", ""),
                           (getattr(self, "sm_reso_all", [{}])[0] or {}).get("dir_ko", ""))
                        )).pack(side="top", anchor="w", pady=(6, 0))

        mid = ttk.Frame(body, padding=(0, 8, 0, 0))
        mid.pack(side="top", fill="both", expand=True)
        cols = [("a", "화석", 140, "w"), ("b", "더 잘 나오게 하는 것", 400, "w"),
                ("c", "막는 것", 400, "w")]
        tv = self._make_tree(mid, [(k, l, w, a, None) for k, l, w, a in cols], "mat")
        tv.configure(height=11)
        for i, f in enumerate(getattr(self, "sm_fossil_all", [])):
            tv.insert("", "end", iid=str(i),
                      values=[f["ko"] or f["en"],
                              (f["desc_ko"] or "").replace("\n", " · "),
                              (f["block_ko"] or "").replace("\n", " · ")])
        if getattr(self, "sm_fossil_all", None):
            tv.selection_set("0")
        tv.bind("<Double-1>", lambda _e: self._mat_fossil_add())
        self._mat_tv = getattr(self, "_mat_tv", {})
        self._mat_tv["fossil"] = tv

        bar = ttk.Frame(body, padding=(0, 8, 0, 0))
        bar.pack(side="top", fill="x")
        ttk.Button(bar, text="담기", width=6,
                   command=self._mat_fossil_add).pack(side="left")
        ttk.Button(bar, text="빼기", width=6,
                   command=self._mat_fossil_drop).pack(side="left", padx=4)
        ttk.Button(bar, text="비우기", width=7,
                   command=lambda: (self.sim_fossil_clear(),
                                    self._mat_fossil_show())).pack(side="left")
        ttk.Label(bar, text="담은 화석", font=(FONT, 9)).pack(side="left", padx=(14, 6))
        self.sm_reso_list = tk.Listbox(bar, height=1, width=52, font=(FONT, 9),
                                       exportselection=False)
        self.sm_reso_list.pack(side="left")
        self._mat_fossil_show()

    def _mat_reso_pick(self, r):
        """공명기를 바꿨다 — 소켓이 줄면 넘치는 화석을 뒤에서부터 뺀다.

        ⚠ 라디오 값도 같이 맞춘다. 사람이 누르면 Tk 가 알아서 맞추지만, **밖에서
          이 함수만 부르면** 고른 표시가 안 따라와 화면이 거짓말을 한다 (찍어 보고 봤다).
        """
        self.sm_reso = r
        v = getattr(self, "sm_reso_v", None)
        if v is not None:
            v.set(r["meta"])
        n = int(r["sockets"])
        if len(self.sm_fossils) > n:
            self.sm_fossils = self.sm_fossils[:n]
            self._sim_pool_rebuild()
        self._mat_fossil_show()

    def _mat_fossil_add(self):
        tv = getattr(self, "_mat_tv", {}).get("fossil")
        sel = tv.selection() if tv is not None else ()
        if not sel:
            return
        ok, why = self.sim_fossil_add(int(sel[0]))
        lab = getattr(self, "_mat_say_lab", {}).get("fossil")
        if lab is not None:
            lab.config(text=why, foreground="#C00000" if why else "#444")
        self._mat_fossil_show()

    def _mat_fossil_drop(self):
        """담은 목록에서 고른 것을 뺀다 (안 골랐으면 **마지막 것**)."""
        if not self.sm_fossils:
            return
        sel = self.sm_reso_list.curselection()
        self.sim_fossil_drop(sel[0] if sel else len(self.sm_fossils) - 1)
        self._mat_fossil_show()

    def _mat_fossil_show(self):
        """담은 화석 목록과 **그것이 하는 일**을 창에 다시 그린다."""
        lb = getattr(self, "sm_reso_list", None)
        if lb is None or not lb.winfo_exists():
            return
        lb.delete(0, "end")
        n = self.sim_sockets()
        for k in range(n):
            if k < len(self.sm_fossils):
                f = self.sm_fossils[k]
                lb.insert("end", "%d. %s" % (k + 1, f["ko"] or f["en"]))
            else:
                lb.insert("end", "%d. (빈 소켓)" % (k + 1))
        lb.configure(height=n)
        lab = getattr(self, "_mat_say_lab", {}).get("fossil")
        if lab is not None and not lab.cget("text").startswith("이미") \
                and "소켓은" not in lab.cget("text"):
            lab.config(text=(getattr(self, "_sm_fossil_txt", "") or "").strip(),
                       foreground="#444")

    # ── [적용] — 창에서 실제로 굴린다 ───────────────────────────────────
    def _sim_mat_go(self, method):
        """창의 [적용]. 못 쓰는 자리면 **창 안 알림줄**에 적는다 (저쪽도 그렇다 · CS장).

        ⚠ 굴리고 나서 창을 **안 닫는다** — 화석 여럿을 갈아 가며 여러 번 굴려 보는 것이
          이 화면을 쓰는 까닭이다. 대신 결과는 뒤의 표에 바로 그려진다.
        """
        import poe_craft as C
        it = getattr(self, "sim_item", None)
        say = getattr(self, "_mat_say_lab", {}).get(method)
        if it is None:
            return
        ok, why = C.can(method, it)
        # 🔴 **소켓을 다 채워야 쓴다** (인게임 규칙 · poewiki "All sockets must be filled
        #    with fossils before this item can be used"). 그래서 공명기를 고르는 일이
        #    뜻을 갖는다 — 화석 둘을 쓰려면 **강화형**을 골라야 한다
        if ok and method == "fossil" and len(self.sm_fossils) != self.sim_sockets():
            if say is not None:
                r = getattr(self, "sm_reso", None)
                say.config(text="%s 소켓을 다 채워야 씁니다 (%d / %d)"
                                % ((r["ko"] or r["en"]) if r else "공명기",
                                   len(self.sm_fossils), self.sim_sockets()),
                           foreground="#C00000")
            return
        if ok and method == "catalyst" and not self._cat_slot(it):
            ok, why = False, "catalyst_needs_jewellery"
        if not ok:
            if say is not None:
                say.config(text="쓸 수 없습니다 — %s" % self.sim_why(why),
                           foreground="#C00000")
            return
        before = self.sim_n
        self.sim_do(method, force=True)
        if say is not None:
            say.config(text=self.msg.cget("text"),
                       foreground="#444" if self.sim_n > before else "#C00000")
        self._mat_qual_sync()
        self._mat_fossil_show()

    # ── 각성자의 오브 (CO장) ───────────────────────────────────────────
    def sim_woke(self):
        """🔴 **각성자의 오브** — 제물을 골라 영향력을 옮긴다.

        규칙은 클라이언트 문구 그대로다 (`WOKE_DESC`) — 옮기는 것은 **영향력**이고
        모드는 **새로 굴린다**. 「파괴한 쪽의 영향력 모드가 남는다」는 그 문구에 없다.

        ⚠ 굴릴 풀은 **영향력 둘짜리**여야 한다. `Pool` 은 한 번 만들어 두고 쓰는
          물건이라 `apply` 가 스스로 못 만든다 — 여기서 만들어 `opt["pool"]` 로 넘긴다.
          안 넘기면 **새 영향력 모드가 한 줄도 안 굴러간다** (조용히 틀리는 자리다 · CO장).
        """
        import poe_craft as C
        it = self.sim_item
        if it is None:
            return
        ok, why = C.can("woke", it)
        if not ok:
            self.note("각성자의 오브 — %s" % self.sim_why(why), warn=True)
            return
        b = self._sim_base() or {}
        cls_ko = b.get("cls_ko") or ""
        bases = self._two_bases(cls_ko)
        if not bases:
            self.note("각성자의 오브 — 같은 부위의 기본형이 없습니다", warn=True)
            return
        have = set(it.influences)
        left = [(t, ko) for t, ko in INFLUENCES if t not in have]

        win, body, say = self._two_win("각성자의 오브", self.WOKE_DESC, w=640)
        self._wk_win, self._wk_say = win, say

        # ── 지금 아이템 (남는 쪽) ──
        cur = ttk.LabelFrame(body, text=" 영향력을 받을 아이템 (지금 굴리고 있는 것) ",
                             padding=(10, 6))
        cur.pack(side="top", fill="x")
        ttk.Label(cur, font=(FONT, 10, "bold"),
                  text=self._clip("%s  [%s]  %s" % (
                      b.get("ko") or b.get("en") or "", cls_ko,
                      "·".join(dict(INFLUENCES).get(x, x) for x in it.influences)),
                      600, self._f10b)).pack(anchor="w")

        # ── 제물 (파괴되는 쪽) ──
        sac = ttk.LabelFrame(body, text=" 파괴할 아이템 (제물) ", padding=(10, 8))
        sac.pack(side="top", fill="x", pady=(8, 0))
        r1 = ttk.Frame(sac)
        r1.pack(side="top", fill="x")
        ttk.Label(r1, text="기본형", font=(FONT, 9), width=7).pack(side="left")
        self.wk_base = tk.StringVar()
        cb = SearchCombo(r1, textvariable=self.wk_base, width=24, font=(FONT, 9),
                         values=[self._base_txt(x) for x in bases])
        cb.pack(side="left")
        self._wide_list(cb, 420)
        cb.current(len(bases) - 1)
        self.wk_base_cb, self.wk_bases = cb, bases
        ttk.Label(r1, text="아이템 레벨", font=(FONT, 9)).pack(side="left", padx=(12, 3))
        self.wk_ilvl = tk.StringVar(value=str(self._sim_ilvl()))
        ttk.Entry(r1, textvariable=self.wk_ilvl, width=5, font=(FONT, 10)).pack(side="left")

        r2 = ttk.Frame(sac)
        r2.pack(side="top", fill="x", pady=(6, 0))
        ttk.Label(r2, text="영향력", font=(FONT, 9), width=7).pack(side="left")
        self.wk_inf = tk.StringVar(value=left[0][1] if left else "")
        icb = ttk.Combobox(r2, textvariable=self.wk_inf, state="readonly", width=8,
                           font=(FONT, 9), values=[ko for _t, ko in left])
        icb.pack(side="left")
        self.wk_inf_left = left
        # 🔴 **같은 영향력은 아예 목록에 없다.** 저쪽은 고르게 두고 나중에
        #    "Items have the same influence" 로 물리는데, 못 고르게 두는 편이 낫다 —
        #    막는 자리는 `apply` 에도 그대로 있다 (여기서 지우지 않는다)
        ttk.Label(r2, text="이미 걸린 영향력은 목록에서 뺐습니다 (같은 영향력끼리는 못 씁니다)",
                  font=(FONT, 9), foreground="#666").pack(side="left", padx=(10, 0))

        self._two_buttons(win, "각성", self._sim_woke_go)
        self._two_show(win)

    def _sim_woke_go(self):
        """[각성] — 제물을 만들고, **영향력 둘짜리 풀**을 새로 지어 `apply` 에 넘긴다."""
        import poe_craft as C
        import poe_db as PDB
        import random
        it = self.sim_item
        i = self.wk_base_cb.current()
        if not (0 <= i < len(self.wk_bases)):
            self._wk_say.config(text="제물로 쓸 기본형을 고르십시오")
            return
        inf = next((t for t, ko in self.wk_inf_left if ko == self.wk_inf.get()), None)
        if inf is None:
            self._wk_say.config(text="제물의 영향력을 고르십시오")
            return
        try:
            ilvl = max(1, min(100, int(self.wk_ilvl.get())))
        except ValueError:
            ilvl = 100
        try:
            con = PDB.connect()
            other = C.make_item(con, self.wk_bases[i]["en"], self.sim_rules,
                                ilvl=ilvl, rarity=C.RARE)
            if other is None:
                con.close()
                self._wk_say.config(text="제물을 만들지 못했습니다")
                return
            other.influences = [inf]
            want = list(it.influences) + [inf]
            # 🔴 **제물도 굴려 둔다** (DW장) — 예전에는 맨 아이템이라 **옮길 모드가
            #    아예 없었다.** 위키는 「양쪽에서 하나씩 반드시 합쳐진다」이므로
            #    제물에 영향력 모드가 하나는 있어야 한다.
            #    인게임에서도 **원하는 모드가 붙은 제물을 골라** 쓰는 것이라, 여기서
            #    하나를 보장하는 편이 실제 쓰임에 가깝다 (안 붙으면 오브를 안 쓴다).
            #    ⚠ **영향력 모드를 먼저 박고 나머지를 채운다.** 거꾸로 하면 여섯 자리가
            #      다 차 버려서 넣을 자리가 없다 (그렇게 만들었다가 넷 중 셋이 빈손이었다)
            po = C.Pool(con, other, influence=[inf])
            rnd = random.Random()
            C.add_mod(po, other, rnd, only=po.influence_ids(inf))
            C.fill_n(po, other, rnd, C.n_affixes(other, rnd))
            # 🔴 **영향력 둘을 얹은 풀** — 이것을 안 넘기면 새 영향력 모드가 안 굴러간다
            pool2 = C.Pool(con, it, influence=want)
            con.close()
        except Exception as e:
            self._wk_say.config(text="읽지 못했습니다: %s" % type(e).__name__)
            return
        ok, why = C.apply("woke", it, self.sim_pool, random.Random(),
                          {"other": other, "pool": pool2})
        if not ok:
            self._wk_say.config(text=self.sim_why(why))
            return
        # 아이템의 풀이 바뀌었다 — 시뮬레이터 쪽도 같이 갈아 끼운다 (안 그러면 다음
        # 엑잘티드 오브가 옛 풀에서 뽑는다)
        self.sim_pool = pool2
        self.sim_pool_key = (self._sim_base()["en"], self._sim_ilvl(), tuple(it.influences))
        ko = dict(INFLUENCES)
        self.sm_inf.set(ko.get(it.influences[0], INF_NONE))
        self.sm_inf2.set(ko.get(it.influences[1], INF_NONE) if len(it.influences) > 1
                         else INF_NONE)
        self.sm_inf2_cb.config(state="readonly")
        self.sim_n += 1
        self._wk_win.destroy()
        self.note("각성자의 오브 — %s 를 파괴하고 영향력을 옮겼습니다 (%s)"
                  % (self.wk_bases[i]["ko"] or self.wk_bases[i]["en"],
                     "·".join(ko.get(x, x) for x in it.influences)))
        self.sim_refresh()

    # ── 재조합기 (CP·CQ장) ─────────────────────────────────────────────
    # 🔴 **저쪽에는 없는 화면이다.** craftofexile 에도 `poec_simRecombinate` 가 남아
    #    있기는 한데 **센티멜 리그 판**이다 (지난 리그) — 결과 개수표가 다르고
    #    (`simRecombDistrib` 은 0~8 · 우리 poewiki Table 1 은 0~6), 되는 부위가
    #    방어구 다섯뿐이며(`simRecombBases`), 무게를 안 보고 **고르게** 뽑는다.
    #    화면에서도 빠져 있다 (`acode=recombinate` 를 아무 데서도 안 그린다).
    #    → 그래서 **인게임 화면이 근거다.** 문구도 사용자가 찍어 준 화면에서 옮겼다.
    #
    # 인게임 「재조합」 창 — 왼쪽 아이템 · 오른쪽 아이템 · 결과.
    # ⚠ 우리는 아이템을 **글 표**로 보여준다. 셋을 가로로 늘어놓으면 효과 열이 150px 이
    #   되어 못 읽는다 — **둘을 나란히 두고 결과는 아래**로 내렸다. 재고 정한 것이다.
    # ⚠ 효과 열은 **재 보고 넓혔다** — 250 에서는 「장착된 젬에 10레벨 아이템 희귀도
    #   보조 …」가 소리 없이 잘렸다 (Treeview 는 「…」도 안 붙인다). 300 이면 창이
    #   832 → 932 로 늘 뿐 1,024 안이다
    # ⚠ 구분 열은 **「접두 전용」이 들어가야** 한다 (CU장) — 44 로는 잘린다. 재서 78 로 뒀다
    RECOMB_COLS = [("gen_ko", "구분", 78, "center"),
                   ("tier_s", "티어", 56, "center"),
                   ("text_1", "효과", 300, "w")]
    RECOMB_OUT_COLS = [("gen_ko", "구분", 44, "center"),
                       ("tier_s", "티어", 56, "center"),
                       ("name_ko", "이름", 100, "w"),
                       ("text_1", "효과", 470, "w")]
    # 🔴 **비용 수식은 어디에도 없다.** poewiki 도 「골드와 마법 가루를 쓰며, 그 양은
    #    아이템 레벨과 붙은 모드에 따라 다르다」까지만 적어 놓았다. 그래서 **세지 않고**
    #    사용자가 찍어 준 인게임 값을 보기로 적는다 — 지어낸 값을 찍는 것보다 낫다.
    RECOMB_COST = ("비용은 골드와 마법 가루입니다 — 수식이 아직 어디에도 없어 세지"
                   " 않습니다 (poewiki: 「아이템 레벨과 붙은 모드에 따라 다르다」)."
                   "   인게임 보기: 다섯을 골랐을 때 골드 506 · 마법 가루 7,330")
    RECOMB_WEIGHT = ("무게가 클수록 잘 뽑힙니다 — ⚠ 정확한 식은 poewiki 도 모른다고"
                     " 적어 두었습니다 (지어낸 값이 아니라 「저쪽도 모르는 자리」입니다).")
    # 🔴 **전용(exclusive) 모드** (CU장) — 결과에 하나만 남는다. 갈래 이름은 우리 말로 옮긴다
    RECOMB_EXCL_KO = {"veiled": "장막", "delve": "탐광", "bench": "작업대",
                      "essence": "에센스", "aspect": "위상", "breach": "브리치",
                      "elevated": "고양됨"}
    # ⚠ 위키가 스스로 「전부는 아니다」라고 적어 두었다. **아는 것만** 가린다고 화면에 밝힌다
    RECOMB_EXCL_NOTE = ("전용 속성은 결과에 하나만 남습니다 (그래서 정해진 개수를 못"
                        " 채우기도 합니다). 가릴 수 있는 것은 장막·탐광·작업대·에센스"
                        " 전용·야수 위상·브리치·고양된 영향력 일곱 — poewiki 도 「전부는"
                        " 아니다」라고 적어 두었습니다 (기습은 못 가립니다 — 제작이 아니라"
                        " 드랍이라 붙일 길이 없습니다).")
    RECOMB_RUNS = 3000                  # 성공 확률을 몇 번 굴려 세나

    def _recomb_tree(self, parent, cols, height=6):
        """재조합 창의 표 하나. **`_make_tree` 를 안 쓴다** — 저쪽 표는 정렬·편집이
        붙어 있어(`sort_by`·`begin_edit`) 줄을 눌러 고르는 이 화면과 다툰다."""
        wrap = ttk.Frame(parent)
        wrap.pack(side="top", fill="both", expand=True)
        tv = ttk.Treeview(wrap, columns=[c[0] for c in cols], show="headings",
                          selectmode="none", height=height)
        for key, label, wd, anc in cols:
            tv.heading(key, text=label)
            tv.column(key, width=wd, anchor=anc, stretch=False)
        # 고른 줄은 **밝게** (인게임과 같다) · 못 고르는 줄은 흐리게
        tv.tag_configure("pick", background="#FFF3C4", foreground="#3A2E00")
        tv.tag_configure("lock", background="#F0F0F0", foreground="#999999")
        tv.tag_configure("suffix", background="#F6F6FA")
        vsb = ttk.Scrollbar(wrap, orient="vertical", command=tv.yview)
        tv.configure(yscrollcommand=vsb.set)
        tv.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")
        return tv

    def sim_recomb(self):
        """🔴 **재조합** — 아이템 둘을 합쳐 새 아이템 하나 (인게임 「재조합」 창).

        규칙 출처가 셋이다 (`poe_craft.recombine` 머리말에 적어 뒀다) —
        클라이언트(되는 등급 26개) · poewiki(개수표·뽑는 차례) · 인게임 화면(나머지).
        """
        import poe_craft as C
        it = self.sim_item
        if it is None:
            return
        ok, why = C.can_recomb(it)
        if not ok:
            self.note("재조합 — %s" % self.sim_why(why), warn=True)
            return
        b = self._sim_base() or {}
        cls_ko = b.get("cls_ko") or ""
        bases = self._two_bases(cls_ko)
        if not bases:
            self.note("재조합 — 같은 부위의 기본형이 없습니다", warn=True)
            return

        win, body, say = self._two_win(
            "재조합",
            "기지의 재조합기입니다. 같은 종류의 아이템 둘을 합쳐 새 아이템 하나를"
            " 만듭니다 — 넣은 둘은 다 사라집니다. " + self.RECOMB_WEIGHT, w=890)
        # 🔴 왼쪽도 **여기서 들고 있는다** (`sim_item` 을 그때그때 보지 않는다) —
        #    재조합이 끝나면 `sim_item` 은 **결과**가 되는데, 그러면 왼쪽 칸이 결과를
        #    보여주게 된다. 인게임에서는 넣은 둘이 **사라져 빈 칸**이 된다
        self._rc = {"win": win, "say": say, "a": it, "b": None, "pick": set(),
                    "done": False, "cls_ko": cls_ko}

        # ── 예측 불가능한 재조합 (인게임 체크 하나) ──
        top = ttk.Frame(body)
        top.pack(side="top", fill="x")
        self.rc_blind = tk.BooleanVar(value=False)
        ttk.Checkbutton(top, text="예측 불가능한 재조합 사용", variable=self.rc_blind,
                        command=self._recomb_mode).pack(anchor="w")
        ttk.Label(top, text=self.RECOMB_DESC, font=(FONT, 9), foreground="#555",
                  wraplength=840, justify="left").pack(anchor="w", padx=(20, 0))

        # ── 왼쪽 · 오른쪽 ──
        pair = ttk.Frame(body)
        pair.pack(side="top", fill="both", expand=True, pady=(8, 0))

        lf = ttk.LabelFrame(pair, text=" 왼쪽 — 지금 굴리고 있는 아이템 ",
                            padding=(8, 6))
        lf.pack(side="left", fill="both", expand=True)
        self.rc_ltitle = tk.Label(lf, text="", font=(FONT, 10, "bold"), anchor="w")
        self.rc_ltitle.pack(anchor="w")
        self.rc_ltv = self._recomb_tree(lf, self.RECOMB_COLS)
        self.rc_ltv.bind("<Button-1>", lambda e: self._recomb_click(e, "a"))

        rf = ttk.LabelFrame(pair, text=" 오른쪽 — 여기서 하나 굴립니다 ", padding=(8, 6))
        rf.pack(side="left", fill="both", expand=True, padx=(10, 0))
        r1 = ttk.Frame(rf)
        r1.pack(side="top", fill="x")
        self.rc_base = tk.StringVar()
        cb = SearchCombo(r1, textvariable=self.rc_base, width=17, font=(FONT, 9),
                         values=[self._base_txt(x) for x in bases])
        cb.pack(side="left")
        self._wide_list(cb, 420)
        cb.current(len(bases) - 1)
        self.rc_base_cb, self.rc_bases = cb, bases
        self.rc_ilvl = tk.StringVar(value=str(self._sim_ilvl()))
        ttk.Entry(r1, textvariable=self.rc_ilvl, width=4,
                  font=(FONT, 10)).pack(side="left", padx=(4, 0))
        self.rc_inf = tk.StringVar(value=INF_NONE)
        ttk.Combobox(r1, textvariable=self.rc_inf, state="readonly", width=6,
                     font=(FONT, 9),
                     values=[INF_NONE] + [ko for _t, ko in INFLUENCES]).pack(
                         side="left", padx=(4, 0))
        self.rc_roll_btn = tk.Button(r1, text="굴리기", font=(FONT, 9), bd=1,
                                     relief="raised", padx=8, bg="#FCFCFC",
                                     activebackground="#E8F0FB",
                                     command=self._recomb_roll)
        self.rc_roll_btn.pack(side="left", padx=(6, 0))
        self.rc_rtitle = tk.Label(rf, text="", font=(FONT, 10, "bold"), anchor="w")
        self.rc_rtitle.pack(anchor="w", pady=(4, 0))
        self.rc_rtv = self._recomb_tree(rf, self.RECOMB_COLS)
        self.rc_rtv.bind("<Button-1>", lambda e: self._recomb_click(e, "b"))

        # ── 고른 것 · 성공 확률 · 비용 ──
        info = ttk.Frame(body)
        info.pack(side="top", fill="x", pady=(8, 0))
        self.rc_pick_lab = ttk.Label(info, text="", font=(FONT, 9), foreground="#444")
        self.rc_pick_lab.pack(side="left")
        self.rc_prob = ttk.Label(info, text="", font=(FONT, 10, "bold"),
                                 foreground="#1F5C8B")
        self.rc_prob.pack(side="left", padx=(16, 0))
        ttk.Label(body, text=self.RECOMB_COST, font=(FONT, 9), foreground="#666",
                  wraplength=840, justify="left").pack(anchor="w", pady=(2, 0))
        # 🔴 **전용 속성 안내** (CU장) — 넣은 둘에 전용이 있을 때만 적는다.
        #    늘 띄워 두면 자리만 먹고, 없을 때 적으면 거짓말이 된다
        self.rc_excl = ttk.Label(body, text="", font=(FONT, 9), foreground="#6B4A9E",
                                 wraplength=840, justify="left")
        self.rc_excl.pack(anchor="w", pady=(2, 0))

        # ── 결과 ──
        # ⚠ 인게임은 가운데 칸이다. 우리는 글 표라 가로로 셋을 못 놓는다 (위 머리말)
        of = ttk.LabelFrame(body, text=" 결과 ", padding=(8, 6))
        of.pack(side="top", fill="both", expand=True, pady=(8, 0))
        self.rc_otitle = tk.Label(of, text="아직 재조합하지 않았습니다",
                                  font=(FONT, 10, "bold"), anchor="w", fg="#666666")
        self.rc_otitle.pack(anchor="w")
        # 🔴 **처음에는 한 줄만** 잡는다. 빈 표를 여섯 줄로 열어 뒀더니 창이 836px 이
        #    되어 세로 768 짜리 화면에 안 들어갔다 (AP장 · 재 보고 고쳤다).
        #    재조합한 뒤에 결과 줄 수만큼 늘린다 (`_recomb_out`)
        self.rc_otv = self._recomb_tree(of, self.RECOMB_OUT_COLS, height=1)

        self.rc_go = self._two_buttons(win, "재조합하기", self._recomb_go)
        self._recomb_roll()                     # 오른쪽을 하나 굴려 놓고 연다
        self._recomb_fill()
        self._two_show(win, dx=40, dy=40)

    def _recomb_mode(self):
        """「예측 불가능」을 켜고 끄면 **고른 것이 뜻을 잃는다** (아무거나 받는다)."""
        if self.rc_blind.get():
            self._rc["pick"] = set()
        self._recomb_fill()

    def _recomb_roll(self):
        """오른쪽 아이템을 **새로 굴린다** (연금술의 오브와 같다 — 일반 → 레어)."""
        import poe_craft as C
        import poe_db as PDB
        import random
        if self._rc.get("done"):
            return
        i = self.rc_base_cb.current()
        if not (0 <= i < len(self.rc_bases)):
            return
        try:
            ilvl = max(1, min(100, int(self.rc_ilvl.get())))
        except ValueError:
            ilvl = 100
        inf = next((t for t, ko in INFLUENCES if ko == self.rc_inf.get()), None)
        try:
            con = PDB.connect()
            item = C.make_item(con, self.rc_bases[i]["en"], self.sim_rules,
                               ilvl=ilvl, rarity=C.NORMAL)
            if item is None:
                con.close()
                self._rc["say"].config(text="오른쪽 아이템을 만들지 못했습니다")
                return
            if inf:
                item.influences = [inf]
            pool = C.Pool(con, item, influence=[inf] if inf else None)
            con.close()
        except Exception as e:
            self._rc["say"].config(text="읽지 못했습니다: %s" % type(e).__name__)
            return
        C.apply("alchemy", item, pool, random.Random())
        self._rc["b"] = item
        # 오른쪽이 바뀌면 **거기서 고른 것은 사라진다** (그 모드가 이제 없다)
        self._rc["pick"] = {k for k in self._rc["pick"] if k[0] == "a"}
        self._recomb_fill()

    def _recomb_rows(self, item, side):
        """한 쪽 표에 넣을 줄들 → `[(열쇠, 모드, 잠긴 까닭)]`.

        열쇠에 **자리 번호를 섞는다** — 같은 모드가 두 줄 있을 수 있어 id 만으로는
        어느 줄을 눌렀는지 못 가른다.
        """
        import poe_craft as C
        out = []
        for gen in (C.PREFIX, C.SUFFIX):
            for n, m in enumerate(item.mods(gen)):
                out.append(((side, gen, n), m, C.recomb_locked(item, m)))
        return out

    def _recomb_click(self, ev, side):
        """줄을 눌러 **고르고 푼다** (인게임처럼 고른 것은 밝게)."""
        if self._rc.get("done") or self.rc_blind.get():
            return
        tv = self.rc_ltv if side == "a" else self.rc_rtv
        iid = tv.identify_row(ev.y)
        if not iid:
            return
        item = self._rc.get(side)
        if item is None:
            return
        rows = {"%s|%s|%s" % k: (k, m, lock)
                for k, m, lock in self._recomb_rows(item, side)}
        if iid not in rows:
            return
        key, mod, lock = rows[iid]
        if lock:
            # 🔴 인게임 문구 그대로다 — 분열된 줄은 붉게 적힌다 (사용자가 찍어 줬다)
            # 🔴 **고를 수만 없다 — 넘어가기는 한다** (CV·CW장). 안 적으면
            #    「안 나오는구나」로 읽힌다 (예측 불가능으로 돌리면 그대로 붙는다)
            self._rc["say"].config(text={
                "fractured": "분열된 속성은 선택할 수 없습니다"
                             " — 다만 **분열된 쪽이 바탕으로 뽑히면** 결과에 넘어갑니다.",
                "bench": "장인의 작업대로 붙인 속성은 선택할 수 없습니다"
                         " — 다만 결과에는 그대로 넘어갈 수 있습니다.",
                "veiled": "가려진 속성은 선택할 수 없습니다 — 먼저 개봉하십시오.",
            }.get(lock, "").replace("**", ""))
            return
        pick = self._rc["pick"]
        if key in pick:
            pick.discard(key)
        else:
            # 고르는 한도는 **접두 3 · 접미 3** — 아이템 자리 한도 그대로다 (인게임 확인)
            gen = key[1]
            if sum(1 for k in pick if k[1] == gen) >= 3:
                self._rc["say"].config(
                    text="%s는 셋까지만 고를 수 있습니다 (아이템 자리 한도입니다)"
                         % ("접두" if gen == "prefix" else "접미"))
                return
            pick.add(key)
        self._rc["say"].config(text="")
        self._recomb_fill()

    def _recomb_fill(self, out=None, fail=False):
        """두 표 · 고른 개수 · 성공 확률 · 결과를 다시 그린다."""
        import poe_craft as C
        blind = self.rc_blind.get()
        for side, tv, lab in (("a", self.rc_ltv, self.rc_ltitle),
                              ("b", self.rc_rtv, self.rc_rtitle)):
            item = self._rc.get(side)
            tv.delete(*tv.get_children())
            if item is None:
                lab.config(text="사라졌습니다" if self._rc.get("done") else "—",
                           fg="#666666")
                # 빈 칸을 여섯 줄로 남겨 두면 창만 100px 높아진다 (재조합이 끝나면
                # 넣은 둘은 없어지고 볼 것은 아래 「결과」다)
                tv.configure(height=1 if self._rc.get("done") else 6)
                continue
            tv.configure(height=6)
            base = (item.base or {})
            lab.config(text=self._clip("%s  [%s]%s" % (
                base.get("ko") or base.get("en") or "",
                SIM_RARITY_KO.get(item.rarity, item.rarity),
                ("  " + "·".join(dict(INFLUENCES).get(x, x) for x in item.influences))
                if item.influences else ""), 330, self._f10b),
                fg=SIM_RARITY_FG.get(item.rarity, "#000000"))
            for key, m, lock in self._recomb_rows(item, side):
                gen_ko = "접두" if key[1] == C.PREFIX else "접미"
                # 🔴 **전용 속성**임을 줄에 적는다 (CU장) — 결과에 하나만 남는 갈래다
                if C.is_exclusive(m):
                    gen_ko += " 전용"
                tier = ("T%d / %d" % (m["tier"], m["tier_max"])) if m.get("tier") else ""
                txt = ("가려진 모드" if m.get("id") == C.VEILED_ID
                       else (m.get("text_ko") or "").replace("\n", " · "))
                if lock:
                    tg = ("lock",)
                elif key in self._rc["pick"] and not blind:
                    tg = ("pick",)
                else:
                    tg = ("suffix",) if key[1] == C.SUFFIX else ()
                tv.insert("", "end", iid="%s|%s|%s" % key, tags=tg,
                          values=[gen_ko, tier, txt])

        a, b = self._rc.get("a"), self._rc.get("b")
        pick = self._rc["pick"]
        n_pre = sum(1 for k in pick if k[1] == C.PREFIX)
        n_suf = sum(1 for k in pick if k[1] == C.SUFFIX)
        if self._rc.get("done"):
            self.rc_pick_lab.config(text="")
            self.rc_prob.config(text="")
        elif blind:
            self.rc_pick_lab.config(text="예측 불가능 — 속성을 고르지 않습니다")
            self.rc_prob.config(text="성공 확률: 100% (항상 성공합니다)")
        else:
            self.rc_pick_lab.config(text="고른 것 — 접두 %d/3 · 접미 %d/3"
                                         % (n_pre, n_suf))
            self.rc_prob.config(text=self._recomb_prob_text(a, b, pick))
        self._recomb_excl_note(a, b)
        if a is not None and b is not None and not self._rc.get("done"):
            ok, why = C.can_recomb(a, b)
            self.rc_go.config(state="normal" if ok else "disabled")
            if not ok:
                self._rc["say"].config(text=self.sim_why(why))
        self._recomb_out(out, fail)

    def _recomb_excl_note(self, a, b):
        """🔴 **전용 속성이 몇이나 들어 있나** — 있을 때만 적는다 (CU장).

        고른 것 중에 전용이 둘 이상이면 **절대 성공하지 못한다** (하나만 남기 때문이다).
        확률이 0% 로 찍히기는 하지만 **왜 0 인지**를 여기서 말해 준다 —
        시뮬레이터 확률 줄이 「왜 0 인지」를 적어 주는 것과 같은 자리다.
        """
        import poe_craft as C
        if a is None and b is None:
            self.rc_excl.config(text="")
            return
        kinds, n = {}, 0
        for side, item in (("a", a), ("b", b)):
            if item is None:
                continue
            for _k, m, _lock in self._recomb_rows(item, side):
                x = C.is_exclusive(m)
                if x:
                    n += 1
                    kinds[x] = kinds.get(x, 0) + 1
        if not n:
            self.rc_excl.config(text="")
            return
        got = "·".join("%s %d" % (self.RECOMB_EXCL_KO.get(k, k), v)
                       for k, v in sorted(kinds.items()))
        txt = "전용 속성 %d줄 (%s) — %s" % (n, got, self.RECOMB_EXCL_NOTE)
        picked = sum(1 for k in self._rc["pick"]
                     for side, item in (("a", a), ("b", b)) if item is not None
                     for kk, m, _l in self._recomb_rows(item, side)
                     if kk == k and C.is_exclusive(m))
        if picked > 1 and not self.rc_blind.get():
            # 🔴 확률 줄은 「0%」라고만 한다 — **왜 0 인지**를 여기서 말해 준다
            #    (시뮬레이터 확률 줄이 「왜 0 인지」를 적어 주는 것과 같은 자리다)
            txt = ("★ 전용 속성을 %d개 골랐습니다 — 하나만 남으므로 절대 성공하지"
                   " 못합니다.   " % picked) + txt
        self.rc_excl.config(text=txt)

    def _recomb_ids(self, a, b, pick):
        """고른 줄(쪽·갈래·자리) → **모드 id 들.** 굴림이 보는 것은 id 다.

        ⚠ 같은 모드를 양쪽에서 골라도 **하나로 친다** — 결과에 같은 무리가 둘 붙는
          일은 없으니 그게 맞다 (`recombine` 이 같은 무리를 뺀다).
        """
        ids = set()
        for side, item in (("a", a), ("b", b)):
            if item is None:
                continue
            for key, m, _lock in self._recomb_rows(item, side):
                if key in pick:
                    ids.add(m.get("id"))
        return ids

    def _recomb_prob_text(self, a, b, pick):
        """🔴 **성공 확률** — 인게임 화면에 찍히는 그 값이다. 굴려서 센다 (CL장과 같은 방식).

        ⚠ 아무것도 안 골랐으면 **예측 불가능과 같다** — 아무 결과나 받으니 늘 성공한다.
        """
        import poe_craft as C
        import random
        if a is None or b is None:
            return ""
        if not pick:
            return "성공 확률: 100% (고른 것이 없으면 아무 결과나 받습니다)"
        ids = self._recomb_ids(a, b, pick)
        p = C.recomb_chance(a, b, ids, random.Random(), n=self.RECOMB_RUNS)
        if p <= 0:
            # ⚠ `0%` 뒤에 `%d` 가 오므로 **`%%` 로 적어야 한다** (안 그러면 그 자리에서 터진다)
            return ("성공 확률: 0%% — %d번 굴려 한 번도 안 나왔습니다"
                    % self.RECOMB_RUNS)
        return "성공 확률: %.2f%%  (평균 %.1f번 · %d번 굴려 셌습니다)" % (
            p * 100, 1.0 / p, self.RECOMB_RUNS)

    def _recomb_out(self, out, fail):
        tv = self.rc_otv
        tv.delete(*tv.get_children())
        if fail:
            # 🔴 인게임 문구 그대로다 — 실패해도 **아이템 둘은 사라진다** (CQ장)
            self.rc_otitle.config(text="재조합 실패 — 넣은 아이템 둘이 다 사라졌습니다",
                                  fg="#C00000")
            tv.configure(height=1)
            return
        if out is None:
            self.rc_otitle.config(text="아직 재조합하지 않았습니다", fg="#666666")
            tv.configure(height=1)
            return
        import poe_craft as C
        base = out.base or {}
        self.rc_otitle.config(
            text="%s  [%s]%s" % (base.get("ko") or base.get("en") or "",
                                 SIM_RARITY_KO.get(out.rarity, out.rarity),
                                 ("  " + "·".join(dict(INFLUENCES).get(x, x)
                                                  for x in out.influences))
                                 if out.influences else ""),
            fg=SIM_RARITY_FG.get(out.rarity, "#000000"))
        tv.configure(height=max(1, len(out.mods())))
        for gen in (C.PREFIX, C.SUFFIX):
            for m in out.mods(gen):
                tv.insert("", "end", tags=(("suffix",) if gen == C.SUFFIX else ()),
                          values=["접두" if gen == C.PREFIX else "접미",
                                  ("T%d / %d" % (m["tier"], m["tier_max"]))
                                  if m.get("tier") else "",
                                  m.get("name_ko") or "",
                                  (m.get("text_ko") or "").replace("\n", " · ")])

    def _recomb_go(self):
        """[재조합하기] — 굴리고, **결과를 시뮬레이터 아이템으로 삼는다.**

        🔴 실패해도 아이템 둘은 사라진다 (인게임 확인 · CQ장). 그래서 실패하면
           시뮬레이터도 **빈 일반 아이템으로 되돌린다** — 없어진 것을 그대로 두면
           거짓말이 된다. 다만 **쓴 값·굴린 횟수는 지키고** 이어 센다.
        """
        import poe_craft as C
        import poe_db as PDB
        import random
        a, b = self._rc.get("a"), self._rc.get("b")
        if a is None or b is None or self._rc.get("done"):
            return
        blind = self.rc_blind.get()
        ids = set() if blind else self._recomb_ids(a, b, self._rc["pick"])
        rng = random.Random()
        if blind or not ids:
            out, ok = C.recombine(a, b, rng, self.sim_rules), True
        else:
            ok, out = C.recombine_pick(a, b, ids, rng, self.sim_rules)
        # 🔴 성공이든 실패든 **넣은 둘은 사라진다** (인게임 확인 · CQ장)
        self._rc["done"] = True
        self._rc["a"] = self._rc["b"] = None
        self.rc_go.config(state="disabled")
        self.rc_roll_btn.config(state="disabled")
        self._rc["win"]._cancel_btn.config(text="닫기")
        self.sim_n += 1
        keep = self.sim_n
        if ok and out is not None:
            # 🔴 바탕이 **오른쪽 것으로 뽑혔을 수 있다** — 그러면 기본형이 바뀐다.
            #    콤보와 풀을 그 기본형으로 옮겨 주지 않으면 제목·수치·다음 굴림이
            #    다 어긋난다 (`_sim_point_at` 머리말)
            self.sim_item = out
            self._sim_point_at((out.base or {}).get("en") or "")
            try:
                con = PDB.connect()
                self.sim_pool = C.Pool(con, out, influence=list(out.influences))
                con.close()
                self.sim_pool_key = ((out.base or {}).get("en"), out.ilvl,
                                     tuple(out.influences), ())
            except Exception:
                pass
            self._recomb_fill(out=out)
            self.note("재조합 — 새 아이템이 나왔습니다 (넣은 둘은 사라졌습니다)")
        else:
            self.sim_new()                  # 아이템이 없어졌다 → 빈 것으로 되돌린다
            self._recomb_fill(fail=True)
            self.note("재조합 실패 — 넣은 아이템 둘이 다 사라졌습니다", warn=True)
        # `sim_new` 는 굴린 횟수를 0 으로 되돌린다. **여태 굴린 횟수는 지킨다**
        # (없어진 것은 아이템이지 굴린 일이 아니다)
        self.sim_n = keep
        self.sim_refresh()

    # ═══ 제작 순서 탭 (7단계 · craftofexile Simulator) ═══════════════════
    # 🔴 **저쪽 Simulator 와 같은 화면이다.** 우리 「시뮬레이터」 탭은 저쪽 **Emulator**
    #    (하나를 굴려 본다)이고, 이쪽은 **순서를 짜 놓고 수천 번 돌려 통계를 낸다.**
    #
    #        단계 = 방법 + 조건 + 행동      성공하면 어디로 · 실패하면 어디로
    #
    # ⚠ 줄마다 방법·조건·행동을 다 늘어놓으므로 **제작 탭처럼 창을 넓힌다** (on_tab).
    # ⚠ 줄은 **통째로 다시 그린다** (`seq_redraw`). 위젯 상태를 자료와 따로 들고 있으면
    #   단계를 지우고 넣을 때마다 어긋난다 — 자료(`sq_steps`) 하나만 진짜로 둔다.
    def build_seq_tab(self):
        self.sq_steps = []                  # 순서 (dict 목록 · 이것만이 진짜다)
        self.sq_pool = self.sq_pool_key = self.sq_rules = None
        self.sq_item0 = None                # 견본 아이템 (조건 목록을 만들 때 쓴다)
        self.sq_mods = []                   # 조건 콤보에 놓을 모드 계열
        self.sq_res = None                  # 마지막 결과
        self.sq_run = False                 # 지금 돌고 있나 (멈춤 단추가 본다)
        self.sq_bases = []
        self.sq_ess_all = []
        self.sq_bench_all = []
        self.sq_cat_all = []

        # ── 1줄: 아이템 ──
        bar = ttk.Frame(self.tab_seq, padding=(4, 6, 4, 0))
        bar.pack(side="top", fill="x")
        ttk.Label(bar, text="부위", font=(FONT, 9)).pack(side="left", padx=(0, 3))
        self.sq_cls = tk.StringVar()
        self.sq_cls_cb = SearchCombo(bar, textvariable=self.sq_cls, values=[],
                                     width=12, font=(FONT, 9))
        self.sq_cls_cb.pack(side="left")
        self.sq_cls_cb.bind("<<ComboboxSelected>>", lambda _e: self.seq_fill_attrs())
        ttk.Label(bar, text="계열", font=(FONT, 9)).pack(side="left", padx=(8, 3))
        self.sq_attr = tk.StringVar(value=ALL)
        self.sq_attr_cb = ttk.Combobox(bar, textvariable=self.sq_attr, values=[ALL],
                                       state="readonly", width=8, font=(FONT, 9))
        self.sq_attr_cb.pack(side="left")
        self.sq_attr_cb.bind("<<ComboboxSelected>>", lambda _e: self.seq_fill_bases())
        ttk.Label(bar, text="기본형", font=(FONT, 9)).pack(side="left", padx=(8, 3))
        self.sq_base = tk.StringVar()
        self.sq_base_cb = SearchCombo(bar, textvariable=self.sq_base, values=[],
                                      width=22, font=(FONT, 9))
        self.sq_base_cb.pack(side="left")
        self.sq_base_cb.bind("<<ComboboxSelected>>", lambda _e: self.seq_new())
        ttk.Label(bar, text="아이템 레벨", font=(FONT, 9)).pack(side="left", padx=(8, 3))
        self.sq_ilvl = tk.StringVar(value="100")
        e = ttk.Entry(bar, textvariable=self.sq_ilvl, width=5, font=(FONT, 10))
        e.pack(side="left")
        e.bind("<Return>", lambda _e: self.seq_new())
        e.bind("<FocusOut>", lambda _e: self.seq_new())
        # ⚠ 퀄리티는 **모드를 안 바꾼다** — 값을 키우는 것인데 우리는 값을 안 센다 (BP장).
        #   조건으로 물어볼 수 있는 것이 전부다
        ttk.Label(bar, text="퀄리티", font=(FONT, 9)).pack(side="left", padx=(8, 3))
        self.sq_qual = tk.StringVar(value="0")
        qe = ttk.Entry(bar, textvariable=self.sq_qual, width=4, font=(FONT, 10))
        qe.pack(side="left")
        qe.bind("<Return>", lambda _e: self.seq_new())
        qe.bind("<FocusOut>", lambda _e: self.seq_new())
        ttk.Label(bar, text="영향력", font=(FONT, 9)).pack(side="left", padx=(8, 3))
        self.sq_inf = tk.StringVar(value=INF_NONE)
        self.sq_inf_cb = ttk.Combobox(bar, textvariable=self.sq_inf, state="readonly",
                                      width=8, font=(FONT, 9),
                                      values=[INF_NONE] + [ko for _t, ko in INFLUENCES])
        self.sq_inf_cb.pack(side="left")
        self.sq_inf_cb.bind("<<ComboboxSelected>>", lambda _e: self.seq_new())
        ttk.Label(bar, text="+", font=(FONT, 10)).pack(side="left", padx=3)
        self.sq_inf2 = tk.StringVar(value=INF_NONE)
        self.sq_inf2_cb = ttk.Combobox(bar, textvariable=self.sq_inf2, state="readonly",
                                       width=8, font=(FONT, 9),
                                       values=[INF_NONE] + [ko for _t, ko in INFLUENCES])
        self.sq_inf2_cb.pack(side="left")
        self.sq_inf2_cb.bind("<<ComboboxSelected>>", lambda _e: self.seq_new())

        # ── 1줄 아래: 고른 기본형이 원래 갖고 있는 **수치** (BS장) ──
        # 유니크 창·제작 탭·시뮬레이터 탭과 같은 자료다 (`craft_base.stat_ko`·`stat_q20`).
        # ⚠ 자리를 픽셀로 못 박고 넘치면 `_clip` — 아래 진행·안내 줄과 같은 처리다 (AP장).
        # ⚠ 칸 높이는 `_line_h()` 로 **재서** 잡는다. 글꼴 높이로 어림잡으면 글이 눌린다
        sqs = ttk.Frame(self.tab_seq, padding=(6, 4, 6, 0))
        sqs.pack(side="top", fill="x")
        # 🔴 DR장에서 **요구 사항 줄이 붙어 두 줄이 됐다** (제작·시뮬레이터와 같은 차례)
        cap3 = ttk.Frame(sqs, width=28, height=self._line_h(10) + self._line_h())
        cap3.pack(side="left", anchor="n")
        cap3.pack_propagate(False)
        for t in ("수치", "요구"):
            ttk.Label(cap3, text=t, font=(FONT, 9), foreground="#666").pack(anchor="w")
        sqsbox = ttk.Frame(sqs, width=900, height=self._line_h(10) + self._line_h())
        sqsbox.pack(side="left", padx=(6, 0))
        sqsbox.pack_propagate(False)
        self.sq_stat_w = 900
        srow3 = ttk.Frame(sqsbox)
        srow3.pack(side="top", fill="x")
        self.sq_stat = ttk.Label(srow3, text="", font=(FONT, 10, "bold"))
        self.sq_stat.pack(side="left")
        self.sq_stat_q = ttk.Label(srow3, text="", font=(FONT, 9))
        self.sq_stat_q.pack(side="left")
        self.sq_stat_r = ttk.Label(sqsbox, text="", font=(FONT, 9))
        self.sq_stat_r.pack(side="top", anchor="w")

        # ── 2줄: 화면 고르기 + 돌리기 ──
        mb = ttk.Frame(self.tab_seq, padding=(4, 6, 4, 0))
        mb.pack(side="top", fill="x")
        self.sq_mode = tk.StringVar(value=SEQ_MODES[0])
        for m in SEQ_MODES:
            self._chip(mb, tk.Radiobutton, text=m, value=m, variable=self.sq_mode,
                       command=self.seq_mode)
        ttk.Label(mb, text="몇 번", font=(FONT, 9)).pack(side="left", padx=(14, 3))
        self.sq_runs = tk.StringVar(value="1000")
        ttk.Entry(mb, textvariable=self.sq_runs, width=7,
                  font=(FONT, 10)).pack(side="left")
        self.sq_go = ttk.Button(mb, text="돌린다", width=7, command=self.seq_start)
        self.sq_go.pack(side="left", padx=(6, 2))
        self.sq_stop_b = ttk.Button(mb, text="멈춘다", width=7, state="disabled",
                                    command=self.seq_stop)
        self.sq_stop_b.pack(side="left")
        ttk.Button(mb, text="본보기", width=7,
                   command=self.seq_preset).pack(side="left", padx=(10, 2))
        ttk.Button(mb, text="단계 추가", width=9,
                   command=lambda: self.seq_add(None)).pack(side="left", padx=2)
        ttk.Button(mb, text="비운다", width=7,
                   command=self.seq_clear).pack(side="left")

        # ── 3줄: 진행·안내 ──
        # ⚠ **자리를 픽셀로 못 박는다** (AP장 · 네 번 물렸다). 여기에 「1000번 중 373번
        #   성공 · 하나에 평균 16.9 카오스」를 그냥 적으면 그 줄이 창 폭을 끈다
        nb = ttk.Frame(self.tab_seq, padding=(6, 4, 6, 2))
        nb.pack(side="top", fill="x")
        SQ_W = 900
        nbox = ttk.Frame(nb, width=SQ_W, height=18)
        nbox.pack(side="left")
        nbox.pack_propagate(False)
        self.sq_note_w = SQ_W
        self.sq_note = ttk.Label(nbox, text="", font=(FONT, 9), foreground="#1F5C8B")
        self.sq_note.pack(side="left")

        # ── 본문: 네 화면을 갈아 끼운다 ──
        self.sq_body = ttk.Frame(self.tab_seq)
        self.sq_body.pack(side="top", fill="both", expand=True)

        # 순서 짜기 — 단계가 늘면 세로로 민다
        self.sq_pane_seq = ttk.Frame(self.sq_body)
        cv = self.sq_canvas = tk.Canvas(self.sq_pane_seq, highlightthickness=0,
                                        width=940, height=300)
        vs = ttk.Scrollbar(self.sq_pane_seq, orient="vertical", command=cv.yview)
        cv.configure(yscrollcommand=vs.set)
        vs.pack(side="right", fill="y")
        cv.pack(side="left", fill="both", expand=True)
        self.sq_inner = ttk.Frame(cv)
        self._sq_win = cv.create_window((0, 0), window=self.sq_inner, anchor="nw")
        self.sq_inner.bind("<Configure>",
                           lambda _e: cv.configure(scrollregion=cv.bbox("all")))
        cv.bind("<Configure>", lambda e: cv.itemconfig(self._sq_win, width=e.width))
        cv.bind("<MouseWheel>", lambda e: cv.yview_scroll(-(e.delta // 120), "units"))

        # 결과 — 단계별 · 비용 두 표
        self.sq_pane_res = ttk.Frame(self.sq_body)
        ttk.Label(self.sq_pane_res, text="단계별 결과", font=(FONT, 10, "bold"),
                  padding=(6, 2, 6, 2)).pack(anchor="w")
        # ⚠ 두 표를 **같이 늘린다.** 높이를 못 박아만 두면 창에 자리가 남아도 표가
        #   네댓 줄로 잘려 있고 아래가 통째로 빈다 (실제로 그랬다). 요구 높이는 150 그대로라
        #   메인창은 안 커지고, 남는 자리만 나눠 갖는다
        # 🔴 **단계별 표가 남는 자리를 다 갖는다.** 줄 수가 단계 수만큼 늘어나는 쪽이라
        #    잘리면 곧바로 아쉽다 (여덟 단계짜리에서 마지막 줄이 접혔다).
        #    비용 표는 아래에서 **높이를 못 박아** 그만큼을 내준다
        # ⚠ **요구 높이는 200 으로 둔다.** 이 값이 곧 메인창 높이를 정한다 —
        #   240 으로 뒀더니 이 탭이 524px 을 요구해 시뮬레이터 탭(488)을 넘겼고
        #   메인창이 통째로 세로로 커졌다 (AP장의 높이판). `expand` 라 **실제로 그려질 때는**
        #   남는 자리를 다 가져가므로 보이는 줄 수는 안 줄어든다
        b1 = ttk.Frame(self.sq_pane_res,
                       width=sum(c[2] for c in SEQ_STEP_COLS) + 19, height=200)
        b1.pack(side="top", fill="both", expand=True)
        b1.pack_propagate(False)
        self.sq_tv_step = self._make_tree(
            b1, [(k, l, w, a, None) for k, l, w, a in SEQ_STEP_COLS], "sqstep",
            hscroll=True)
        self.sq_tv_step._cols_src = list(SEQ_STEP_COLS)
        ttk.Label(self.sq_pane_res, text="하나 얻는 데 쓰는 재료",
                  font=(FONT, 10, "bold"), padding=(6, 4, 6, 2)).pack(anchor="w")
        # ⚠ **늘리지 않는다** (`expand` 없이 못 박는다). 줄 수가 「쓴 화폐 가짓수 + 셋」이라
        #   단계별 표만큼 늘어나지 않는다. 대신 **합계 줄이 늘 보이게** 아래에서 맞춰 준다
        #   (`seq_fill_result` 의 `see`) — 안 그러면 줄여 놓은 자리에 낱줄만 보인다
        b2 = ttk.Frame(self.sq_pane_res,
                       width=sum(c[2] for c in SEQ_COST_COLS) + 19, height=132)
        b2.pack(side="top", fill="x")
        b2.pack_propagate(False)
        self.sq_tv_cost = self._make_tree(
            b2, [(k, l, w, a, None) for k, l, w, a in SEQ_COST_COLS], "sqcost")
        self.sq_tv_cost._cols_src = list(SEQ_COST_COLS)
        self.sq_tv_cost.tag_configure("sum", background="#FFF6DA")

        # 만들어진 아이템
        self.sq_pane_item = ttk.Frame(self.sq_body)
        b3 = ttk.Frame(self.sq_pane_item,
                       width=sum(c[2] for c in SEQ_ITEM_COLS) + 19, height=320)
        b3.pack(side="top", fill="both", expand=True)
        b3.pack_propagate(False)
        self.sq_tv_item = self._make_tree(
            b3, [(k, l, w, a, None) for k, l, w, a in SEQ_ITEM_COLS], "sqitem",
            hscroll=True)
        self.sq_tv_item._cols_src = list(SEQ_ITEM_COLS)
        self.sq_tv_item.tag_configure("suffix", background="#F6F6FA")
        self.sq_tv_item.tag_configure("implicit", background="#E8F1E4",
                                      foreground="#33582F")
        self.sq_tv_item.tag_configure("head", background="#EFEFEF")

        # 사람이 읽는 차례
        self.sq_pane_txt = ttk.Frame(self.sq_body)
        ts = ttk.Scrollbar(self.sq_pane_txt, orient="vertical")
        ts.pack(side="right", fill="y")
        self.sq_txt = tk.Text(self.sq_pane_txt, font=(FONT, 10), wrap="word",
                              height=15, width=1, bd=1, relief="solid", bg="#FCFCFC")
        self.sq_txt.pack(side="left", fill="both", expand=True)
        ts.configure(command=self.sq_txt.yview)
        self.sq_txt.configure(yscrollcommand=ts.set, state="disabled")

        self.sq_pane_seq.pack(fill="both", expand=True)
        self.seq_load()

    # ── 아이템 고르기 (시뮬레이터 탭과 같은 틀) ─────────────────────────
    def seq_load(self):
        try:
            import poe_db as PDB
            con = PDB.connect()
            if not PDB.has_craft(con):
                con.close()
                self.sq_note.config(text="craft_mod 표가 없습니다")
                return
            import poe_craft as C
            self.sq_rules = C.load_rules(con)
            cls = [r[0] for r in con.execute(
                "SELECT cls_ko FROM craft_base WHERE cls_ko<>'' GROUP BY cls_ko"
                " ORDER BY COUNT(*) DESC")]
            con.close()
        except Exception as e:
            self.sq_note.config(text="읽지 못했습니다: %s" % type(e).__name__)
            return
        self.sq_cls_cb.configure(values=[ALL] + cls)
        if cls:
            self.sq_cls.set(cls[0])
        self.seq_fill_attrs()

    def seq_fill_attrs(self):
        self._sq_all = self._load_bases(self.sq_cls.get())
        attrs = self._attrs_of(self._sq_all)
        self.sq_attr_cb.configure(values=[ALL] + attrs,
                                  state="readonly" if attrs else "disabled")
        if self.sq_attr.get() not in ([ALL] + attrs):
            self.sq_attr.set(ALL)
        self.seq_fill_bases()

    def seq_fill_bases(self):
        if getattr(self, "_sq_all", None) is None or \
                getattr(self, "_sq_all_cls", None) != self.sq_cls.get():
            self._sq_all = self._load_bases(self.sq_cls.get())
        self._sq_all_cls = self.sq_cls.get()
        want = self.sq_attr.get()
        self.sq_bases = [b for b in self._sq_all
                         if want == ALL
                         or _attr_of([t for t in (b["tags"] or "").split(",") if t]) == want]
        self.sq_base_cb.configure(
            values=[self._base_txt(b) for b in self.sq_bases])
        if self.sq_bases:
            self.sq_base_cb.current(len(self.sq_bases) - 1)
        else:
            self.sq_base.set("")
        self.seq_new()

    def _seq_base(self):
        if not self.sq_bases:
            return None
        i = self.sq_base_cb.current()
        return self.sq_bases[i if 0 <= i < len(self.sq_bases) else 0]

    def _seq_ilvl(self):
        try:
            return max(1, min(100, int(self.sq_ilvl.get())))
        except ValueError:
            return 100

    def _seq_quality(self):
        """시작 퀄리티 (0~30 · 저쪽과 같은 범위)."""
        try:
            return max(0, min(30, int(self.sq_qual.get())))
        except ValueError:
            return 0

    def seq_influences(self):
        ko = {k: t for t, k in INFLUENCES}
        out = [ko[x] for x in (self.sq_inf.get(), self.sq_inf2.get()) if x in ko]
        return [x for i, x in enumerate(out) if x not in out[:i]]

    def seq_new(self):
        """기본형·레벨·영향력이 바뀌었다 — **모드 풀과 조건 목록**을 새로 만든다.

        🔴 조건 콤보에 놓는 것은 **그 기본형에 굴러갈 수 있는 모드**뿐이다.
           안 굴러가는 것을 조건으로 걸면 영원히 안 끝나는 순서가 된다.
        """
        b = self._seq_base()
        self._stat_note(self.sq_stat, self.sq_stat_r, self.sq_stat_q,
                        self.sq_stat_w, b)
        if b is None:
            self.sq_note.config(text="기본형이 없습니다")
            return
        inf = self.seq_influences()
        ilvl = self._seq_ilvl()
        try:
            import poe_craft as C
            import poe_db as PDB
            con = PDB.connect()
            if self.sq_rules is None:
                self.sq_rules = C.load_rules(con)
            self.sq_item0 = C.make_item(con, b["en"], self.sq_rules,
                                        ilvl=ilvl, rarity=C.NORMAL,
                                        quality=self._seq_quality())
            key = (b["en"], ilvl, tuple(inf),
                   tuple(f["en"] for f in getattr(self, "sm_fossils", [])))
            if self.sq_item0 is not None and key != self.sq_pool_key:
                self.sq_pool = C.Pool(con, self.sq_item0, influence=inf,
                                      fossils=getattr(self, "sm_fossils", None))
                self.sq_pool_key = key
            if getattr(self, "_sq_mats_cls", None) != (b.get("cls_ko") or ""):
                self._sq_mats_cls = b.get("cls_ko") or ""
                self.sq_ess_all = PDB.essence_list(con, self._sq_mats_cls)
                self.sq_bench_all = [dict(r) for r in
                                     PDB.bench_recipes(con, self._sq_mats_cls or None)]
            if not self.sq_cat_all:
                # 촉매는 부위와 상관없이 목록이 같다 (「더럽혀진」은 뺀다 · 시뮬레이터와 같다)
                self.sq_cat_all = [dict(r) for r in con.execute(
                    "SELECT * FROM catalyst WHERE en<>'Tainted Catalyst'"
                    # 갈래 열 개를 앞에 둔다 — 흔히 쓰는 것들이고 환율표에도 있다
                    " ORDER BY kind DESC, ko")]
            con.close()
        except Exception as e:
            self.sq_note.config(text="읽지 못했습니다: %s" % type(e).__name__)
            return
        self._seq_mods_load()
        self.sq_res = None
        self.seq_redraw()
        self.sq_note.config(text=self._clip(
            "%s · lv%d — 조건에 놓을 수 있는 모드 %d갈래"
            % (b["ko"] or b["en"], ilvl, len(self.sq_mods)), self.sq_note_w - 6))

    _SEQ_NUM_RX = re.compile(r"\(-?\d+(?:\.\d+)?~-?\d+(?:\.\d+)?\)|-?\d+(?:\.\d+)?")

    def _seq_mods_load(self):
        """조건 콤보에 놓을 **모드 계열** 목록. 계열마다 한 줄이다.

        🔴 값(범위)을 `#` 로 지운다 — craftofexile 의 「+# to maximum Life」와 같은 처리다.
           티어마다 숫자가 다르니 숫자를 남기면 같은 계열이 열 줄로 늘어난다.
        """
        self.sq_mods = []
        pool = self.sq_pool
        if pool is None:
            return
        seen = {}
        for m in pool.mods:
            k = (m.get("gen"), m.get("family") or "")
            if not k[1] or k in seen:
                continue
            seen[k] = True
            txt = self._SEQ_NUM_RX.sub("#", (m.get("text_ko") or "").split("\n")[0])
            self.sq_mods.append({"gen": m.get("gen"), "family": k[1], "text": txt})
        self.sq_mods.sort(key=lambda x: (x["gen"] != "prefix", x["text"]))

    # ── 순서 짜기 ──────────────────────────────────────────────────────
    @staticmethod
    def _seq_blank():
        return {"cat": "basic", "method": "transmute", "mat": -1, "conds": [],
                "count": None, "auto": True, "adv": False,
                "on_ok": "continue", "ok_step": 0,
                "on_fail": "restart", "fail_step": 0}

    # ── 추가 설정 (저쪽 ADDITIONAL OPTIONS) ────────────────────────────
    # 🔴 저쪽에서 이 토글을 열면 **딱 둘**이 나온다 (눌러 보고 확인했다).
    #      Copy conditions ▾  다른 단계의 조건을 **이 단계로 가져온다**
    #                         (빈 단계를 고르면 이쪽이 비워진다 — 그렇게 도는 것을 봤다)
    #      Reset              이 단계의 조건을 비운다
    #    자주 쓰는 것이 아니라 접어 둔 것이지 딴 기능이 더 있는 게 아니다.
    def _seq_adv(self, i):
        self.sq_steps[i]["adv"] = not self.sq_steps[i].get("adv")
        self.seq_redraw()

    def _seq_cond_reset(self, i):
        self.sq_steps[i]["conds"] = []
        self.sq_steps[i]["count"] = None
        self.sq_steps[i]["auto"] = True
        self.seq_redraw()

    def _seq_cond_copy(self, i, k):
        """`k`단계의 조건을 **이 단계로 가져온다**.

        🔴 **깊이 베낀다.** 얕게 이으면 두 단계가 같은 dict 를 나눠 갖게 되어 한 쪽을
           고치면 다른 쪽도 같이 바뀐다 — 묶음이 끼면 눈에도 안 띈다.
        ⚠ 「몇 개 채우면 성공」도 같이 가져온다 (조건 묶음의 뜻이 거기 걸려 있다).
          조건이 생겼으면 **「늘 성공」을 끈다** — 안 그러면 가져와 놓고 안 보게 된다.
        """
        import copy
        if not (0 <= k < len(self.sq_steps)) or k == i:
            return
        src = self.sq_steps[k]
        self.sq_steps[i]["conds"] = copy.deepcopy(src["conds"])
        self.sq_steps[i]["count"] = src["count"]
        if self.sq_steps[i]["conds"]:
            self.sq_steps[i]["auto"] = False
        self.seq_redraw()

    def seq_add(self, at=None):
        s = self._seq_blank()
        if at is None:
            self.sq_steps.append(s)
        else:
            self.sq_steps.insert(at + 1, s)
        self.seq_redraw()

    def seq_del(self, i):
        if 0 <= i < len(self.sq_steps):
            del self.sq_steps[i]
        self.seq_redraw()

    def seq_clear(self):
        self.sq_steps = []
        self.sq_res = None
        self.seq_redraw()

    def _seq_methods(self, cat):
        """그 갈래에서 고를 수 있는 방법 (영어 id 목록)."""
        for k, _ko, ids in SEQ_CATS:
            if k == cat:
                return list(ids)
        return []

    def _seq_set(self, i, key, val):
        if 0 <= i < len(self.sq_steps):
            self.sq_steps[i][key] = val

    def _seq_cat_changed(self, i, ko):
        cat = next((k for k, kko, _ in SEQ_CATS if kko == ko), "basic")
        ids = self._seq_methods(cat)
        self.sq_steps[i]["cat"] = cat
        self.sq_steps[i]["method"] = ids[0] if ids else ""
        self.sq_steps[i]["mat"] = -1
        self.seq_redraw()

    def _seq_holder(self, i, path):
        """조건이 실제로 들어 있는 목록. `path` 는 **묶음을 따라 들어간 자취**다.

            ()      단계의 조건 목록
            (2,)    그 단계 세 번째 조건(묶음) 안의 목록

        🔴 자리를 번호 하나로 잡으면 묶음 안의 조건을 가리킬 수가 없다. 자취로 잡으면
           지우기·고르기·넣기가 **깊이와 상관없이 한 벌**로 끝난다.
        """
        lst = self.sq_steps[i]["conds"]
        for k in path:
            lst = lst[k]["conds"]
        return lst

    def _seq_cond_add(self, i, path=()):
        self._seq_holder(i, path).append(
            {"kind": "count", "key": "open_prefix", "cmin": 1, "cmax": None})
        self.sq_steps[i]["auto"] = False
        self.seq_redraw()

    def _seq_group_add(self, i, path=()):
        """**조건 묶음**을 하나 넣는다 (저쪽 「Add a condition group」).

        `path` 를 주면 **그 묶음 안에** 넣는다 — 묶음 안의 묶음이다.
        「(A 이거나 (B 이면서 C)) 이면서 D」처럼 괄호를 겹쳐 적을 수 있다.

        ⚠ 깊이는 `SEQ_MAX_DEPTH` 까지만 단추를 낸다. **로직(`Cond.test`)은 되짚어 부르므로
          깊이 제한이 없고**, 막는 것은 화면 쪽 사정이다 — 한 겹 들어갈 때마다 줄이
          22px 밀려서 더 깊어지면 조건 콤보가 읽을 수 없이 좁아진다 (AP장).
        """
        self._seq_holder(i, path).append(
            {"kind": "group", "count": 1,
             "conds": [{"kind": "count", "key": "open_prefix", "cmin": 1, "cmax": None}]})
        self.sq_steps[i]["auto"] = False
        self.seq_redraw()

    def _seq_cond_del(self, i, path, j):
        del self._seq_holder(i, path)[j]
        # 🔴 묶음이 통째로 비면 지운다 — 빈 묶음은 늘 거짓이라 단계가 영영 실패한다.
        #    ⚠ **거슬러 올라가며** 지운다. 안쪽 묶음 하나를 지웠을 뿐인데 그것을 담고 있던
        #      바깥 묶음까지 빌 수 있다 (묶음 안의 묶음을 만들면서 생긴 자리다)
        while path and not self._seq_holder(i, path):
            j2, path = path[-1], path[:-1]
            del self._seq_holder(i, path)[j2]
        if not self.sq_steps[i]["conds"]:
            self.sq_steps[i]["auto"] = True
        self.seq_redraw()

    def _seq_cond_pick(self, i, path, j, label):
        """조건 콤보에서 골랐다 — 세는 것인가 모드인가."""
        c = self._seq_holder(i, path)[j]
        for k, ko in SEQ_COUNT_KO:
            if label == ko:
                c.clear()
                c.update({"kind": "count", "key": k, "cmin": 1, "cmax": None})
                self.seq_redraw()
                return
        for m in self.sq_mods:
            if self._seq_mod_label(m) == label:
                c.clear()
                c.update({"kind": "mod", "key": m["family"], "gen": m["gen"],
                          "tier": None})
                self.seq_redraw()
                return

    @staticmethod
    def _seq_mod_label(m):
        return "%s · %s" % ("접두" if m["gen"] == "prefix" else "접미", m["text"])

    def _seq_cond_values(self):
        return ([ko for _k, ko in SEQ_COUNT_KO]
                + [self._seq_mod_label(m) for m in self.sq_mods])

    @staticmethod
    def _seq_num(s):
        s = (s or "").strip()
        if not s:
            return None
        try:
            return int(s)
        except ValueError:
            return None

    def seq_redraw(self):
        """순서를 **통째로 다시 그린다.** 자료(`sq_steps`)가 유일한 진짜다."""
        for w in self.sq_inner.winfo_children():
            w.destroy()
        if not self.sq_steps:
            ttk.Label(self.sq_inner, font=(FONT, 10), foreground="#666",
                      padding=(10, 14),
                      text="단계가 없습니다 — 「본보기」나 「단계 추가」를 누르십시오"
                      ).pack(anchor="w")
            return
        n = len(self.sq_steps)
        steps_ko = ["%d단계" % (k + 1) for k in range(n)]
        for i, s in enumerate(self.sq_steps):
            box = ttk.Frame(self.sq_inner, padding=(4, 3, 4, 3))
            box.pack(fill="x", pady=1)
            # ── 윗줄: 번호 · 방법 · 행동 ──
            top = ttk.Frame(box)
            top.pack(fill="x")
            tk.Label(top, text="%d" % (i + 1), font=(FONT, 10, "bold"), width=3,
                     bg="#E8E8EE", relief="ridge", bd=1).pack(side="left", padx=(0, 6))
            cat_ko = next((ko for k, ko, _ in SEQ_CATS if k == s["cat"]), "기본 화폐")
            cb = ttk.Combobox(top, values=[ko for _k, ko, _i in SEQ_CATS],
                              state="readonly", width=9, font=(FONT, 9))
            cb.set(cat_ko)
            cb.pack(side="left")
            cb.bind("<<ComboboxSelected>>",
                    lambda _e, ii=i, c=cb: self._seq_cat_changed(ii, c.get()))
            ids = self._seq_methods(s["cat"])
            if ids:
                mb = ttk.Combobox(top, values=[self.sim_ko.get(x, x) for x in ids],
                                  state="readonly", width=13, font=(FONT, 9))
                mb.set(self.sim_ko.get(s["method"], s["method"]))
                mb.pack(side="left", padx=(3, 0))
                mb.bind("<<ComboboxSelected>>",
                        lambda _e, ii=i, c=mb, idl=list(ids): self._seq_pick_method(ii, c, idl))
            else:
                ttk.Label(top, text="(굴리지 않는다)", font=(FONT, 9),
                          foreground="#666", width=15).pack(side="left", padx=(3, 0))
            # 재료 — 에센스·작업대는 **무엇을 쓰느냐**로 결과와 값이 달라진다
            if s["cat"] in ("essence", "bench", "catalyst"):
                rows = {"essence": self.sq_ess_all, "bench": self.sq_bench_all,
                        "catalyst": self.sq_cat_all}[s["cat"]]
                if s["cat"] == "essence":
                    vals = ["%s → %s" % (r["essence_ko"],
                                         (r["text_ko"] or "").replace("\n", " · "))
                            for r in rows]
                elif s["cat"] == "bench":
                    vals = [(r["text_ko"] or "").replace("\n", " · ") for r in rows]
                else:
                    vals = [r["ko"] or r["en"] for r in rows]
                # ⚠ 예전에는 값을 **자료에서 미리 잘라** 넣었다(`_clip(v, 250)`).
                #   그러면 목록을 넓혀도 잘린 글밖에 못 본다 — 자르지 않고 넣고
                #   **펼친 목록만** 넓힌다 (`_wide_list`)
                rb = SearchCombo(top, values=vals, width=26, font=(FONT, 9))
                self._wide_list(rb, 720)
                if rows:
                    rb.current(s["mat"] if 0 <= s["mat"] < len(rows) else 0)
                    if not (0 <= s["mat"] < len(rows)):
                        s["mat"] = 0
                rb.pack(side="left", padx=(3, 0))
                rb.bind("<<ComboboxSelected>>",
                        lambda _e, ii=i, c=rb: self._seq_set(ii, "mat", c.current()))
            elif s["cat"] == "fossil":
                ttk.Label(top, text="시뮬레이터 탭 「공명기」 창에 담은 화석을 씁니다", font=(FONT, 9),
                          foreground="#666").pack(side="left", padx=(6, 0))
            # 행동
            act = ttk.Frame(top)
            act.pack(side="right")
            ttk.Button(act, text="✕", width=2,
                       command=lambda ii=i: self.seq_del(ii)).pack(side="right", padx=1)
            ttk.Button(act, text="＋", width=2,
                       command=lambda ii=i: self.seq_add(ii)).pack(side="right", padx=1)
            self._seq_act(act, i, "실패", SEQ_FAIL_KO, "on_fail", "fail_step", steps_ko)
            self._seq_act(act, i, "성공", SEQ_OK_KO, "on_ok", "ok_step", steps_ko)
            # ── 아랫줄: 조건 ──
            for j, c in enumerate(s["conds"]):
                self._seq_cond_row(box, i, (), j, c)
            cr = ttk.Frame(box, padding=(24, 2, 0, 0))
            cr.pack(fill="x")
            ttk.Button(cr, text="조건 추가", width=9,
                       command=lambda ii=i: self._seq_cond_add(ii)).pack(side="left")
            ttk.Button(cr, text="묶음 추가", width=9,
                       command=lambda ii=i: self._seq_group_add(ii)).pack(side="left",
                                                                          padx=(3, 0))
            if s["conds"]:
                ttk.Label(cr, text="몇 개 채우면 성공", font=(FONT, 9),
                          foreground="#666").pack(side="left", padx=(10, 3))
                ce = ttk.Entry(cr, width=4, font=(FONT, 10))
                ce.insert(0, "" if s["count"] is None else str(s["count"]))
                ce.pack(side="left")
                ce.bind("<KeyRelease>",
                        lambda _e, ii=i, w=ce: self._seq_set(ii, "count",
                                                             self._seq_num(w.get())))
                ttk.Label(cr, text="(비우면 전부)", font=(FONT, 9),
                          foreground="#999").pack(side="left", padx=3)
                v = tk.BooleanVar(value=s["auto"])
                self._chip(cr, tk.Checkbutton, text="늘 성공", variable=v,
                           command=lambda ii=i, vv=v: (self._seq_set(ii, "auto", vv.get()),
                                                       self.seq_redraw()))
            # ── 추가 설정 (저쪽 ADDITIONAL OPTIONS) ──
            # ⚠ **접어 두는 이유는 자주 안 쓰기 때문**이다 (저쪽도 그렇다). 펴 놓으면
            #   조건 줄마다 단추가 셋씩 늘어서 무엇이 중요한지 안 보인다
            av = tk.BooleanVar(value=bool(s.get("adv")))
            self._chip(cr, tk.Checkbutton, text="추가 설정", variable=av,
                       command=lambda ii=i: self._seq_adv(ii))
            if s.get("adv"):
                others = [k for k in range(n) if k != i]
                cbx = ttk.Combobox(cr, values=["조건 가져오기"] + [steps_ko[k] for k in others],
                                   state="readonly", width=12, font=(FONT, 9))
                cbx.current(0)
                cbx.pack(side="left", padx=(6, 0))
                cbx.bind("<<ComboboxSelected>>",
                         lambda _e, ii=i, w=cbx, o=list(others):
                             self._seq_cond_copy(ii, o[w.current() - 1])
                             if w.current() > 0 else None)
                ttk.Button(cr, text="조건 비우기", width=10,
                           command=lambda ii=i: self._seq_cond_reset(ii)).pack(side="left",
                                                                              padx=3)
                ttk.Label(cr, text="다른 단계의 조건을 이 단계로 가져옵니다", font=(FONT, 9),
                          foreground="#999").pack(side="left", padx=4)

    def _seq_pick_method(self, i, cb, ids):
        k = cb.current()
        if 0 <= k < len(ids):
            self._seq_set(i, "method", ids[k])

    def _seq_act(self, parent, i, ko, table, akey, skey, steps_ko):
        """성공/실패 행동 한 벌 — 「몇 단계로」일 때만 단계 콤보가 뜬다."""
        s = self.sq_steps[i]
        # 🔴 **콤보에 없는 값이면 자료 쪽을 고친다.** 그냥 첫 칸을 보여 주면 화면과 실제가
        #    어긋난다 — 「다음 단계」라고 적혀 있는데 되풀이가 도는 식이다
        if s[akey] not in [a for a, _k in table]:
            s[akey] = table[0][0]
        f = ttk.Frame(parent)
        f.pack(side="right", padx=(8, 0))
        if s[akey] == "goto":
            sb = ttk.Combobox(f, values=steps_ko, state="readonly", width=6,
                              font=(FONT, 9))
            sb.current(s[skey] if 0 <= s[skey] < len(steps_ko) else 0)
            sb.pack(side="right", padx=(2, 0))
            sb.bind("<<ComboboxSelected>>",
                    lambda _e, ii=i, c=sb, kk=skey: self._seq_set(ii, kk, c.current()))
        ab = ttk.Combobox(f, values=[k2 for _a, k2 in table], state="readonly",
                          width=8, font=(FONT, 9))
        ab.set(dict(table).get(s[akey], table[0][1]))
        ab.pack(side="right")
        ab.bind("<<ComboboxSelected>>",
                lambda _e, ii=i, c=ab, t=list(table), kk=akey:
                    self._seq_pick_act(ii, c, t, kk))
        ttk.Label(f, text=ko, font=(FONT, 9), foreground="#666").pack(side="right", padx=3)

    def _seq_pick_act(self, i, cb, table, key):
        k = cb.current()
        if 0 <= k < len(table):
            self._seq_set(i, key, table[k][0])
        self.seq_redraw()

    def _seq_cond_row(self, box, i, path, j, c, depth=0):
        """조건 한 줄. **묶음이면 머리줄을 그리고 안의 조건을 한 칸 더 들여쓴다.**

        ⚠ 들여쓰기가 늘면 콤보가 오른쪽으로 밀린다. 줄 끝이 창 밖으로 안 나가게
          **들여쓴 만큼 콤보를 줄인다** (AP장 · 폭은 늘 이렇게 지킨다).
        """
        ind = 24 + depth * 22
        if c["kind"] == "group":
            g = ttk.Frame(box, padding=(ind, 2, 0, 0))
            g.pack(fill="x")
            tk.Label(g, text="묶음", font=(FONT, 9, "bold"), bg="#E4EAF4",
                     relief="ridge", bd=1, padx=5).pack(side="left")
            ttk.Label(g, text="안에서 몇 개 채우면", font=(FONT, 9),
                      foreground="#666").pack(side="left", padx=(6, 3))
            ge = ttk.Entry(g, width=4, font=(FONT, 10))
            ge.insert(0, "" if c.get("count") is None else str(c["count"]))
            ge.pack(side="left")
            ge.bind("<KeyRelease>",
                    lambda _e, cc=c, w=ge: cc.__setitem__("count", self._seq_num(w.get())))
            ttk.Label(g, text="(비우면 전부 · 1이면 「이거나」)", font=(FONT, 9),
                      foreground="#999").pack(side="left", padx=3)
            ttk.Button(g, text="조건 추가", width=9,
                       command=lambda ii=i, pp=path + (j,):
                           self._seq_cond_add(ii, pp)).pack(side="left", padx=(8, 0))
            # 묶음 안의 묶음. ⚠ 너무 깊어지면 줄이 읽을 수 없어져 단추를 안 낸다
            if depth + 1 < SEQ_MAX_DEPTH:
                ttk.Button(g, text="묶음 추가", width=9,
                           command=lambda ii=i, pp=path + (j,):
                               self._seq_group_add(ii, pp)).pack(side="left", padx=(3, 0))
            ttk.Button(g, text="✕", width=2,
                       command=lambda ii=i, pp=path, jj=j:
                           self._seq_cond_del(ii, pp, jj)).pack(side="left", padx=4)
            for k, cc in enumerate(c.get("conds") or ()):
                self._seq_cond_row(box, i, path + (j,), k, cc, depth + 1)
            return
        r = ttk.Frame(box, padding=(ind, 1, 0, 1))
        r.pack(fill="x")
        ttk.Label(r, text="조건", font=(FONT, 9), foreground="#666").pack(side="left")
        vals = self._seq_cond_values()
        cur = (dict(SEQ_COUNT_KO).get(c.get("key"), "") if c["kind"] == "count"
               else next((self._seq_mod_label(m) for m in self.sq_mods
                          if m["family"] == c.get("key") and m["gen"] == c.get("gen")), ""))
        cb = SearchCombo(r, values=vals, width=max(22, 40 - depth * 3), font=(FONT, 9))
        self._wide_list(cb, 640)        # 묶음이 깊어지면 칸이 좁아진다 — 목록만 넓힌다
        cb.set(cur)
        cb.pack(side="left", padx=(3, 0))
        cb.bind("<<ComboboxSelected>>",
                lambda _e, ii=i, pp=path, jj=j, w=cb:
                    self._seq_cond_pick(ii, pp, jj, w.get()))
        if c["kind"] == "count":
            for lab, key in (("최소", "cmin"), ("최대", "cmax")):
                ttk.Label(r, text=lab, font=(FONT, 9),
                          foreground="#666").pack(side="left", padx=(6, 2))
                e = ttk.Entry(r, width=4, font=(FONT, 10))
                e.insert(0, "" if c.get(key) is None else str(c[key]))
                e.pack(side="left")
                e.bind("<KeyRelease>",
                       lambda _e, cc=c, kk=key, w=e: cc.__setitem__(kk,
                                                                    self._seq_num(w.get())))
        else:
            ttk.Label(r, text="티어 이상 (비우면 아무 티어나)", font=(FONT, 9),
                      foreground="#666").pack(side="left", padx=(6, 2))
            e = ttk.Entry(r, width=4, font=(FONT, 10))
            e.insert(0, "" if c.get("tier") is None else str(c["tier"]))
            e.pack(side="left")
            e.bind("<KeyRelease>",
                   lambda _e, cc=c, w=e: cc.__setitem__("tier", self._seq_num(w.get())))
        ttk.Button(r, text="✕", width=2,
                   command=lambda ii=i, pp=path, jj=j:
                       self._seq_cond_del(ii, pp, jj)).pack(side="left", padx=4)

    def seq_preset(self):
        """**본보기** — 저쪽 「Alt, Aug, Regal」이다 (지어낸 순서가 아니다).

        변화의 오브로 굴려 원하는 접두가 나오면 제왕의 오브로 레어를 만든다.
        안 나오면 빈 접두 자리가 있는지 보고, 있으면 확장으로 하나 더,
        없으면 정제 → 진화로 되돌려 다시 굴린다.

        🔴 **맨 앞에 진화의 오브를 하나 더 넣었다.** 저쪽 본보기는 변화의 오브로 시작하는데
           우리는 늘 **일반 아이템**에서 출발하므로 그대로 두면 1단계에서 곧바로
           「매직 아이템에만 씁니다」로 멈춘다 (지어낸 것이 아니라 시작 상태가 다른 것이다).
        """
        pre = next((m for m in self.sq_mods if m["gen"] == "prefix"), None)
        cond = ([{"kind": "mod", "key": pre["family"], "gen": "prefix", "tier": None}]
                if pre else [])
        S = self._seq_blank
        st = []
        s = S(); s.update(method="transmute", auto=True, on_ok="continue")
        st.append(s)                                            # 1 진화
        # ⚠ 실패 쪽에 「다음 단계」는 없다 — 저쪽 ON FAILURE 는 되풀이·처음부터·몇 단계로
        #   셋뿐이다. 콤보에 없는 값을 넣으면 **화면과 실제가 어긋난다**
        s = S(); s.update(method="alteration", conds=[dict(x) for x in cond], count=1,
                          auto=not cond, on_ok="goto", ok_step=6,
                          on_fail="goto", fail_step=2)
        st.append(s)                                            # 2 변화
        s = S(); s.update(cat="check", method="", auto=False,
                          conds=[{"kind": "count", "key": "open_prefix",
                                  "cmin": 1, "cmax": None}],
                          on_ok="continue", on_fail="goto", fail_step=4)
        st.append(s)                                            # 3 빈 접두 자리?
        s = S(); s.update(method="augmentation", conds=[dict(x) for x in cond], count=1,
                          auto=not cond, on_ok="goto", ok_step=6,
                          on_fail="goto", fail_step=4)
        st.append(s)                                            # 4 확장
        s = S(); s.update(method="scour", auto=True, on_ok="continue")
        st.append(s)                                            # 5 정제
        s = S(); s.update(method="transmute", auto=True, on_ok="goto", ok_step=1)
        st.append(s)                                            # 6 진화 → 2단계로
        s = S(); s.update(method="regal", auto=True, on_ok="end")
        st.append(s)                                            # 7 제왕
        self.sq_steps = st
        self.sq_res = None
        self.seq_redraw()
        self.sq_note.config(text=self._clip(
            "본보기를 넣었습니다 — 변화·확장·제왕 (craftofexile 의 「Alt, Aug, Regal」)"
            + ("  원하는 접두: %s" % pre["text"] if pre else ""), self.sq_note_w - 6))

    # ── 돌리기 ────────────────────────────────────────────────────────
    def seq_mode(self):
        for p in (self.sq_pane_seq, self.sq_pane_res, self.sq_pane_item,
                  self.sq_pane_txt):
            p.pack_forget()
        m = self.sq_mode.get()
        if m == "순서":
            self.sq_pane_seq.pack(fill="both", expand=True)
        elif m == "결과":
            self.sq_pane_res.pack(fill="both", expand=True)
            self.seq_fill_result()
        elif m == "아이템":
            self.sq_pane_item.pack(fill="both", expand=True)
            self.seq_fill_items()
        else:
            self.sq_pane_txt.pack(fill="both", expand=True)
            self.seq_fill_text()

    def seq_stop(self):
        self.sq_run = False

    def _seq_build(self):
        """화면의 순서를 **로직이 아는 꼴**로 옮긴다 → (steps, 왜 안 되나)."""
        import poe_craft as C
        out = []
        for i, s in enumerate(self.sq_steps):
            if s["cat"] != "check" and not s["method"]:
                return None, "%d단계에 방법이 없습니다" % (i + 1)
            opt = None
            if s["cat"] in ("essence", "bench"):
                rows = self.sq_ess_all if s["cat"] == "essence" else self.sq_bench_all
                if not (0 <= s["mat"] < len(rows)):
                    return None, "%d단계의 재료를 고르십시오" % (i + 1)
                m = self._seq_mat_mod(s)
                if m is None:
                    return None, "%d단계의 재료 모드를 못 읽었습니다" % (i + 1)
                opt = {"mod": m}
            if s["cat"] == "catalyst":
                # 촉매는 모드가 아니라 **갈래**를 넘긴다 (퀄리티 유형)
                if not (0 <= s["mat"] < len(self.sq_cat_all)):
                    return None, "%d단계의 촉매를 고르십시오" % (i + 1)
                opt = {"kind": self.sq_cat_all[s["mat"]]["en"]}
            if s["cat"] == "fossil" and not getattr(self, "sm_fossils", None):
                return None, "화석을 시뮬레이터 탭 「공명기」 창에서 먼저 담으십시오"
            # 🔴 **빈 묶음은 늘 거짓이라 단계가 영영 실패한다.** 돌리기 전에 막는다
            #    (저쪽도 「Configuration Error」로 먼저 잡아 준다).
            #    ⚠ **안쪽까지 되짚어 본다** — 묶음 안의 묶음이 빈 경우도 똑같이 막힌다
            if self._seq_empty_group(s["conds"]):
                return None, "%d단계의 빈 묶음을 채우거나 지우십시오" % (i + 1)
            conds = [self._seq_mkcond(c) for c in s["conds"]]
            out.append(C.Step(method=("" if s["cat"] == "check" else s["method"]),
                              opt=opt, conds=conds, count=s["count"],
                              auto=bool(s["auto"]) or not conds,
                              on_ok=s["on_ok"], ok_step=s["ok_step"],
                              on_fail=s["on_fail"], fail_step=s["fail_step"],
                              label=self._seq_label(s)))
        return out, ""

    def _seq_empty_group(self, conds):
        """빈 묶음이 **어디 깊이에든** 있나."""
        for c in conds:
            if c["kind"] != "group":
                continue
            if not c.get("conds") or self._seq_empty_group(c["conds"]):
                return True
        return False

    def _seq_mkcond(self, c):
        """화면의 조건 하나 → 로직의 `Cond`. **묶음이면 안쪽까지 되짚어 만든다.**"""
        import poe_craft as C
        if c["kind"] == "group":
            return C.Cond(kind="group", count=c.get("count"),
                          conds=[self._seq_mkcond(x) for x in (c.get("conds") or ())])
        return C.Cond(kind=c["kind"], key=c.get("key", ""), gen=c.get("gen"),
                      tier=c.get("tier"), cmin=c.get("cmin"), cmax=c.get("cmax"))

    def _seq_mat_mod(self, s):
        rows = self.sq_ess_all if s["cat"] == "essence" else self.sq_bench_all
        try:
            import poe_db as PDB
            con = PDB.connect()
            m = PDB.mod_row(con, rows[s["mat"]]["mod_id"])
            con.close()
            return m
        except Exception:
            return None

    def _seq_label(self, s):
        """비용을 셀 때 쓰는 열쇠이자 **표에 적는 이름**이다 (재료까지 적는다)."""
        if s["cat"] == "check":
            return SEQ_CHECK
        nm = self.sim_ko.get(s["method"], s["method"])
        if s["cat"] == "essence" and 0 <= s["mat"] < len(self.sq_ess_all):
            return "%s (%s)" % (nm, self.sq_ess_all[s["mat"]]["essence_ko"])
        if s["cat"] == "bench" and 0 <= s["mat"] < len(self.sq_bench_all):
            t = (self.sq_bench_all[s["mat"]]["text_ko"] or "").replace("\n", " · ")
            return "%s (%s)" % (nm, t[:22])
        if s["cat"] == "catalyst" and 0 <= s["mat"] < len(self.sq_cat_all):
            c = self.sq_cat_all[s["mat"]]
            return c["ko"] or c["en"]
        if s["cat"] == "fossil" and getattr(self, "sm_fossils", None):
            return "%s (%s)" % (nm, "+".join(f["ko"] or f["en"] for f in self.sm_fossils))
        return nm

    def seq_start(self):
        """순서를 몇 번이고 돌린다. **멈춤 단추가 듣게** 사이사이 화면을 갱신한다."""
        import poe_craft as C
        import random
        if self.sq_run:
            return
        if not self.sq_steps:
            self.sq_note.config(text="단계가 없습니다")
            return
        steps, why = self._seq_build()
        if steps is None:
            self.sq_note.config(text=why)
            return
        if self.sq_pool is None or self.sq_item0 is None:
            self.sq_note.config(text="기본형을 먼저 고르십시오")
            return
        try:
            runs = max(1, min(200000, int(self.sq_runs.get())))
        except ValueError:
            runs = 1000
        b = self._seq_base()
        ilvl = self._seq_ilvl()
        rules = self.sq_rules
        try:
            import poe_db as PDB
            con = PDB.connect()
            proto = C.make_item(con, b["en"], rules, ilvl=ilvl, rarity=C.NORMAL,
                                quality=self._seq_quality())
            con.close()
        except Exception as e:
            self.sq_note.config(text="읽지 못했습니다: %s" % type(e).__name__)
            return

        def new_item():
            # ⚠ **매번 새 아이템**이어야 한다 (앞 결과가 쌓이면 확률이 통째로 틀린다).
            #   자료를 다시 읽지 않으려고 견본을 얕게 베낀다
            it = C.Item(base=proto.base, cls_en=proto.cls_en, tags=list(proto.tags),
                        ilvl=proto.ilvl, rarity=C.NORMAL, rules=rules,
                        implicits=list(proto.implicits), quality=proto.quality)
            return it

        self.sq_run = True
        self.sq_go.config(state="disabled")
        self.sq_stop_b.config(state="normal")
        self.sq_mode.set("결과")
        self.seq_mode()

        # 🔴 **시간으로 끊는다** (DI장 · 사용자 지적 — 「가끔 이렇게 먹통 된다」).
        #    예전에는 **200판마다** 화면을 갱신했는데, 한 판이 무거우면(400수까지 돈다)
        #    그 사이가 몇 초씩 벌어져 윈도우가 **「응답 없음」**을 붙인다.
        #    판 수가 아니라 **지난 시간**으로 끊으면 판이 무겁든 가볍든 같은 간격이 된다.
        #    ⚠ `update()` 는 값이 비싸다 — 0.12초보다 자주는 안 부른다
        import time
        last = [time.time()]

        def tick(n, total):
            now = time.time()
            if now - last[0] >= 0.12 or n == total:
                last[0] = now
                self.sq_note.config(text="%s / %s 번 돌렸습니다"
                                         % (format(n, ","), format(total, ",")))
                self.update()
            return self.sq_run

        try:
            self.sq_res = C.run_many(steps, new_item, self.sq_pool,
                                     random.Random(), runs=runs, keep=20,
                                     on_step=tick)
        finally:
            self.sq_run = False
            self.sq_go.config(state="normal")
            self.sq_stop_b.config(state="disabled")
        self.sq_res["labels"] = [self._seq_label(s) for s in self.sq_steps]
        self.seq_fill_result()

    # ── 결과 ──────────────────────────────────────────────────────────
    # ⛔ **`seq_cost_of()` 는 없앴다** (DD장) — 단계마다의 카오스 값을 세던 자리다.
    #    화폐 시세는 리그 내내 움직여서 그 숫자가 곧 거짓이 된다 (사용자 지적).
    #    대신 **하나 얻는 데 몇 개**를 적는다 — 그 값은 시세와 상관이 없다.

    def seq_fill_result(self):
        tv, tc = self.sq_tv_step, self.sq_tv_cost
        tv.delete(*tv.get_children())
        tc.delete(*tc.get_children())
        r = self.sq_res
        if not r:
            self.sq_note.config(text="아직 안 돌렸습니다 — 「돌린다」를 누르십시오")
            return
        # ── 단계별 ──
        wide = 0
        for i, s in enumerate(self.sq_steps):
            tried = r["tried"].get(i, 0)
            passed = r["passed"].get(i, 0)
            pct = (100.0 * passed / tried) if tried else 0.0
            cond = ("늘 성공" if (s["auto"] or not s["conds"])
                    else " · ".join(self._seq_cond_ko(c) for c in s["conds"]))
            # 🔴 **「몇 개 채우면 성공」을 여기에도 적는다** (DG장 · 사용자 지적).
            #    조건 둘을 ` · ` 로만 이어 놓으면 **둘 다 맞아야 하는 것처럼 읽힌다** —
            #    실제로는 그 칸이 1이면 **하나만 맞아도 성공**이다 (묶음 안에서는 이미
            #    「이거나 / 이면서」로 적어 주고 있었는데 맨 바깥 줄만 안 적고 있었다)
            if not s["auto"] and len(s["conds"]) > 1:
                cond = ("(%s) 중 %d개" % (cond, s["count"])) if s["count"] \
                    else ("(%s) 전부" % cond)
            wide = max(wide, self._f10.measure(cond))
            tv.insert("", "end", iid=str(i), values=[
                i + 1, self._seq_label(s), format(tried, ","), format(passed, ","),
                "%.3f%%" % pct,
                ("%.1f" % (float(tried) / passed)) if passed else "—", cond])
        self._fit_last(tv, SEQ_STEP_COLS, wide)
        # ── 하나 얻는 데 쓰는 재료 (평균 몇 개) ──
        # 🔴 **카오스·디바인 값은 안 적는다** (DD장 · 사용자 지적) — 시세가 계속 바뀐다.
        #    「몇 개」는 굴린 결과에서 나온 값이라 시세와 상관없이 늘 맞다
        ok = r["ok"] or 0
        # 🔴 **같은 화폐를 쓰는 단계가 둘이면 이름도 같다** (본보기의 진화의 오브가 그렇다).
        #    `used` 는 이름으로 이미 합쳐 놓았으므로 여기서 이름을 겹쳐 세면 **개수가
        #    두 배**가 된다. 차례는 지키고 겹치는 것만 뺀다
        names = list(r["labels"]) if "labels" in r else sorted(r["used"])
        names = [x for k, x in enumerate(names) if x not in names[:k]]
        n_tot = 0.0
        last = None
        for name in names:
            n = r["used"].get(name, 0)
            if not n:
                continue
            each = (float(n) / ok) if ok else 0.0
            n_tot += each
            last = tc.insert("", "end", values=[name, "%.3f" % each,
                                                format(n, ",")])
        last = tc.insert("", "end", tags=("sum",), values=[
            "하나 얻는 데 (평균)", "%.3f" % n_tot, ""])
        # 🔴 **합계 줄이 늘 보이게 맞춘다** — 표 자리를 줄여 놓았고 합계가 맨 아래다
        if last is not None:
            tc.see(last)
        rate = (100.0 * ok / r["runs"]) if r["runs"] else 0.0
        cap = r["why"].get("capped", 0)
        bits = ["%s번 중 %s번 성공 (%.2f%%)" % (format(r["runs"], ","),
                                            format(ok, ","), rate)]
        if n_tot:
            bits.append("하나에 재료 평균 %.1f개" % n_tot)
        if cap:
            bits.append("안 끝나서 자른 것 %d번" % cap)
            # 🔴 **자른 판이 성공보다 많으면 「하나에 몇 개」가 부풀어 오른다** (DH장).
            #    자른 판은 더 돌렸으면 성공했을 수도 있는데, 거기까지 쓴 재료는 이미
            #    합계에 들어가 있기 때문이다. 그대로 읽으면 「하나에 15만 개」가 된다
            if ok and cap > ok:
                # ⚠ **어느 쪽으로 틀리는지는 정해져 있지 않다** — 자른 판의 재료는
                #   합계에 들었는데 성공은 안 세어져 **부풀고**, 성공이 운 좋게 몇 번
                #   더 나오면 **줄어든다.** 그래서 「부풀었다」로 단정하지 않는다
                bits.append("⚠ 자른 판이 성공보다 많습니다 — 재료 평균은 어림값입니다"
                            " (성공 %d번으로 낸 값)" % ok)
            elif not ok:
                bits.append("⚠ 한 번도 못 끝냈습니다 — 「몇 번」을 늘리거나 조건을 푸십시오")
        stuck = sum(v for k, v in r["why"].items()
                    if k not in ("done", "end", "capped"))
        if stuck:
            bits.append("못 쓰는 화폐를 만나 멈춘 것 %d번" % stuck)
            # 🔴 **여기가 사용자를 물었던 자리다** (DH장) — 10만 번 돌려 0번 성공인데
            #    까닭이 「조합이 드물어서」가 아니라 **1단계에서 막혀서**였다.
            #    무엇이 막았는지까지 적어 준다
            why_ko = [self.sim_why(k) for k, v in sorted(r["why"].items(),
                                                        key=lambda x: -x[1])
                      if k not in ("done", "end", "capped") and v]
            if why_ko:
                bits.append("막힌 까닭 — %s" % why_ko[0])
        self.sq_note.config(text=self._clip(" · ".join(bits), self.sq_note_w - 6))

    # ⛔ **`_seq_run_costs()` 도 없앴다** (DD장) — 「제일 싼 제작·제일 비싼 제작」을
    #    카오스로 내던 자리다. 값이 시세라 곧 거짓이 된다.

    def _seq_cond_ko(self, c):
        """조건 하나를 사람이 읽는 글로. **묶음은 괄호로 묶어 적는다.**

        「몇 개」에 따라 잇는 말이 달라진다 — 그래야 괄호를 만든 뜻이 글에도 남는다.

            1개면       (냉기 저항 **이거나** 화염 저항)
            전부면      (생명력 **이면서** 냉기 저항)
            그 사이면   (셋 중 2개: 생명력 · 냉기 저항 · 화염 저항)
        """
        if c["kind"] == "group":
            inner = [self._seq_cond_ko(x) for x in (c.get("conds") or ())]
            if not inner:
                return "(빈 묶음)"
            want = c.get("count")
            if want == 1:
                return "(" + " 이거나 ".join(inner) + ")"
            if want is None or want >= len(inner):
                return "(" + " 이면서 ".join(inner) + ")"
            return "(%d개 중 %d개: %s)" % (len(inner), want, " · ".join(inner))
        if c["kind"] == "count":
            ko = dict(SEQ_COUNT_KO).get(c.get("key"), c.get("key"))
            lo, hi = c.get("cmin"), c.get("cmax")
            if lo is not None and hi is not None:
                return "%s %d~%d" % (ko, lo, hi)
            if lo is not None:
                return "%s %d 이상" % (ko, lo)
            if hi is not None:
                return "%s %d 이하" % (ko, hi)
            return ko
        txt = next((m["text"] for m in self.sq_mods
                    if m["family"] == c.get("key") and m["gen"] == c.get("gen")),
                   c.get("key"))
        gen = "접두" if c.get("gen") == "prefix" else "접미"
        t = c.get("tier")
        return "%s %s%s" % (gen, txt, (" T%d 이상" % t) if t else "")

    def seq_fill_items(self):
        tv = self.sq_tv_item
        tv.delete(*tv.get_children())
        r = self.sq_res
        if not r or not r.get("items"):
            return
        import poe_craft as C
        wide, n = 0, 0
        for k, it in enumerate(r["items"]):
            # ⚠ 퀄리티도 적는다 — 촉매를 스무 번 바르는 순서를 돌려 놓고 만들어진 아이템에
            #   아무 표시가 없으면 「발라지긴 한 건가」가 된다 (상태줄과 같은 처리)
            head = "접두 %d · 접미 %d" % (len(it.prefixes), len(it.suffixes))
            if it.quality:
                ko = next((c["ko"] or c["en"] for c in getattr(self, "sq_cat_all", [])
                           if c["en"] == it.qual_kind), "")
                head += "   퀄리티 %d%%%s" % (it.quality, (" · " + ko) if ko else "")
            tv.insert("", "end", iid="h%d" % k, tags=("head",),
                      values=[k + 1, "아이템", "", "", head])
            for t in it.enchants:                       # 인챈트가 위다 (DT장)
                n += 1
                txt = (t or "").replace("\n", " · ")
                wide = max(wide, self._f10.measure(txt))
                tv.insert("", "end", iid="r%d" % n, tags=("implicit",),
                          values=["", "인챈트", "", "기본형", txt])
            for t in it.implicits:
                n += 1
                txt = (t or "").replace("\n", " · ")
                wide = max(wide, self._f10.measure(txt))
                tv.insert("", "end", iid="r%d" % n, tags=("implicit",),
                          values=["", "고정 속성", "", "기본형", txt])
            for gen, mods in ((C.PREFIX, it.prefixes), (C.SUFFIX, it.suffixes)):
                for m in mods:
                    n += 1
                    txt = (m.get("text_ko") or "").replace("\n", " · ")
                    wide = max(wide, self._f10.measure(txt))
                    tv.insert("", "end", iid="r%d" % n,
                              tags=(("suffix",) if gen == C.SUFFIX else ()),
                              values=["", "접두" if gen == C.PREFIX else "접미",
                                      ("T%d / %d" % (m["tier"], m["tier_max"]))
                                      if m.get("tier") else "",
                                      m.get("name_ko") or "", txt])
        self._fit_last(tv, SEQ_ITEM_COLS, wide)

    def seq_fill_text(self):
        """**사람이 읽는 차례.** 저쪽 Instructions 그대로다 — 인게임에서 보고 따라 한다."""
        t = self.sq_txt
        t.configure(state="normal")
        t.delete("1.0", "end")
        b = self._seq_base()
        if b is not None:
            t.insert("end", "%s (아이템 레벨 %d)\n"
                            % (b["ko"] or b["en"], self._seq_ilvl()))
            inf = self.seq_influences()
            if inf:
                t.insert("end", "영향력: %s\n"
                                % " + ".join(dict(INFLUENCES).get(x, x) for x in inf))
            t.insert("end", "\n")
        if not self.sq_steps:
            t.insert("end", "단계가 없습니다.\n")
        for i, s in enumerate(self.sq_steps):
            if s["cat"] == "check":
                t.insert("end", "%d. 아이템을 살펴본다\n" % (i + 1))
            else:
                nm = self._seq_label(s)
                t.insert("end", "%d. %s%s 쓴다\n"
                                % (i + 1, nm, self._josa(nm, "을", "를")))
            if s["auto"] or not s["conds"]:
                if s["on_ok"] == "end":
                    t.insert("end", "     여기서 끝난다\n")
                elif s["on_ok"] == "goto":
                    t.insert("end", "     그리고 %d단계로 간다\n" % (s["ok_step"] + 1))
            else:
                want = (len(s["conds"]) if s["count"] is None else s["count"])
                t.insert("end", "     다음 %d개 중 %d개를 채웠나 —\n"
                                % (len(s["conds"]), want))
                for c in s["conds"]:
                    t.insert("end", "       · %s\n" % self._seq_cond_ko(c))
                t.insert("end", "     채웠으면 %s\n" % self._seq_act_ko(s, True))
                t.insert("end", "     못 채웠으면 %s\n" % self._seq_act_ko(s, False))
            t.insert("end", "\n")
        t.configure(state="disabled")

    @staticmethod
    def _josa(word, with_batchim, without):
        """받침에 맞는 조사를 고른다 — 「오브**를**」 · 「공명기**를**」 · 「장막**을**」.

        ⚠ 이름 끝이 괄호일 수 있다 (「에센스 (비탄의 에센스)」). **뒤에서부터 첫 한글**을
          찾아 받침을 본다. 한글이 없으면 받침 없는 쪽으로 적는다.
        """
        for ch in reversed(word or ""):
            if "가" <= ch <= "힣":
                return with_batchim if (ord(ch) - 0xAC00) % 28 else without
        return without

    @staticmethod
    def _seq_act_ko(s, ok):
        a = s["on_ok"] if ok else s["on_fail"]
        n = (s["ok_step"] if ok else s["fail_step"]) + 1
        return {"continue": "다음 단계로 간다", "end": "여기서 끝난다",
                "goto": "%d단계로 간다" % n, "loop": "같은 것을 다시 한다",
                "restart": "1단계부터 다시 한다"}.get(a, a)

    def _make_tree(self, parent, cols, name, hscroll=False):
        """표 하나. `hscroll` 은 **가로 스크롤 막대** — 맨 끝 열이 창보다 길 때 쓴다.

        ⚠ 가로 막대를 **먼저** 붙여야 한다. `expand=True` 인 것을 먼저 붙이면 그것이
          남는 자리를 다 가져가 막대가 설 자리가 없어진다.
        """
        wrap = pane = ttk.Frame(parent)
        wrap.pack(side="top", fill="both", expand=True)
        if hscroll:
            hsb = ttk.Scrollbar(wrap, orient="horizontal")
            hsb.pack(side="bottom", fill="x")
            inner = ttk.Frame(wrap)
            inner.pack(side="top", fill="both", expand=True)
        else:
            hsb, inner = None, wrap
        wrap = inner
        tv = ttk.Treeview(wrap, columns=[c[0] for c in cols],
                          show="headings", selectmode="browse", height=7)
        if hsb is not None:
            hsb.configure(command=tv.xview)
            tv.configure(xscrollcommand=hsb.set)
            # 창 크기가 바뀌면 맨 끝 열을 다시 잰다 (`_fit_last` 설명)
            # ⚠ 이 표는 **나무로도 쓴다** (접두·접미 화면). 그때는 늘리는 칸이 다르다
            tv.bind("<Configure>", lambda _e, t=tv: (
                self._coe_fit(t) if getattr(t, "_coe_ready", None)
                else (self._fit_last(t, t._cols_src)
                      if getattr(t, "_cols_src", None) else None)))
        tv._name = name
        # 🔴 **이 표가 든 바깥 칸을 붙들어 둔다** (EL장) — `pack(before=…)` 은
        #    **형제**를 가리켜야 한다. `tv.master` 는 가로 막대 때문에 한 겹 더 깊어서
        #    그걸로 `before` 를 주면 라벨이 **표 안으로 들어가 표 밑에 깔린다.**
        #    제작 탭 머리글(「접두 208」)이 그래서 여태 안 보이고 있었다
        tv._pane = pane
        for key, label, wd, anc, _e in cols:
            tv.heading(key, text=label,
                       command=lambda k=key, t=tv: self.sort_by(t, k))
            tv.column(key, width=wd, anchor=anc, stretch=False)
        tv.tag_configure("input", background="#FFFDE7")
        tv.tag_configure("bad", foreground="#C00000")
        # 화폐 교환소에서 못 바꾸는 줄 — 지우지는 않는다. 웹 거래소에서는 팔리기 때문이다
        tv.tag_configure("market", background="#F0F0F0", foreground="#666666")
        vsb = ttk.Scrollbar(wrap, orient="vertical", command=tv.yview)
        tv.configure(yscrollcommand=vsb.set)
        tv.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")
        tv._cols = cols
        tv.bind("<Double-1>", lambda e, t=tv: self.begin_edit(e, t))
        return tv

    def _field(self, parent, label, width, default=""):
        ttk.Label(parent, text=label).pack(side="left", padx=(6, 3))
        e = ttk.Entry(parent, width=width)
        e.insert(0, default)
        e.pack(side="left")
        return e

    # ── 거래처 ─────────────────────────────────────────────────────────
    VENUE_ALL = "거래처 전체"
    VENUE_PICK = [(VENUE_ALL, None), ("화폐 교환소", "exchange"), ("웹 거래소", "market")]

    def _venue_combo(self, bar, tab):
        """거래처 필터 콤보. 두 탭이 각자 하나씩 가진다."""
        ttk.Label(bar, text="거래처", font=(FONT, 9)).pack(side="left", padx=(16, 4))
        var = tk.StringVar(value=self.VENUE_ALL)
        setattr(self, "venue_var_" + tab, var)
        cb = ttk.Combobox(bar, textvariable=var, state="readonly", width=11,
                          font=(FONT, 9), values=[t for t, _v in self.VENUE_PICK])
        cb.pack(side="left")
        cb.bind("<<ComboboxSelected>>", lambda _e: self.refresh())

    def venue_filter(self, tab, row):
        """이 줄이 그 탭의 거래처 콤보를 통과하나."""
        var = getattr(self, "venue_var_" + tab, None)
        if var is None:
            return True
        want = dict(self.VENUE_PICK).get(var.get())
        if want is None:
            return True
        return self.venue.get(row.get("id") or "") == want

    @staticmethod
    def _load_venue():
        """웹 거래소 id → 'exchange' | 'market'.

        DB 나 trade_venue 표가 없어도 앱은 그대로 돌아야 한다 (열이 「-」로 빌 뿐).
        """
        try:
            import poe_db as PDB
            con = PDB.connect()
            m = PDB.venue_map(con)
            con.close()
            return m
        except Exception:
            return {}

    def venue_of(self, row):
        """한 줄의 거래처. **둘 중 하나만** 적는다 — 둘 다인 품목은 없다."""
        v = self.venue.get(row.get("id") or "")
        if not v:
            return "-"
        return "화폐 교환소" if v == "exchange" else "웹 거래소"

    # ── 계산 ───────────────────────────────────────────────────────────
    @staticmethod
    def match(row, kw):
        """검색어가 이 줄에 걸리나. 품목명·웹 거래소 id 어느 쪽이든 통과."""
        return (kw in row["name"].lower()
                or kw in str(row.get("id", "")).lower())

    # ── 정렬 ───────────────────────────────────────────────────────────
    def sort_by(self, tv, key):
        """헤더 클릭 — 오름차순 → 내림차순 → 원래 순서 로 돈다.

        ⚠ 줄 번호(iid)는 **언제나 self.rows 의 번호**다. 편집·삭제·뒤집기가
           그 번호로 줄을 찾으므로, 정렬은 그리는 순서만 바꾸고 번호는 안 건드린다.
        """
        cur = self._sort.get(tv._name)
        if cur and cur[0] == key:
            self._sort[tv._name] = None if cur[1] else (key, True)
        else:
            self._sort[tv._name] = (key, False)
        {"uniq": self.uniq_refresh, "craft": self.craft_refresh,
         "craft2": self.craft_refresh, "card": self.card_refresh,
         "gem": self.gem_refresh}.get(tv._name, self.refresh)()

    def _mark_headers(self, tv):
        st = self._sort.get(tv._name)
        for key, label, _w, _a, _e in tv._cols:
            mark = ("  ▼" if st[1] else "  ▲") if st and st[0] == key else ""
            tv.heading(key, text=label + mark)

    def _sort_key(self, key, dv, desc=False):
        """열별 정렬 값.

        표시 문자열이 아니라 **숫자 그대로** 정렬한다.
        「1,133」 같은 문자열로 정렬하면 자릿수가 섞여 순서가 엉킨다.

        `desc` 는 「요청」처럼 **일부만 뒤집어야 하는 열** 때문에 받는다.
        """
        def k(d):
            _i, row, c, bb, _sc, _sr = d
            if key == "name":
                return row["name"]
            if key == "base":
                return row.get("base", BASE_CHAOS)
            if key == "venue":
                # 화폐 교환소에서 바꿀 수 있는 것을 먼저 (▲ 기준)
                return {"exchange": 0, "market": 1}.get(self.venue.get(row.get("id") or ""), 2)
            if key == "chaos_ratio":
                # 「요청」은 값이 클수록 비싼 화폐다 (요청 9.42 : 보유 1 = 1개에 9.42 카오스).
                # 다만 기준이 다르면 그대로 견줄 수 없으므로 **기준으로 먼저 묶는다.**
                #     기준 화폐  디바인 → 카오스 → 그 외   ← ▲▼ 와 무관하게 고정
                #     그 안에서  요청을 숫자로            ← ▲▼ 로 뒤집는 건 이쪽만
                # 그룹까지 같이 뒤집히면 ▼ 를 눌러도 제일 비싼 것이 맨 위로 안 온다.
                # sorted(reverse=True) 가 통째로 뒤집으므로 순위 부호를 미리 뒤집어 둔다.
                try:
                    v = float(row.get("chaos", 0) or 0)
                except (TypeError, ValueError):
                    v = 0.0
                rank = BASE_RANK.get(row.get("base", BASE_CHAOS), 3)
                return (-rank if desc else rank, v)
            if key == "per":
                # 「개당 기준」은 곧 단가다. 기준이 섞여 있으면 그대로는 못 견주므로
                # (디바인 기준 1 = 195 카오스인데 카오스 기준 1 = 1 카오스)
                # **카오스로 환산해서** 정렬한다. 제일 싼 것·비싼 것을 한 열로 찾는다.
                if not c:
                    return -1.0
                p = c.get("per", 0) or 0
                return float(p * dv if c["base"] == BASE_DIV else p)
            if key == "bundle":                  # 한 번에 넘기는 개수 = 묶음 크기
                return bb["a"] if bb else -1
            if key == "sell":
                return bb["sell"] if bb else -1
            if key == "got":
                # 기준이 줄마다 다르므로 카오스로 환산해서 견준다.
                # 안 그러면 「5 디바인」이 「89 카오스」보다 작게 잡힌다.
                if not (bb and c):
                    return -1.0
                return float(bb["get"] * dv if c["base"] == BASE_DIV else bb["get"])
            if not c:                            # 환율 오류 줄은 맨 아래로
                return -1
            return c.get(key, -1)
        return k

    def _values(self, tv, row, c, bb):
        """한 줄의 표시 값. 두 탭이 같은 규칙을 쓴다."""
        vals = []
        for k, *_ in tv._cols:
            if k == "name":
                # 🔴 **같은 품목이 기준별로 여러 줄일 때만** 기준을 이름 뒤에 적는다
                #    (EQ장). 계산 탭에는 기준 열이 없어서 안 적으면 **똑같은 이름 두 줄**로
                #    보인다. 늘 적으면 920줄에 군더더기가 붙으므로 겹칠 때만 붙인다
                vals.append("%s (%s)" % (row["name"], c["base"])
                            if self._dup_names.get(row["name"], 0) > 1 else row["name"])
            elif k == "venue":
                vals.append(self.venue_of(row))
            elif k == "bundle":
                vals.append(f"{bb['b']:,} : {bb['a']:,}" if bb else "-")
            elif k == "sell":
                vals.append(f"{bb['sell']:,}" if bb else "0")
            elif k == "got":
                if not bb:
                    vals.append(f"0 {c['base']}")
                else:
                    tail = f"   (시세대로면 {c['get']:,})" if bb["get"] > c["get"] else ""
                    vals.append(f"{bb['get']:,} {c['base']}{tail}")
            else:
                vals.append(fmt(k, c[k]))
        return vals

    def divine_rate(self):
        """디바인 1개가 몇 카오스인지.

        두 가지 형태를 다 인정한다. 인게임에서 어느 방향으로 걸어놨든 맞게 읽힌다.
            「디바인」 행 · 기준 카오스   →  per 가 곧 카오스/디바인
            「카오스」 행 · 기준 디바인   →  per 는 디바인/카오스 이므로 역수
        """
        for r in self.rows:
            nm, bs = r["name"].strip(), r.get("base", BASE_CHAOS)
            rid = r.get("id")
            c = settle(r, 0)            # 비율만 보면 되므로 보유량 무관
            if not c:
                continue
            # 이름이 「신성한 오브」처럼 바뀔 수 있으므로 웹 거래소 id 도 같이 본다
            is_div = (nm == BASE_DIV or rid == "divine")
            is_cha = (nm == BASE_CHAOS or rid == "chaos")
            if is_div and bs == BASE_CHAOS and c["per"] > 0:
                return c["per"]
            if is_cha and bs == BASE_DIV and c["per"] > 0:
                return 1 / c["per"]
        return DIV_FALLBACK

    def refresh(self):
        self.cancel_edit()
        dv = self.divine_rate()
        for tv in (self.calc, self.rate):
            tv.delete(*tv.get_children())

        totals = {BASE_CHAOS: 0.0, BASE_DIV: 0.0}
        t_left = 0
        self.tips = []
        kw = self.rate_q.get().strip().lower() if hasattr(self, "rate_q") else ""
        ckw = self.calc_q.get().strip().lower() if hasattr(self, "calc_q") else ""
        c_total = 0
        # 🔴 기준별로 여러 줄인 품목을 미리 센다 (`_values` 가 이름 뒤에 기준을 붙인다)
        self._dup_names = {}
        for _r in self.rows:
            self._dup_names[_r["name"]] = self._dup_names.get(_r["name"], 0) + 1
        market_held = []     # 보유량은 있는데 화폐 교환소에서는 못 바꾸는 품목
        data = []            # 한 줄씩 계산해 모아둔다. 그리는 건 탭별로 따로 한다
        for i, row in enumerate(self.rows):
            h = held_get(self.held, row)
            c = settle(row, h)
            # 🔴 시장 비율을 그대로 걸면 최소 묶음이 커져 0 이 나오는 일이 잦다.
            #    보유량 안에서 실제로 걸 수 있는 묶음을 직접 찾아 그 값을 보여준다.
            bb = best_bundle(row, h)
            hide_held = self.only_held.get() and h <= 0
            if h > 0 and self.venue.get(row.get("id") or "") == "market":
                market_held.append(row["name"])
            if not hide_held:
                c_total += 1                     # 검색을 안 걸었을 때 보일 줄 수
            skip_calc = (hide_held or (bool(ckw) and not self.match(row, ckw))
                         or not self.venue_filter("calc", row))
            skip_rate = ((bool(kw) and not self.match(row, kw))
                         or not self.venue_filter("rate", row))
            data.append((i, row, c, bb, skip_calc, skip_rate))
            if bb:
                totals[c["base"]] = totals.get(c["base"], 0) + bb["get"]
                t_left += bb["left"]
                if bb["get"] > c["get"]:
                    self.tips.append(
                        f"{row['name']} {bb['b']:,}:{bb['a']:,} 로 걸면 "
                        f"{c['get']:,} → {bb['get']:,}")
            elif c:
                t_left += c["left"]

        # 탭마다 정렬·검색이 다르므로 따로 그린다.
        # iid 는 정렬과 무관하게 항상 self.rows 의 번호다.
        n_shown = {}
        for tv, si in ((self.calc, 4), (self.rate, 5)):
            items = [d for d in data if not d[si]]
            st = self._sort.get(tv._name)
            if st:
                items.sort(key=self._sort_key(st[0], dv, st[1]), reverse=st[1])
            self._mark_headers(tv)
            for i, row, c, bb, _sc, _sr in items:
                if not c:
                    tv.insert("", "end", iid=str(i), tags=("bad",),
                              values=[row["name"]] + ["환율 오류"] * (len(tv._cols) - 1))
                    continue
                # 화폐 교환소에서 못 바꾸는 줄은 흐리게 — 「걸 묶음」을 인게임에 넣을 수 없다
                tag = "input" if self.venue.get(row.get("id") or "") != "market" else "market"
                tv.insert("", "end", iid=str(i), tags=(tag,),
                          values=self._values(tv, row, c, bb))
            n_shown[tv._name] = len(items)
        c_shown, shown = n_shown["calc"], n_shown["rate"]

        # 기준별 소계를 그대로 보여주고, 환산값은 따로 표시한다
        parts = [f"{v:,.0f} {b}" for b, v in totals.items() if v]
        unit = self.unit_var.get()
        conv = 0.0
        # 🔴 카오스·디바인 말고 다른 기준이 섞일 수 있다 (뒤집기로 「카드묶음 기준」이 되는 등).
        #    그건 환산할 환율이 없다. 예전에는 그냥 더해서 뜻 없는 숫자를 만들었다.
        no_conv = []
        for b, v in totals.items():
            if not v:
                continue
            if b == unit:
                conv += v
            elif b == BASE_CHAOS and unit == BASE_DIV:
                conv += v / dv
            elif b == BASE_DIV and unit == BASE_CHAOS:
                conv += v * dv
            else:
                no_conv.append(f"{v:,.0f} {b}")
        self.big.config(text="  +  ".join(parts) if parts else "0")
        self.sub.config(
            text=f"≈ {conv:,.2f} {unit} 환산 (디바인 {dv:,.6g}c 기준 — 유저 호가라 정확하지 않음)"
                 + (f"  ※ {' · '.join(no_conv)} 은 환산에서 제외" if no_conv else "") + "\n"
                 f"「걸 묶음」을 인게임 시장 비율 칸에 그대로 넣으십시오 · 남는 화폐 {t_left:,}개"
                 # 화폐 교환소에서 못 바꾸는 것은 합계에 들어 있어도 인게임에서 그대로 못 판다
                 + (f"\n⇄ 보유 중 {len(market_held)}종은 「웹 거래소」 — "
                    f"화폐 교환소에 없어 홈페이지에서 사람과 직접 거래해야 합니다 "
                    f"({' · '.join(market_held[:4])}"
                    f"{' 외 %d종' % (len(market_held) - 4) if len(market_held) > 4 else ''})"
                    if market_held else "")
                 + self._tip_line())
        # 검색이든 거래처 콤보든 뭐 하나라도 걸려 있으면 「N / 전체」로 보여준다
        v_rate = getattr(self, "venue_var_rate", None)
        v_calc = getattr(self, "venue_var_calc", None)
        f_rate = bool(kw) or (v_rate is not None and v_rate.get() != self.VENUE_ALL)
        f_calc = bool(ckw) or (v_calc is not None and v_calc.get() != self.VENUE_ALL)
        if hasattr(self, "rate_count"):
            self.rate_count.config(
                text=("%d / %d줄" % (shown, len(self.rows))) if f_rate
                else ("%d줄" % len(self.rows)))
        if hasattr(self, "calc_count"):
            # 필터는 보이는 줄만 줄인다. 아래 합계는 언제나 **전부** 판 값이다.
            self.calc_count.config(
                text=("%d / %d줄 (합계는 전부)" % (c_shown, c_total)) if f_calc
                else ("%d줄" % c_total))
        save(self.rows, self.held)

    # ── 셀 편집 ────────────────────────────────────────────────────────
    def cancel_edit(self):
        if self._editor:
            self._editor.destroy()
            self._editor = None

    def begin_edit(self, event, tv):
        self.commit_open()
        iid = tv.identify_row(event.y)
        col = tv.identify_column(event.x)
        if not iid or not col:
            return
        try:
            key, label, _w, _a, editkey = tv._cols[int(col[1:]) - 1]
        except (IndexError, ValueError):
            return
        if not editkey:
            return
        x, y, wd, ht = tv.bbox(iid, col)
        row = self.rows[int(iid)]
        name = row["name"]

        if editkey == "name":                       # 품목은 선택 모달로 고른다
            self.cancel_edit()
            self.change_name(int(iid))
            return

        if editkey == "base":                       # 기준 화폐는 콤보로 고른다
            cur_base = row.get("base", BASE_CHAOS)
            # 뒤집기로 카오스·디바인이 아닌 기준(예: 카드묶음)이 될 수 있다.
            # 다른 줄의 품목도 기준이 될 수 있으므로 후보에 넣는다.
            opts = list(BASES)
            for r in self.rows:
                if r["name"] not in opts:
                    opts.append(r["name"])
            if cur_base not in opts:
                opts.insert(0, cur_base)
            var = tk.StringVar(value=cur_base)
            ent = ttk.Combobox(tv, textvariable=var, values=opts,
                               state="readonly", font=(FONT, 10))
            ent.place(x=x, y=y, width=wd, height=ht)
            ent.focus_set()
            done = {"v": False}

            def pick(_=None, quiet=False):
                if done["v"]:
                    return
                done["v"] = True
                old = row.get("base", BASE_CHAOS)
                row["base"] = var.get()
                self.cancel_edit()
                if old != row["base"]:
                    self.note(f"{name} 기준 화폐 {old} → {row['base']}")
                self.refresh()

            ent.bind("<<ComboboxSelected>>", pick)
            ent.bind("<Return>", pick)
            ent.bind("<FocusOut>", lambda e: pick(e, True))
            ent.bind("<Escape>", lambda _: (done.__setitem__("v", True), self.cancel_edit()))
            self._editor = ent
            self._commit = pick
            return

        # 보유량은 환율표(row)가 아니라 held 사전에 있다. row[editkey] 로 읽으면 KeyError.
        cur = held_get(self.held, row) if editkey == "held" else row[editkey]
        ent = ttk.Entry(tv, justify="right", font=(FONT, 10))
        ent.insert(0, f"{cur:g}")
        ent.select_range(0, "end")
        ent.place(x=x, y=y, width=wd, height=ht)
        ent.focus_set()
        done = {"v": False}

        def commit(_=None, quiet=False):
            if done["v"]:
                return
            try:
                val = float(ent.get().strip().replace(",", ""))
                if val < 0 or (val == 0 and editkey != "held"):
                    raise ValueError
            except ValueError:
                if quiet:
                    done["v"] = True
                    self.cancel_edit()
                    self.note(f"{name} {label} — 값이 잘못돼 되돌렸습니다", warn=True)
                else:
                    messagebox.showwarning(
                        "입력 오류", "0보다 큰 숫자를 넣으십시오. (보유량은 0 가능)")
                return
            done["v"] = True
            if editkey == "held":       # 보유량은 환율표가 아니라 held 사전에 넣는다
                val = int(val)
                old = held_get(self.held, row)
                held_set(self.held, row, val)
            else:
                old = row[editkey]
                row[editkey] = val
            self.cancel_edit()
            if old != val:
                self.note(f"{name} · {label} {old:g} → {val:g} 적용됨")
            self.refresh()

        ent.bind("<Return>", commit)
        ent.bind("<FocusOut>", lambda e: commit(e, quiet=True))
        ent.bind("<Escape>", lambda _: (done.__setitem__("v", True), self.cancel_edit()))
        self._editor = ent
        self._commit = commit

    def commit_open(self):
        if self._editor and self._commit:
            self._commit(quiet=True)
        self.cancel_edit()

    def focus_row(self, i):
        """방금 건드린 줄을 두 탭 모두에서 골라 스크롤해 보여준다.

        추가한 줄이 화면 밖에 있으면 「추가가 안 됐다」로 읽힌다."""
        iid = str(i)
        for tv in (self.calc, self.rate):
            try:
                if tv.exists(iid):
                    tv.selection_set(iid)
                    tv.see(iid)
            except tk.TclError:
                pass

    # ── 유니크 탭 ──────────────────────────────────────────────────────
    def uniq_load(self):
        """poe_items.db 의 unique_item 을 읽어 둔다 (1,100줄이라 가볍다).

        ⚠ **삭제된 것·이벤트 리그 전용은 여기서 빠진다** (`poe_db.uniq_hide_sql()`).
          빠졌다는 사실을 화면에 알리지 않는다 — 화폐 쪽과 같은 방침이다.
        """
        self.uniq_rows = []
        try:
            import poe_db as PDB
            con = PDB.connect()
            self.uniq_rows = [dict(r) for r in PDB.uniques(con)]
            con.close()
        except Exception:
            pass                      # 표가 없으면 빈 탭. 나머지 기능은 그대로 돈다

        # 「추가」 열에 쓸 값을 미리 만들어 둔다.
        # ⚠ 글자로 정렬하면 3.10 이 3.2 보다 앞에 온다. 자릿수를 맞춘 정렬용 열쇠를 따로 둔다.
        import re as _re
        for r in self.uniq_rows:
            v, lg = r.get("release_version") or "", r.get("league_ko") or ""
            short = ".".join(v.split(".")[:2]) if v else ""
            # 2.0 처럼 리그 둘이 함께 나온 판은 poedb 가 「Warbands and Tempest」로 적는다.
            # 표에는 그대로 두고 **화면에서만** 줄인다 (안 줄이면 열을 넘는다).
            r["added"] = ("%s %s" % (short, lg.replace(" and ", "·"))).strip()
            nums = _re.findall(r"\d+", v)
            r["added_key"] = "".join("%04d" % int(x) for x in nums[:3]).ljust(12, "0")
            # 콤보에서 고르는 열쇠. 리그 이름이 없는 판(0.9·0.10)은 한 덩어리로 묶는다 —
            # 「0.9 (102)」가 항목으로 서 있으면 리그 목록으로 보이지 않는다
            r["league_key"] = r["added"] if lg else PRE_LEAGUE

        # 콤보 목록은 실제 데이터에서 뽑는다. 분류는 **많은 것부터**가 찾기 쉽다.
        from collections import Counter
        cats = Counter(r.get("cat") or "" for r in self.uniq_rows)
        self.uniq_cat_cb.configure(
            values=[ALL] + ["%s (%d)" % (c, n) for c, n in cats.most_common() if c])
        avs = Counter(r.get("avail") or "" for r in self.uniq_rows)
        self.uniq_av_cb.configure(
            values=[ALL] + ["%s (%d)" % (a, n) for a, n in avs.most_common() if a])
        # 리그는 **최신부터** 늘어놓는다 (개수 순으로 하면 언제 것인지 가늠이 안 된다).
        # 판번호가 없는 옛 아이템은 「리그 이전」으로 묶어 맨 뒤에 둔다.
        lgs = Counter(r["league_key"] for r in self.uniq_rows)
        order = {}
        for r in self.uniq_rows:                 # 각 항목의 가장 이른 판번호로 줄 세운다
            k = r["league_key"]
            if k not in order or r["added_key"] < order[k]:
                order[k] = r["added_key"]
        keys = sorted((k for k in lgs if k != PRE_LEAGUE),
                      key=lambda k: order[k], reverse=True)
        vals = [ALL] + ["%s (%d)" % (k, lgs[k]) for k in keys]
        if PRE_LEAGUE in lgs:
            vals.append("%s (%d)" % (PRE_LEAGUE, lgs[PRE_LEAGUE]))
        self.uniq_lg_cb.configure(values=vals)
        self.uniq_refresh()

    @staticmethod
    def _combo_key(v):
        """「투구 (119)」 → 「투구」. 전체면 None."""
        if not v or v == ALL:
            return None
        return v.rsplit(" (", 1)[0]

    def uniq_refresh(self):
        tv = self.uniq
        tv.delete(*tv.get_children())
        if not self.uniq_rows:
            self.uniq_count.config(
                text="unique_item 표가 없습니다 — poe1_data/build_unique_db.py 로 만드십시오")
            return
        kw = self.uniq_q.get().strip().lower()
        cat = self._combo_key(self.uniq_cat.get())
        avail = self._combo_key(self.uniq_avail.get())
        league = self._combo_key(self.uniq_league.get())
        rows = []
        for i, r in enumerate(self.uniq_rows):
            if cat and r.get("cat") != cat:
                continue
            if avail and r.get("avail") != avail:
                continue
            if league and r["league_key"] != league:
                continue
            # 🔴 **속성 글까지 훑는다** (DL장 · 사용자 지시) — 「물리 피해」로 찾으면
            #    **검은 심장**이 나와야 한다 (그 암시가 「공격 시 물리 피해 1~4 추가」다).
            #    ⚠ 자료는 이미 줄 안에 다 있었다 (`mods_ko`·`implicit_ko`) — 훑지를
            #      않고 있었을 뿐이다. 그래서 표를 더 읽지 않는다 (값이 안 든다).
            #    ⚠ **암시도 본다.** 검은 심장이 딱 그 경우다 — 물리 피해가 암시에만 있다
            if kw and not (kw in (r["ko"] or "").lower()
                           or kw in (r["en"] or "").lower()
                           or kw in (r["base_ko"] or "").lower()
                           or kw in (r["added"] or "").lower()
                           or kw in (r["source_ko"] or "").lower()
                           or kw in (r["mods_ko"] or "").lower()
                           or kw in (r["mods_en"] or "").lower()
                           or kw in (r["implicit_ko"] or "").lower()):
                continue
            rows.append((i, r))
        st = self._sort.get("uniq")
        if st:
            # 「추가」는 판번호라 글자 정렬이면 3.10 < 3.2 가 된다. 자릿수 맞춘 열쇠로 정렬한다
            k = "added_key" if st[0] == "added" else st[0]
            rows.sort(key=lambda x: (x[1].get(k) or ""), reverse=st[1])
        self._mark_headers(tv)
        for i, r in rows:
            tv.insert("", "end", iid=str(i), tags=("input",),
                      values=[r["ko"], r["base_ko"] or r["base_en"], r["added"],
                              r["source_ko"] or "일반 드랍", r["en"]])
        n = len(self.uniq_rows)
        self.uniq_count.config(
            text=("%d / %d개" % (len(rows), n)) if len(rows) != n else ("%d개" % n))

    def uniq_copy(self, event):
        """Ctrl+클릭 — 한글명 복사."""
        return self._uniq_copy(event, "ko")

    def uniq_copy_en(self, event):
        """Ctrl+Shift+클릭 — 영문명 복사."""
        return self._uniq_copy(event, "en")

    def _uniq_copy(self, event, key):
        iid = self.uniq.identify_row(event.y)
        if not iid:
            return
        r = self.uniq_rows[int(iid)]
        self.clipboard_clear()
        self.clipboard_append(r[key])
        self.note("복사됨 — %s  (%s)" % (r[key], "한글명" if key == "ko" else "영문명"))
        return "break"                      # 기본 선택 동작까지 겹치지 않게

    # ── 유니크 정보 창 ─────────────────────────────────────────────────
    # 인게임 아이템 설명과 같은 순서로 늘어놓는다.
    #   이름 / 기본형 · 요구 사항 · 암시(구분선 위) · 나머지 모드 · 획득처
    # 색은 인게임을 따라간다 (유니크 이름 주황 · 수치 파랑 · 모드 하늘색).
    UI_BG, UI_LINE = "#0B0B0F", "#3D3223"
    UI_NAME, UI_BASE, UI_MOD, UI_IMP, UI_GREY = "#AF6025", "#C8AA6E", "#88A0DE", "#8B8BE0", "#7F7F7F"
    # 플레이버 문구 — 인게임도 이 자리(맨 아래)에 흐린 갈색 기울임으로 적는다
    UI_FLAV = "#9C8055"

    def uniq_trade(self, r):
        """웹 거래소에서 이 유니크를 찾는 검색을 기본 브라우저로 연다.

        검색만 열 뿐 아무것도 사거나 걸지 않는다.
        ⚠ 리그는 `poe_db.TRADE_LEAGUE` — 리그가 바뀌면 거기를 고친다.
        """
        import webbrowser
        import poe_db as PDB
        url = PDB.trade_search_url(r["ko"], r.get("base_ko") or "")
        try:
            webbrowser.open(url)
            self.note("거래소 검색 — %s (%s)" % (r["ko"], PDB.TRADE_LEAGUE))
        except Exception as e:
            self.note("거래소를 열지 못했습니다: %s" % type(e).__name__)

    @staticmethod
    def _variant_label(v):
        """PoB 변종 이름 → 화면에 적을 것. 「지금 판」이라는 뜻뿐이면 빈 문자열."""
        import re as _re
        s = _re.sub(r"\(?\bCurrent\b\)?", "", v or "").strip(" ()-·")
        return s

    def uniq_info(self, event):
        """더블클릭 — **모듈리스** 정보 창. 여러 개를 띄워 놓고 견줄 수 있다."""
        iid = self.uniq.identify_row(event.y)
        if not iid:
            return
        r = self.uniq_rows[int(iid)]

        win = tk.Toplevel(self)             # grab_set 을 안 한다 = 모듈리스
        # 🔴 만들자마자 **바로 화면에 뜬다.** 그대로 두면 빈 창이 엉뚱한 자리에 잠깐 번쩍였다가
        #    내용을 채우면서 크기가 바뀌고 위치까지 옮겨 가서, **창이 두 번 뜨는 것처럼 보인다.**
        #    다 만들 때까지 감춰 두고 마지막에 한 번만 보여준다.
        win.withdraw()
        win.title("%s — %s" % (r["ko"], r["en"]))
        win.configure(bg=self.UI_BG)
        win.transient(self)                 # 본 창 위에 뜨되 조작은 막지 않는다

        # ⚠ `wraplength` 이 폭을 붙들어 준다 — 긴 줄이 와도 **창이 넓어지지 않고 접힌다**
        #   (AP장. 여기서 픽셀을 안 박아도 되는 것은 그 덕이다)
        def line(text, color, size=10, bold=False, pady=(0, 0), wrap=430, italic=False):
            style = " ".join(x for x in ("bold" if bold else "",
                                         "italic" if italic else "") if x) or "normal"
            tk.Label(win, text=text, bg=self.UI_BG, fg=color, wraplength=wrap,
                     justify="center", font=(FONT, size, style)).pack(pady=pady)

        def sep():
            tk.Frame(win, bg=self.UI_LINE, height=1).pack(fill="x", padx=14, pady=6)

        # 아이템 그림 — 클라이언트의 유니크 보관함 아트 (poe1_data/build_unique_icons.py)
        # 🔴 `PhotoImage` 는 **참조를 붙들지 않으면 사라진다.** 지역 변수로만 두면
        #    함수가 끝나는 순간 회수돼 빈 칸이 된다. 창에 매달아 둔다.
        # 그림과 곁들이(기본형 수치·플레이버 문구)를 **한 번에** 가져온다.
        # 목록에는 안 싣는다 — 1,257줄을 통째로 들고 있을 이유가 없다
        extra = {"stats": [], "flavour": "", "flavour_en": 0}
        try:
            import poe_db as PDB
            con = PDB.connect()
            blob = PDB.uniq_icon(con, r["en"], r.get("base_en") or "")
            extra = PDB.uniq_extra(con, r["en"], r.get("base_en") or "", r.get("cat") or "")
            con.close()
        except Exception:
            blob = None
        if blob:
            try:
                img = tk.PhotoImage(data=blob)
                win.image = img                      # ← 참조 유지
                tk.Label(win, image=img, bg=self.UI_BG).pack(pady=(12, 2))
            except tk.TclError:
                pass                                 # PNG 를 못 읽는 Tk 면 그냥 건너뛴다

        line(r["ko"], self.UI_NAME, 13, True, (12 if not blob else 0, 0))
        line(r["base_ko"] or r["base_en"] or "", self.UI_BASE, 11, True, (0, 2))
        meta = " · ".join(x for x in (r.get("cat"), r.get("avail")) if x)
        if meta:
            line(meta, self.UI_GREY, 9, pady=(0, 4))
        # 변종이 갈래로 나뉘는 아이템(현신 5원소 · 도리아니의 기만 9조합 …)은 **그중 하나만**
        # 보여준다. 어느 갈래인지 안 적으면 그게 전부인 척하게 된다.
        # ⚠ 「Current」류는 「지금 판」이라는 뜻뿐이라 띄우지 않는다 (678행 중 631행이 그것이다).
        #   남는 47행만 뜬다. 문구는 PoB 가 붙인 이름이라 공식 한글 표기가 없어 원문 그대로 둔다.
        v = self._variant_label(r.get("variant_en"))
        if v:
            line("변종  %s" % v, self.UI_GREY, 9, pady=(0, 4))

        # ── 기본형이 원래 갖고 있는 수치 ───────────────────────────────
        # 인게임에서 이름 바로 밑에 뜨는 줄이다 (물리 피해 · 방어도 · 막기 확률 …).
        # 🔴 **유니크의 최종 수치가 아니라 기본형의 수치다.** 유니크가 「방어도 100%
        #    증가」를 달고 있으면 실제로는 더 높다 — 그 증가분은 바로 아래 모드 칸에 있다.
        #    그래서 머리말에 「기본형」이라고 못 박는다. 자료는 poe1_data/build_base_stats.py
        if extra["stats"]:
            sep()
            if len(extra["stats"]) > 1:
                # 「두 가지 색 장화」처럼 같은 이름의 기본형이 갈래로 나뉘는 것.
                # 하나만 적으면 그게 전부인 척하게 된다 (변종 줄과 같은 이유)
                line("기본형 수치 — 기본형이 %d갈래다 · 그중 하나" % len(extra["stats"]),
                     self.UI_GREY, 9, pady=(0, 2))
            else:
                line("기본형 수치", self.UI_GREY, 9, pady=(0, 2))
            for text_ko, text_q20 in extra["stats"]:
                if text_ko:
                    line(text_ko, self.UI_BASE, 10)
                # 🔴 퀄리티 줄은 **뽑은 값이 아니라 계산한 값**이다 (build_flavour.py 머리말).
                #    유니크가 원래 몇 퀄리티로 나오는지는 어느 자료에도 없어서, 거래소·PoB 가
                #    다 쓰는 20% 기준을 대신 낸다
                if text_q20:
                    line(text_q20, self.UI_GREY, 9)

        if r.get("req_ko"):
            sep()
            line(r["req_ko"], self.UI_BASE, 10)
        if r.get("implicit_ko"):
            sep()
            for x in r["implicit_ko"].split("\n"):
                if x:
                    line(x, self.UI_IMP, 10)
        if r.get("mods_ko"):
            sep()
            for x in r["mods_ko"].split("\n"):
                if x:
                    line(x, self.UI_MOD, 10)

        # ── 가능한 모드 목록 ───────────────────────────────────────────
        # 감시자의 눈처럼 **모드가 고정이 아니라 풀에서 뽑히는** 아이템이 있다.
        # 고정 모드처럼 죽 늘어놓으면 「이게 다 붙는다」로 읽히므로 칸을 나누고
        # 「하나가 무작위로 붙는다」를 머리말에 적는다. 자료는 poe1_data/build_unique_pools.py.
        pool = [x for x in (r.get("pool_ko") or "").split("\n") if x.strip()]
        note = (r.get("pool_note") or "").strip()
        if pool:
            sep()
            line("가능한 모드 %d개 — 이 중 하나가 무작위로 붙는다" % len(pool),
                 self.UI_GREY, 9, pady=(0, 4))
            if note:
                line(note, self.UI_BASE, 9, pady=(0, 4))
            # 🔴 103줄을 라벨로 쌓으면 창이 화면 밖으로 나간다. 스크롤되는 칸에 담는다.
            box = tk.Frame(win, bg=self.UI_BG)
            box.pack(fill="x", padx=14, pady=(0, 4))
            # ⚠ 줄 사이 여백(`spacing3`)을 주면 칸 높이가 줄 높이의 배수가 아니게 되어
            #   **맨 아래 줄이 반쯤 잘린다.** `height` 는 줄 수로 세는데 여백 픽셀은 거기
            #   안 들어가기 때문이다. 목록이라 여백 없이도 읽힌다 — 안 준다.
            txt = tk.Text(box, height=min(12, len(pool)), width=52, wrap="word",
                          bg=self.UI_BG, fg=self.UI_MOD, bd=0, highlightthickness=0,
                          font=(FONT, 9))
            sb = ttk.Scrollbar(box, orient="vertical", command=txt.yview)
            txt.configure(yscrollcommand=sb.set)
            txt.insert("1.0", "\n".join(pool))
            txt.configure(state="disabled")
            txt.pack(side="left", fill="both", expand=True)
            if len(pool) > 12:
                sb.pack(side="right", fill="y")
        elif note:
            # 풀이 패시브 트리·젬 자료에 있어 우리가 못 뽑는 것. 지어내지 않고 어디서 보는지만 적는다
            sep()
            line(note, self.UI_GREY, 9)
        elif not r.get("mods_ko") and not r.get("implicit_ko"):
            sep()
            # ⚠ 예전에는 「PoB 자료에 없는 아이템」이라고 적었는데 **틀린 설명**이었다.
            #   251종 중 실제로 자료가 없는 것은 5종뿐이고, 123종은 PoB 에 멀쩡히 있는데
            #   우리 파서가 `{variant:…}`·`{tags:…}` 로 시작하는 줄을 통째로 버려서 안 나온다.
            #   원인을 모르는 척하지 말고 그냥 없다고만 적는다.
            line("모드 정보가 없습니다", self.UI_GREY, 9)

        if r.get("source_ko") or r.get("added"):
            sep()
            if r.get("source_ko"):
                line(r["source_ko"], self.UI_GREY, 9)
            # 「상인 거래법」이라고만 적으면 무엇을 팔아야 하는지 알 수 없다. 재료를 같이 적는다
            if r.get("recipe_ko"):
                line(r["recipe_ko"], self.UI_BASE, 9)
            if r.get("added"):
                v = r.get("release_version") or ""
                lg = r.get("league_ko") or ""
                line("추가  %s%s" % (v, ("  ·  " + lg) if lg else ""), self.UI_GREY, 9)

        # ── 플레이버 문구 ─────────────────────────────────────────────
        # 인게임도 맨 아래다. 시라서 **줄바꿈이 뜻이 있다** — 한 덩어리로 접지 않고
        # 원래 줄 그대로 한 줄씩 적는다. 자료는 poe1_data/build_flavour.py
        if extra["flavour"]:
            sep()
            for x in extra["flavour"].split("\n"):
                line(x or " ", self.UI_FLAV, 9, italic=True)
            # ⚠ 한글이 없어 영문이 뜬 것은 그렇다고 적는다. 안 적으면 번역을 빠뜨린 것으로 읽힌다
            if extra["flavour_en"]:
                line("(한국어판에 아직 없는 문구입니다)", self.UI_GREY, 8, pady=(2, 0))

        # ── 이 유니크를 주는 카드 ───────────────────────────────────────
        # 🔴 **거꾸로 찾기의 나머지 반쪽이다** (사용자 결정 · 카드 탭이 앞쪽 반이다).
        #    카드 탭에서 유니크 이름을 쳐도 나오지만, 유니크를 보다가 「이거 카드로도
        #    나오나」가 궁금해지는 자리는 여기다.
        #    ⚠ 창을 열 때만 훑는다 (470줄이라 가볍다). 목록에는 안 싣는다
        try:
            con = poe_db.connect()
            got = poe_db.cards_for_item(con, r["ko"])
            con.close()
        except Exception:
            got = []
        if got:
            sep()
            line("이 아이템을 주는 카드", self.UI_GREY, 9, pady=(0, 2))
            for c in got:
                line("%s  —  %d장" % (c["ko"], c["stack"] or 0), self.UI_BASE, 10)

        sep()
        line("%s  ·  %s" % (r["en"], r.get("base_en") or ""), self.UI_GREY, 9, pady=(0, 4))

        bar = tk.Frame(win, bg=self.UI_BG)
        bar.pack(pady=(2, 10))

        def copy(v):
            self.clipboard_clear()
            self.clipboard_append(v)
            self.note("복사됨 — %s" % v)

        ttk.Button(bar, text="한글명 복사", width=10,
                   command=lambda: copy(r["ko"])).pack(side="left", padx=2)
        ttk.Button(bar, text="영문명 복사", width=10,
                   command=lambda: copy(r["en"])).pack(side="left", padx=2)
        ttk.Button(bar, text="거래소", width=7,
                   command=lambda: self.uniq_trade(r)).pack(side="left", padx=2)
        ttk.Button(bar, text="닫기", width=6, command=win.destroy).pack(side="left", padx=2)
        win.bind("<Escape>", lambda _e: win.destroy())

        # 본 창 옆에 살짝 어긋나게 — 여러 개 띄웠을 때 겹쳐 가려지지 않게.
        # 자리를 다 잡은 **뒤에** 보여준다 (위에서 감춰 뒀다).
        win.update_idletasks()
        n = len([w for w in self.winfo_children()
                 if isinstance(w, tk.Toplevel) and w is not win and w.winfo_viewable()])
        win.geometry("+%d+%d" % (self.winfo_rootx() + 60 + n * 26,
                                 self.winfo_rooty() + 60 + n * 26))
        win.resizable(False, False)
        win.deiconify()

    # ── 카드 탭 ────────────────────────────────────────────────────────
    # 유니크 탭과 **같은 모양**이다 (사용자 지시) — 목록 + 검색·거르개 + 더블클릭 정보 창.
    #
    # 🔴 **양방향이다** (사용자 결정). 한 화면으로 둘 다 한다 —
    #    ① 카드 → 보상   목록의 「보상」 열이 무엇이 나오는지 적는다
    #    ② 보상 → 카드   검색어가 **보상 이름까지 훑는다.** 「헤드헌터」를 치면
    #                    그것을 주는 카드 셋(악마·의사·마귀)이 걸린다
    #    ⚠ 화면을 둘로 나누지 않은 까닭 — 같은 표에서 검색어만 달라지는 일이라
    #      탭을 하나 더 만들면 자료는 같은데 볼 곳만 늘어난다
    #
    # 🔴 **보상만 poewiki 것이다** (build_cards.py 머리말). 이름·플레이버·드랍 지역은
    #    다 클라이언트다. 정보 창이 그 사실을 적는다 — 우리 클라이언트가 아닌 자료는
    #    출처를 밝힌다 (`coe_section` 과 같은 처리 · CI장).
    def build_card_tab(self):
        bar = ttk.Frame(self.tab_card, padding=(4, 6, 4, 0))
        bar.pack(side="bottom", fill="x")
        ttk.Label(bar, text="검색", font=(FONT, 9)).pack(side="left", padx=(0, 4))
        self.card_q = tk.StringVar()
        e = ttk.Entry(bar, textvariable=self.card_q, width=20, font=(FONT, 10))
        e.pack(side="left")
        e.bind("<Return>", lambda _e: self.card_refresh())
        ttk.Button(bar, text="필터", width=5,
                   command=self.card_refresh).pack(side="left", padx=3)
        ttk.Button(bar, text="✕", width=3,
                   command=lambda: (self.card_q.set(""),
                                    self.card_refresh())).pack(side="left")
        ttk.Label(bar, text="장수", font=(FONT, 9)).pack(side="left", padx=(14, 3))
        self.card_stack = tk.StringVar(value=ALL)
        self.card_stack_cb = ttk.Combobox(bar, textvariable=self.card_stack, values=[ALL],
                                          state="readonly", width=10, font=(FONT, 9))
        self.card_stack_cb.pack(side="left")
        self.card_stack_cb.bind("<<ComboboxSelected>>", lambda _e: self.card_refresh())
        self.card_count = ttk.Label(bar, text="", font=(FONT, 9), foreground="#666")
        self.card_count.pack(side="left", padx=8)
        # 🔴 안내 글씨는 **줄을 따로** 쓴다. 조작 줄에 붙이면 그게 창 폭을 끈다 (AP장)
        hint = ttk.Frame(self.tab_card, padding=(6, 0, 6, 4))
        hint.pack(fill="x")
        ttk.Label(hint, foreground="#666", font=(FONT, 9),
                  text="더블클릭 = 정보 보기  ·  검색은 보상까지 훑는다"
                       " (유니크 이름을 치면 그것을 주는 카드가 나온다)").pack(side="left")
        self.card = self._make_tree(self.tab_card,
                                    [(k, l, w, a, None) for k, l, w, a in CARD_COLS],
                                    "card")
        self.card.bind("<Double-1>", self.card_info)
        self.card_rows = []
        self.card_load()

    def card_load(self):
        """`card` 표를 읽어 둔다 (470줄이라 가볍다).

        ⚠ 그림은 안 읽는다 — 창을 열 때 `poe_db.card_icon()` 이 한 장만 가져온다
          (유니크와 같은 처리).
        """
        self.card_rows = []
        try:
            con = poe_db.connect()
            self.card_rows = [dict(r) for r in poe_db.cards(con)]
            con.close()
        except Exception:
            pass                      # 표가 없으면 빈 탭. 나머지 기능은 그대로 돈다
        # 🔴 목록 칸에 적을 **드랍처 한 줄**을 여기서 짓는다 (EH장).
        #    지역 → 몬스터 → 산문 차례로 첫째 있는 것. 열쇠를 따로 두는 까닭은
        #    **머리글을 눌러 정렬**할 때 화면에 보이는 값 그대로 줄을 세우기 위해서다
        #    (표 값과 정렬 열쇠가 어긋나면 눌러도 안 움직이는 것처럼 보인다)
        for r in self.card_rows:
            r["drop_show"] = ((r.get("drop_areas") or r.get("drop_mons")
                               or r.get("drop_ko") or "").replace("\n", " · "))
        stacks = collections.Counter(r.get("stack") or 0 for r in self.card_rows)
        self.card_stack_cb.configure(
            values=[ALL] + ["%d장 (%d)" % (s, n)
                            for s, n in sorted(stacks.items()) if s])
        self.card_refresh()

    def card_refresh(self):
        tv = self.card
        tv.delete(*tv.get_children())
        if not self.card_rows:
            self.card_count.config(
                text="card 표가 없습니다 — poe1_data/build_cards.py 로 만드십시오")
            return
        kw = self.card_q.get().strip().lower()
        st = self._combo_key(self.card_stack.get())
        stn = int(st.replace("장", "")) if st and st.replace("장", "").isdigit() else None
        rows = []
        for i, r in enumerate(self.card_rows):
            if stn is not None and (r.get("stack") or 0) != stn:
                continue
            # 🔴 **보상까지 훑는다** — 이것이 「거꾸로 찾기」다.
            #    `reward_items_ko` 도 같이 보는 까닭: 보상 글이 「의사」처럼 짧게 나오는
            #    카드가 있어 `reward_ko` 만으로는 놓치는 자리가 생긴다
            if kw and not any(kw in (r.get(k) or "").lower()
                              for k in ("ko", "en", "reward_ko", "reward_en",
                                        "reward_items_ko", "reward_items",
                                        "drop_areas", "drop_mons", "drop_ko",
                                        "drop_text", "flavour_ko")):
                continue
            rows.append((i, r))
        s = self._sort.get("card")
        if s:
            rows.sort(key=lambda x: (x[1].get(s[0]) if s[0] == "stack"
                                     else (x[1].get(s[0]) or "")) or 0
                      if s[0] == "stack" else (x[1].get(s[0]) or ""), reverse=s[1])
        self._mark_headers(tv)
        for i, r in rows:
            # ⚠ 보상·드랍처는 여러 줄이다. 표는 한 줄짜리라 **가운뎃점으로 잇는다**
            tv.insert("", "end", iid=str(i), tags=("input",),
                      values=[r["ko"], r.get("stack") or "",
                              (r.get("reward_ko") or "").replace("\n", " · "),
                              r.get("drop_show") or "", r["en"]])
        n = len(self.card_rows)
        self.card_count.config(
            text=("%d / %d장" % (len(rows), n)) if len(rows) != n else ("%d장" % n))

    # 카드 보상 색 — 위키 클래스 이름을 **인게임 색**으로 옮긴다.
    # ⚠ 유니크 창(`UI_*`)과 같은 색을 쓴다. 같은 것을 두 화면에서 다르게 칠하면 다르게 읽힌다
    CARD_TC = {"-unique": "#AF6025", "-gem": "#1BA29B", "-currency": "#AA9E82",
               "-rare": "#FFFF77", "-magic": "#8888FF", "-normal": "#C8C8C8",
               "-white": "#FFFFFF", "-corrupted": "#D20000", "-augmented": "#8888FF",
               "-fractured": "#A29160", "-enchanted": "#B4B4FF",
               "-divination": "#C8C8C8", "-default": "#7F7F7F",
               "-vestigial": "#AF6025", "-foulborn": "#AF6025"}

    def card_info(self, event):
        """더블클릭 — 카드 정보 창. 유니크 창과 같은 꼴이다 (모듈리스)."""
        iid = self.card.identify_row(event.y)
        if not iid:
            return
        r = self.card_rows[int(iid)]

        win = tk.Toplevel(self)
        win.withdraw()                      # 다 채운 뒤 한 번에 보여준다 (유니크 창과 같다)
        win.title("%s — %s" % (r["ko"], r["en"]))
        win.configure(bg=self.UI_BG)
        win.transient(self)

        def line(text, color, size=10, bold=False, pady=(0, 0), wrap=430, italic=False):
            style = " ".join(x for x in ("bold" if bold else "",
                                         "italic" if italic else "") if x) or "normal"
            tk.Label(win, text=text, bg=self.UI_BG, fg=color, wraplength=wrap,
                     justify="center", font=(FONT, size, style)).pack(pady=pady)

        def sep():
            tk.Frame(win, bg=self.UI_LINE, height=1).pack(fill="x", padx=14, pady=6)

        blob = None
        try:
            con = poe_db.connect()
            blob = poe_db.card_icon(con, r["ko"])
            con.close()
        except Exception:
            pass
        if blob:
            try:
                img = tk.PhotoImage(data=blob)
                win.image = img                      # 🔴 참조를 안 붙들면 회수돼 빈 칸이 된다
                tk.Label(win, image=img, bg=self.UI_BG).pack(pady=(12, 2))
            except tk.TclError:
                blob = None
        line(r["ko"], self.UI_NAME, 13, True, (12 if not blob else 0, 0))
        # 세트 장수 — 인게임 카드에도 「3/8」 꼴로 적힌다. 여기서는 필요한 장수만 적는다
        if r.get("stack"):
            line("%d장을 모으면" % r["stack"], self.UI_GREY, 9, pady=(0, 2))

        # ── 보상 ───────────────────────────────────────────────────────
        sep()
        line("보상", self.UI_GREY, 9, pady=(0, 2))
        runs = []
        try:
            runs = json.loads(r.get("reward_rich") or "[]")
        except ValueError:
            runs = []
        if runs:
            # 🔴 색을 **줄 단위로** 칠한다. 한 줄 안에 색이 여럿이면 이어 붙인 라벨로 놓는다
            #    (Text 위젯을 쓰면 높이를 따로 재야 해서 창이 커진다)
            cur = tk.Frame(win, bg=self.UI_BG)
            cur.pack()
            for text, klass in runs:
                for j, piece in enumerate((text or "").split("\n")):
                    if j:
                        cur = tk.Frame(win, bg=self.UI_BG)
                        cur.pack()
                    if piece == "":
                        continue
                    tk.Label(cur, text=piece, bg=self.UI_BG,
                             fg=self.CARD_TC.get(klass, self.UI_BASE),
                             font=(FONT, 10)).pack(side="left")
        else:
            line(r.get("reward_ko") or "-", self.UI_BASE, 10)
        # ⚠ 우리 클라이언트가 아닌 자료는 **출처를 적는다** (CI장과 같은 처리).
        #   보상은 클라이언트에 아예 없어서 위키에서 받아 온 것이다
        line("보상은 poewiki 자료입니다", self.UI_GREY, 8, pady=(3, 0))

        # ── 드랍처 ─────────────────────────────────────────────────────
        # 🔴 **세 갈래를 다 적는다** (EH장) — 지역 · 몬스터 · 산문.
        #    예전에는 지역과 **위키 원문(영문 · 마크업째)**만 적었다.
        #    「13 공포증」이 `Drops from [[Uber Atziri]].` 라고 찍히던 자리다
        if (r.get("drop_areas") or r.get("drop_mons") or r.get("drop_ko")
                or r.get("drop_text") or r.get("drop_lvl")):
            sep()
            line("드랍", self.UI_GREY, 9, pady=(0, 2))
            if r.get("drop_lvl"):
                line("지역 레벨 %s 이상" % r["drop_lvl"], self.UI_BASE, 9)
            if r.get("drop_areas"):
                line(r["drop_areas"], self.UI_MOD, 9)
            if r.get("drop_mons"):
                line(r["drop_mons"], self.UI_NAME, 9)
            # 산문은 한글이 있으면 한글, 없으면 정리한 영문 (지어내지 않는다)
            if r.get("drop_ko") or r.get("drop_text"):
                line(r.get("drop_ko") or r["drop_text"], self.UI_GREY, 9)
            if not (r.get("drop_areas") or r.get("drop_mons")
                    or r.get("drop_ko") or r.get("drop_text")):
                line("특정 지역이 정해져 있지 않습니다", self.UI_GREY, 9)
            # ⚠ 우리 클라이언트가 아닌 자료는 출처를 적는다 (보상 줄과 같은 처리).
            #   **이름만** 클라이언트 것이고, 「어디서 나오나」는 위키가 준 자료다
            line("드랍처도 poewiki 자료입니다",
                 self.UI_GREY, 8, pady=(3, 0))

        # ── 플레이버 ───────────────────────────────────────────────────
        # 인게임도 맨 아래다. 시라서 **줄바꿈이 뜻이 있다** (유니크 창과 같은 처리)
        if r.get("flavour_ko"):
            sep()
            for x in r["flavour_ko"].split("\n"):
                line(x or " ", self.UI_FLAV, 9, italic=True)

        sep()
        line(r["en"], self.UI_GREY, 9, pady=(0, 4))
        bar = tk.Frame(win, bg=self.UI_BG)
        bar.pack(pady=(2, 10))

        def copy(v):
            self.clipboard_clear()
            self.clipboard_append(v)
            self.note("복사됨 — %s" % v)

        ttk.Button(bar, text="한글명 복사", width=10,
                   command=lambda: copy(r["ko"])).pack(side="left", padx=2)
        ttk.Button(bar, text="영문명 복사", width=10,
                   command=lambda: copy(r["en"])).pack(side="left", padx=2)
        ttk.Button(bar, text="닫기", width=6,
                   command=win.destroy).pack(side="left", padx=2)
        win.bind("<Escape>", lambda _e: win.destroy())
        self._place_info(win)

    def _place_info(self, win):
        """정보 창을 본 창 옆에 살짝 어긋나게 놓고 보여준다.

        유니크 창이 하던 것을 함수로 뽑았다 — 카드·젬 창도 같은 자리 규칙을 쓴다.
        """
        win.update_idletasks()
        n = len([w for w in self.winfo_children()
                 if isinstance(w, tk.Toplevel) and w is not win and w.winfo_viewable()])
        win.geometry("+%d+%d" % (self.winfo_rootx() + 60 + n * 26,
                                 self.winfo_rooty() + 60 + n * 26))
        win.resizable(False, False)
        win.deiconify()

    # ── 스킬젬 탭 ──────────────────────────────────────────────────────
    # 유니크 탭과 같은 모양 + 정보 창에 **레벨별 수치 표**가 붙는다 (사용자 결정).
    #
    # 🔴 자료는 `gem`(1,124줄) · `gem_level`(37,156줄) 이다. **레벨 표는 창을 열 때**
    #    `poe_db.gem_levels()` 로 그 젬 것만 가져온다 — 37,000줄을 통째로 들고 있으면
    #    앱이 무거워진다 (그림·플레이버와 같은 처리).
    GEM_KIND = [("is_transfigured", "변성"), ("is_vaal", "바알"), ("is_support", "보조")]

    def build_gem_tab(self):
        bar = ttk.Frame(self.tab_gem, padding=(4, 6, 4, 0))
        bar.pack(side="bottom", fill="x")
        ttk.Label(bar, text="검색", font=(FONT, 9)).pack(side="left", padx=(0, 4))
        self.gem_q = tk.StringVar()
        e = ttk.Entry(bar, textvariable=self.gem_q, width=18, font=(FONT, 10))
        e.pack(side="left")
        e.bind("<Return>", lambda _e: self.gem_refresh())
        ttk.Button(bar, text="필터", width=5,
                   command=self.gem_refresh).pack(side="left", padx=3)
        ttk.Button(bar, text="✕", width=3,
                   command=lambda: (self.gem_q.set(""),
                                    self.gem_refresh())).pack(side="left")
        ttk.Label(bar, text="갈래", font=(FONT, 9)).pack(side="left", padx=(12, 3))
        self.gem_kind = tk.StringVar(value=ALL)
        self.gem_kind_cb = ttk.Combobox(bar, textvariable=self.gem_kind, values=[ALL],
                                        state="readonly", width=9, font=(FONT, 9))
        self.gem_kind_cb.pack(side="left")
        self.gem_kind_cb.bind("<<ComboboxSelected>>", lambda _e: self.gem_refresh())
        ttk.Label(bar, text="속성", font=(FONT, 9)).pack(side="left", padx=(10, 3))
        self.gem_attr = tk.StringVar(value=ALL)
        self.gem_attr_cb = ttk.Combobox(bar, textvariable=self.gem_attr, values=[ALL],
                                        state="readonly", width=9, font=(FONT, 9))
        self.gem_attr_cb.pack(side="left")
        self.gem_attr_cb.bind("<<ComboboxSelected>>", lambda _e: self.gem_refresh())
        ttk.Label(bar, text="태그", font=(FONT, 9)).pack(side="left", padx=(10, 3))
        self.gem_tag = tk.StringVar(value=ALL)
        self.gem_tag_cb = ttk.Combobox(bar, textvariable=self.gem_tag, values=[ALL],
                                       state="readonly", width=11, font=(FONT, 9))
        self.gem_tag_cb.pack(side="left")
        self.gem_tag_cb.bind("<<ComboboxSelected>>", lambda _e: self.gem_refresh())
        self.gem_count = ttk.Label(bar, text="", font=(FONT, 9), foreground="#666")
        self.gem_count.pack(side="left", padx=8)
        hint = ttk.Frame(self.tab_gem, padding=(6, 0, 6, 4))
        hint.pack(fill="x")
        ttk.Label(hint, foreground="#666", font=(FONT, 9),
                  text="더블클릭 = 정보 보기 (레벨별 수치까지)"
                       "  ·  변성 젬은 원본과 같은 그림입니다").pack(side="left")
        self.gem = self._make_tree(self.tab_gem,
                                   [(k, l, w, a, None) for k, l, w, a in GEM_COLS],
                                   "gem")
        self.gem.bind("<Double-1>", self.gem_info)
        self.gem_rows = []
        self.gem_load()

    def gem_load(self):
        self.gem_rows = []
        try:
            con = poe_db.connect()
            self.gem_rows = [dict(r) for r in poe_db.gems(con)]
            con.close()
        except Exception:
            pass
        for r in self.gem_rows:
            r["kind"] = self._gem_kind(r)
        kinds = collections.Counter(r["kind"] for r in self.gem_rows)
        self.gem_kind_cb.configure(
            values=[ALL] + ["%s (%d)" % (k, n) for k, n in kinds.most_common() if k])
        attrs = collections.Counter(r.get("attr") or "" for r in self.gem_rows)
        self.gem_attr_cb.configure(
            values=[ALL] + ["%s (%d)" % (a, n) for a, n in attrs.most_common() if a])
        tags = collections.Counter()
        for r in self.gem_rows:
            for t in (r.get("tags_ko") or "").split(" · "):
                if t:
                    tags[t] += 1
        self.gem_tag_cb.configure(
            values=[ALL] + ["%s (%d)" % (t, n) for t, n in tags.most_common()])
        self.gem_refresh()

    @classmethod
    def _gem_kind(cls, r):
        """줄 하나의 갈래 — 변성 / 바알 / 보조 / 스킬.

        ⚠ 차례가 있다. 변성 바알 젬도 있어서 **변성을 먼저** 본다 (안 그러면 다 바알이 된다).
        """
        for key, label in cls.GEM_KIND:
            if r.get(key):
                return label
        return "스킬"

    def gem_refresh(self):
        tv = self.gem
        tv.delete(*tv.get_children())
        if not self.gem_rows:
            self.gem_count.config(
                text="gem 표가 없습니다 — poe1_data/build_gems.py 로 만드십시오")
            return
        kw = self.gem_q.get().strip().lower()
        kind = self._combo_key(self.gem_kind.get())
        attr = self._combo_key(self.gem_attr.get())
        tag = self._combo_key(self.gem_tag.get())
        rows = []
        for i, r in enumerate(self.gem_rows):
            if kind and r["kind"] != kind:
                continue
            if attr and (r.get("attr") or "") != attr:
                continue
            if tag and tag not in (r.get("tags_ko") or "").split(" · "):
                continue
            # 🔴 **「무엇을 지원하나」까지 훑는다** — 「투사체 스킬」로 찾으면 그것을
            #    떠받치는 보조 젬이 다 나온다. 이 탭에서 제일 자주 찾는 것이 그것이다
            if kw and not any(kw in (r.get(k) or "").lower()
                              for k in ("ko", "en", "base_ko", "base_en", "tags_ko",
                                        "support_ko")):
                continue
            rows.append((i, r))
        s = self._sort.get("gem")
        if s:
            rows.sort(key=lambda x: (x[1].get(s[0]) or ("" if s[0] != "max_level" else 0)),
                      reverse=s[1])
        self._mark_headers(tv)
        for i, r in rows:
            tv.insert("", "end", iid=str(i), tags=("input",),
                      values=[r["ko"], r.get("attr") or "", r["kind"],
                              r.get("tags_ko") or "", r.get("max_level") or "",
                              r["en"]])
        n = len(self.gem_rows)
        self.gem_count.config(
            text=("%d / %d개" % (len(rows), n)) if len(rows) != n else ("%d개" % n))

    # 레벨 표의 열. ⚠ 창 안에 있으므로 메인창 폭과 상관없다 — 다만 화면을 넘지 않게 잰 값이다
    GEMLV_COLS = [("lv", "젬", 42, "center"), ("req", "요구", 46, "center"),
                  ("str", "힘", 42, "center"), ("dex", "민첩", 42, "center"),
                  ("int", "지능", 42, "center"), ("mana", "마나", 46, "center"),
                  ("stats", "수치", 360, "w")]

    def gem_info(self, event):
        """더블클릭 — 젬 정보 창. 아래에 **레벨별 수치 표**가 붙는다."""
        iid = self.gem.identify_row(event.y)
        if not iid:
            return
        r = self.gem_rows[int(iid)]

        win = tk.Toplevel(self)
        win.withdraw()
        win.title("%s — %s" % (r["ko"], r["en"]))
        win.configure(bg=self.UI_BG)
        win.transient(self)

        def line(text, color, size=10, bold=False, pady=(0, 0), wrap=620):
            tk.Label(win, text=text, bg=self.UI_BG, fg=color, wraplength=wrap,
                     justify="center",
                     font=(FONT, size, "bold" if bold else "normal")).pack(pady=pady)

        def sep():
            tk.Frame(win, bg=self.UI_LINE, height=1).pack(fill="x", padx=14, pady=6)

        blob, lvs = None, []
        try:
            con = poe_db.connect()
            blob = poe_db.gem_icon(con, r["vid"])
            lvs = poe_db.gem_levels(con, r["vid"])
            con.close()
        except Exception:
            pass
        if blob:
            try:
                img = tk.PhotoImage(data=blob)
                win.image = img
                tk.Label(win, image=img, bg=self.UI_BG).pack(pady=(12, 2))
            except tk.TclError:
                blob = None
        line(r["ko"], self.UI_NAME, 13, True, (12 if not blob else 0, 0))
        meta = " · ".join(x for x in (r["kind"], r.get("attr") or "") if x)
        if meta:
            line(meta, self.UI_GREY, 9, pady=(0, 2))
        # 변성 젬은 **원본이 무엇인지** 적는다. 안 적으면 어느 스킬의 갈래인지 알 수 없다
        if r.get("is_transfigured") and r.get("base_ko"):
            line("%s 의 변성 젬" % r["base_ko"], self.UI_BASE, 10, pady=(0, 2))
        if r.get("tags_ko"):
            line(r["tags_ko"], self.UI_MOD, 9, pady=(0, 2))

        # ── 무엇을 지원하나 ─────────────────────────────────────────────
        # 🔴 **인게임 젬 카드의 그 줄 그대로**다 (`GemEffects.SupportText` 한국어판) —
        #    「적을 명중하는 모든 스킬에 적용됩니다.」
        #    ⚠ 보조 젬만이 아니다. 주문투척·신비학자 낙인·장군의 함성처럼 **다른 스킬을
        #      떠받치는 액티브 젬**도 이 줄을 갖는다 (인게임도 그렇다).
        #    ⚠ 3.29 보조 넷은 GGG 가 아직 문구를 안 채워 뒀다 — 그때는 줄을 안 그린다
        if r.get("support_ko"):
            line(r["support_ko"], self.UI_IMP, 10, pady=(2, 0), wrap=600)

        # ── 퀄리티 효과 ─────────────────────────────────────────────────
        # 🔴 인게임 젬 카드의 「퀄리티 20%」 줄이다 (`GrantedEffectQualityStats`).
        #    자료는 **퍼밀(1/1000)**로 들어 있고 빌더가 20% 기준으로 지어 둔다.
        #    ⚠ 젬 888 중 619 에만 있다 — 나머지는 퀄리티 효과가 **내부 스탯**이라
        #      띄울 글이 없다. 없으면 줄을 아예 안 그린다 (없는 것을 지어내지 않는다)
        if r.get("qual_ko"):
            sep()
            line("퀄리티 20%", self.UI_GREY, 9, pady=(0, 2))
            for x in r["qual_ko"].split("\n"):
                if x:
                    line(x, self.UI_BASE, 10)

        # ── 레벨별 ─────────────────────────────────────────────────────
        sep()
        if lvs:
            line("레벨별 수치  (%d단계)" % len(lvs), self.UI_GREY, 9, pady=(0, 4))
            box = tk.Frame(win, bg=self.UI_BG)
            box.pack(fill="both", expand=True, padx=10)
            keys = [c[0] for c in self.GEMLV_COLS]
            tv = ttk.Treeview(box, columns=keys, show="headings", height=min(20, len(lvs)))
            for key, label, w, anchor in self.GEMLV_COLS:
                tv.heading(key, text=label)
                tv.column(key, width=w, anchor=anchor, stretch=(key == "stats"))
            sb = ttk.Scrollbar(box, orient="vertical", command=tv.yview)
            tv.configure(yscrollcommand=sb.set)
            sb.pack(side="right", fill="y")
            tv.pack(side="left", fill="both", expand=True)
            for row in lvs:
                # ⚠ 수치는 여러 줄이다 — 표는 한 줄이라 가운뎃점으로 잇는다
                #   (카드 표와 같은 처리)
                tv.insert("", "end", values=[
                    row["lv"],
                    row["req_lvl"] if row["req_lvl"] is not None else "",
                    row["req_str"] or "", row["req_dex"] or "", row["req_int"] or "",
                    row["mana"] if row["mana"] is not None else "",
                    (row["stats_ko"] or "").replace("\n", " · ")])
            # ⚠ 요구 능력치가 통째로 빈 젬이 있다 (위키에 그 쪽이 없다) — 그렇다고 적는다.
            #   빈 칸만 두면 「요구가 없다」로 읽힌다
            if not any(x["req_str"] or x["req_dex"] or x["req_int"] for x in lvs):
                line("요구 능력치 자료가 없는 젬입니다", self.UI_GREY, 8, pady=(3, 0))
        else:
            line("레벨별 자료가 없습니다", self.UI_GREY, 9)

        sep()
        line("%s  ·  %s" % (r["en"], r.get("effect_id") or ""), self.UI_GREY, 9, pady=(0, 4))
        bar = tk.Frame(win, bg=self.UI_BG)
        bar.pack(pady=(2, 10))

        def copy(v):
            self.clipboard_clear()
            self.clipboard_append(v)
            self.note("복사됨 — %s" % v)

        ttk.Button(bar, text="한글명 복사", width=10,
                   command=lambda: copy(r["ko"])).pack(side="left", padx=2)
        ttk.Button(bar, text="영문명 복사", width=10,
                   command=lambda: copy(r["en"])).pack(side="left", padx=2)
        ttk.Button(bar, text="닫기", width=6,
                   command=win.destroy).pack(side="left", padx=2)
        win.bind("<Escape>", lambda _e: win.destroy())
        self._place_info(win)

    def pick_tab(self, label):
        """🔴 탭을 **번호가 아니라 이름으로** 고른다.

        검사 아홉 개가 `nbw.select(3)` 처럼 번호로 박아 두고 있었는데, 카드·스킬젬 탭이
        유니크와 제작 사이에 들어오자 **한꺼번에 엉뚱한 탭을 골랐다** (제작인 줄 알고
        카드를 열어 「표가 둘이다」가 실패하는 식이다). 탭이 또 늘어도 안 깨지게 둔다.
        """
        for i in range(self.nbw.index("end")):
            if self.nbw.tab(i, "text") == label:
                self.nbw.select(i)
                return i
        raise KeyError("그런 탭이 없다: %s" % label)

    def on_tab(self, _event=None):
        """유니크·제작 탭에서는 「전부 팔면」 패널을 감춘다. 화폐 합계와 상관없는 화면이다."""
        try:
            cur = self.nbw.tab(self.nbw.select(), "text")
        except tk.TclError:
            return
        # 카드·스킬젬도 화폐 합계와 상관없는 화면이다 (유니크와 같다)
        if cur in ("유니크", "카드", "스킬젬", "제작", "시뮬레이터", "제작 순서"):
            self.box.pack_forget()
        elif not self.box.winfo_ismapped():
            # before= 로 원래 자리(안내줄 위 · 탭 아래)에 되돌린다
            self.box.pack(side="bottom", fill="x", padx=10, pady=(10, 4), before=self.nbw)
        # 🔴 **재료 옆칸은 시뮬레이터 탭의 것**이다 (DB장). 탭을 옮기면 닫는다 —
        #    열어 둔 채로 나가면 딴 탭 옆에 남고, 창 폭을 되돌리는 자가 둘이 되어 어긋난다.
        #    ⚠ 폭을 되돌리는 차례가 있다 — **옆칸을 먼저 닫고** 그 다음 제작 탭 폭이다
        if cur != "시뮬레이터" and getattr(self, "sm_dock", None) is not None:
            self._mat_close()
        # 시뮬레이터도 긴 모드 글을 보여주므로 같이 넓힌다 (제작 탭과 같은 이유).
        # 제작 순서 탭은 **한 줄에 방법·조건·행동을 다 늘어놓아** 더더욱 넓어야 한다
        self._craft_widen(cur in ("제작", "시뮬레이터", "제작 순서"))
        # ⛔ 시세를 다시 읽던 자리였다 — 제작 화면에서 시세 값을 다 걷어냈다 (DD장)

    def _craft_widen(self, on):
        """제작 탭에 있는 동안만 창을 넓힌다.

        🔴 접두·접미가 **좌우 두 표**라 991px 에서는 효과 글이 한 쪽 222px 밖에 안 된다
           (한 표였을 때는 430px 이었다 · AW장). 늘어나는 것은 맨 끝 효과 열이므로
           창을 넓히면 그대로 글이 더 보인다 — 그것을 탭에 들어갈 때 대신 해 준다.

        나올 때 **들어오기 전 크기·자리로 되돌린다.** 다른 탭은 991px 이 알맞다 —
        넓혀 둔 채로 나가면 표 오른쪽에 빈 자리만 생긴다.

        ⚠ 화면 밖으로 나가지 않게 가로 폭과 x 자리를 화면 크기로 자른다.
        ⚠ 이미 그만큼 넓게 쓰고 있으면 손대지 않는다 (사람이 키워 둔 것을 줄이지 않는다).
        """
        if on:
            if self._geo_before_craft:              # 이미 넓혀 뒀다
                return
            self.update_idletasks()
            self._geo_before_craft = self.geometry()
            want = min(CRAFT_W, self.winfo_screenwidth() - 40)
            if self.winfo_width() >= want:
                return
            x = max(0, min(self.winfo_x(), self.winfo_screenwidth() - want - 10))
            self.geometry("%dx%d+%d+%d" % (want, self.winfo_height(), x, self.winfo_y()))
        elif self._geo_before_craft:
            self.geometry(self._geo_before_craft)
            self._geo_before_craft = None

    # ── 「전부 팔면」 안내줄 (CT장) ─────────────────────────────────────
    # 🔴 이 줄이 메인창을 1,625px 로 벌려 놓고 있었다. 자세한 것은 `self.sub` 를 만드는
    #    자리에 적어 뒀다. 여기 둘은 그 뒷마무리다.
    #
    # ★ 걸 묶음 줄에 쓸 **자리** (픽셀). 창이 991 일 때 이 라벨에 남는 폭이 그만큼이다 —
    #   전체 971 − 안쪽 여백 28 − 「전부 팔면」과 큰 숫자 400 ≈ 543.
    #   ⚠ 못 담는 것은 **버리는 게 아니다** — 계산 탭 표에 줄마다 「(시세대로면 N)」로
    #     그대로 있다. 이 줄은 눈에 띄게 하는 자리일 뿐이라 접어도 잃는 것이 없다.
    TIP_W = 543

    def _tip_line(self):
        """★ 걸 묶음 줄 — **자리에 담기는 만큼만** 적고 나머지는 「외 N개」로 접는다.

        🔴 접지 않으면 보유 화폐가 늘 때마다 이 줄이 길어져 **창 폭이 따라 늘어난다**
           (보유 다섯 종에서 이미 1,199px 이었다). 위의 `market_held[:4]` 와 같은 처리다.
        """
        tips = list(getattr(self, "tips", ()) or ())
        if not tips:
            return ""
        f = getattr(self, "_f9", None)
        if f is None:                       # 글꼴이 아직이면 접지 않는다 (그릴 때 다시 온다)
            return "\n★ " + "   ·   ".join(tips)
        sep, shown, used = "   ·   ", [], f.measure("★ ")

        def tail_w(n_left):
            """아직 못 담은 것이 `n_left` 개일 때 「외 N개」가 먹는 자리."""
            return f.measure("   외 %d개" % n_left) if n_left else 0

        for i, t in enumerate(tips):
            w = f.measure(t) + (f.measure(sep) if shown else 0)
            # ⚠ **첫 줄도 자리를 잰다.** 「하나는 무조건 넣자」로 두면 그 하나가 길 때
            #   그대로 자리를 넘어간다 (t_mainw 가 1,648px 로 잡아냈다)
            if used + w + tail_w(len(tips) - i - 1) > self.TIP_W:
                break
            used += w
            shown.append(t)
        if not shown:
            # 하나도 안 담긴다 → **첫 줄을 잘라서라도** 적는다 (빈 줄로 두지 않는다)
            room = self.TIP_W - f.measure("★ ") - tail_w(len(tips) - 1)
            shown = [self._clip(tips[0], max(40, room), f)]
        out = "\n★ " + sep.join(shown)
        if len(shown) < len(tips):
            out += "   외 %d개" % (len(tips) - len(shown))
        return out

    # ═══ 🔴 아이콘 · 최상위 고정 · 트레이 (ER장 · 2026-08-09 · 사용자 지시) ═══
    #
    # 아이콘은 **카오스 오브**다. 그림은 따로 받아 두지 않고 **우리 DB 안**에서 꺼낸다
    # (`item` 표의 48x48 PNG · id=`chaos`). 리그가 바뀌어 DB 를 다시 만들면 같이 새것이 된다.
    #
    #   창 왼쪽 위 · 작업 표시줄   `iconphoto` — DB 의 PNG 를 그대로 건다
    #   exe 파일 자체            얼릴 때 `--icon=chaos.ico` (`make_icon.py` 가 만든다)
    #   트레이                   얼린 exe 는 **제 아이콘**을 꺼내 쓰고, .py 로 돌 때만 chaos.ico
    #
    # ⚠ `iconphoto` 로 건 그림은 **참조를 붙들어야** 한다 — 안 그러면 회수돼 빈 칸이 된다
    #   (유니크·카드 정보 창에서 이미 물린 자리다).
    def _set_icon(self):
        """창·작업 표시줄 아이콘 — DB 의 카오스 오브 그림."""
        try:
            import poe_db as PDB
            con = PDB.connect()
            r = con.execute("SELECT image FROM item WHERE id='chaos'").fetchone()
            con.close()
            if not r or not r[0]:
                return
            self._icon_img = tk.PhotoImage(data=bytes(r[0]))
            self.iconphoto(True, self._icon_img)      # True = 앞으로 뜰 창에도 물려준다
        except Exception:
            pass                                      # 그림이 없어도 프로그램은 그대로 돈다

    def _icon_path(self):
        """트레이가 쓸 아이콘의 출처. 얼린 exe 면 **exe 자신**이다."""
        if getattr(sys, "frozen", False):
            return sys.executable
        # ⚠ `HERE` 는 소스 폴더다. 얼린 판은 위에서 이미 돌아갔으므로 여기는 .py 일 때뿐이다
        p = os.path.join(HERE, "chaos.ico")
        return p if os.path.exists(p) else None

    # ── 최상위 고정 ────────────────────────────────────────────────────
    def _build_ontop(self):
        """🔴 **우측 상단**에 「최상위 고정」 체크칸 (사용자 지시).

        ⚠ `place` 로 띄운다 — `pack` 으로 줄을 하나 더 두면 창이 그만큼 높아져
          제작 탭 높이 못(511)·메인창 못(680)을 건드린다 (AP장). 띄워 두면 요구 크기가 안 는다.
        """
        self.ontop = tk.BooleanVar(value=False)
        self._ontop_cb = ttk.Checkbutton(self, text="최상위 고정",
                                         variable=self.ontop, command=self._ontop_apply)
        # 탭 줄 오른쪽 끝에 맞춰 띄운다 (창을 늘려도 오른쪽에 붙어 있게 relx=1.0)
        self._ontop_cb.place(relx=1.0, y=12, x=-16, anchor="ne")

    def _ontop_apply(self):
        self.attributes("-topmost", bool(self.ontop.get()))
        self.note("최상위 고정 %s" % ("켬" if self.ontop.get() else "끔"))

    # ── 트레이 ────────────────────────────────────────────────────────
    # 🔴 Tk 에는 트레이가 없다. 윈도우 API(`Shell_NotifyIcon`)를 pywin32 로 직접 부른다.
    #    ⚠ 트레이 창은 **제 스레드에서 돌아야** 메시지를 받는다 — 데몬 스레드에 둔다.
    #    ⚠ Tk 위젯은 **그 스레드에서 만지면 안 된다.** 그래서 트레이가 하는 일은
    #      `after(0, …)` 로 **본 스레드에 넘긴다** (안 그러면 조용히 멈춘다).
    TRAY_MSG = 0x0400 + 20               # WM_APP+20 — 트레이가 우리에게 보내는 알림
    TRAY_OPEN, TRAY_QUIT = 1001, 1002

    def _tray_start(self):
        self._tray_hidden = False
        self._tray_hwnd = None
        try:
            import win32gui                       # noqa: F401  (있나만 본다)
        except Exception:
            return                                # pywin32 가 없으면 트레이 없이 그대로 돈다
        t = threading.Thread(target=self._tray_loop, daemon=True)
        t.start()
        # 최소화하면 트레이로 내린다 (다시 부르면 트레이 아이콘을 누르면 된다)
        self.bind("<Unmap>", self._tray_on_unmap)

    def _tray_loop(self):
        """트레이 아이콘을 만들고 그 창의 메시지를 받는다 (딴 스레드)."""
        import win32api
        import win32con
        import win32gui
        try:
            wc = win32gui.WNDCLASS()
            wc.lpszClassName = "PoEUtilTray"
            wc.lpfnWndProc = self._tray_proc
            cls = win32gui.RegisterClass(wc)
            hwnd = win32gui.CreateWindow(cls, "PoE 유틸 트레이", 0, 0, 0, 0, 0,
                                         0, 0, win32api.GetModuleHandle(None), None)
            self._tray_hwnd = hwnd
            p = self._icon_path()
            hicon = 0
            if p:
                try:
                    big, small = win32gui.ExtractIconEx(p, 0)
                    hicon = (small or big or [0])[0]
                    for h in (big or []) + (small or []):
                        if h and h != hicon:
                            win32gui.DestroyIcon(h)
                except Exception:
                    hicon = 0
            if not hicon:
                hicon = win32gui.LoadIcon(0, win32con.IDI_APPLICATION)
            win32gui.Shell_NotifyIcon(win32gui.NIM_ADD, (
                hwnd, 0,
                win32gui.NIF_ICON | win32gui.NIF_MESSAGE | win32gui.NIF_TIP,
                self.TRAY_MSG, hicon, TITLE))
            win32gui.PumpMessages()
        except Exception:
            self._tray_hwnd = None                # 트레이가 안 되어도 앱은 그대로 돈다

    def _tray_proc(self, hwnd, msg, wparam, lparam):
        import win32con
        import win32gui
        if msg == self.TRAY_MSG:
            if lparam in (win32con.WM_LBUTTONUP, win32con.WM_LBUTTONDBLCLK):
                self.after(0, self._tray_show)    # 🔴 Tk 는 본 스레드에서만 만진다
            elif lparam == win32con.WM_RBUTTONUP:
                self._tray_menu(hwnd)
        elif msg == win32con.WM_COMMAND:
            cid = wparam & 0xFFFF          # LOWORD
            if cid == self.TRAY_OPEN:
                self.after(0, self._tray_show)
            elif cid == self.TRAY_QUIT:
                self.after(0, self._tray_quit)
        elif msg == win32con.WM_DESTROY:
            win32gui.PostQuitMessage(0)
        return win32gui.DefWindowProc(hwnd, msg, wparam, lparam)

    def _tray_menu(self, hwnd):
        import win32con
        import win32gui
        m = win32gui.CreatePopupMenu()
        win32gui.AppendMenu(m, win32con.MF_STRING, self.TRAY_OPEN, "열기")
        win32gui.AppendMenu(m, win32con.MF_SEPARATOR, 0, "")
        win32gui.AppendMenu(m, win32con.MF_STRING, self.TRAY_QUIT, "끝내기")
        x, y = win32gui.GetCursorPos()
        win32gui.SetForegroundWindow(hwnd)        # ⚠ 안 하면 메뉴가 안 닫힌다 (윈도우 규칙)
        win32gui.TrackPopupMenu(m, win32con.TPM_LEFTALIGN, x, y, 0, hwnd, None)
        win32gui.PostMessage(hwnd, win32con.WM_NULL, 0, 0)

    def _tray_on_unmap(self, ev):
        """최소화하면 작업 표시줄에서 내리고 트레이에만 둔다."""
        if ev.widget is not self or not self._tray_hwnd:
            return
        if self.state() == "iconic" and not self._tray_hidden:
            self._tray_hidden = True
            self.withdraw()

    def _tray_show(self):
        self._tray_hidden = False
        self.deiconify()
        self.state("normal")
        self.lift()
        self.focus_force()

    def _tray_quit(self):
        self._tray_remove()
        self.destroy()

    def _tray_remove(self):
        try:
            import win32gui
            if self._tray_hwnd:
                win32gui.Shell_NotifyIcon(win32gui.NIM_DELETE, (self._tray_hwnd, 0))
        except Exception:
            pass

    def destroy(self):
        self._tray_remove()                       # 트레이 아이콘을 남기지 않는다
        return super().destroy()

    def _sub_wrap(self, ev):
        """받은 폭에 맞춰 접는다 — 라벨이 창을 미는 대신 **줄을 나눈다.**

        ⚠ `wraplength` 를 그대로 다시 넣으면 `<Configure>` 가 또 돌아 끝없이 맴돈다.
          값이 달라졌을 때만 넣는다.
        """
        w = max(120, ev.width - 4)
        if abs(int(self.sub.cget("wraplength") or 0) - w) > 2:
            self.sub.config(wraplength=w)

    def note(self, text, warn=False):
        self.msg.config(text=text, foreground="#C00000" if warn else "#1F7A1F")
        if self._note_job:
            self.after_cancel(self._note_job)
        self._note_job = self.after(5000, lambda: self.msg.config(text=""))

    def apply_now(self):
        self.commit_open()
        self.refresh()
        self.note("환율 적용됨 — 계산 탭에 반영했습니다")

    # ── 비율 뒤집기 (인게임 Ctrl 과 같은 동작) ─────────────────────────
    def swap_input(self):
        a, b = self.e_chaos.get(), self.e_rate.get()
        self.e_chaos.delete(0, "end"); self.e_chaos.insert(0, b)
        self.e_rate.delete(0, "end"); self.e_rate.insert(0, a)

    def swap_row(self):
        """인게임 Ctrl 과 같이 요청↔보유를 통째로 맞바꾼다.

        품목 ↔ 기준 화폐 · 요청 ↔ 보유  네 값이 전부 자리를 바꾼다.
        그래서 「받는 값」의 단위도 반대편 화폐로 바뀐다.
            카드묶음 · 기준 카오스 · 2.77 : 1  →  277 카오스
              ⇄
            카오스 · 기준 카드묶음 ·  1 : 2.77 →  0 카드묶음

        ✅ 보유량은 환율표에 없다. 품목 이름으로 held 사전에서 찾아 쓴다.
        그래서 뒤집어도 보유량이 망가지지 않는다. 뒤집으면 파는 품목이 바뀌므로
        그 품목의 보유량을 자동으로 집어 온다 (없으면 0).
        두 탭 어느 쪽에서 고르든 동작한다 (iid 가 같은 행 번호라서)."""
        self.commit_open()
        sel = self.calc.selection() or self.rate.selection()
        if not sel:
            messagebox.showinfo("선택 없음",
                                "뒤집을 줄을 먼저 고르십시오.\n"
                                "받는 값이 이상한 줄을 클릭하면 됩니다.")
            return
        row = self.rows[int(sel[0])]
        old_name = row["name"]
        old_base = row.get("base", BASE_CHAOS)

        row["name"], row["base"] = old_base, old_name
        row["chaos"], row["rate"] = row["rate"], row["chaos"]
        # 보유량은 건드리지 않는다 — held 사전이 품목 이름으로 따로 들고 있다

        # 🔴 웹 거래소 id 는 **품목 이름에 붙은 값**이다. 품목이 바뀌었으니 옛 id 를 두면 안 된다.
        #    그대로 두면 poe.ninja 초기화 때 그 id 를 다리로 삼아
        #    보유량이 엉뚱한 품목으로 옮겨간다 (카드묶음 id 를 단 「카오스」 줄 등).
        row.pop("id", None)
        self._resolve_id(row)          # 새 이름으로 다시 찾는다. 못 찾으면 없는 채로 둔다

        self.refresh()
        h = held_get(self.held, row)
        self.note(f"{old_name} ⇄ {old_base} 뒤집음 — 이제 {row['name']}을(를) 팔아 "
                  f"{row['base']}을(를) 받습니다. "
                  f"{row['name']} 보유량 {h:,}개로 계산합니다.")

    # ── poe.ninja 시세 ────────────────────────────────────────────────
    def _resolve_id(self, row):
        """줄의 웹 거래소 id 를 찾는다. 없으면 DB 에서 이름으로 맞춰본다.

        ⚠ 예전에는 connect() 만 try 로 감싸고 execute 는 밖에 있었다.
           sqlite3 는 파일이 없으면 **빈 DB 를 만들어** 연결에 성공하므로,
           예외는 언제나 execute 에서 났고 그건 안 잡혀서 그대로 창이 죽었다.
           id 는 있으면 좋은 값이지 없다고 기능이 멈출 값이 아니다. 통째로 감싼다.
        """
        if row.get("id"):
            return row["id"]
        con = None
        try:
            import poe_db as PDB
            con = PDB.connect()
            key = row["name"].replace(" ", "")
            for r in con.execute("SELECT id,name FROM item"):
                n = r["name"].replace(" ", "")
                if n == key or key in n or n in key:
                    row["id"] = r["id"]      # 한 번 찾으면 줄에 박아둔다
                    return r["id"]
        except Exception:
            return None
        finally:
            if con is not None:
                con.close()
        return None

    def from_ninja(self):
        """poe.ninja 시세를 **통째로** 가져와 환율 그리드를 채운다.

        🔴 **초기화**다. 환율표를 전부 지우고 poe.ninja 목록으로 다시 채운다.
        보유량은 품목 이름에 붙어 있으므로 이름이 같으면 그대로 남는다.
        """
        if poe_ninja is None:
            messagebox.showwarning("파일 없음", "poe_ninja.py 를 이 폴더에 두십시오.")
            return
        if not messagebox.askyesno(
                "환율 초기화",
                "환율표를 지우고 poe.ninja 시세로 다시 채웁니다.\n"
                "지금 있는 %d줄은 사라집니다.\n\n"
                "보유량은 품목 이름이 같으면 그대로 남습니다.\n\n진행할까요?" % len(self.rows)):
            return
        self.commit_open()
        self._fetch_ninja(self._apply_ninja)

    # ── poe.ninja 가져오기 (진행 표시) ─────────────────────────────────
    def _fetch_ninja(self, done):
        """종류 12개를 받아오는 동안 진행 창을 띄운다.

        🔴 **받는 일은 딴 실 에서 한다.** 한 종류마다 HTTP 한 번 + 0.4초 쉼이라
           통째로 5~10초가 걸리는데, 메인 실 에서 하면 창이 그동안 얼어붙어
           진행 막대가 아예 안 움직인다 (하얗게 굳은 것처럼 보인다).

        ⚠ tkinter 는 스레드 안전하지 않다. 딴 실 은 **큐에 넣기만** 하고
           위젯을 만지는 것은 전부 메인 실 의 `after` 안에서 한다.
        """
        import queue
        import threading

        types = list(poe_ninja.TYPES)
        win = tk.Toplevel(self)
        win.title("poe.ninja 시세")
        win.transient(self)
        win.resizable(False, False)
        win.protocol("WM_DELETE_WINDOW", lambda: None)   # 받는 중엔 못 닫는다
        frm = ttk.Frame(win, padding=(18, 14))
        frm.pack(fill="both", expand=True)
        ttk.Label(frm, text="poe.ninja 에서 시세를 받는 중",
                  font=(FONT, 11)).pack(anchor="w")
        bar = ttk.Progressbar(frm, mode="determinate", length=340,
                              maximum=len(types))
        bar.pack(pady=(10, 6), fill="x")
        msg = ttk.Label(frm, text="연결하는 중...", font=(FONT, 9), foreground="#666")
        msg.pack(anchor="w")
        win.update_idletasks()
        win.geometry("+%d+%d" % (self.winfo_rootx() + (self.winfo_width() - win.winfo_width()) // 2,
                                 self.winfo_rooty() + 140))
        win.grab_set()

        q = queue.Queue()
        seen = [0]              # 받은 종류 수. bar.step 은 최대치에서 0 으로 돌아가 버린다

        def work():
            try:
                lines = poe_ninja.fetch_lines(log=lambda s: q.put(("log", s)))
                q.put(("done", lines))
            except Exception as e:                    # 네트워크 오류 등
                q.put(("err", e))

        threading.Thread(target=work, daemon=True).start()

        def pump():
            try:
                while True:
                    kind, val = q.get_nowait()
                    if kind == "log":
                        seen[0] = min(seen[0] + 1, len(types))
                        bar["value"] = seen[0]
                        msg.config(text="%s  (%d / %d 종류)"
                                        % (str(val).strip(), seen[0], len(types)))
                    elif kind == "err":
                        win.grab_release(); win.destroy()
                        messagebox.showerror("가져오기 실패",
                                             str(val) + "\n\n인터넷 연결을 확인하십시오.")
                        return
                    else:
                        # 막대가 꽉 찬 것을 잠깐 보여주고 닫는다.
                        # 바로 없애면 12번째가 안 보여 「덜 받고 끝났나」 싶어진다.
                        bar["value"] = len(types)
                        msg.config(text="%d종 정리하는 중..." % len(val))
                        win.update_idletasks()

                        def finish():
                            if win.winfo_exists():
                                win.grab_release()
                                win.destroy()
                            if not val:
                                messagebox.showwarning("빈 응답", "시세를 받지 못했습니다.")
                                return
                            done(val)

                        win.after(160, finish)
                        return
            except queue.Empty:
                pass
            if win.winfo_exists():
                win.after(80, pump)

        win.after(80, pump)

    def _apply_ninja(self, lines):
        """받아온 시세를 환율표에 통째로 앉힌다."""

        # 웹 거래소 id → 한글 이름.
        # 웹 거래소 목록(1,412종) + 게임 클라이언트에서 뽑은 사전(5,024종)을 합쳐 쓴다.
        # 클라이언트 사전이 있으면 점술 카드처럼 웹 거래소가 안 주던 이름도 채워진다.
        names = {}
        try:
            import poe_db as PDB
            con = PDB.connect()
            names = PDB.name_map(con)
            con.close()
        except Exception:
            pass

        # 🔴 보유량은 품목 이름을 키로 쓰는데 초기화하면 이름이 바뀐다
        #    (야생생기 → 야생 생기 결정). 웹 거래소 id 를 다리 삼아 옮겨준다.
        #    기존 줄이 **쓰던 기준 화폐**도 여기서 같이 챙긴다 (아래 keep_base).
        id_by_old, keep_base = {}, {}
        for r in self.rows:
            rid = r.get("id") or self._resolve_id(r)
            if rid:
                id_by_old[r["name"]] = rid
                keep_base[rid] = r.get("base", BASE_CHAOS)

        # poe.ninja 가 쓰는 기준 그대로 표기한다 (카오스 881종 · 디바인 46종).
        # 카오스로 통일하면 거울·천벌 같은 비싼 것이 14만 : 1 로 나와 읽기 어렵다.
        ko_base = {"chaos": BASE_CHAOS, "divine": BASE_DIV}
        # 🔴 그런데 **이미 쓰던 줄의 기준을 바꿔버리면 안 된다.**
        #    poe.ninja 는 거래량이 많은 쪽을 기준으로 주는데 생기류가 디바인 기준이다.
        #    그대로 받으면 「1 디바인 = 야생생기 10,500개」가 되어
        #    보유 4,800개로는 한 묶음도 못 채워 **89 카오스가 0 디바인으로 사라진다.**
        #    그래서 원래 있던 줄은 쓰던 기준을 지키고, 새로 들어오는 줄만 poe.ninja 기준을 쓴다.
        values = {i: L["chaos"] for i, L in lines.items() if L.get("chaos")}
        values.setdefault("chaos", 1.0)
        # ⚠ 여기서는 **그 품목이 가진 것을 다 합쳐** 본다 (EQ장) — 어느 기준으로
        #   받는 것이 유리한지 고르는 자리라 기준별로 나눠 볼 것이 아니다
        def _all_held(nm):
            v = self.held.get(nm)
            return sum(int(x or 0) for x in v.values()) if isinstance(v, dict) else int(v or 0)
        held_by_id = {rid: _all_held(nm) for nm, rid in id_by_old.items()}

        def realized(cid, pair, base):
            """이 비율로 실제로 받는 값을 **카오스로 환산**해서 돌려준다. 못 팔면 0."""
            bb = best_bundle({"chaos": pair[0], "rate": pair[1]}, held_by_id.get(cid, 0))
            return 0.0 if not bb else bb["get"] * values.get(BASE_ID.get(base, ""), 0)

        rows, n_kept, n_fixed = [], 0, 0
        for cid, L in sorted(lines.items(), key=lambda x: -(x[1].get("chaos") or 0)):
            base = ko_base.get(L["base"], L["base"])
            pair = poe_ninja.pair_from_line(L)
            want = keep_base.get(cid)
            if want and want != base:
                alt = poe_ninja.rate_for(values, cid, BASE_ID.get(want, ""))
                if alt:
                    base, pair = want, alt
                    n_kept += 1

            # 🔴 보유량이 있는 줄은 **실제로 더 많이 받는 기준**으로 고른다.
            #    예전 초기화로 「야생 생기 4,000개 = 0 디바인」처럼 굳어버린 줄을 여기서 되살린다.
            #    (그 화폐 자신을 기준으로 삼는 건 제외 — 카오스를 카오스로 팔 수는 없다)
            qty = held_by_id.get(cid, 0)
            if qty and pair:
                other = BASE_CHAOS if base == BASE_DIV else BASE_DIV
                oid = BASE_ID.get(other, "")
                if oid != cid:
                    alt = poe_ninja.rate_for(values, cid, oid)
                    if alt and realized(cid, alt, other) > realized(cid, pair, base):
                        base, pair = other, alt
                        n_fixed += 1
            if not pair:
                continue
            rows.append({"name": names.get(cid, cid), "base": base,
                         "chaos": pair[0], "rate": pair[1], "id": cid})

        name_by_id = {r["id"]: r["name"] for r in rows}
        base_by_name = {r["name"]: r["base"] for r in rows}
        # 🔴 초기화는 **한 품목에 한 줄**로 갈아 끼운다 (기준도 여기서 정해진다).
        #    그런데 보유량은 기준별로 나뉘어 있을 수 있다 (EQ장) —
        #    그대로 두면 새 줄에 없는 기준에 붙은 것이 **조용히 사라져 보인다.**
        #    그래서 그 품목 것을 **다 합쳐 새 줄의 기준에** 얹는다. 잃는 것이 없다.
        moved, n_moved = {}, 0
        for nm, qty in self.held.items():
            tgt = name_by_id.get(id_by_old.get(nm, ""), None)
            if tgt and tgt != nm:
                n_moved += 1
            key = tgt or nm
            total = (sum(int(x or 0) for x in qty.values())
                     if isinstance(qty, dict) else int(qty or 0))
            if total:
                moved.setdefault(key, {})
                b2 = base_by_name.get(key, BASE_CHAOS)
                moved[key][b2] = moved[key].get(b2, 0) + total
        self.held = moved

        self.rows[:] = rows                 # 통째로 교체 = 초기화

        # 🔴 표(그리드)도 같이 초기화한다 — 두 탭 모두.
        #    정렬·검색이 남아 있으면 새로 받은 표가 걸러진 채로 보여서
        #    「초기화했는데 계산 탭에 안 넘어온다」로 읽힌다.
        #    「보유한 것만」도 푼다. 안 그러면 환율 탭엔 926줄인데
        #    계산 탭엔 보유 중인 몇 줄만 남아 「전부 안 넘어왔다」로 보인다.
        #    (줄이 많아지면 검색·정렬로 추리면 된다)
        self.only_held.set(False)
        self._sort.clear()
        for var in (getattr(self, "calc_q", None), getattr(self, "rate_q", None)):
            if var is not None:
                var.set("")
        self.calc.selection_set(())
        self.rate.selection_set(())
        self.refresh()
        self.note("poe.ninja 시세로 초기화 — 두 탭 %d줄 · 정렬·검색·「보유한 것만」 해제 · "
                  "보유량 %d건 이름 이전 · "
                  "기준 화폐 %d건 유지 · %d건 더 받는 쪽으로 교정. "
                  "글로벌 집계라 인게임과 −4%%~+5%% 차이가 납니다"
                  % (len(rows), n_moved, n_kept, n_fixed))

    # ── 화폐 선택 모달 ─────────────────────────────────────────────────
    def _picker(self):
        if pick_currency is None:
            messagebox.showwarning("파일 없음",
                                   "poe_picker2.py 와 poe_db.py 를 이 폴더에 두십시오.")
            return None
        return pick_currency(self)

    def pick_into_entry(self):
        """「화폐 추가」의 품목 칸을 모달로 채운다."""
        r = self._picker()
        if r:
            self.e_name.delete(0, "end")
            self.e_name.insert(0, r["text"])
            self._pending_id = r["id"]
            self.note(f"{r['text']} 선택됨 ({r['id']})")

    def change_name(self, i):
        """이미 있는 줄의 품목을 바꾼다. 보유량도 새 이름으로 같이 옮긴다."""
        r = self._picker()
        if not r:
            return
        row = self.rows[i]
        old = row["name"]
        new = r["text"]
        if new == old:
            return
        # ⚠ 여기도 **이름+기준**이다 (EQ장)
        if any(x is not row and x["name"] == new
               and x.get("base", BASE_CHAOS) == row.get("base", BASE_CHAOS)
               for x in self.rows):
            messagebox.showwarning(
                "중복", f"'{new} : {row.get('base', BASE_CHAOS)}' 은(는) 이미 있습니다.")
            return
        row["name"] = new
        row["id"] = r["id"]                  # 웹 거래소 id — poe.ninja 연결용
        if old in self.held:                 # 보유량은 이름을 따라간다
            # ⚠ 기준별 묶음을 **통째로** 옮긴다 (EQ장)
            self.held[new] = self.held.pop(old)
        self.refresh()
        self.note(f"품목 {old} → {new}")

    # ── 추가 / 삭제 ────────────────────────────────────────────────────
    def add(self):
        name = self.e_name.get().strip()
        if not name:
            messagebox.showwarning("입력 오류", "품목 이름을 넣으십시오.")
            return
        # 🔴 **이름만으로 막지 않는다** (EQ장 · 사용자 지적 「혈기 생기 결정 : 디바인을
        #    만들 수가 없네?」). 같은 품목이라도 **기준 화폐가 다르면 딴 줄**이다 —
        #    인게임 화폐 교환소에서 실제로 둘 다 걸 수 있는 자리다.
        #    ⚠ 보유량도 줄마다 따로 세므로 「전부 팔면」이 두 번 세지 않는다
        base_new = self.add_base.get()
        if any(r["name"] == name and r.get("base", BASE_CHAOS) == base_new
               for r in self.rows):
            messagebox.showwarning(
                "중복",
                f"'{name} : {base_new}' 은 이미 있습니다." + chr(10) * 2 + "기준 화폐가 다르면 따로 넣을 수 있습니다.")
            return
        try:
            chaos = float(self.e_chaos.get())
            rate = float(self.e_rate.get())
            held = int(float(self.e_held.get() or 0))
            if chaos <= 0 or rate <= 0 or held < 0:
                raise ValueError
        except ValueError:
            messagebox.showwarning(
                "입력 오류",
                "시장 비율 두 칸은 0보다 큰 숫자, 보유량은 0 이상이어야 합니다.\n\n"
                "인게임 화폐 교환의 「시장 비율」을 그대로 옮겨 적으십시오.\n"
                "   요청 = 기준 화폐 쪽 숫자\n"
                "   보유 = 파는 화폐 쪽 숫자")
            return
        base = base_new
        newrow = {"name": name, "base": base, "chaos": chaos, "rate": rate}
        if getattr(self, "_pending_id", None):
            newrow["id"] = self._pending_id
            self._pending_id = None
        self.rows.append(newrow)
        if held:
            held_set(self.held, newrow, held)
        self.e_name.delete(0, "end")
        self.e_chaos.delete(0, "end"); self.e_rate.delete(0, "end")
        self.e_held.delete(0, "end"); self.e_held.insert(0, "0")

        # 🔴 보유량 0 으로 추가하면 「보유한 것만」에 걸려 계산 탭에서 사라진다.
        #    「추가했는데 계산 탭에 안 나온다」가 이것이었다. 필터를 풀어 보이게 한다.
        hint = ""
        if not held and self.only_held.get():
            self.only_held.set(False)
            hint = " · 「보유한 것만」을 풀어 계산 탭에 띄웠습니다"
        # 검색 필터가 걸려 있으면 새 줄이 또 안 보인다. 안 걸리는 필터만 푼다.
        for var, label in ((self.calc_q, "계산"), (self.rate_q, "환율")):
            q = var.get().strip().lower()
            if q and not self.match(newrow, q):
                var.set("")
                hint += f" · {label} 탭 검색 해제"

        self.refresh()
        self.focus_row(len(self.rows) - 1)
        self.note(f"{name} 추가됨 — 개당 {chaos / rate:,.6g} {base}"
                  + (f" · 보유량 {held:,}개" if held else "") + hint)

    def remove(self):
        sel = self.rate.selection()
        if not sel:
            messagebox.showinfo("선택 없음", "환율 탭에서 지울 줄을 먼저 고르십시오.")
            return
        i = int(sel[0])
        if messagebox.askyesno("삭제", f"'{self.rows[i]['name']}' 을 지울까요?"):
            held_pop(self.held, self.rows[i])
            self.rows.pop(i)
            self.refresh()

    # ── 도움말 ─────────────────────────────────────────────────────────
    # ═══ 🔴 탭마다 다른 도움말 (DN장 · 사용자 지시) ═══════════════════════
    # 「하단에 도움말이 있는데 프로그램 전체에 대한 도움말이 되어 있는 것 같다.
    #   탭마다 도움말을 클릭했을 때 **해당 탭에 대한 도움말**을 기록해 주고 정렬 맞춰 줘」
    #
    # 예전에는 `messagebox` 하나에 계산·환율 이야기만 길게 들어 있었다 (탭 여섯 중 둘).
    # 유니크·제작·시뮬레이터·제작 순서는 **한 줄도 없었다.**
    #
    # 🔴 **정렬은 칸을 나눠서 맞춘다.** 한글은 폭이 제각각이라 **빈칸으로는 못 맞춘다** —
    #    왼쪽(이름)·오른쪽(설명) 두 칸을 `grid` 로 두고 왼쪽 폭을 못 박는다.
    # ⚠ 줄이 길면 **접는다** (`wraplength`) — 안 접으면 그 줄이 창 폭을 끈다 (AP장).
    HELP_LAB_W = 150            # 왼쪽 이름 칸 (px)
    HELP_W, HELP_H = 780, 560   # 도움말 창

    # ⚠ **여기 글에 `**굵게**` 나 이모지를 쓰지 말 것** — Tk 라벨은 문서 문법을 모르고,
    #   이모지(🔴)는 글꼴이 없어 **네모나 동그라미**로 찍힌다 (찍어 보고 둘 다 걸렀다).
    #   별표가 화면에 그대로 찍힌다 (DA장에서 한 번 물리고 여기서 또 물렸다).
    # 탭 이름 → (한 줄 요약, [(왼쪽, 오른쪽), …])
    #   왼쪽이 "■" 로 시작하면 **소제목** · 빈 글이면 **온 줄 설명**이다
    HELP = {
        "계산": ("가진 화폐를 다 팔면 얼마인가 — 평소엔 이 탭만 봅니다.", [
            ("■ 표", ""),
            ("가지고 있는 화폐", "창고에 있는 개수입니다. 줄을 더블클릭해서 고칩니다."),
            ("걸 묶음", "인게임 「시장 비율」 칸에 그대로 넣을 두 숫자입니다 (요청 : 보유)."),
            ("파는 화폐", "그 묶음으로 실제로 넘기는 개수입니다."),
            ("받는 값", "그 대가로 받는 양과 기준 화폐입니다."),
            ("거래처", "어디서 바꾸는지. 둘 중 하나이고 둘 다인 품목은 없습니다."),
            ("", "화폐 교환소 — 인게임 목록에 이번 리그도 올라와 있습니다."),
            ("", "웹 거래소 — 화폐 교환소에 없어 홈페이지에서 사람과 직접 거래합니다"
                 " (줄이 회색으로 흐려집니다)."),
            ("검색", "품목명·웹 거래소 id 로 줄을 걸러냅니다."
                     " 걸러도 아래 합계는 안 바뀝니다 — 언제나 전부 판 값입니다."),
            ("보유한 것만", "보유량이 0 인 줄을 감춥니다."),
            ("■ ★ 걸 묶음", ""),
            ("", "시장 비율을 그대로 걸면 나눠떨어지지 않아 손해를 봅니다."
                 " 「걸 묶음」은 정수로 떨어지는 묶음을 찾아 줍니다 —"
                 " 환율을 조금 손해 보고도 더 받는 자리가 있습니다."),
            ("", "맨 아래 파란 칸이 최종 답입니다. ★ 줄은 특히 이득이 큰 것을 짚어 줍니다."),
            ("■ ⇄ 뒤집기", ""),
            ("", "인게임에서 Ctrl 로 요청·보유를 맞바꾸는 것과 같습니다."
                 " 품목↔기준 화폐, 요청↔보유 네 값이 다 자리를 바꿉니다."),
            ("", "시장 비율을 반대로 넣었을 때 이것으로 고칩니다."),
        ]),
        "환율": ("시세가 바뀔 때만 보는 탭입니다.", [
            ("기준 화폐", "이 화폐가 무엇과 거래되는지 (카오스 / 디바인)."),
            ("요청 : 보유", "인게임 「시장 비율」 두 숫자를 그대로 적습니다."),
            ("", "디바인을 팔 때  기준 카오스 · 193 : 1"),
            ("", "생기를 팔 때    기준 카오스 ·   1 : 52.44"),
            ("", "감시자의 눈     기준 디바인 ·   9 : 1"),
            ("개당 기준", "화폐 하나가 기준 화폐 몇 개인지 — 방향 확인용입니다."),
            ("보유량", "계산 탭과 같은 값입니다. 계산 탭은 「보유한 것만」으로 걸러지니,"
                      " 0 인 줄은 여기서 넣으십시오."),
            ("poe.ninja", "시세를 통째로 받아 옵니다. 기준 화폐는 우리가 정합니다 —"
                          " 저쪽이 정하게 두면 디바인 시세가 카오스 환산으로 들어옵니다."),
            ("■ 왜 화폐마다 기준이 다른가", ""),
            ("", "화폐 교환소는 유저 호가라 「카오스 대비」와 「디바인 대비」가 딱"
                 " 맞아떨어지지 않습니다. 카오스 값을 디바인으로 나눠 견주면 실제 호가와"
                 " 어긋나므로, 실제로 거래하는 단위 그대로 적습니다."),
            ("■ 정렬", ""),
            ("", "열 이름을 누르면 그 열로 정렬합니다 — ▲오름 · ▼내림 · 세 번이면 원래대로."),
            ("", "「요청」은 기준이 다르면 그대로 못 견주므로 기준으로 먼저 묶습니다."
                 " 싼 것을 찾을 때는 「개당 기준」으로 정렬하십시오."),
        ]),
        "유니크": ("유니크 1,257종을 찾아보는 탭입니다.", [
            ("검색", "이름·기본형·출처는 물론 속성 글까지 걸립니다 —"
                    " 「물리 피해」로 찾으면 그 속성을 가진 유니크가 다 나옵니다."),
            ("갈래 · 구할 수 있나 · 리그", "위 콤보 셋으로 좁힙니다."),
            ("줄을 누르면", "정보 창이 열립니다 — 그림 · 요구 사항 · 기본형 수치 ·"
                          " 퀄리티 20% · 고정 속성 · 속성 · 플레이버 문구."),
            ("Ctrl+클릭", "한글 이름을 복사합니다 (Ctrl+Shift+클릭이면 영문 이름)."),
            ("", "기본형 수치는 그 기본형의 값이지 다 만든 유니크의 값이 아닙니다."
                 " 퀄리티 20% 줄은 뽑은 값이 아니라 계산한 값입니다."),
        ]),
        "카드": ("점술 카드 449장 — 무엇을 모으면 무엇이 나오나.", [
            ("검색", "이름은 물론 보상까지 걸립니다 — 「헤드헌터」로 찾으면 그것을 주는"
                    " 카드가 다 나옵니다. 드랍처·플레이버 문구도 걸립니다."),
            ("장수", "세트를 채우는 데 필요한 장수입니다. 위 콤보로 좁힐 수 있습니다."),
            ("드랍처", "지역이 정해진 카드는 지역을, 보스가 정해진 카드는 보스 이름을,"
                     " 둘 다 아닌 카드는 조건을 적습니다. 449장 중 441장에 있습니다."),
            ("줄을 누르면", "정보 창이 열립니다 — 그림 · 장수 · 보상 · 드랍처 ·"
                          " 플레이버 문구."),
            ("보상 색", "인게임과 같습니다. 주황은 유니크, 청록은 젬, 빨강은 타락입니다."),
            ("■ 거꾸로 찾기", ""),
            ("", "유니크 이름을 검색창에 치면 그것을 주는 카드가 걸립니다."
                 " 반대로 유니크 탭의 정보 창에도 「이 아이템을 주는 카드」 줄이 있습니다."),
            ("■ 자료는 어디서 왔나", ""),
            ("", "보상 · 세트 장수 · 「어디서 나오나」는 poewiki 것입니다. 정보 창에도 적어 둡니다."),
            ("", "나머지(이름 · 플레이버 문구 · 지역명 · 몬스터명)는 인게임 표기 그대로입니다."),
            ("", "겸손 · 자만심 두 장은 플레이버 문구가 없고,"
                 " 심장의 투영 · 바알의 보물 두 장은 아직 그림이 없습니다."),
            ("", "게임에서 지워진 21장은 목록에서 빠집니다 (유니크 탭과 같습니다)."
                 " 자료에는 470장이 다 남아 있습니다."),
        ]),
        "스킬젬": ("스킬 젬 872종 — 태그 · 요구 · 퀄리티 · 레벨별 수치.", [
            ("검색", "이름·원본 이름·태그는 물론 「무엇을 지원하나」까지 걸립니다 —"
                    " 「투사체 스킬」로 찾으면 그것을 떠받치는 보조 젬이 다 나옵니다."),
            ("무엇을 지원하나", "보조 젬이 어떤 스킬에 붙는지입니다 (인게임 젬 카드의 그 줄)."
                             " 271종에 있습니다."),
            ("", "보조 젬만이 아닙니다 — 주문투척 · 신비학자 낙인 · 장군의 함성처럼"
                 " 다른 스킬을 떠받치는 액티브 젬도 이 줄을 갖습니다."),
            ("갈래", "스킬 · 보조 · 바알 · 변성. 변성 젬은 원본 스킬의 다른 갈래입니다."),
            ("속성 · 태그", "위 콤보로 좁힙니다. 흰 젬은 속성 칸이 비어 있습니다"
                          " — 능력치를 안 타기 때문입니다."),
            ("줄을 누르면", "정보 창이 열리고 아래에 레벨별 표가 붙습니다 —"
                          " 젬 레벨 · 요구 레벨 · 힘 · 민첩 · 지능 · 마나 · 수치."),
            ("퀄리티 20%", "퀄리티를 20%까지 올렸을 때 무엇이 붙는지입니다"
                          " (인게임 젬 카드의 그 줄)."),
            ("", "젬 888종 중 619종에만 있습니다. 나머지는 퀄리티 효과가 화면에 안 띄우는"
                 " 내부 수치라 적을 글이 없어 줄을 아예 그리지 않습니다."),
            ("■ 자료는 어디서 왔나", ""),
            ("", "이름 · 태그 · 레벨별 수치 · 마나는 인게임 표기 그대로입니다."),
            ("", "레벨별 요구 능력치만 poewiki 것입니다."),
            ("", "요구 능력치가 통째로 빈 젬이 있습니다. 그때는 표 아래에 그렇다고 적습니다."),
            ("", "변성 젬은 원본과 그림이 같습니다 — 인게임도 같습니다."),
        ]),
        "제작": ("이 기본형에 무엇이 굴러가나를 보는 탭입니다 (craftofexile 의 계산기).", [
            ("부위 → 계열 → 기본형", "차례로 좁혀 갑니다. 아이템 레벨도 같이 봅니다."),
            ("제작법", "무엇으로 굴리나. 고르면 칩 하나로 접히고, 이름을 누르면 다시 펴집니다."),
            ("", "접두·접미 · 화석 · 에센스 · 영향력 엑잘 — 이 넷은 같은 표를 다시 계산합니다."),
            ("", "세계 포식자 · 작열의 총주교 — 엘드리치 고정 속성입니다 (접두·접미가 아닙니다)."),
            ("", "타락 고정 속성 · 작업대 · 성유 · 야수 · 수확 · 미궁 — 목록을 보여줍니다."),
            ("태그 칩", "한 번 누르면 「있어야」, 두 번이면 「없어야(¬)」, 세 번이면 끕니다."),
            ("요구 조건", "표에서 줄을 골라 담으면 그것들이 한 아이템에 같이 붙을 확률을"
                        " 굴려서 냅니다 (저쪽 계산기의 핵심)."),
            ("줄을 누르면", "그 모드를 아래 칸에 온전히 폅니다 (티어·요구·가중치·범위)."),
            ("■ 두 백분율", ""),
            ("", "접두% = 가중치 ÷ 기본 구획의 접두 합 · 전체% = 접두+접미 합 기준입니다."
                 " 영향력·장막은 그 위에 얹히는 것이라 다 더하면 100을 넘습니다."),
            ("그룹", "번호가 같은 줄은 한 아이템에 하나만 붙습니다."
                    " 번호가 없으면 같이 못 붙는 짝이 없다는 뜻입니다."),
        ]),
        "시뮬레이터": ("화폐를 눌러 실제로 굴려 보는 탭입니다.", [
            ("부위 → 계열 → 기본형", "제작 탭과 같은 차례입니다. 「요구 84」는 요구 레벨이고"
                                  " 옆의 「아이템 레벨」과는 다른 값입니다."),
            ("처음부터", "빈 일반 아이템으로 되돌립니다 — 영향력 칸과 재료까지 다 풉니다."),
            ("화폐 단추", "쓸 수 있는 것만 살아 있습니다. 못 쓰면 눌러 보면 까닭이 아래에 뜹니다."),
            ("", "신성한·축복의 오브는 늘 잠겨 있습니다 — 우리는 값을 안 굴립니다."),
            ("재료 넷", "공명기 · 에센스 · 작업대 · 기폭제는 누르면 오른쪽에 칸이 붙습니다."
                     " 거기서 고르고 [적용]을 눌러야 굴러갑니다. [닫기]면 칸이 없어집니다."),
            ("공명기", "공명기를 고르고 화석을 담습니다. 인게임과 같이 소켓을 다 채워야"
                     " 쓸 수 있고, 희귀 아이템에만 씁니다."),
            ("에센스", "등급(속삭이는 … 귀를 찢는) · 갈래(증오·비애·탐욕 …) · 검색으로 거릅니다."),
            ("기폭제", "무슨 갈래를 키우는지 인게임 설명 그대로 적어 둡니다."
                     " 반지·목걸이·허리띠에만 씁니다."),
            ("표 「구분」", "접두·접미와 출처를 적습니다 (「접미 · 쉐이퍼」·「접두 작업대」)."),
            ("원하는 모드", "찾을 말을 적고 [확률]을 누르면 다음 하나에서 나올 확률과"
                         " 평균 몇 번인지를 냅니다. 0% 면 왜 0인지도 적습니다."),
            ("", "바알 오브는 굳히기만 합니다 — 타락 고정 속성은 제작 탭에서 봅니다."
                 " 굳히고 나면 아무것도 못 씁니다 (바알 오브도)."),
        ]),
        "제작 순서": ("순서를 짜 놓고 몇천 번 돌려 통계를 내는 탭입니다"
                   " (craftofexile 의 Simulator).", [
            ("단계 추가", "방법을 고르고, 조건과 성공·실패 행동을 정합니다."),
            ("조건", "모드(계열·티어)나 세는 것(빈 자리 수 …)입니다. 묶음으로 괄호도 칩니다."),
            ("몇 개 채우면 성공", "비우면 전부(다 맞아야 성공)이고, 1을 넣으면"
                               " 하나만 맞아도 성공입니다."
                               " 흔한 조건이 하나 끼면 성공률만 높고 찾던 조합은 안 나옵니다."),
            ("성공 · 실패", "다음 단계 · 끝낸다 · 몇 단계로 · 되풀이 · 처음부터."),
            ("처음부터", "시작 아이템으로 되돌려 1단계부터 다시 합니다"
                      " (굴리던 것을 들고 가지 않습니다)."),
            ("돌린다", "몇 번 칸만큼 돌립니다. 돌리는 동안 [멈춘다]가 듣습니다."),
            ("결과", "단계마다 몇 번 돌려 몇 번 통과했는지 · 몇 번에 한 번인지."),
            ("", "「몇 번에 한 번」은 그 단계 기준입니다 — 처음부터로 되돌아 여러 번 밟으면"
                 " 1,000판을 돌려도 그 단계는 20만 번이 될 수 있습니다."),
            ("하나 얻는 데 쓰는 재료", "평균 몇 개 쓰는지입니다. 값(카오스)은 안 적습니다 —"
                                  " 시세는 리그 내내 바뀌어서 숫자로 박으면 곧 거짓이 됩니다."),
            ("아이템 · 차례", "성공한 아이템 스무 개와, 사람이 읽는 순서 글입니다."),
            ("", "성공이 0이면 안내줄의 막힌 까닭부터 보십시오 —"
                 " 「일반 아이템에만 씁니다」처럼 첫 단계에서 막힌 경우가 많습니다."),
        ]),
    }

    def help(self):
        """🔴 **지금 보고 있는 탭의** 도움말을 연다 (DN장 · 사용자 지시).

        ⚠ 탭 이름을 못 읽으면 계산 탭 것을 낸다 (창이 안 뜨는 것보다 낫다).
        """
        try:
            tab = self.nbw.tab(self.nbw.select(), "text")
        except tk.TclError:
            tab = "계산"
        head, rows = self.HELP.get(tab, self.HELP["계산"])
        win = tk.Toplevel(self)
        win.withdraw()
        win.title("도움말 — %s" % tab)
        win.transient(self)
        top = ttk.Frame(win, padding=(14, 12, 14, 6))
        top.pack(side="top", fill="x")
        tk.Label(top, text="[%s] 탭" % tab, font=(FONT, 13, "bold"),
                 anchor="w").pack(anchor="w")
        ttk.Label(top, text=head, font=(FONT, 10), foreground="#555",
                  wraplength=self.HELP_W - 40, justify="left").pack(anchor="w",
                                                                   pady=(2, 0))
        # 🔴 **굴러가는 칸** — 도움말이 창보다 길다. 캔버스 + 안쪽 틀 (제작 순서와 같은 수법)
        body = ttk.Frame(win)
        body.pack(side="top", fill="both", expand=True, padx=(14, 0))
        cv = tk.Canvas(body, highlightthickness=0, width=self.HELP_W,
                       height=self.HELP_H)
        sb = ttk.Scrollbar(body, orient="vertical", command=cv.yview)
        cv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        cv.pack(side="left", fill="both", expand=True)
        inner = ttk.Frame(cv)
        wid = cv.create_window((0, 0), window=inner, anchor="nw")
        inner.bind("<Configure>", lambda _e: cv.configure(scrollregion=cv.bbox("all")))
        cv.bind("<Configure>", lambda e: cv.itemconfig(wid, width=e.width))
        cv.bind("<MouseWheel>", lambda e: cv.yview_scroll(-(e.delta // 120), "units"))
        inner.columnconfigure(1, weight=1)

        r = 0
        for left, right in rows:
            if left.startswith("■"):                      # 소제목
                tk.Label(inner, text=left, font=(FONT, 10, "bold"), anchor="w",
                         fg="#1F3864").grid(row=r, column=0, columnspan=2,
                                            sticky="w", pady=(10, 2))
            elif left:                                    # 이름 + 설명
                ttk.Label(inner, text=left, font=(FONT, 9, "bold"), anchor="nw",
                          width=0).grid(row=r, column=0, sticky="nw", pady=1)
                ttk.Label(inner, text=right, font=(FONT, 9), justify="left",
                          wraplength=self.HELP_W - self.HELP_LAB_W - 40
                          ).grid(row=r, column=1, sticky="w", padx=(10, 0), pady=1)
            else:                                         # 온 줄 설명 (한 칸 들여쓴다)
                ttk.Label(inner, text=right, font=(FONT, 9), foreground="#444",
                          justify="left", wraplength=self.HELP_W - 60
                          ).grid(row=r, column=0, columnspan=2, sticky="w",
                                 padx=(16, 0), pady=1)
            r += 1
        # 🔴 이름 칸 폭을 **못 박아** 오른쪽 글이 다 같은 자리에서 시작하게 한다 —
        #    한글은 글자 폭이 제각각이라 빈칸으로는 절대 안 맞는다 (사용자가 짚은 「정렬」)
        inner.columnconfigure(0, minsize=self.HELP_LAB_W)

        bar = ttk.Frame(win, padding=(14, 8, 14, 12))
        bar.pack(side="top", fill="x")
        ttk.Label(bar, font=(FONT, 9), foreground="#888",
                  text="탭마다 도움말이 따로 있습니다 — 보고 싶은 탭에서 누르십시오."
                  ).pack(side="left")
        ttk.Button(bar, text="닫기", command=win.destroy).pack(side="right")
        win.update_idletasks()
        win.geometry("+%d+%d" % (self.winfo_rootx() + 60, self.winfo_rooty() + 40))
        win.deiconify()
        return win

    # ── 환율 제안 (BR장) ──────────────────────────────────────────────
    def suggest(self):
        """「환율 제안」 — 이제 **걸 묶음**을 내민다. 계산 탭과 결론이 같다.

        🔴 예전에는 `better_rates` 로 **환율을 0.01씩 올려 훑은** 결과를 내밀고,
           고르면 그 값을 **환율표에 써 넣었다.** 두 가지가 틀렸다.

           ① 계산 탭의 「걸 묶음」(`best_bundle`)과 **결론이 다르다.**
              혈기생기 20.83 · 1,000개 → 0.01 훑기는 21.0(묶음 21:1)로 47 카오스,
              걸 묶음은 125:6 으로 **48 카오스**다. 제안이 더 적게 받는 값을 권했다.
           ② **시장 환율 칸에 지어낸 값을 써 넣는다.** 다음에 poe.ninja 로 갱신하면
              사라지고, 그 전까지는 합계·환산이 그 거짓 값으로 나온다.

        지금은 **환율을 안 건드린다.** 인게임 화폐 교환소는 「팔 개수 : 받을 개수」를
        내가 정해서 거는 곳이고, 그 두 숫자가 곧 답이다.
        """
        found = []
        for i, row in enumerate(self.rows):
            h = held_get(self.held, row)
            c = settle(row, h)
            bb = best_bundle(row, h) if c else None
            # 「제안」이라는 말이 뜻이 있으려면 **더 받는 줄**만 내밀어야 한다
            if c and bb and bb["get"] > c["get"]:
                found.append((i, row, c, bb))
        # 더 받는 값이 큰 것부터
        found.sort(key=lambda x: (-(x[3]["get"] - x[2]["get"]), x[1]["name"]))

        win = tk.Toplevel(self)
        win.withdraw()
        win.title("환율 제안 — 걸 묶음")
        # ⚠ 열이 열하나라 900px 로는 「거래처」와 아래 단추가 잘렸다 (찍어 보고 알았다)
        win.geometry("980x420")
        win.transient(self)
        # ⚠ 안내 글은 **접는다** (`wraplength`). 한 줄로 두면 창보다 길어 잘린다
        ttk.Label(win, padding=(10, 8, 10, 2), foreground="#555", font=(FONT, 9),
                  justify="left", wraplength=940,
                  text="환율은 안 건드립니다 — 인게임 화폐 교환소는 「팔 개수 : 받을 개수」를"
                       " 내가 정해서 거는 곳입니다."
                       "  아래 「걸 묶음」을 시장 비율 칸에 그대로 넣으면"
                       " 시세대로 걸 때보다 더 받습니다."
                  ).pack(anchor="w")

        cols = ("품목", "보유", "시세대로면", "걸 묶음 (요청:보유)", "몇 번",
                "파는 화폐", "받는 값", "더 받음", "남는 것", "시세 대비", "거래처")
        wds = (95, 70, 85, 125, 55, 75, 85, 70, 70, 70, 75)
        tv = ttk.Treeview(win, columns=cols, show="headings", selectmode="browse")
        for c2, wd in zip(cols, wds):
            tv.heading(c2, text=c2)
            tv.column(c2, width=wd, anchor="w" if c2 in ("품목", "거래처") else "e")
        # ⚠ 화폐 교환소에 없는 것은 **걸 묶음을 인게임에 넣을 수가 없다** — 흐리게 갈라 둔다
        tv.tag_configure("market", background="#F0F0F0", foreground="#666666")
        tv.pack(fill="both", expand=True, padx=10)

        for n, (i, row, c, bb) in enumerate(found):
            mk = self.venue.get(row.get("id") or "") == "market"
            tv.insert("", "end", iid=str(n), tags=(("market",) if mk else ()), values=(
                row["name"], f"{c['held']:,}", f"{c['get']:,} {c['base']}",
                f"{bb['b']:,} : {bb['a']:,}", f"{bb['times']:,}",
                f"{bb['sell']:,}", f"{bb['get']:,} {c['base']}",
                f"+{bb['get'] - c['get']:,}", f"{bb['left']:,}",
                f"{bb['worse_pct']:+.3f}%", self.venue_of(row)))
        if not found:
            ttk.Label(win, padding=10, font=(FONT, 10),
                      text="더 받을 것이 없습니다 — 지금 「걸 묶음」이 이미"
                           " 가장 많이 받는 값입니다."
                      ).pack(anchor="w")

        bar = ttk.Frame(win, padding=10)
        bar.pack(fill="x")
        note = ttk.Label(bar, text="", font=(FONT, 9), foreground="#1F7A1F")
        note.pack(side="left")

        def copy():
            """고른 줄의 **두 숫자**를 클립보드에 넣는다 — 인게임 칸에 그대로 붙인다."""
            sel = tv.selection()
            if not sel:
                messagebox.showinfo("선택 없음", "복사할 줄을 고르십시오.", parent=win)
                return
            _i, row, _c, bb = found[int(sel[0])]
            txt = "%d:%d" % (bb["b"], bb["a"])
            self.clipboard_clear()
            self.clipboard_append(txt)
            note.config(text="%s — %s 복사했습니다" % (row["name"], txt))

        ttk.Button(bar, text="걸 묶음 복사", command=copy).pack(side="right")
        ttk.Button(bar, text="닫기", command=win.destroy).pack(side="right", padx=(0, 6))
        win.update_idletasks()
        win.geometry("+%d+%d" % (self.winfo_rootx() + 40, self.winfo_rooty() + 90))
        win.deiconify()
        self.sug_win, self.sug_tv, self.sug_found = win, tv, found
        return win


if __name__ == "__main__":
    App().mainloop()
