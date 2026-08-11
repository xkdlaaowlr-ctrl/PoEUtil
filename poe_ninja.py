# -*- coding: utf-8 -*-
"""poe.ninja 시세 가져오기 — v0.2

엔드포인트 (공개 문서가 없어 브라우저 네트워크 탭에서 확인한 것)
    https://poe.ninja/poe1/api/economy/exchange/current/overview?league=<리그>&type=<종류>

  · 응답의 `id` 가 **웹 거래소 API id 와 같다** (chaos · divine · alch · wild-lifeforce ...)
    그래서 우리 DB·환율표와 그대로 이어붙일 수 있다.
  · `primaryValue` = 그 화폐 1개가 몇 카오스인가
  · 옛 /api/data/currencyoverview 는 전부 404 다. 쓰지 말 것.

⚠ poe.ninja 는 글로벌 서버 집계다. 카카오 인게임 시세와 −4% ~ +5% 쯤 차이가 난다
   (2026-08-06 실측: 야생생기 +3.1% · 원시생기 +4.8% · 혈기생기 −4.1% · 디바인 −0.6%).
   그대로 쓰지 말고 **참고값으로 넣은 뒤 인게임에서 확인**하는 용도다.
"""
import json
import time
import urllib.error
import urllib.parse
import urllib.request

BASE = "https://poe.ninja/poe1/api/economy/exchange/current/overview"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")

# 데이터가 실제로 나오는 종류만 (Incubator·Coffin·Allflame·Beast 는 0줄)
TYPES = ["Currency", "Fragment", "Essence", "DivinationCard", "Scarab", "Oil",
         "Fossil", "Resonator", "DeliriumOrb", "Artifact", "Tattoo", "Omen"]

_cache = {"t": 0, "data": None, "league": None}
CACHE_SEC = 300


def fetch_chaos_values(league="Allflame", types=None, log=None, force=False):
    """→ {웹 거래소 id: 카오스 환산값}   (카오스 자신은 1.0)"""
    types = types or TYPES
    now = time.time()
    if (not force and _cache["data"] and _cache["league"] == league
            and now - _cache["t"] < CACHE_SEC):
        return _cache["data"]

    out = {}
    for t in types:
        url = "%s?league=%s&type=%s" % (BASE, urllib.parse.quote(league), t)
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA,
                                                       "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=20) as r:
                d = json.loads(r.read().decode("utf-8"))
        except Exception as e:
            if log:
                log("  %s 실패: %s" % (t, type(e).__name__))
            continue
        n = 0
        for L in d.get("lines") or []:
            i, v = L.get("id"), L.get("primaryValue")
            if i and v:
                out.setdefault(i, float(v))
                n += 1
        if log:
            log("  %-15s %4d종" % (t, n))
        time.sleep(0.4)
    out.setdefault("chaos", 1.0)
    _cache.update(t=now, data=out, league=league)
    return out


def rate_for(values, name_id, base_id):
    """환율표 한 줄에 넣을 (요청비, 보유비) 를 계산한다.

    base 1개 = name 몇 개인가가 핵심이다.
        value(X) = X 1개의 카오스값
        base 1개 = value(base) 카오스 = value(base)/value(name) 개의 name

    양쪽 다 1 이상이 되게 방향을 잡는다 (인게임 표시와 같은 모양).
    """
    vn, vb = values.get(name_id), values.get(base_id)
    if not vn or not vb:
        return None
    if vn >= vb:                       # name 이 더 비싸다 → name 1개 = N base
        return (round(vn / vb, 6), 1)
    return (1, round(vb / vn, 6))      # base 1개 = N name


def fetch_lines(league="Allflame", types=None, log=None):
    """→ {웹 거래소 id: {"chaos":값, "base":"chaos"|"divine", "rate":기준1개당 개수}}

    poe.ninja 는 화폐마다 **거래량이 가장 많은 상대**를 기준으로 보여준다.
        maxVolumeCurrency  그 상대 (chaos 881종 · divine 46종)
        maxVolumeRate      그 상대 1개당 이 화폐 몇 개인가
    비싼 것들(거울·천벌·혈기생기 대량 등)이 divine 기준으로 잡히므로,
    화면에도 그대로 디바인으로 표기해야 헷갈리지 않는다.
    """
    types = types or TYPES
    out = {}
    for t in types:
        url = "%s?league=%s&type=%s" % (BASE, urllib.parse.quote(league), t)
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA,
                                                       "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=20) as r:
                d = json.loads(r.read().decode("utf-8"))
        except Exception as e:
            if log:
                log("  %s 실패: %s" % (t, type(e).__name__))
            continue
        n = 0
        for L in d.get("lines") or []:
            i = L.get("id")
            if not i or i in out:
                continue
            out[i] = {"chaos": L.get("primaryValue"),
                      "base": L.get("maxVolumeCurrency") or "chaos",
                      "rate": L.get("maxVolumeRate")}
            n += 1
        if log:
            log("  %-15s %4d종" % (t, n))
        time.sleep(0.4)
    return out


def pair_from_line(line):
    """poe.ninja 한 줄 → (요청비, 보유비). 양쪽 다 1 이상이 되게 방향을 잡는다.

        rate >= 1   기준 1개  : 이 화폐 rate개
        rate <  1   기준 1/rate개 : 이 화폐 1개   (이 화폐가 더 비싸다)
    """
    r = line.get("rate")
    if not r or r <= 0:
        return None
    if r >= 1:
        return (1, round(r, 6))
    return (round(1 / r, 6), 1)


if __name__ == "__main__":
    v = fetch_chaos_values(log=print)
    print("\n총 %d종" % len(v))
    for i in ["chaos", "divine", "wild-lifeforce", "primal-lifeforce", "vivid-lifeforce"]:
        print("   %-18s %s 카오스" % (i, v.get(i)))
    print("\n예) 카오스 기준 야생생기:", rate_for(v, "wild-lifeforce", "chaos"))
    print("예) 디바인 기준 카오스  :", rate_for(v, "chaos", "divine"))