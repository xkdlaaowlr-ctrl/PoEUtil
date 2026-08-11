# -*- coding: utf-8 -*-
"""PoE 화폐/아이템 카탈로그 SQLite — v0.2

  poe_items.db
    category     웹 거래소 API 의 대분류 (화폐 · 조각/갑충석/지도 탐험 · 에센스 ...)
    subcategory  대분류 밑의 계열 (균열 갑충석 · 칼구르 갑충석 ...)
    item         id · 한글명 · 아이콘(BLOB, 48×48 PNG) · 소속
    favorite     즐겨찾기

■ 하위 분류를 어디서 얻나
  웹 거래소 API 에는 하위 분류가 없다. 두 가지를 쓴다.
    1) poedb.tw/kr  — 계열이 영문 slug 에 들어 있다 (Breach_Scarab_of_the_Hive → Breach Scarab)
    2) 한글 이름 접미 2단어 — 갑충석 27계열 중 26개가 poedb 와 정확히 일치했다
  poedb 를 우선 쓰고, 없는 분류는 접미 규칙으로 채운다.

■ 아이콘
  원본이 48×48 · 46×46 · 95×95 등으로 섞여 있어 **48×48 로 통일**해서 BLOB 으로 넣는다.
  비율은 유지하고 남는 자리는 투명하게 채운다 (늘려서 뭉개지 않는다).

빌드:  python poe_db.py            (poedb 까지 긁어서 다시 만든다)
       python poe_db.py --fast     (poedb 생략, 접미 규칙만)
"""
import hashlib
import io
import json
import os
import re
import sqlite3
import sys
import urllib.request

ICON = 48                      # 통일할 아이콘 한 변

if getattr(sys, "frozen", False):
    HERE = os.path.dirname(os.path.abspath(sys.executable))
else:
    HERE = os.path.dirname(os.path.abspath(__file__))
DB_FILE = os.path.join(HERE, "poe_items.db")
STATIC_FILE = os.path.join(HERE, "poe_static.json")
ICON_DIR = os.path.join(HERE, "icons")

# ══ 🔴 잠근 DB (EP장 · 2026-08-09 · 사용자 지시 「아무나 못 열게」) ══════════
#
# 배포본의 `poe_items.db` 는 **SQLCipher(AES-256)로 잠겨 있다.** 여기서 푼다.
#
# 🔴🔴 **이것은 자물쇠가 아니라 문턱이다 — 밝혀 적어 둔다.**
#    받는 사람 컴퓨터에서 앱이 스스로 열어야 하므로 **열쇠가 exe 안에 같이 간다.**
#    얼린 exe 는 풀어서 상수를 다 꺼내 볼 수 있다 (그 방법이 README 재빌드 절에 있다).
#    → **DB 브라우저로 툭 여는 것은 막지만, 작정한 사람은 못 막는다.**
#      그걸 알고 고른 것이다 (사용자에게 그대로 알리고 골랐다).
#
# ⚠ **작업용 DB 는 안 잠근다.** 빌더 스물몇 개와 검사 서른둘이 평범한 sqlite3 로
#   읽고 쓴다. 그래서 `connect()` 가 **파일 머리를 보고** 갈라 연다 —
#   평범한 SQLite 파일은 `SQLite format 3\0` 으로 시작한다.
#
# ⚠ 열쇠는 **날 것(raw key)** 으로 준다 — KDF 를 건너뛰어 여는 것이 빠르다
#   (0.012초). 문구로 주면 매번 PBKDF2 를 돌린다.
SQLITE_MAGIC = b"SQLite format 3\x00"
# 🔴 **모듈 머리에서 부른다** (DF장) — 함수 안에서 처음 부르면 얼린 exe 가 거기서 죽는다
try:
    from sqlcipher3 import dbapi2 as _sqlcipher
except Exception:                       # 없어도 **평문 DB 는** 그대로 돌아간다
    _sqlcipher = None


# 🔴 **열쇠는 소스에 안 둔다** (ES장 · 2026-08-12 · 저장소를 올리기 때문이다).
#    찾는 차례가 셋이다 —
#
#      ① `_secret.py` 의 `DB_KEY`   ← 평소 쓰는 길. **저장소에 안 올린다**(.gitignore)
#      ② 환경변수 `POE_DB_KEY`      ← 빌드 기계에 넣어 두고 쓸 때
#      ③ 없으면 None               ← 잠긴 DB 를 못 연다. 평문 DB 는 그대로 열린다
#
# 🔴 **얼린 exe 는 그대로 돈다.** `_secret.py` 를 여기서 `import` 하므로 PyInstaller 가
#    그 모듈을 exe 안에 같이 굽는다 — 받는 사람 컴퓨터에 그 파일이 없어도 된다.
#    (환경변수로만 읽게 하면 **받는 사람 쪽에 그 변수가 없어** DB 를 못 연다. 그 길은 안 쓴다.)
#
# ⚠ 그래도 **자물쇠가 아니라 문턱이다** — exe 안에 있는 것은 꺼낼 수 있다 (위 머리말).
#   소스에서 뺀 것은 **저장소를 보는 사람**에게까지 그냥 보이지는 않게 하려는 것뿐이다.
try:
    from _secret import DB_KEY as _DB_KEY
except Exception:
    _DB_KEY = os.environ.get("POE_DB_KEY") or None


def _raw_key():
    """날 열쇠 64자리 16진수. 없으면 None (잠긴 DB 를 못 연다는 뜻)."""
    if not _DB_KEY:
        return None
    k = _DB_KEY.strip()
    # 16진수 64자리면 그대로 쓰고, 아니면 문구로 보고 해시해서 날 열쇠로 만든다
    if len(k) == 64 and all(c in "0123456789abcdefABCDEF" for c in k):
        return k.lower()
    return hashlib.sha256(k.encode("utf-8")).hexdigest()


def is_locked(path=None):
    """그 DB 가 잠겨 있나 (평범한 SQLite 가 아닌가)."""
    p = path or DB_FILE
    try:
        with open(p, "rb") as f:
            return f.read(16) != SQLITE_MAGIC
    except OSError:
        return False

BASE = "https://poe.kakaogames.com"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")

# poedb 에서 계열을 긁어올 페이지 — (poedb 경로, 이 계열이 속한 웹 거래소 분류 키워드)
POEDB_PAGES = [
    # 이 형식(<a class="whiteitem ...">)으로 목록을 내주는 페이지만 쓴다.
    # 에센스·기폭제·성유 페이지는 구조가 달라 아무것도 안 나오므로 접미 규칙에 맡긴다.
    ("/kr/Scarab", "갑충석"),
]

SCHEMA = """
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS category (
    id    INTEGER PRIMARY KEY,
    name  TEXT UNIQUE NOT NULL,
    sort  INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS subcategory (
    id          INTEGER PRIMARY KEY,
    category_id INTEGER NOT NULL REFERENCES category(id),
    name        TEXT NOT NULL,
    source      TEXT NOT NULL DEFAULT 'suffix',   -- poedb | suffix
    sort        INTEGER NOT NULL DEFAULT 0,
    UNIQUE(category_id, name)
);
CREATE TABLE IF NOT EXISTS item (
    id             TEXT PRIMARY KEY,
    name           TEXT NOT NULL,
    category_id    INTEGER NOT NULL REFERENCES category(id),
    subcategory_id INTEGER REFERENCES subcategory(id),
    poedb_slug     TEXT,
    image          BLOB,
    sort           INTEGER NOT NULL DEFAULT 0,
    -- 게임에서 삭제됐나 · 어느 판에서 삭제됐나. poe1_data/mark_gone.py 가 채운다.
    -- 이 두 열은 **사실 기록**이다. 화면에 띄우지 않는다.
    removed         INTEGER NOT NULL DEFAULT 0,
    removed_version TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS favorite (
    item_id TEXT PRIMARY KEY REFERENCES item(id)
);
CREATE INDEX IF NOT EXISTS ix_item_cat ON item(category_id);
CREATE INDEX IF NOT EXISTS ix_item_sub ON item(subcategory_id);
CREATE INDEX IF NOT EXISTS ix_item_name ON item(name);
"""


# ── 이미지 ─────────────────────────────────────────────────────────────
def normalize_icon(raw, size=ICON):
    """어떤 크기로 오든 size×size PNG 로 통일. 비율 유지, 남는 곳은 투명."""
    try:
        from PIL import Image
    except ImportError:
        return raw                      # Pillow 가 없으면 원본 그대로
    try:
        im = Image.open(io.BytesIO(raw)).convert("RGBA")
    except Exception:
        return None
    if im.size != (size, size):
        w, h = im.size
        s = min(size / w, size / h)
        im2 = im.resize((max(1, int(round(w * s))), max(1, int(round(h * s)))),
                        Image.LANCZOS)
        canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        canvas.paste(im2, ((size - im2.width) // 2, (size - im2.height) // 2), im2)
        im = canvas
    buf = io.BytesIO()
    im.save(buf, "PNG", optimize=True)
    return buf.getvalue()


# ── 원천 데이터 ────────────────────────────────────────────────────────
def _static():
    if os.path.exists(STATIC_FILE):
        return json.load(io.open(STATIC_FILE, encoding="utf-8"))
    req = urllib.request.Request(BASE + "/api/trade/data/static",
                                 headers={"User-Agent": UA})
    d = json.loads(urllib.request.urlopen(req, timeout=30).read().decode("utf-8"))
    io.open(STATIC_FILE, "w", encoding="utf-8").write(json.dumps(d, ensure_ascii=False))
    return d


def poedb_families(log=print):
    """poedb 에서 {한글 아이템명: (계열 한글명, 영문 slug)} 를 긁는다."""
    out = {}
    hdr = {"User-Agent": UA, "Accept-Language": "ko,en;q=0.8"}
    for path, _hint in POEDB_PAGES:
        try:
            req = urllib.request.Request("https://poedb.tw" + path, headers=hdr)
            html = urllib.request.urlopen(req, timeout=30).read().decode("utf-8", "ignore")
        except Exception as e:
            log("  poedb %s 실패: %s" % (path, type(e).__name__))
            continue
        rows = re.findall(r'<a class="whiteitem [^"]*"[^>]*href="([^"]+)"[^>]*>([^<]+)</a>', html)
        n = 0
        for slug, ko in rows:
            ko = ko.strip()
            slug = slug.split("/")[-1]
            if not ko or ko in out:
                continue
            eng_fam = slug
            for sep in ("_of_the_", "_of_"):
                if sep in eng_fam:
                    eng_fam = eng_fam.split(sep)[0]
                    break
            out[ko] = (eng_fam, slug)
            n += 1
        log("  poedb %-18s %4d종" % (path, n))
    return out


def suffix_family(name, n=2):
    t = name.split()
    return " ".join(t[-n:]) if len(t) >= n else name


# ── 태그로 묶기 ────────────────────────────────────────────────────────
# 게임 클라이언트가 아이템마다 달아둔 태그다 (client_item.tags).
# 이름 접미 규칙만으로는 「기타」가 너무 커진다 — 화폐 101종 중 54종이 기타였다.
# ⚠ 에센스·갑충석은 **이름 규칙이 더 낫다**. 태그는 essence·scarab 하나로 뭉뚱그려져
#   「에센스 105개」 한 덩어리가 되어 버린다. 그래서 일부러 뺐다.
TAG_GROUP = [
    ("currency_shard", "화폐 파편"),
    ("quality_currency", "품질 화폐"),
    ("extreme_tier_currency", "최상급 화폐"),
    ("high_tier_currency", "상급 화폐"),
    ("mid_tier_currency", "중급 화폐"),
    ("low_tier_currency", "하급 화폐"),
    ("very_low_tier_currency", "최하급 화폐"),
    ("lesser_currency", "하위 화폐"),
    ("eldritch_ember", "이차원 잉걸불"),
    ("eldritch_ichor", "이차원 영액"),
    ("all_eldritch_currency", "이차원 화폐"),
    ("catalyst", "촉매"),
    ("mushrune", "성유"),
    ("affliction_orb", "환영의 오브"),
    ("str_tattoo", "힘 문신"),
    ("dex_tattoo", "민첩 문신"),
    ("int_tattoo", "지능 문신"),
    ("str_runegraft", "힘 룬 접목"),
    ("dex_runegraft", "민첩 룬 접목"),
    ("int_runegraft", "지능 룬 접목"),
    # 점술 카드는 468종이 통째로 「기타」였다. 태그가 **무엇을 주는지**를 말해 주므로
    # 그걸로 묶는다. 구체적인 것(유니크 무기)이 일반적인 것(무기)보다 먼저다.
    ("boss_drop_card", "보스 드랍"),
    ("unique_weapon_divination", "유니크 무기"),
    ("unique_armour_divination", "유니크 방어구"),
    ("unique_jewellery_divination", "유니크 장신구"),
    ("unique_corrupted_divination", "유니크 타락"),
    ("unique_divination", "유니크"),
    ("currency_basic_divination", "기본 화폐"),
    ("currency_league_divination", "리그 화폐"),
    ("currency_divination", "화폐"),
    ("gems_levelled_divination", "젬 레벨"),
    ("gems_quality_divination", "젬 퀄리티"),
    ("gems_divination", "젬"),
    ("maps_divination", "지도"),
    ("weapon_divination", "무기"),
    ("armour_divination", "방어구"),
    ("jewellery_divination", "장신구"),
    ("corrupted_divination", "타락"),
]


def tag_group(tags):
    """태그 목록 → 묶음 이름. 없으면 None. 위에 적힌 순서가 우선순위다."""
    s = set(tags)
    for t, label in TAG_GROUP:
        if t in s:
            return label
    return None


def client_info(con):
    """이름·슬러그 → (등급, 태그[]) — 그룹을 정하는 데 쓴다."""
    by_slug, by_ko = {}, {}
    try:
        for r in con.execute("SELECT slug, ko, cls, tags FROM client_item"):
            v = (r["cls"] or "", (r["tags"] or "").split(",") if r["tags"] else [])
            if r["slug"]:
                by_slug.setdefault(r["slug"], v)
            if r["ko"]:
                by_ko.setdefault(r["ko"], v)
    except sqlite3.OperationalError:
        pass                                  # 클라이언트 사전이 아직 없으면 그냥 건너뛴다
    return by_slug, by_ko


# ── 빌드 ───────────────────────────────────────────────────────────────
def build(use_poedb=True, log=print):
    data = _static()
    fam_map = poedb_families(log) if use_poedb else {}

    # 🔴 예전에는 DB 파일을 통째로 지웠다. 지금은 클라이언트 사전(client_item)과
    #    유니크 목록(unique_item)이 같은 파일에 있어서 그러면 안 된다.
    #    이 함수가 만드는 세 표만 비운다.
    #    ⚠ favorite 은 건드리지 않는다. 웹 거래소 id 는 그대로라 즐겨찾기가 계속 유효하다.
    con = sqlite3.connect(DB_FILE)
    con.row_factory = sqlite3.Row
    for t in ("item", "subcategory", "category"):
        con.execute("DROP TABLE IF EXISTS %s" % t)
    con.executescript(SCHEMA)
    by_slug, by_ko = client_info(con)
    log("클라이언트 정보: 슬러그 %d · 이름 %d" % (len(by_slug), len(by_ko)))

    # 영문 계열 → 한글 계열 이름 (그 계열에서 가장 많이 나온 접미를 쓴다)
    eng_ko = {}
    for ko, (eng, _slug) in fam_map.items():
        eng_ko.setdefault(eng, {}).setdefault(suffix_family(ko), 0)
        eng_ko[eng][suffix_family(ko)] += 1
    eng_label = {e: max(c.items(), key=lambda x: x[1])[0] for e, c in eng_ko.items()}

    n_item = n_img = 0
    n_sep = 0
    for ci, g in enumerate(data.get("result", [])):
        # 🔴 `id == "sep"` 은 아이템이 아니라 **구획 머리말**이다.
        #    웹 거래소가 목록을 나눠 보여주려고 끼워 넣은 줄이고, text 에 구획 이름이 들어 있다.
        #
        #        sep "지도"              → map-tier-1..16 · 악몽 지도 · 발도 지도 · 바알 사원 지도
        #        sep "역병 걸린 지도"       → blighted-map-tier-*
        #        sep "역병에 유린당한 지도"   → blight-ravaged-map-tier-*
        #        sep "기억의 영향을 받음"    → zana-map-tier-*
        #
        #    이걸 아이템으로 넣으면 ① 「기억의 영향을 받음」 같은 가짜 품목이 생기고
        #    ② id 가 전부 `sep` 이라 기본키가 부딪혀 딱 하나만 살아남는다. 실제로 그랬다.
        #    ③ 무엇보다 **「지도 (10등급)」이 세 개**가 되어 어느 게 역병인지 알 수 없다.
        #    → 머리말은 빼고 그 이름을 **하위 분류로** 쓴다.
        section = {}          # 품목 id → 그 앞에 나온 구획 이름
        cur_sec = None
        for e in (g.get("entries") or []):
            if e.get("id") == "sep":
                cur_sec = (e.get("text") or "").strip() or None
                n_sep += 1
                continue
            if cur_sec:
                section[e.get("id")] = cur_sec
        entries = [e for e in (g.get("entries") or [])
                   if e.get("text") and e.get("id") != "sep"]
        if not entries:
            continue
        cname = g.get("label") or g.get("id") or "기타"
        cur = con.execute("INSERT OR IGNORE INTO category(name, sort) VALUES(?,?)",
                          (cname, ci))
        cid = con.execute("SELECT id FROM category WHERE name=?", (cname,)).fetchone()[0]

        # 이 분류 안에서 계열을 정한다.
        #   ① poedb 계열  ② 클라이언트 태그  ③ 이름 접미 2단어  ④ 접미 1단어  ⑤ 등급
        # 🔴 열쇠는 **품목 id** 다. 한글 이름으로 잡으면 안 된다 —
        #    「지도 (10등급)」이 일반·역병·기억 셋인데 이름이 똑같아서 뒤엣것이 앞을 덮는다.
        #    실제로 지도 55종이 「기억의 영향을 받음」 51 · 「지도」 3 으로 뭉개졌다.
        assign = {}
        for e in entries:
            ko, tid = e["text"], e["id"]
            cls, tags = by_slug.get(tid) or by_ko.get(ko) or ("", [])
            if tid in section:                  # ⓪ 웹 거래소가 직접 나눠 준 구획이 가장 정확하다
                assign[tid] = (section[tid], "sep")
                continue
            if ko in fam_map:
                eng, _slug = fam_map[ko]
                assign[tid] = (eng_label.get(eng, suffix_family(ko)), "poedb")
                continue
            tg = tag_group(tags)
            assign[tid] = (tg, "tag") if tg else (suffix_family(ko), "suffix")

        ko_of = dict((e["id"], e["text"]) for e in entries)

        # 2종 미만인 계열은 묶지 않고 「기타」로 (한 개짜리 하위분류가 수백 개 생기는 걸 막는다)
        cnt = {}
        for tid, (fam, _s) in assign.items():
            cnt[fam] = cnt.get(fam, 0) + 1

        # 혼자 남은 것은 접미 1단어 → 등급 순으로 한 번 더 묶어 본다.
        # 「낯선 화석」·「이질적인 화석」처럼 2단어가 전부 다른 계열이 여기서 살아난다.
        for tid, (fam, src) in list(assign.items()):
            if cnt[fam] >= 2 or src in ("poedb", "tag", "sep"):
                continue
            ko = ko_of[tid]
            cls, _tags = by_slug.get(tid) or by_ko.get(ko) or ("", [])
            for cand in (suffix_family(ko, 1), cls):
                if cand and cand != ko and sum(
                        1 for k in assign if suffix_family(ko_of[k], 1) == cand) >= 2:
                    cnt[fam] -= 1
                    assign[tid] = (cand, "suffix1")
                    cnt[cand] = cnt.get(cand, 0) + 1
                    break

        def sub_key(tid):
            fam, src = assign[tid]
            # sep 구획은 한 개짜리라도 「기타」로 묶지 않는다 — 거래소가 직접 나눈 것이다
            return fam if (cnt[fam] >= 2 or src == "sep") else "기타"

        subs = {}
        order = 0
        for tid in assign:
            key = sub_key(tid)
            if key not in subs:
                con.execute(
                    "INSERT OR IGNORE INTO subcategory(category_id,name,source,sort) VALUES(?,?,?,?)",
                    (cid, key, assign[tid][1], order))
                subs[key] = con.execute(
                    "SELECT id FROM subcategory WHERE category_id=? AND name=?",
                    (cid, key)).fetchone()[0]
                order += 1

        for si, e in enumerate(entries):
            ko = e["text"]
            key = sub_key(e["id"])
            blob = None
            p = os.path.join(ICON_DIR, "%s.png" % e["id"].replace("/", "_"))
            if os.path.exists(p):
                blob = normalize_icon(io.open(p, "rb").read())
                if blob:
                    n_img += 1
            slug = fam_map.get(ko, (None, None))[1]
            con.execute(
                "INSERT OR REPLACE INTO item(id,name,category_id,subcategory_id,"
                "poedb_slug,image,sort) VALUES(?,?,?,?,?,?,?)",
                (e["id"], ko, cid, subs[key], slug, blob, si))
            n_item += 1

    con.commit()
    checkpoint(con)
    log("아이템 %d · 아이콘 %d개를 %d×%d 로 통일해 저장" % (n_item, n_img, ICON, ICON))
    for r in con.execute(
            "SELECT c.name,"
            " (SELECT COUNT(*) FROM subcategory s WHERE s.category_id=c.id),"
            " (SELECT COUNT(*) FROM item i WHERE i.category_id=c.id)"
            " FROM category c ORDER BY c.sort"):
        log("   %-24s 하위 %3d · 아이템 %4d" % tuple(r))
    con.close()
    return DB_FILE


# ── 조회 ───────────────────────────────────────────────────────────────
def checkpoint(con):
    """🔴 WAL 을 본체 파일에 밀어 넣고 곁딸린 파일을 없앤다.

    스키마가 `PRAGMA journal_mode=WAL` 이라 쓴 내용이 `poe_items.db-wal` 에 남는다.
    그 상태로 **`.db` 만 복사하면 최근 변경이 통째로 사라진다.**
    실제로 겪었다 — mark_gone 이 115종을 적었는데 복사본에는 113종만 있었다.

    exe 옆에 DB 를 두고 배포하므로, 쓰는 쪽은 끝날 때 반드시 이걸 부른다.
    """
    try:
        con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    except sqlite3.OperationalError:
        pass


def connect():
    """읽기용 연결.

    🔴 sqlite3.connect() 는 파일이 없으면 **빈 DB 를 새로 만든다.**
       그대로 두면 「없음」이 「표가 없음」으로 바뀌어 엉뚱한 곳에서 터지고,
       한 번 빈 파일이 생기면 poe_picker2 의 존재 검사까지 통과해버린다.
       그래서 여기서 먼저 막는다.
    """
    if not os.path.exists(DB_FILE):
        raise FileNotFoundError(
            "poe_items.db 가 없습니다. 먼저 만드십시오:  python poe_db.py\n" + DB_FILE)
    # 🔴 **잠긴 DB 면 SQLCipher 로 연다** (EP장 · 위 머리말). 파일 머리로 가른다 —
    #    작업용 평문 DB 와 배포용 잠근 DB 를 **같은 코드가 다 읽게** 하려고 그렇다
    if is_locked():
        if _sqlcipher is None:
            raise RuntimeError(
                "잠긴 poe_items.db 인데 SQLCipher 가 없습니다 —"
                " pip install sqlcipher3")
        if not _raw_key():
            raise RuntimeError(
                "잠긴 poe_items.db 인데 열쇠가 없습니다 —"
                " `_secret.py` 에 DB_KEY 를 두거나 POE_DB_KEY 환경변수를 넣으십시오")
        con = _sqlcipher.connect(DB_FILE)
        # ⚠ `PRAGMA key` 는 **매개변수를 안 받는다** (`?` 를 쓰면 문법 오류다) —
        #   16진수 날 열쇠라 따옴표 문제도 없다
        con.execute('PRAGMA key = "x\'%s\'"' % _raw_key())
        con.row_factory = _sqlcipher.Row
        return con
    con = sqlite3.connect(DB_FILE)
    con.row_factory = sqlite3.Row
    return con


def categories(con):
    """보이는 품목이 하나라도 있는 대분류만.

    ⚠ 「레거시 아이템」처럼 **소속 품목이 전부 삭제된 분류**가 있다. 그대로 두면
      트리에는 있는데 눌러도 아무것도 안 나오는 빈 칸이 된다.
    """
    if not has_gone(con):
        return con.execute("SELECT id,name FROM category ORDER BY sort").fetchall()
    return con.execute(
        "SELECT c.id, c.name FROM category c JOIN item i ON i.category_id=c.id"
        " WHERE NOT (%s) GROUP BY c.id HAVING COUNT(*)>0 ORDER BY c.sort" % _hide_sql(con)
    ).fetchall()


def subcategories(con, cid):
    gone = " AND NOT (%s)" % _hide_sql(con) if has_gone(con) else ""
    return con.execute(
        "SELECT s.id, s.name, COUNT(i.id) n FROM subcategory s "
        "LEFT JOIN item i ON i.subcategory_id=s.id" + gone +
        " WHERE s.category_id=? "
        "GROUP BY s.id HAVING n>0 ORDER BY (s.name='기타'), s.sort", (cid,)).fetchall()


def name_map(con):
    """웹 거래소 id → 한글명. 웹 거래소 목록을 먼저 쓰고 **클라이언트 사전으로 메운다.**

    웹 거래소 `/api/trade/data/static` 은 1,412종뿐이라 poe.ninja 가 주는 id 중
    일부(점술 카드 등)의 이름을 못 준다. 그때 `client_item` 의 슬러그로 찾는다.
        reflection-of-the-heart → 심장의 투영
    웹 거래소를 먼저 보는 이유 — 같은 슬러그라도 거래 품목명이 더 정확한 경우가 있다
    (portal = 웹 거래소 「포탈 주문서」 vs 클라이언트 「포탈」).

    `client_item` 표는 `poe1_data/build_db.py` 가 게임 클라이언트에서 만든다.
    """
    m = {}
    try:
        for r in con.execute("SELECT slug, ko FROM client_item "
                             "WHERE slug IS NOT NULL AND ko<>''"):
            m[r["slug"]] = r["ko"]
    except sqlite3.OperationalError:
        pass                                  # 아직 클라이언트 사전을 안 만든 경우
    for r in con.execute("SELECT id, name FROM item"):
        m[r["id"]] = r["name"]                # 웹 거래소가 이긴다
    return m


def has_gone(con):
    """`item.removed` 열이 있나. 옛 DB 면 없다."""
    try:
        con.execute("SELECT removed FROM item LIMIT 1")
        return True
    except sqlite3.OperationalError:
        return False


def _hide_sql(con):
    """목록에서 빼야 할 줄의 조건.

    **삭제됐고, 게다가 화폐 교환소에도 안 올라와 있는 것**만 뺀다.
    삭제됐어도 화폐 교환소가 켜놓았으면 남은 물량이 거래되므로 그대로 둔다
    (카오스·제왕·엑잘티드·소멸의 파편 · 옛 점술 카드 7 · 가려진 환영의 오브).

    `trade_venue` 가 아직 없는 DB 에서는 삭제된 것을 전부 뺀다 (옛 동작).
    """
    if has_venue(con):
        return ("i.removed=1 AND COALESCE("
                "(SELECT venue FROM trade_venue tv WHERE tv.id=i.id), 'market')<>'exchange'")
    return "i.removed=1"


def has_venue(con):
    try:
        con.execute("SELECT 1 FROM trade_venue LIMIT 1")
        return True
    except sqlite3.OperationalError:
        return False


# ── 유니크 ─────────────────────────────────────────────────────────────
def has_uniq_facts(con):
    """`unique_item.removed` 열이 있나. 옛 DB 면 없다."""
    try:
        con.execute("SELECT removed, event_only FROM unique_item LIMIT 1")
        return True
    except sqlite3.OperationalError:
        return False


def uniq_hide_sql():
    """유니크 목록에서 빼야 할 줄의 조건.

    화폐의 `_hide_sql()` 과 같은 생각이다 — **사실은 표에 남기고, 뺄지 말지는 여기서 정한다.**

        removed / removed_version   게임에서 지워졌나, 어느 판에서   (사실)
        event_only                  이벤트 리그에서만 나오나         (사실)
        이 함수                       목록에서 뺀다                (정책)

    앱은 이 사실을 화면 어디에도 안 띄운다. 목록에서 조용히 빠질 뿐이다.
    빠지는 것은 190행 (더 이상 획득 불가 179 · 이벤트 전용 11) — 남는 것 1,120행.

    ⚠ 화폐 쪽은 「삭제됐어도 화폐 교환소가 켜놓았으면 남긴다」는 예외가 있다.
      유니크에는 그런 예외가 없다 — 화폐 교환소에서 안 거래되는 물건이다.
    """
    return "u.removed=1 OR u.event_only=1"


def uniques(con, show_hidden=False):
    """유니크 목록. 삭제·이벤트 전용은 기본으로 빠진다.

    ⚠ `icon` 은 빼고 읽는다. 1,310행 × 7KB 를 통째로 들고 있을 이유가 없다 —
      정보 창을 열 때 `uniq_icon()` 으로 한 장만 가져온다.

    show_hidden — 점검용. 빠진 것까지 다 보고 싶을 때만 쓴다.
    """
    cols = [r[1] for r in con.execute("PRAGMA table_info(unique_item)") if r[1] != "icon"]
    sql = "SELECT %s FROM unique_item u" % ", ".join("u." + c for c in cols)
    if not show_hidden and has_uniq_facts(con):
        sql += " WHERE NOT (%s)" % uniq_hide_sql()
    sql += " ORDER BY u.ko, u.base_ko"
    return con.execute(sql).fetchall()


def has_bench(con):
    try:
        con.execute("SELECT 1 FROM bench_recipe LIMIT 1")
        return True
    except sqlite3.OperationalError:
        return False


def bench_recipes(con, cls_ko=None, q=None):
    """장인의 작업대 제조법. `poe1_data/build_bench.py` 가 만든 `bench_recipe` 를 읽는다.

    cls_ko — 아이템 등급(「갑옷」·「한손 검」). 그 등급에 쓸 수 있는 것만 남긴다.
    q      — 이름·효과·비용·적용에 걸리는 검색어

    🔴 **가중치로 거르면 안 된다.** 작업대 모드는 자연적으로 굴러가지 않아
       `SpawnWeight` 가 전부 `default:0` 이다. `craft_mods()` 를 그대로 쓰면 0줄이 나온다.
       어느 등급에 쓰나는 `CraftingBenchOptions` 의 **분류**가 알려준다 (build_bench 참조).
    """
    if not has_bench(con):
        return []
    sql = ["SELECT * FROM bench_recipe WHERE 1=1"]
    args = []
    if cls_ko:
        # 등급 이름이 서로의 부분 문자열이다(「한손 검」 ⊂ 「날카로운 한손 검」).
        # 쉼표로 끊어 **정확히 한 칸**을 맞춘다
        sql.append("AND (',' || replace(cls_ko, ', ', ',') || ',') LIKE ?")
        args.append("%," + cls_ko + ",%")
    if q:
        sql.append("AND (name_ko LIKE ? OR text_ko LIKE ? OR cost LIKE ? OR cat LIKE ?)")
        args += ["%" + q + "%"] * 4
    sql.append("ORDER BY cost_key, name_ko")
    con.row_factory = sqlite3.Row
    return [dict(r) for r in con.execute(" ".join(sql), args)]


def bench_classes(con):
    """작업대에서 쓸 수 있는 등급 목록 (많은 것부터)."""
    if not has_bench(con):
        return []
    seen = {}
    for (c,) in con.execute("SELECT cls_ko FROM bench_recipe"):
        for x in (c or "").split(", "):
            if x:
                seen[x] = seen.get(x, 0) + 1
    return [k for k, _v in sorted(seen.items(), key=lambda kv: (-kv[1], kv[0]))]


# ── 리그 제작 (에센스 · 화석 · 성유) ───────────────────────────────────
#
# 🔴 셋 다 **가중치로 못 거른다.** 굴러가는 모드가 아니라 「이걸 쓰면 이게 붙는다」다.
#    거르는 잣대가 갈래마다 다르다 — 에센스는 **부위**, 화석은 없음, 성유는 **갈래**.
#    자료는 poe1_data/build_league_craft.py 가 만든다.

def _like(q, cols):
    return "(" + " OR ".join("%s LIKE ?" % c for c in cols) + ")", ["%" + q + "%"] * len(cols)


def has_league(con):
    try:
        con.execute("SELECT 1 FROM essence_mod LIMIT 1")
        return True
    except sqlite3.OperationalError:
        return False


def essence_slots(con, cls_ko):
    """등급(한손 검) → 쓸 수 있는 에센스 부위들(한손 무기·근접 무기·무기).

    🔴 **등급 이름과 부위 이름이 다르다.** 무기가 특히 그렇다.
       표는 클라이언트 분류(`CraftingItemClassCategories`)로 만든다.
    """
    if not has_league(con) or not cls_ko:
        return []
    return [r[0] for r in con.execute(
        "SELECT slot_ko FROM essence_slot_map WHERE cls_ko=? ORDER BY slot_ko", (cls_ko,))]


def essence_mods(con, cls_ko=None, q=None):
    """에센스 — 고른 등급에 쓸 수 있는 것만. 검색은 에센스명·등급·부위·효과에 걸린다."""
    if not has_league(con):
        return []
    sql, args = ["SELECT * FROM essence_mod WHERE 1=1"], []
    if cls_ko:
        slots = essence_slots(con, cls_ko)
        if not slots:
            return []            # 에센스를 못 쓰는 등급 (플라스크·주얼 …)
        sql.append("AND slot_ko IN (%s)" % ",".join("?" * len(slots)))
        args += slots
    if q:
        w, a = _like(q, ("essence_ko", "tier_ko", "slot_ko", "text_ko", "name_ko"))
        sql.append("AND " + w)
        args += a
    sql.append("ORDER BY lvl DESC, essence_ko, slot_ko")
    con.row_factory = sqlite3.Row
    return [dict(r) for r in con.execute(" ".join(sql), args)]


def fossils(con, q=None):
    """화석 — 거를 것이 없다. 검색만."""
    if not has_league(con):
        return []
    sql, args = ["SELECT * FROM fossil WHERE 1=1"], []
    if q:
        w, a = _like(q, ("ko", "en", "desc_ko", "block_ko", "added"))
        sql.append("AND " + w)
        args += a
    sql.append("ORDER BY ko")
    con.row_factory = sqlite3.Row
    return [dict(r) for r in con.execute(" ".join(sql), args)]


def resonators(con):
    """🔴 **공명기 넷** — 화석을 담는 그릇 (`build_matdesc.py` · DA장).

    소켓이 적은 것부터 준다 (초기형 1 → 최종형 4). 지금 리그에 있는 것은
    **혼돈 공명기**뿐이다 — 연금술 공명기는 3.20 부터 무자비 전용이다.
    """
    if not _has_table(con, "resonator"):
        return []
    con.row_factory = sqlite3.Row
    return [dict(r) for r in con.execute(
        "SELECT * FROM resonator ORDER BY sockets")]


def catalysts(con, with_special=True):
    """🔴 **기폭제(촉매)** — 설명 글까지 (`catalyst.desc_ko` · DA장).

    ⚠ 「더럽혀진 기폭제」는 **늘 뺀다.** 「타락한 … 에 **무작위 유형 및 수치**」라
      우리 모형에 없는 것을 지어내야 한다 (BP장에서 정한 것을 여기로 옮겼다).
    ⚠ `with_special=False` 면 좌측·우측(접두·접미 전용)도 뺀다.
    """
    if not _has_table(con, "catalyst"):
        return []
    sql = ["SELECT * FROM catalyst WHERE en<>'Tainted Catalyst'"]
    if not with_special:
        sql.append("AND kind='tag'")
    # 갈래 열 개를 앞에 둔다 — 흔히 쓰는 것들이고 환율표에도 있다
    sql.append("ORDER BY kind DESC, ko")
    con.row_factory = sqlite3.Row
    return [dict(r) for r in con.execute(" ".join(sql))]


def _has_table(con, name):
    return bool(con.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
        (name,)).fetchone())


def oil_recipes(con, kind=None, q=None):
    """성유 — 갈래(목걸이·반지·역병 걸린 지도)로 거른다.

    검색은 성유 조합·노터블 이름·갈래·**효과 글**에 걸린다.
    ⚠ 효과까지 걸어야 「생명력」처럼 **결과로 찾는** 검색이 된다. 그리고 반지·지도 성유는
      노터블 이름이 아예 없어서(`effect_ko` 에만 글이 있다) 이걸 빼면 검색에서 사라진다.
    """
    if not has_league(con):
        return []
    sql, args = ["SELECT * FROM oil_recipe WHERE 1=1"], []
    if kind:
        sql.append("AND kind=?")
        args.append(kind)
    if q:
        w, a = _like(q, ("oils_ko", "result_ko", "kind", "effect_ko"))
        sql.append("AND " + w)
        args += a
    sql.append("ORDER BY tier_max DESC, result_ko")
    con.row_factory = sqlite3.Row
    return [dict(r) for r in con.execute(" ".join(sql), args)]


def oil_kinds(con):
    if not has_league(con):
        return []
    return [r[0] for r in con.execute(
        "SELECT kind, COUNT(*) n FROM oil_recipe GROUP BY kind ORDER BY n DESC")]


# ── 리그 제작 둘째 묶음 (야수 · 수확 · 미궁 · 강령술사) ─────────────────
#   poe1_data/build_league_craft2.py 가 만든다. 넷 다 **거를 잣대가 없어 검색만** 쓴다.

def has_league2(con):
    try:
        con.execute("SELECT 1 FROM harvest_craft LIMIT 1")
        return True
    except sqlite3.OperationalError:
        return False


def _simple(con, table, cols, order, q):
    if not has_league2(con):
        return []
    sql, args = ["SELECT * FROM %s WHERE 1=1" % table], []
    if q:
        w, a = _like(q, cols)
        sql.append("AND " + w)
        args += a
    sql.append("ORDER BY " + order)
    con.row_factory = sqlite3.Row
    return [dict(r) for r in con.execute(" ".join(sql), args)]


def bestiary_recipes(con, q=None):
    return _simple(con, "bestiary_recipe", ("cat_ko", "text_ko", "beasts", "note"),
                   "cat_ko, text_ko", q)


def harvest_crafts(con, q=None):
    return _simple(con, "harvest_craft", ("tier", "text_ko", "cost"), "tier, text_ko", q)


def lab_crafts(con, q=None):
    return _simple(con, "lab_craft", ("tier", "text_ko"), "tier, text_ko", q)


def necro_mods(con, q=None):
    return _simple(con, "necro_mod", ("item_ko", "text_ko", "id"), "text_ko", q)


# ── 웹 거래소 검색 링크 ────────────────────────────────────────────────
TRADE_BASE = "https://poe.kakaogames.com/trade/search/"

# ⚠ 리그가 바뀌면 여기만 고친다. id 목록은 `/api/trade/data/leagues` 가 준다
#   (지금 리그: Allflame=올플레임 · 상시는 Standard).
TRADE_LEAGUE = "Allflame"


# 거래소 상단 드롭다운(`status`) 값. 거래소가 실제로 쓰는 id 를 그대로 옮겼다
# (`localStorage['lscache-tradefilters']` → status_filters.status.option.options).
TRADE_STATUS = {
    "available": "즉시 구입 및 직접 거래",
    "securable": "즉시 구입",
    "onlineleague": "직접 거래 (리그에 온라인)",
    "online": "직접 거래 (온라인)",
    "any": "모두",
}


def trade_search_url(name_ko, base_ko="", league=TRADE_LEAGUE, status="securable"):
    """유니크 하나를 웹 거래소에서 찾는 주소.

    거래소는 유니크를 **한글 이름 + 한글 기본형**으로 찾는다
    (`/api/trade/data/items` 의 `name` 과 `type`). 우리 이름과 1,119/1,120 이 그대로 맞는다.

    🔴 **기본형의 꼬리 괄호는 떼야 한다.** 우리는 「쌍보석 반지 (냉기/번개)」로 갈라 두었지만
       거래소는 셋을 「쌍보석 반지」 하나로 부른다. 안 떼면 0건이 나온다.
       (안 맞는 1종은 「들불 체관」 — 거래소 목록에 아직 없다. 그래도 이름만으로는 검색된다.)

    ⚠ `status` 는 「online=직접 거래」가 아니라 **`securable`=즉시 구입** 이 기본이다.
      값 이름이 뜻과 안 이어져서(즉시 구입 = securable) 짐작으로 쓰면 틀린다 —
      거래소 화면에서 골라 보고 그 때 남는 값을 그대로 가져왔다.
    """
    import urllib.parse
    q = {"query": {"status": {"option": status},
                   "name": name_ko,
                   "stats": [{"type": "and", "filters": []}]},
         "sort": {"price": "asc"}}
    t = re.sub(r"\s*\(.*\)$", "", base_ko or "").strip()
    if t:
        q["query"]["type"] = t
    return (TRADE_BASE + urllib.parse.quote(league) + "?q="
            + urllib.parse.quote(json.dumps(q, ensure_ascii=False, separators=(",", ":"))))


# ── 제작 ───────────────────────────────────────────────────────────────
def has_craft(con):
    try:
        con.execute("SELECT 1 FROM craft_mod LIMIT 1")
        return True
    except sqlite3.OperationalError:
        return False


def craft_bases(con, cls=None, q=None):
    """제작 탭의 기본형 목록. cls 는 한글 등급(갑옷·한손 검 …)."""
    sql = "SELECT * FROM craft_base"
    w, a = [], []
    if cls:
        w.append("cls_ko=?"); a.append(cls)
    if q:
        w.append("(ko LIKE ? OR en LIKE ?)"); a += ["%%%s%%" % q] * 2
    if w:
        sql += " WHERE " + " AND ".join(w)
    sql += " ORDER BY req_lvl, ko"
    return con.execute(sql, a).fetchall()


def gen_weight(spec, tags):
    """**생성 가중치** — 등장 가중치에 곱하는 백분율 (`Mods.GenerationWeight`).

    100 = 그대로 · 50 = 절반 · 0 = 아예 안 굴러간다. 적힌 것이 없으면 100 이다.
    🔴 여기도 **먼저 맞는 태그가 이긴다** (`spawn_weight` 와 같은 규칙).
       `attack_dagger:100` 이 `dagger:50` 앞에 있어서 보통 단검은 안 깎이고
       룬 단검만 절반이 된다.

    ⚠ 이 열이 없으면(옛 DB) 100 으로 본다 — 그때는 예전과 똑같이 돈다.
    """
    for pair in (spec or "").split(","):
        if ":" not in pair:
            continue
        t, v = pair.rsplit(":", 1)
        if t in tags:
            try:
                return int(v)
            except ValueError:
                return 100
    return 100


def spawn_weight(spec, tags):
    """「태그:가중치」 목록에서 이 기본형의 가중치를 고른다.

    🔴 **먼저 맞는 태그가 이긴다.** 앞에서부터 훑다가 기본형이 가진 태그를 처음 만나면
       그 값으로 끝이다. 뒤에 더 큰 값이 있어도 안 본다 — 앞쪽 `weight 0` 으로
       특정 기본형만 막는 식으로 쓰이기 때문이다. 다 더하거나 최대값을 쓰면 틀린다.
    """
    for pair in (spec or "").split(","):
        if ":" not in pair:
            continue
        t, v = pair.rsplit(":", 1)
        if t in tags:
            try:
                return int(v)
            except ValueError:
                return 0
    return 0


def _veiled_weight(spec, have, masters):
    """장막 한 줄의 가중치 → `(가중치, 장인태그로_걸렸나)`.

    🔴 **차례가 중요하다.** 부위 태그 → 장인 태그 → `default` 순으로 본다.
       그냥 `spawn_weight` 에 장인 태그를 얹어 버리면, `helmet:2000,
       gravicius_veiled_prefix:1000, body_armour:0, default:0` 같은 줄에서
       **갑옷인데도 장인 태그가 먼저 걸려** 뒤의 `body_armour:0`(막음)을 못 본다.
    """
    mval = None
    dval = 0
    for pair in (spec or "").split(","):
        if ":" not in pair:
            continue
        t, v = pair.rsplit(":", 1)
        try:
            n = int(v)
        except ValueError:
            n = 0
        if t == "default":
            dval = n
            continue
        if t in have:
            return n, False                      # 부위 태그가 이긴다 (0 이면 막힌 것)
        if mval is None and t in masters:
            mval = n
    if mval is not None:
        return mval, True
    return dval, False


_VEILED_TAGS = set()
_VEILED_CLS = {}


def veiled_master_tags(con):
    """🔴 **장막 모드의 「장인」 태그** (`gravicius_veiled_prefix` …) 열여덟 가지.

    장막 모드의 가중치는 두 갈래다 —
        부위 태그로 걸리는 것   `helmet:2000,body_armour:0,default:0`   172줄
        **장인 태그로만** 걸리는 것 `gravicius_veiled_prefix:2000,default:0`  22줄
    뒤엣것은 **기본형이 가진 태그가 아니다** — 어느 장인이 봉인했느냐로 정해진다.
    기본형 태그로만 거르면 그 스물둘이 통째로 사라진다 (갑옷에서 두 줄이 비었다).

    ⚠ 안전한가 — 장인 태그와 부위 태그가 **섞인 39줄**을 다 훑어 보니 장인 태그가
      부위 태그보다 앞에 오는 줄은 **0개**다. `spawn_weight` 는 앞엣것이 이기므로
      `body_armour:0` 같은 막음이 그대로 살아 있다 (2026-08-07 · BZ장에서 확인).
    ⚠ 이름을 손으로 안 적는다 — 자료에서 `_veiled_` 가 든 가중치 태그를 모은다.
    ⚠ **이것만으로는 너무 넓다** — 그러면 22줄이 모든 부위에 붙는다.
      부위는 `veiled_master_cls` 가 따로 좁힌다.
    """
    if not _VEILED_TAGS:
        for (w,) in con.execute("SELECT weights FROM craft_mod WHERE domain='veiled'"):
            for pair in (w or "").split(","):
                k = pair.split(":")[0]
                if "_veiled_" in k:
                    _VEILED_TAGS.add(k)
    return _VEILED_TAGS


def veiled_master_cls(con):
    """🔴 장인 전용 장막 모드가 **어느 등급에 붙나** → `{(무리, 접두/접미): {등급 …}}`

    가중치에 부위 태그가 없으니 어디서 가져오나 — **개봉하면 작업대 제조법이 된다.**
    같은 무리·같은 쪽의 `bench_recipe.cls_ko` 가 곧 그 부위다. 손으로 안 적는다.

    craftofexile 과 맞대 확인했다 (BZ장) —
        BannerEffect → 갑옷            저쪽 Body Armour 일곱 갈래
        AlwaysHits   → 열세 등급        저쪽 열세 갈래
        AllDamage    → 반지·허리띠       저쪽 Ring·Belt·Unset Ring·Bone Ring
    """
    if not _VEILED_CLS:
        cur = con.execute(
            "SELECT m.families, m.gen, b.cls_ko FROM bench_recipe b"
            " JOIN craft_mod m ON m.id=b.mod_id")
        for fams, gen, cls in cur:
            for c in (cls or "").split(","):
                c = c.strip()
                if c:
                    _VEILED_CLS.setdefault((fams or "", gen), set()).add(c)
    return _VEILED_CLS


_INF_TAGS = {}


def influence_tags(con, inf):
    """그 영향력이 쓰는 태그 전부 (`boots_elder` · `ring_elder` · `body_armour_elder` …).

    🔴 **부위 이름을 손으로 적지 않는다.** 자료에서 「…_elder」로 끝나는 가중치 태그를
       모아 쓴다. 부위가 늘거나 이름이 바뀌어도 따라간다.
    """
    if inf not in _INF_TAGS:
        suf = "_" + inf
        s = set()
        for (w,) in con.execute("SELECT weights FROM craft_mod WHERE domain='item'"):
            for pair in (w or "").split(","):
                t = pair.rsplit(":", 1)[0]
                if t.endswith(suf):
                    s.add(t)
        _INF_TAGS[inf] = s
    return _INF_TAGS[inf]


# 🔴 **넓은 태그 → 좁은 태그.** 둘 다 가진 기본형은 **좁은 쪽으로만** 영향력을 얹는다.
#    양손 도끼는 `axe` 와 `2h_axe` 를 둘 다 갖는데(기본 풀이 `axe` 를 쓴다),
#    영향력 태그는 게임에서 **등급마다 하나**다 — `2h_axe_shaper` 뿐이고 `axe_shaper` 는 아니다.
#    이걸 안 가르면 양손 도끼에 **쌍수 막기** 같은 한손 전용 모드가 굴러간다 (2026-08-07 · BZ장).
NARROW_TAG = {"sword": "2h_sword", "axe": "2h_axe", "mace": "2h_mace",
              "staff": "warstaff", "dagger": "rune_dagger"}


def with_influence(con, tags, inf):
    """기본형 태그에 **영향력 태그를 얹는다.** 엘더 갑옷이면 `body_armour_elder` 가 붙는다.

    영향력 모드의 가중치는 `body_armour_elder:800,default:0` 꼴이라, 그 태그가 없으면
    뒤의 `default:0` 에 걸려 0 이 된다 (= 안 굴러간다). 얹으면 그대로 살아난다.

    `inf` 는 하나여도 되고 **여럿(목록)이어도 된다** — 화면의 「영향력: 전체」가 여섯을
    한꺼번에 얹어 본다. ⚠ 실제 아이템에는 둘까지만 붙으므로 그때의 확률은
    「무엇이 있나」를 보는 값이지 실제 확률이 아니다 (화면이 그렇게 적는다).

    🔴 **좁은 태그가 있으면 넓은 쪽은 안 얹는다** (`NARROW_TAG`). 양손 무기·룬 단검·
       전쟁지팡이가 여기서 갈린다 — 안 가르면 다섯 갈래에서 150군데가 어긋난다.
    """
    if not inf:
        return list(tags)
    infs = [inf] if isinstance(inf, str) else [x for x in inf if x]
    have = set(tags)
    use = [t for t in tags if not (t in NARROW_TAG and NARROW_TAG[t] in have)]
    out = list(tags)
    for one in infs:
        ok = influence_tags(con, one)
        # 🔴 **기본형이 가진 부위 태그에만 얹는다.** 아무 태그에나 붙이면 없는 조합이 생긴다
        out += [t + "_" + one for t in use if t + "_" + one in ok]
    return out


def has_implicit(con):
    try:
        con.execute("SELECT 1 FROM implicit_mod LIMIT 1")
        return True
    except sqlite3.OperationalError:
        return False


# 🔴 **엘드리치 암시의 티어 ↔ 무슨 화폐로 붙나** (EJ장 · 2026-08-09 · 사용자 지시)
#
# 모드마다 `no_tier_N_eldritch_implicit` 태그가 **하나씩** 붙어 있다 (N = 1~6 · 676줄씩).
# 그 N 이 곧 티어다 — **1 이 제일 세다** (poedb 화면과 차례가 같다).
#
# 등급 낱말은 클라이언트가 여섯 개를 들고 있다 —
#   `EldritchCurrencyTier1~6` = 하급 · 상급 · 우수한 · 특출난 · 정교한 · 완벽한
# 그런데 **아이템은 넷뿐**이다 (하급·상급·우수한·특출난 섬뜩한 잉걸불/영액).
# 남는 위 둘(정교한·완벽한)이 **갈등의 오브로만 닿는 자리**다.
#
# 🔴 어느 화폐가 어느 속성을 붙이나는 **클라이언트가 제 설명에 적어 두었다** —
#   Lesser Eldritch Ember  「**하급** 작열의 총주교 고정 속성을 추가합니다」
#   Lesser Eldritch Ichor  「**하급** 세계 포식자 고정 속성을 추가합니다」
#   Orb of Conflict        「…강도를 예측 불가능하게 올리고, 나머지 하나는 낮춥니다」
# → Ember 는 총주교, Ichor 는 포식자. 등급이 낮은 것이 티어 번호가 큰 쪽이다.
# ⚠ **Ember 의 한글은 「섬뜩한 불씨」다** — 「잉걸불」이 아니다 (그건 올플레임 잉걸불).
#   그래서 이름을 여기 박아 두지 않고 `client_item` 에서 읽는다 (한 번 헛짚었다).
ELDRITCH_TIER = re.compile(r"no_tier_(\d)_eldritch_implicit")
# 티어 → 화폐 영문 이름의 앞말 (한글 이름은 `client_item` 에서 읽는다)
ELDRITCH_GRADE = {6: "Lesser", 5: "Greater", 4: "Grand", 3: "Exceptional"}
# 근원 → 화폐 갈래. 잉걸불(Ember)이 총주교, 영액(Ichor)이 포식자다
ELDRITCH_KIND = {"작열의 총주교": "Eldritch Ember", "세계 포식자": "Eldritch Ichor"}


def eldritch_tier(weights):
    """`no_tier_N_eldritch_implicit` → 티어 번호 N. 없으면 None."""
    m = ELDRITCH_TIER.search(weights or "")
    return int(m.group(1)) if m else None


def _name_ko(con, en):
    """클라이언트 아이템 영문 이름 → 한글. 못 찾으면 영문 그대로 (지어내지 않는다)."""
    r = con.execute("SELECT ko FROM client_item WHERE en=? AND ko<>'' LIMIT 1",
                    (en,)).fetchone()
    return (r[0] if r else en)


def eldritch_currency(con, force, tier):
    """(근원, 티어) → **무슨 화폐로 붙이나**. 한글 이름은 클라이언트에서 읽는다."""
    if not tier:
        return ""
    if tier not in ELDRITCH_GRADE:              # 정교한·완벽한 — 아이템이 없는 자리
        return _name_ko(con, "Orb of Conflict")
    kind = ELDRITCH_KIND.get(force)
    if not kind:
        return ""
    return _name_ko(con, "%s %s" % (ELDRITCH_GRADE[tier], kind))


def eldritch_implicits(con, tags, ilvl=100, q=None, force=None):
    """**엘드리치 암시** — 작열의 총주교 · 세계 포식자 (`implicit_mod`).

    접두·접미가 아니라 **암시**라서 `craft_mod` 가 아니라 따로 있다 (개발기록 AZ장).
    거르는 법은 같다 — 기본형 태그로 등장 가중치를 고른다.

    🔴 **티어와 화폐를 같이 준다** (EJ장) — `no_tier_N_eldritch_implicit` 태그가
       티어이고, 그 티어를 붙이는 화폐 이름을 클라이언트에서 읽어 붙인다.
       ⚠ 기본형에는 그 태그가 없으므로 **거르는 데는 안 쓴다** (다 굴러간다).
         인게임에서 실제로 무엇이 뜨나를 정하는 것이 **잉걸불·영액의 등급**이다
    """
    have = set(x for x in tags if x)
    out = []
    sql = "SELECT * FROM implicit_mod"
    a = []
    if force:
        sql += " WHERE force=?"
        a.append(force)
    for r in con.execute(sql, a):
        w = spawn_weight(r["weights"], have)
        if w <= 0 or (r["ilvl"] or 0) > ilvl:
            continue
        t = eldritch_tier(r["weights"])
        out.append({k: r[k] for k in r.keys()}
                   | {"weight": w, "tier": t,
                      "tier_s": ("T%d" % t) if t else "",
                      "cur_ko": eldritch_currency(con, r["force"], t)})
    # 🔴 **확률의 분모는 (근원 · 티어)다** (EJ장). 인게임에서 굴리는 것은 「우수한
    #    섬뜩한 영액을 쓴다」는 자리이지 「포식자 속성 아무거나」가 아니다.
    #    ⚠ 예전에는 근원 하나로 다 묶어 나눴다 — 티어를 몰랐을 때 이야기다
    tot = {}
    for x in out:
        k = (x["force"], x["tier"])
        tot[k] = tot.get(k, 0) + x["weight"]
    for x in out:
        t = tot.get((x["force"], x["tier"])) or 0
        x["chance"] = (100.0 * x["weight"] / t) if t else 0.0
    if q:
        k = q.lower()
        out = [x for x in out
               if k in (x["text_ko"] or "").lower() or k in (x["id"] or "").lower()
               or k in (x["family"] or "").lower()]
    # 티어를 **센 것부터** 늘어놓는다 (T1 이 제일 세다)
    out.sort(key=lambda x: (x["force"], x["family"], x["tier"] or 9, x["id"]))
    return out


# 🔴 **이 모드를 무엇으로 붙이나** (EJ장 · 2026-08-09 · 사용자 지시)
#
# 제작 탭은 구획(기본·영향력 여섯·장막·작업대·탐광·에센스·야수)까지만 알려 주고 있었다.
# 「그래서 무슨 오브를 쓰나」가 없어서, 줄을 눌렀을 때 그것을 적어 준다.
#
# ⚠ **아는 것만 적는다.** 화석은 어느 화석이 이 모드를 준다는 자료가 클라이언트에
#   없다 (`DelveCraftingModifiers.AddedMods` 는 445줄 중 **3줄**뿐이다) — 그래서
#   「화석 (공명기)」까지만 적는다. 지어내서 화석 이름을 고르지 않는다.
CRAFT_CURRENCY_EN = {
    "shaper": "Shaper's Exalted Orb", "elder": "Elder's Exalted Orb",
    "crusader": "Crusader's Exalted Orb", "basilisk": "Hunter's Exalted Orb",
    "adjudicator": "Warlord's Exalted Orb", "eyrie": "Redeemer's Exalted Orb",
}


def mod_currency(con, src, mod_id):
    """(구획, 모드 id) → 「무엇으로 붙이나」 한 줄. 모르면 빈 글자.

    ⚠ 한글 이름은 **클라이언트**(`client_item`)에서 읽는다. 여기 박아 두지 않는다.
    """
    if src in CRAFT_CURRENCY_EN:
        return _name_ko(con, CRAFT_CURRENCY_EN[src])
    if src == "essence":
        try:
            names = [r[0] for r in con.execute(
                "SELECT DISTINCT essence_ko FROM essence_mod WHERE mod_id=?"
                " ORDER BY lvl DESC", (mod_id,))]
        except sqlite3.OperationalError:
            names = []
        if not names:
            return ""
        # 에센스는 등급이 여럿이라 이름이 길게 늘어난다 — 넷까지만 적고 센다
        head = " · ".join(names[:4])
        return head + ((" 외 %d" % (len(names) - 4)) if len(names) > 4 else "")
    if src == "bench":
        try:
            r = con.execute("SELECT cost FROM bench_recipe WHERE mod_id=? AND cost<>''"
                            " LIMIT 1", (mod_id,)).fetchone()
        except sqlite3.OperationalError:
            r = None
        return r[0] if r else ""
    if src == "delve":
        # ⛔ 어느 화석인지는 자료가 없다 (위 머리말) — 갈래까지만 적는다.
        #    「화석」·「공명기」는 우리 자료가 판정한다 — `fossil` 25줄이 다 「… 화석」이고
        #    `resonator` 4줄이 다 「… 공명기」다 (build_cards 의 REWARD_NOUN 과 같은 처리)
        return "화석 (공명기)"
    if src == "veiled":
        return "%s / %s" % (_name_ko(con, "Veiled Exalted Orb"),
                            _name_ko(con, "Veiled Chaos Orb"))
    return ""


def has_vaal_implicit(con):
    try:
        con.execute("SELECT 1 FROM vaal_implicit LIMIT 1")
        return True
    except sqlite3.OperationalError:
        return False


def vaal_implicits(con, tags, ilvl=100, domain="item", q=None):
    """**타락 암시** — 바알의 오브가 붙이는 암시 (`vaal_implicit`).

    거르는 법은 엘드리치 암시와 같다 — 기본형 태그로 등장 가중치를 고른다.
    확률은 **그 도메인 안에서의 몫**이다 (암시는 접두/접미로 안 갈린다).

    🔴 **이것은 「붙었을 때 무엇이 나오나」의 몫이지 「바알의 오브를 쓰면 얼마」가
       아니다.** 바알의 오브가 어떤 갈래로 갈리는지(그대로/레어/암시/…)는 클라이언트에
       표가 없다 — 지어내지 않기로 했다 (`build_vaal_implicits.py` 첫머리).
    """
    have = set(x for x in tags if x)
    rows = []
    for r in con.execute("SELECT * FROM vaal_implicit WHERE domain=?", (domain,)):
        w = spawn_weight(r["weights"], have)
        if w <= 0:
            continue
        g = gen_weight(r["gweights"], have)
        if g != 100:
            w = w * g // 100
            if w <= 0:
                continue
        rows.append({k: r[k] for k in r.keys()} | {"weight": w})
    # ① 티어 — 계열별로 요구 레벨 내림차순. **아이템 레벨로 거르기 전에** 매긴다
    #    (`craft_mods` 와 같은 규칙 — 먼저 거르면 낮은 레벨에서 T1 이 거짓이 된다)
    fam = {}
    for x in rows:
        fam.setdefault(x["family"], []).append(x)
    for v in fam.values():
        v.sort(key=lambda x: (-x["ilvl"], x["id"]))
        for n, x in enumerate(v, 1):
            x["tier"], x["tier_max"] = n, len(v)
    # ② 아이템 레벨로 거른다
    out = [x for x in rows if (x["ilvl"] or 0) <= ilvl]
    tot = sum(x["weight"] for x in out)
    for x in out:
        x["chance"] = (100.0 * x["weight"] / tot) if tot else 0.0
    # 🔴 **검색어는 확률을 낸 뒤에 거른다** (`craft_mods` 와 같은 규칙 — 거르면서
    #    다시 100% 로 나누면 검색어에 따라 확률이 달라지는 거짓말이 된다)
    if q:
        k = q.lower()
        out = [x for x in out
               if k in (x["text_ko"] or "").lower() or k in (x["id"] or "").lower()
               or k in (x["family"] or "").lower()]
    out.sort(key=lambda x: (x["family"], x["tier"]))
    return out


def craft_mods(con, tags, ilvl=100, domain="item", gen=None, q=None, tag_all=None,
               cls_ko=None):
    """이 기본형·이 아이템 레벨에 굴러가는 모드. → dict 목록

    ⚠ **티어는 아이템 레벨과 무관하게 매긴다.** 그 기본형에 굴러갈 수 있는 것 전부를 놓고
      요구 레벨이 높은 순으로 T1·T2… 다. 레벨로 먼저 걸러 버리면 낮은 레벨에서
      「T1 생명력 +99」 같은 거짓말이 나온다. 거른 뒤에도 티어 번호는 그대로다.

    확률은 **굴러갈 수 있는 것 전부**를 분모로 접두·접미 따로 낸다 (가중치 / 그 무리의 합).
    🔴 **검색어·태그는 확률을 낸 뒤에 거른다.** 예전에는 검색어로 먼저 걸러서
       「생명력」을 치면 남은 것들끼리 다시 100% 로 나뉘었다 — 굴러갈 확률이
       검색어에 따라 달라지는 셈이라 틀린 값이다. 거르고 나면 합이 100% 가 아닌 것이
       맞다 (그것이 「전체에서 차지하는 몫」이다).

    `tag_all` 은 태그 칩 — **적어 준 태그를 다 가진** 모드만 남긴다 (좁혀 가는 거르개).

    🔴 **장막은 장인 태그를 얹고 본다** (`veiled_master_tags`) — 그러면 부위가 안 걸리므로
       `cls_ko` 를 주면 `veiled_master_cls` 로 좁힌다. 자세한 것은 그 두 함수.
    """
    have = set(x for x in tags if x)
    veil = domain == "veiled"
    masters = veiled_master_tags(con) if veil else ()
    mcls = veiled_master_cls(con) if (veil and cls_ko) else None
    rows = []
    for r in con.execute("SELECT * FROM craft_mod WHERE domain=?", (domain,)):
        if veil:
            w, by_master = _veiled_weight(r["weights"], have, masters)
            # 🔴 장인 태그로만 걸린 줄은 **그 장인이 그 부위에 봉인할 수 있을 때만** 산다
            # ⚠ 작업대 제조법이 **아예 없는** 것은 개봉할 길이 없다 → 버린다
            #   (헌납 · 재생 계열 여섯. 저쪽도 안 싣는다)
            if w > 0 and by_master and mcls is not None:
                ok = mcls.get((r["families"] or "", r["gen"]))
                if not ok or cls_ko not in ok:
                    continue
        else:
            w = spawn_weight(r["weights"], have)
        if w <= 0:
            continue
        # 🔴 **생성 가중치를 곱한다** (`gweights`). 이걸 빠뜨려서 마법봉·셉터·룬 단검·
        #    지팡이의 공격 모드가 두 배로 잡히고 있었다 (craftofexile 대조에서 잡았다).
        #    내림이다 — 저쪽도 175×0.5 를 87 로 쓴다.
        keys = r.keys()
        g = gen_weight(r["gweights"], have) if "gweights" in keys else 100
        if g != 100:
            w = w * g // 100
            if w <= 0:
                continue
        rows.append({k: r[k] for k in keys} | {"weight": w})

    # ① 티어 — 계열별로 요구 레벨 내림차순
    from collections import defaultdict
    fam = defaultdict(list)
    for x in rows:
        fam[(x["family"], x["gen"])].append(x)
    for v in fam.values():
        v.sort(key=lambda x: (-x["ilvl"], x["id"]))
        for n, x in enumerate(v, 1):
            x["tier"], x["tier_max"] = n, len(v)

    # ② 아이템 레벨로 거른다 — 여기까지가 「이 아이템에 굴러갈 수 있는 것」이다
    out = [x for x in rows if x["ilvl"] <= ilvl]
    if gen:
        out = [x for x in out if x["gen"] == gen]

    # ③ 확률 — 접두·접미 따로. **거르기 전** 무리가 분모다
    tot = {}
    for x in out:
        tot[x["gen"]] = tot.get(x["gen"], 0) + x["weight"]
    for x in out:
        t = tot.get(x["gen"]) or 0
        x["chance"] = (100.0 * x["weight"] / t) if t else 0.0

    # ④ 검색어·태그로 거른다 — 확률은 그대로 둔다 (위 설명)
    if q:
        k = q.lower()
        out = [x for x in out
               if k in (x["text_ko"] or "").lower() or k in (x["name_ko"] or "").lower()
               or k in (x["id"] or "").lower()]
    if tag_all:
        want = set(tag_all)
        out = [x for x in out
               if want <= set(t for t in (x["tags"] or "").split(",") if t)]
    out.sort(key=lambda x: (x["gen"] != "prefix", x["family"], x["tier"]))
    return out


_SLOT_RANK = {}


def slot_rank(con):
    """부위 이름이 **얼마나 좁은가** — 적은 등급에 걸릴수록 좁다.

    🔴 한손 검처럼 부위가 여럿인 등급(`무기`·`근접 무기`·`한손 무기`)에서는 에센스 하나가
       모드를 둘 준다. 그때 **좁은 쪽이 이긴다** — 손으로 차례를 적지 않고 자료에서 센다.
    """
    if not _SLOT_RANK:
        for slot, n in con.execute(
                "SELECT slot_ko, COUNT(DISTINCT cls_ko) FROM essence_slot_map"
                " GROUP BY slot_ko"):
            _SLOT_RANK[slot] = n
    return _SLOT_RANK


def essence_list(con, cls_ko):
    """이 등급에 쓸 수 있는 **에센스 목록** → [{en, ko, lvl, mod_id, text_ko, slot_ko}]

    에센스 하나에 모드 하나다 (부위가 겹치면 좁은 쪽을 고른다 · `slot_rank`).
    """
    slots = [r[0] for r in con.execute(
        "SELECT slot_ko FROM essence_slot_map WHERE cls_ko=?", (cls_ko or "",))]
    if not slots:
        return []
    rank = slot_rank(con)
    best = {}
    q = ("SELECT * FROM essence_mod WHERE slot_ko IN (%s)"
         % ",".join("?" * len(slots)))
    for r in con.execute(q, slots):
        k = r["essence_en"]
        old = best.get(k)
        if old is None or rank.get(r["slot_ko"], 99) < rank.get(old["slot_ko"], 99):
            best[k] = {x: r[x] for x in r.keys()}
    out = list(best.values())
    out.sort(key=lambda x: (x["lvl"] or 0, x["essence_ko"] or ""))
    return out


def elevated_mods(con, tags):
    """🔴 **고양된(Elevated) 영향력 모드** 중 이 기본형에 붙을 수 있는 것 (CX장).

    지배의 오브가 「등급이 가장 높은」 모드를 올릴 때 갈아 끼우는 것들이다.

    🔴 **`craft_mods()` 로는 못 가져온다.** 고양된 모드는 가중치가 **전부 0** 이라
       (`build_maven.py` 가 247/247 확인) 그쪽 함수가 다 버린다 — 그리고 그게 맞다.
       그냥은 절대 안 굴러가고 **지배의 오브로만** 붙는 것들이기 때문이다.
    ⚠ 그래서 **가중치가 아니라 태그가 있나**로 고른다. 고양된 모드의 가중치는
      `body_armour_shaper:0,default:0` 꼴이라 값은 0 이어도 **부위·영향력 태그는 남아 있다.**
    """
    have = {t for t in (tags or ()) if t}
    con.row_factory = sqlite3.Row
    out = []
    for r in con.execute("SELECT * FROM craft_mod WHERE elevated=1"):
        d = {k: r[k] for k in r.keys()}
        # 태그 하나라도 이 기본형이 갖고 있어야 한다 (`default` 는 아무 데나 붙는 꼬리표다)
        ok = False
        for pair in (d.get("weights") or "").split(","):
            t = pair.rsplit(":", 1)[0].strip()
            if t and t != "default" and t in have:
                ok = True
                break
        if not ok:
            continue
        d.setdefault("weight", 0)
        d["tier"] = d["tier_max"] = 0
        d["chance"] = 0.0
        out.append(d)
    return out


def mod_row(con, mod_id):
    """`craft_mod` 한 줄을 dict 로 (에센스·작업대가 박을 모드를 되찾을 때)."""
    r = con.execute("SELECT * FROM craft_mod WHERE id=?", (mod_id,)).fetchone()
    if r is None:
        return None
    d = {k: r[k] for k in r.keys()}
    d.setdefault("weight", 0)
    d["tier"] = d["tier_max"] = 0
    d["chance"] = 0.0
    return d


def craft_sources(con, tags, cls_ko, ilvl=100, domain="item", base_en=None):
    """🔴 **출처 구획별로** 이 기본형에 붙을 수 있는 것 전부 (craftofexile 계산기와 같은 갈래).

        기본 · 쉐이퍼 · 엘더 · 십자군 · 사냥꾼 · 전쟁군주 · 대속자
        장막(개봉) · 작업대(장인) · 탐광(화석 전용) · 에센스

    → `{구획코드: [craft_mod 줄 …]}`. 줄은 `craft_mods` 가 주는 것과 같은 모양이고
      **가중치가 없는 갈래**(작업대·에센스)는 `weight` 가 None 이다.

    ⚠ 영향력 구획은 **기본 풀에 이미 있는 것을 뺀다.** 안 빼면 기본 모드가 일곱 번 나온다.
    ⚠ 작업대·에센스는 표가 따로 있고 **접두/접미가 안 적혀 있다** → `mod_id` 로 `craft_mod`
      에서 되찾는다 (720/720 · 1,601 줄 다 이어진다).
    """
    out = {}
    base = craft_mods(con, tags, ilvl=ilvl, domain=domain)
    out["base"] = base
    seen = {r["id"] for r in base}
    for inf in ("shaper", "elder", "crusader", "basilisk", "adjudicator", "eyrie"):
        rows = craft_mods(con, with_influence(con, tags, inf), ilvl=ilvl, domain=domain)
        out[inf] = [r for r in rows if r["id"] not in seen]
    for dom, key in (("veiled", "veiled"), ("delve", "delve")):
        try:
            out[key] = craft_mods(con, tags, ilvl=ilvl, domain=dom, cls_ko=cls_ko)
        except Exception:
            out[key] = []

    # ── 접두/접미를 되찾는 다리 ──
    gen_of = {}
    for r in con.execute("SELECT id,gen,family,families,text_ko,name_ko,ilvl"
                         " FROM craft_mod"):
        gen_of[r["id"]] = r

    def _from_ids(rows, id_key, text_key=None):
        got = []
        for r in rows:
            m = gen_of.get(r[id_key])
            if m is None:
                continue
            got.append({"id": m["id"], "gen": m["gen"], "family": m["family"],
                        "families": m["families"], "ilvl": m["ilvl"] or 0,
                        "name_ko": m["name_ko"],
                        "text_ko": (r[text_key] if text_key else None) or m["text_ko"],
                        "weight": None, "tier": 0, "tier_max": 0, "chance": 0.0,
                        "tags": ""})
        return got

    try:
        out["bench"] = _from_ids(bench_recipes(con, cls_ko or None), "mod_id", "text_ko")
    except Exception:
        out["bench"] = []
    # 🔴 **에센스 하나에 줄 하나다.** `essence_mods` 는 부위마다 한 줄씩 주는데,
    #    무기는 부위가 셋~넷이라(무기·근접 무기·한손 무기 …) 같은 에센스가 두 번 나온다.
    #    `essence_list` 가 **좁은 부위 쪽을 골라** 하나로 접어 준다 (`slot_rank`).
    #    안 접으면 한손 검 110줄 · 양손 도끼 123줄이 되어 저쪽 105줄과 어긋난다 (BZ장).
    try:
        out["essence"] = _from_ids(essence_list(con, cls_ko or ""), "mod_id", "text_ko")
    except Exception:
        out["essence"] = []
    # 🔴 **야수 도감** — 저쪽(craftofexile) 자료에서 가져온 유일한 구획이다 (개발기록 CI장).
    #    클라이언트에는 「이 모드가 야수 것이다」도 「어느 기본형에 붙나」도 없다.
    #    `BestiaryFamilies.ModsKeys` 로 갈래는 갈리지만 적용 범위가 안 나온다 —
    #    그 자리를 저쪽 자료(`coe_section`)로 채운다. **화면에 출처를 적는다.**
    out["bestiary"] = _coe_rows(con, base_en, "bestiary")
    return out


def _coe_rows(con, base_en, src):
    """`coe_section` 에서 이 기본형의 그 구획 줄들 → `craft_sources` 와 같은 모양.

    ⚠ 가중치가 없다 (굴러가는 게 아니라 붙이는 것이다) — 작업대·에센스와 같은 처리.
    ⚠ 표가 없거나 못 이은 기본형이면 **빈 목록**이다 (없는 것과 구별할 일이 없다).
    """
    if not base_en:
        return []
    try:
        rows = con.execute(
            "SELECT s.mod_id, s.gen, s.ilvl, s.text FROM coe_section s"
            " JOIN coe_base_map m ON m.coe_base = s.coe_base"
            " WHERE m.base_en = ? AND s.src = ?", (base_en, src)).fetchall()
    except sqlite3.OperationalError:
        return []                      # 아직 build_coe_sections.py 를 안 돌린 DB
    seen, got = set(), []
    for r in rows:
        key = (r["mod_id"], r["gen"])
        if key in seen:                # 저쪽은 계열마다 줄이 여럿일 수 있다
            continue
        seen.add(key)
        got.append({"id": r["mod_id"] or "", "gen": r["gen"], "family": r["mod_id"] or "",
                    "families": "", "ilvl": r["ilvl"] or 0, "name_ko": None,
                    "text_ko": r["text"] or "", "weight": None,
                    "tier": 0, "tier_max": 0, "chance": 0.0, "tags": ""})
    return got


def uniq_icon(con, en, base_en):
    """유니크 한 줄의 그림 (64×64 PNG bytes). 없으면 None."""
    try:
        r = con.execute("SELECT icon FROM unique_item WHERE en=? AND base_en=?",
                        (en, base_en)).fetchone()
    except sqlite3.OperationalError:
        return None                       # 아직 icon 열이 없는 DB
    return r[0] if r else None


def uniq_extra(con, en, base_en, cat):
    """유니크 정보 창의 **곁들이** — 기본형이 원래 갖고 있는 수치 · 플레이버 문구.

        {"stats": [(수치 줄, 퀄리티 20% 줄), …], "flavour": 문구, "flavour_en": 1/0}

    목록을 읽을 때가 아니라 **창을 열 때** 한 줄만 가져온다 (그림과 같은 처리).

    ⚠ 기본형 수치는 `(영문 이름, 한글 등급)` 짝으로 잇는다. 이름만으로는 못 잇는다
      (`BaseItemTypes` 는 같은 이름이 겹친다 · AZ장).
    ⚠ 「두 가지 색 장화」는 실제로 갈래가 셋이라 **줄이 여럿 온다.** 하나만 고르면
      나머지 둘을 없는 셈 치게 된다 — 다 보여주고 창이 「그중 하나」라고 적는다.
    ⚠ 표가 아직 없는 DB 도 있다 (`build_base_stats.py`·`build_flavour.py` 를 안 돌린 것).
      그때는 빈 값을 준다 — 창은 그 줄을 아예 안 그린다.
    """
    out = {"stats": [], "flavour": "", "flavour_en": 0}
    try:
        out["stats"] = con.execute(
            "SELECT text_ko, text_q20 FROM base_stat WHERE en=? AND cls_ko=?"
            " ORDER BY seq", (base_en or "", cat or "")).fetchall()
    except sqlite3.OperationalError:
        pass
    try:
        # 기본형까지 맞는 것이 먼저다 — 웅대한 스펙트럼은 보석 색마다 문구가 다르다
        r = con.execute("SELECT text_ko, text_en FROM unique_flavour"
                        " WHERE en=? AND base_en=?", (en, base_en or "")).fetchone()
        if not r:
            r = con.execute("SELECT text_ko, text_en FROM unique_flavour"
                            " WHERE en=? LIMIT 1", (en,)).fetchone()
        if r:
            out["flavour"] = r[0] or r[1] or ""
            out["flavour_en"] = 0 if r[0] else (1 if r[1] else 0)
    except sqlite3.OperationalError:
        pass
    return out


# ── 점술 카드 ──────────────────────────────────────────────────────────
# 자료는 `poe1_data/build_cards.py` 가 만든다 (`card` 470줄).
# 🔴 **이름·플레이버는 클라이언트, 보상과 드랍처는 poewiki 다** —
#    화면이 그 사실을 적는다 (`coe_section` 과 같은 처리).
#    ⚠ 드랍처는 반반이다 — **어디서 나오나**는 위키가 주고, 그 지역·몬스터의
#      **한글 이름**은 클라이언트가 준다 (`drop_areas`·`drop_mons` · EH장).
#      `drop_ko` 는 위키 산문을 손으로 옮긴 것이고 `drop_text` 가 그 영문이다.
def cards(con, show_hidden=False):
    """카드 목록. 무거운 열(`reward_rich`)까지 다 준다 — 470장이라 가볍다.

    🔴 **게임에서 지워진 21장은 기본으로 빠진다** (`removed`). 유니크의
       `uniq_hide_sql()` 과 같은 생각이다 — 사실은 표에 남기고 정책은 여기서 정한다.
       ✅ 남는 것이 **449장**인데, 이것은 `_cards.txt`(mark_gone 판정)의 449 와 같다.
       ⚠ 지워진 카드는 위키가 보상을 「Disabled」로 적어 둔다. 안 빼면 목록에
         「Disabled」가 열넷 뜬다 (화면을 찍어 보고 알았다).
         ⚠ 「Disabled」로 거르면 안 된다 — 지워졌는데 옛 보상이 그대로 적힌 카드가
           일곱 더 있다 (세 여신의 탄생 · 신의 축복 …). `removed` 가 더 넓게 잡는다.

    ⚠ 그림은 여기 없다. `item` 표에 따로 있어서 `card_icon()` 이 창을 열 때 가져온다
      (유니크의 `uniq_icon` 과 같은 처리).

    show_hidden — 점검용. 빠진 것까지 다 보고 싶을 때만 쓴다.
    """
    try:
        sql = "SELECT * FROM card"
        if not show_hidden:
            sql += " WHERE COALESCE(removed, 0) = 0"
        return con.execute(sql + " ORDER BY ko").fetchall()
    except sqlite3.OperationalError:
        return []                         # 표가 없으면 빈 탭. 나머지는 그대로 돈다


def card_icon(con, ko):
    """카드 한 장의 그림 (48×48 PNG bytes). 없으면 None.

    🔴 카드 그림은 `card` 가 아니라 **`item` 표**에 있다 (웹 거래소에서 받아 둔 것).
       한글 이름으로 잇는다 — 카드 이름은 겹치지 않는다 (빌더가 확인한다).
    """
    try:
        r = con.execute("SELECT image FROM item WHERE category_id=18 AND name=?",
                        (ko,)).fetchone()
    except sqlite3.OperationalError:
        return None
    return r[0] if r else None


# ── 스킬 젬 ────────────────────────────────────────────────────────────
def gems(con, show_hidden=False):
    """젬 목록. ⚠ `icon` 은 빼고 읽는다 — 1,100줄 × 몇 KB 를 들고 있을 이유가 없다
    (유니크와 같은 처리 · 창을 열 때 `gem_icon()` 으로 한 장만 가져온다).

    🔴 **개발용 줄 14개는 기본으로 빠진다** (`hidden`) — `[DNT]`·`[UNUSED]`·`WIP`.
       클라이언트에는 남아 있지만 인게임에 안 나오는 것들이라 목록에 있으면
       「…」 같은 이름이 맨 앞에 뜬다 (실제로 떴다).
       유니크의 `uniq_hide_sql()` 과 같은 생각이다 — 사실은 표에 남기고 정책은 여기서.

    show_hidden — 점검용. 빠진 것까지 다 보고 싶을 때만 쓴다.
    """
    try:
        cols = [r[1] for r in con.execute("PRAGMA table_info(gem)") if r[1] != "icon"]
        if not cols:
            return []
        sql = "SELECT %s FROM gem" % ", ".join(cols)
        if not show_hidden and "hidden" in cols:
            sql += " WHERE COALESCE(hidden, 0) = 0"
        return con.execute(sql + " ORDER BY ko").fetchall()
    except sqlite3.OperationalError:
        return []


def gem_icon(con, vid):
    """젬 한 개의 그림 (48×48 PNG bytes). 없으면 None."""
    try:
        r = con.execute("SELECT icon FROM gem WHERE vid=?", (vid,)).fetchone()
    except sqlite3.OperationalError:
        return None
    return r[0] if r else None


def gem_levels(con, vid):
    """젬 하나의 **레벨별 수치** — 정보 창의 표가 쓴다.

    ⚠ 목록을 읽을 때가 아니라 **창을 열 때** 가져온다. 전체가 45,000줄이라
      통째로 들고 있으면 앱이 무거워진다 (그림·플레이버와 같은 처리).
    """
    try:
        return con.execute(
            "SELECT lv, req_lvl, req_str, req_dex, req_int, mana, stats_ko"
            " FROM gem_level WHERE vid=? ORDER BY lv", (vid,)).fetchall()
    except sqlite3.OperationalError:
        return []


def cards_for_item(con, name_ko):
    """🔴 **거꾸로 찾기** — 이 아이템을 주는 카드들 (사용자 결정 · 양방향 화면).

    `card.reward_items_ko` 에 보상 아이템의 한글 이름이 줄바꿈으로 들어 있다.
    ⚠ 부분 일치로 찾으면 「의사」가 「의사당」에 걸린다 — 줄 단위로 정확히 맞춘다.
    """
    out = []
    for r in cards(con):
        for x in (r["reward_items_ko"] or "").split("\n"):
            if x and x == name_ko:
                out.append(r)
                break
    return out


# 어디서 바꾸는가 — trade_venue.venue 값을 사람이 읽는 말로
VENUE_LABEL = {"exchange": "화폐 교환소", "market": "웹 거래소"}
VENUE_MARK = {"exchange": "⇄", "market": "·"}


def venue_map(con):
    """웹 거래소 id → 'exchange' | 'market'. **둘 중 하나다.**

    exchange  인게임 화폐 교환소에서 바꾼다
    market    홈페이지 웹 거래소에서 사람과 직접 거래한다
              (화폐 교환소가 안 다루거나 이번 리그에 꺼놓았다)

    🔴 **둘 다인 품목은 없다.** 화폐 교환소가 생긴 뒤로는 거기서 바뀌는 것이
       거기서만 거래된다. 웹 거래소 목록에 이름이 남아 있어도 실제 거래는 그쪽으로 안 간다.
       그래서 예전 `both` 라는 이름을 `exchange` 로 바꿨다.

    출처는 클라이언트의 `CurrencyExchange` 표 그 자체다 — 화폐 교환소 목록과 같다.
    `poe1_data/build_venue.py` 가 만든다. 표가 없으면 빈 dict 를 준다.
    """
    if not has_venue(con):
        return {}
    return dict((r[0], r[1]) for r in con.execute("SELECT id, venue FROM trade_venue"))


def venue_detail(con):
    """웹 거래소 id → (venue, 화폐 교환소 대분류, 화폐 교환소 하위분류, 사유)."""
    if not has_venue(con):
        return {}
    return dict((r[0], (r[1], r[2], r[3], r[4]))
                for r in con.execute("SELECT id,venue,ce_cat,ce_sub,note FROM trade_venue"))


def items(con, cid=None, sid=None, q=None, fav=False, limit=None, show_removed=False):
    """목록. **삭제됐고 화폐 교환소에서도 안 팔리는 것은 언제나 빠진다.**

    삭제 여부(`item.removed` · `item.removed_version`)는 DB 에만 있는 기록이고
    화면에는 내보내지 않는다. 목록에서 조용히 빠질 뿐이다.

    ⚠ 삭제됐어도 화폐 교환소가 켜놓은 것은 빠지지 않는다 (파편·옛 점술 카드 등).
      대신 `venue` 열이 어디서 바꾸는지 알려 준다.

    show_removed — 점검용. 빠진 것까지 다 보고 싶을 때만 쓴다.
    """
    ven = ",v.venue venue" if has_venue(con) else ",'' venue"
    sql = ("SELECT i.id,i.name,i.image,s.name sub" + ven + " FROM item i "
           "LEFT JOIN subcategory s ON s.id=i.subcategory_id")
    if has_venue(con):
        sql += " LEFT JOIN trade_venue v ON v.id=i.id"
    w, a = [], []
    if fav:
        sql += " JOIN favorite f ON f.item_id=i.id"
    if not show_removed and has_gone(con):
        w.append("NOT (%s)" % _hide_sql(con))
    if sid:
        w.append("i.subcategory_id=?"); a.append(sid)
    elif cid:
        w.append("i.category_id=?"); a.append(cid)
    if q:
        w.append("(i.name LIKE ? OR i.id LIKE ?)"); a += ["%%%s%%" % q, "%%%s%%" % q]
    if w:
        sql += " WHERE " + " AND ".join(w)
    sql += " ORDER BY i.sort"
    if limit:
        sql += " LIMIT %d" % limit
    return con.execute(sql, a).fetchall()


if __name__ == "__main__":
    build(use_poedb="--fast" not in sys.argv)
