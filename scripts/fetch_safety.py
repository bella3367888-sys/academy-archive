#!/usr/bin/env python3
"""어린이 안전 데이터 수집기 — 전국 어린이보호구역(스쿨존·CCTV) + 전국 어린이놀이시설.

1) 전국어린이보호구역표준데이터 (data.go.kr/data/15012891/standard.do)
   - 로그인·승인 없이 data.go.kr 표준데이터 배포 API(/download/columList.json → /download/standard.json)로
     전국 스쿨존을 받는다.  대상시설명·시설종류·도로명/지번주소·위경도·관할경찰서·CCTV 설치여부/대수·도로폭·기준일자
   - 결과: data/safety_extra.json 의 zones[]

2) 전국 어린이놀이시설 (행정안전부 오픈API 15124519 · 구 표준데이터 15139210)
   - https://apis.data.go.kr/1741000/pfc3/getPfctInfo3?serviceKey=...&type=json&pageIndex=N&recordCountPerPage=1000
   - 이 API 는 pageNo·numOfRows·pageUnit 을 무시한다(하면 항상 1페이지 10건). 페이지는 pageIndex,
     페이지 크기는 recordCountPerPage 로 넘긴다(최대 1000; 2000 이상은 1000으로 잘림). 지역 필터 파라미터는 없다.
   - 전국 85,549행을 1,000행원 86페이지로 받아 data/raw/safety_raw/playground_pages/page_NNNN.json 에
     재개 가능하게 캐시하고, 다 받으면 data/raw/safety_raw/어린이놀이시설_API.json 으로 합친다.
   - 결과: data/safety_extra.json 의 playgrounds[] (중복 정리·지역매칭 후 85,547곳)

결과
  data/safety_extra.json   {"zones": [...], "playgrounds": [...]}
  data/safety_meta.json    수집 시각·출처·건수·놀이시설 상태
  data/raw/safety_raw/     원본 JSON (git 제외)

쓰는 법
  python3 scripts/fetch_safety.py            # 원본이 있으면 그대로 사용
  python3 scripts/fetch_safety.py --force    # 원본을 다시 내려받음
"""
from __future__ import annotations

import argparse
import json
import os
import re
import time
from datetime import datetime
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw" / "safety_raw"
OUT = ROOT / "data" / "safety_extra.json"
OUT_META = ROOT / "data" / "safety_meta.json"
COORDS_PATH = ROOT / "data" / "region_coords.json"

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/120 Safari/537.36")

ZONE_PK = "15012891"
ZONE_PAGE = f"https://www.data.go.kr/data/{ZONE_PK}/standard.do"
ZONE_RAW = RAW / "어린이보호구역_표준데이터.json"

PLAY_OPENAPI_PK = "15124519"
PLAY_OPENAPI_PAGE = f"https://www.data.go.kr/data/{PLAY_OPENAPI_PK}/openapi.do"
PLAY_STANDARD_PAGE = "https://www.data.go.kr/data/15139210/standard.do"
PLAY_API_URL = "https://apis.data.go.kr/1741000/pfc3/getPfctInfo3"
PLAY_RAW = RAW / "어린이놀이시설_API.json"
PLAY_PAGES = RAW / "playground_pages"          # 페이지별 원본 캐시(재개 가능) page_0001.json ...
PLAY_PAGE_SIZE = 1000                          # recordCountPerPage 최대값(1000; 2000 이상은 1000으로 잘림)
PLAY_PAGE_PARAM = "pageIndex"                  # 이 API 는 pageNo 가 아니라 pageIndex 로 페이지를 넘긴다

SIDO_ORDER = [
    "서울특별시", "부산광역시", "대구광역시", "인천광역시", "광주광역시", "대전광역시", "울산광역시", "세종특별자치시",
    "경기도", "강원특별자치도", "충청북도", "충청남도", "전북특별자치도", "전라남도", "경상북도", "경상남도", "제주특별자치도",
]
SHORT_SIDO = {
    "서울": "서울특별시", "부산": "부산광역시", "대구": "대구광역시", "인천": "인천광역시", "광주": "광주광역시",
    "대전": "대전광역시", "울산": "울산광역시", "세종": "세종특별자치시", "경기": "경기도", "강원": "강원특별자치도",
    "충북": "충청북도", "충남": "충청남도", "전북": "전북특별자치도", "전남": "전라남도", "경북": "경상북도",
    "경남": "경상남도", "제주": "제주특별자치도",
}
GWANGJU_GU = {"동구", "서구", "남구", "북구", "광산구"}


def clean(v) -> str:
    return re.sub(r"\s+", " ", str(v if v is not None else "")).strip()


def load_valid() -> set[str]:
    return set(json.loads(COORDS_PATH.read_text(encoding="utf-8"))["regions"].keys())


def sido_of(tok: str):
    if tok in SIDO_ORDER:
        return tok
    if tok in SHORT_SIDO:
        return SHORT_SIDO[tok]
    if "전남광주" in tok:
        return "전남광주통합특별시"
    return None


def match_region(addr: str, instt: str, org: str, valid: set[str]):
    """주소·기관명 문자열에서 (시도, 시군구, slug) 를 사이트의 235개 시·군·구 키로 맞춘다."""
    toks = (clean(instt) + " " + clean(addr)).split()
    sido, idx = None, -1
    for i, t in enumerate(toks[:4]):
        s = sido_of(t)
        if s:
            sido, idx = s, i
            break
    if not sido:
        return "", "", ""
    if sido == "전남광주통합특별시":
        nxt = toks[idx + 1] if idx + 1 < len(toks) else ""
        sido = "광주광역시" if nxt in GWANGJU_GU else "전라남도"
    if sido == "세종특별자치시":
        return sido, "세종특별자치시", "세종특별자치시-세종특별자치시"
    head = clean(addr)[:30] + " " + clean(instt) + " " + clean(org)
    best = ""
    for k in valid:
        if not k.startswith(sido + "-"):
            continue
        g = k.split("-", 1)[1]
        if g and g in head and len(g) > len(best):
            best = g
    if best:
        return sido, best, f"{sido}-{best}"
    return sido, "", ""


def fetch_school_zones(session: requests.Session, force: bool = False) -> list[dict]:
    """data.go.kr 표준데이터 배포 API — columList.json 으로 헤더/총건수, standard.json 으로 페이지별 레코드."""
    RAW.mkdir(parents=True, exist_ok=True)
    if ZONE_RAW.exists() and ZONE_RAW.stat().st_size > 10000 and not force:
        return json.loads(ZONE_RAW.read_text(encoding="utf-8"))
    hdr = session.get("https://www.data.go.kr/download/columList.json",
                      params={"pk": ZONE_PK, "ext": "CSV"}, timeout=30,
                      headers={"Referer": ZONE_PAGE}).json()
    total = int(hdr.get("totalCount") or 0)
    tv = hdr["tableVO"]
    rows: list[dict] = []
    page = 1
    while True:
        params = [("publicDataPk", ZONE_PK), ("totalCount", str(total)), ("svcTableNm", tv["svcTableNm"]),
                  ("perPage", "10000"), ("page", str(page))]
        for col in tv["colNmList"]:
            params.append(("colNmList", col))
        r = session.get("https://www.data.go.kr/download/standard.json", params=params, timeout=180,
                        headers={"Referer": ZONE_PAGE})
        r.raise_for_status()
        data = r.json()
        if not data:
            break
        rows.extend(data)
        if len(rows) >= total:
            break
        page += 1
        time.sleep(0.3)
    ZONE_RAW.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    return rows


def _play_page_path(i: int) -> Path:
    return PLAY_PAGES / f"page_{i:04d}.json"


def _play_call(session: requests.Session, key: str, page_index: int, rows: int = PLAY_PAGE_SIZE):
    """getPfctInfo3 한 페이지 호출 → (items, body). pageIndex·recordCountPerPage 가 실제로 먹는 파라미터
    (pageNo·numOfRows·pageUnit 은 무시되어 항상 1페이지·10건만 돌아옴)."""
    params = {"serviceKey": key, "type": "json", PLAY_PAGE_PARAM: page_index, "recordCountPerPage": rows}
    last = None
    for attempt in range(3):
        try:
            r = session.get(PLAY_API_URL, params=params, timeout=120)
            j = r.json()
            if isinstance(j, dict) and "OpenAPI_ServiceResponse" in j:
                hdr = j["OpenAPI_ServiceResponse"].get("cmmMsgHeader") or {}
                raise RuntimeError(f"{hdr.get('returnReasonCode', '')} {hdr.get('errMsg', '')} — {hdr.get('returnAuthMsg', '')}".strip())
            body = (j.get("response") or {}).get("body") or j.get("body") or {}
            its = body.get("items") or []
            if isinstance(its, dict):
                its = [its]
            return its, body
        except Exception as e:  # noqa: BLE001
            last = e
            if attempt < 2:
                time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"page {page_index} 호출 실패: {type(last).__name__}: {last}")


def fetch_playground_pages(session: requests.Session, key: str, budget_sec: float = 240.0) -> dict:
    """어린이놀이시설 전국 전수(85,549건)를 1000건씩 페이지 캐시로 내려받는다.

    - 이미 받은 페이지(page_0001.json …)는 건너뛰므로 중간에 멈춰도 다음 실행에서 이어 받는다.
    - 호출 간 1.0초 간격, 페이지당 최대 3회 재시도. 시간 예산(budget_sec)을 넘기면 멈추고 진행 상황을 돌려준다.
    - 86페이지(1,000건 × 86)면 충분하고, 하루 트래픽 한도(개발계정 10,000회)에도 여유가 있다.
    """
    PLAY_PAGES.mkdir(parents=True, exist_ok=True)
    meta_path = PLAY_PAGES / "meta.json"
    t0 = time.time()
    if not meta_path.exists() or not _play_page_path(1).exists():
        items, body = _play_call(session, key, 1)
        meta = {"totalCnt": int(body.get("totalCnt") or 0), "totalPageCnt": int(body.get("totalPageCnt") or 0),
                "recordCountPerPage": int(body.get("recordCountPerPage") or len(items)), "page_param": PLAY_PAGE_PARAM,
                "fetched_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
        _play_page_path(1).write_text(json.dumps(items, ensure_ascii=False), encoding="utf-8")
        meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
        time.sleep(1.0)
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    total_pages = int(meta.get("totalPageCnt") or 0)
    for page in range(1, total_pages + 1):
        path = _play_page_path(page)
        if path.exists():
            continue
        if time.time() - t0 > budget_sec:
            break
        items, _body = _play_call(session, key, page)
        path.write_text(json.dumps(items, ensure_ascii=False), encoding="utf-8")
        time.sleep(1.0)
    done = sum(1 for i in range(1, total_pages + 1) if _play_page_path(i).exists())
    return {"totalCnt": meta.get("totalCnt", 0), "totalPageCnt": total_pages, "pages_done": done,
            "complete": total_pages > 0 and done >= total_pages, "meta": meta}


def merge_playground_pages() -> int:
    """페이지 캐시를 합쳐 data/raw/safety_raw/어린이놀이시설_API.json 으로 저장하고 건수를 돌려준다."""
    meta = json.loads((PLAY_PAGES / "meta.json").read_text(encoding="utf-8"))
    items: list[dict] = []
    for i in range(1, int(meta["totalPageCnt"]) + 1):
        items.extend(json.loads(_play_page_path(i).read_text(encoding="utf-8")))
    PLAY_RAW.write_text(json.dumps(items, ensure_ascii=False), encoding="utf-8")
    return len(items)


def try_playground_api(session: requests.Session, key: str, force: bool = False, budget_sec: float = 240.0) -> dict:
    """놀이시설 오픈API 전수 수집. 키 미등록 등이면 상태만 돌려준다. 페이지 단위로 재개된다."""
    status = {"ok": False, "url": PLAY_API_URL, "apply_url": PLAY_OPENAPI_PAGE,
              "standard_url": PLAY_STANDARD_PAGE, "message": "", "scope": "전국"}
    if PLAY_RAW.exists() and PLAY_RAW.stat().st_size > 1000 and not force:
        status["ok"] = True
        return status
    if not key:
        status["message"] = "DATA_GO_KR_KEY 없음 — 활용신청 후 키 필요"
        return status
    if force:
        for f in PLAY_PAGES.glob("page_*.json"):
            f.unlink(missing_ok=True)
        (PLAY_PAGES / "meta.json").unlink(missing_ok=True)
        PLAY_RAW.unlink(missing_ok=True)
    try:
        prog = fetch_playground_pages(session, key, budget_sec=budget_sec)
    except Exception as e:  # noqa: BLE001
        msg = str(e)
        status["message"] = msg
        if "SERVICE_KEY_IS_NOT_REGISTERED" in msg or msg.startswith("30 "):
            status["code"] = "30"
        return status
    status["progress"] = {"pages_done": prog["pages_done"], "totalPageCnt": prog["totalPageCnt"],
                          "totalCnt": prog["totalCnt"], "recordCountPerPage": prog["meta"].get("recordCountPerPage")}
    if not prog["complete"]:
        status["message"] = f"수집 중 — {prog['pages_done']}/{prog['totalPageCnt']}페이지 (다시 실행하면 이어 받습니다)"
        return status
    n = merge_playground_pages()
    status["ok"] = True
    status["count"] = n
    status["totalCnt"] = prog["totalCnt"]
    status["pages"] = prog["totalPageCnt"]
    return status


def parse_int(v):
    s = clean(v).replace(",", "")
    return int(s) if s.isdigit() else None


def _fmt_ymd(v) -> str:
    s = clean(v)
    if len(s) == 8 and s.isdigit():
        return f"{s[:4]}-{s[4:6]}-{s[6:]}"
    return s


def normalize_playgrounds(raw: list[dict], valid: set[str]) -> list[dict]:
    """getPfctInfo3 원본 → 사이트용 경량 레코드. 전국 85,549행 전수를 시·군·구 233곳 기준으로 매칭한다.

    - 같은 pfctSn 이 여러 행(검사설계일만 다름)인 경우 exfcDsgnYmd 가 가장 늦은 한 건만 남긴다.
    - 주소는 도로명(없으면 지번), 지번은 따로(jb), 좌표가 비어 있으면 None.
    - 설치장소(pl)·의무여부(duty)·공공민간(pub)·운영상태(op)·실내외(ino)·설치일(instl)을 담는다.
    """
    best: dict[str, tuple[str, dict]] = {}
    for r in raw:
        sn = clean(r.get("pfctSn"))
        if not sn:
            continue
        score = clean(r.get("exfcDsgnYmd"))
        if sn not in best or score > best[sn][0]:
            best[sn] = (score, r)
    out = []
    for _sn, (_score, r) in best.items():
        nm = clean(r.get("pfctNm"))
        if not nm:
            continue
        lot = " ".join(x for x in (clean(r.get("lotnoAddr")), clean(r.get("lotnoDaddr"))) if x)
        road = " ".join(x for x in (clean(r.get("ronaAddr")), clean(r.get("ronaDaddr"))) if x)
        addr = road or lot
        sido, sigungu, slug = match_region(addr, clean(r.get("rgnCdNm")), "", valid)
        if slug == "충청남도-연기군":            # 옛 행정구역 → 현행(세종특별자치시)으로 합친다
            sido, sigungu, slug = "세종특별자치시", "세종특별자치시", "세종특별자치시-세종특별자치시"
        elif slug == "경상북도-군위군":
            sido, sigungu, slug = "대구광역시", "군위군", "대구광역시-군위군"
        if not slug:
            continue
        try:
            lat = round(float(r.get("latCrtsVl")), 6)
            lng = round(float(r.get("lotCrtsVl")), 6)
        except (TypeError, ValueError):
            lat = lng = 0.0
        if not lat or not lng:
            lat = lng = None
        out.append({
            "n": nm, "a": addr, "jb": lot, "lat": lat, "lng": lng,
            "place": clean(r.get("instlPlaceCdNm")), "duty": clean(r.get("dutyCdNm")),
            "pub": clean(r.get("prvtPblcYnCdNm")), "oper": clean(r.get("operYnCdNm")),
            "ino": clean(r.get("idrodrCdNm")), "instl": _fmt_ymd(r.get("instlYmd")),
            "rgn": clean(r.get("rgnCdNm")), "sn": clean(r.get("pfctSn")),
            "sido": sido, "sigungu": sigungu, "slug": slug,
        })
    out.sort(key=lambda x: (SIDO_ORDER.index(x["sido"]) if x["sido"] in SIDO_ORDER else 99,
                            x["sigungu"], x["place"], x["n"], x["a"]))
    for i, p in enumerate(out):
        p["i"] = f"p{i}"
    return out


def normalize_zones(rows: list[dict], valid: set[str]) -> list[dict]:
    # 같은 이름·주소의 중복(기준일만 다른 행 등)은 최신 기준일 → CCTV 대수 많은 쪽만 남긴다
    best: dict[tuple, tuple] = {}
    for r in rows:
        name = clean(r.get("TRGET_FCLTY_NM"))
        addr = clean(r.get("RDNMADR")) or clean(r.get("LNMADR"))
        if not name or not addr:
            continue
        try:
            lat = round(float(clean(r.get("LATITUDE"))), 6)
            lng = round(float(clean(r.get("LONGITUDE"))), 6)
        except ValueError:
            continue
        if not lat or not lng:
            continue
        ref = clean(r.get("REFERENCE_DATE"))
        cy = clean(r.get("CCTV_YN")).upper()
        cn = parse_int(r.get("CCTV_NUMBER"))
        score = (ref, cn if cn is not None else -1)
        key = (name, addr)
        if key not in best or score > best[key][0]:
            best[key] = (score, r, lat, lng, cy, cn, ref, addr)
    out = []
    for (_score, r, lat, lng, cy, cn, ref, addr) in best.values():
        org = clean(r.get("INSTITUTION_NM"))
        instt = clean(r.get("INSTT_NM"))
        sido, sigungu, slug = match_region(clean(r.get("RDNMADR")) or clean(r.get("LNMADR")), instt, org, valid)
        if not slug:
            continue
        out.append({
            "n": clean(r.get("TRGET_FCLTY_NM")), "kd": clean(r.get("FCLTY_KND")),
            "a": clean(r.get("RDNMADR")) or clean(r.get("LNMADR")), "jb": clean(r.get("LNMADR")),
            "lat": lat, "lng": lng, "org": org, "instt": instt,
            "pol": clean(r.get("CMPTNC_POLCSTTN_NM")), "cy": "Y" if cy == "Y" else "N",
            "cn": cn if cn is not None else (0 if cy != "Y" else None),
            "w": clean(r.get("PRTCAREA_RW")), "zy": clean(r.get("CHLD_PRTN_ZON_YN")),
            "ref": ref, "sido": sido, "sigungu": sigungu, "slug": slug,
        })
    out.sort(key=lambda x: (SIDO_ORDER.index(x["sido"]) if x["sido"] in SIDO_ORDER else 99, x["sigungu"], x["kd"], x["n"], x["a"]))
    for i, z in enumerate(out):
        z["i"] = f"z{i}"
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="원본을 다시 내려받는다")
    ap.add_argument("--budget", type=float, default=240.0, help="놀이시설 API 수집에 쓸 최대 시간(초). 모자라면 다시 실행해 이어 받는다")
    args = ap.parse_args()

    valid = load_valid()
    session = requests.Session()
    session.headers.update({"User-Agent": UA})

    print("전국 어린이보호구역 표준데이터 내려받는 중 ...")
    raw_zones = fetch_school_zones(session, force=args.force)
    zones = normalize_zones(raw_zones, valid)
    print(f"  원본 {len(raw_zones):,}행 → 중복 정리·지역매칭 {len(zones):,}곳")

    print("전국 어린이놀이시설 API 확인 중 ...")
    play_status = try_playground_api(session, os.environ.get("DATA_GO_KR_KEY", "").strip(), force=args.force,
                                     budget_sec=args.budget)
    print(f"  놀이시설: {'성공 ' + str(play_status.get('count', 0)) + '건' if play_status['ok'] else '미완료 — ' + play_status['message']}")
    playgrounds: list[dict] = []
    raw_play_rows = 0
    if play_status["ok"] and PLAY_RAW.exists():
        raw_play = json.loads(PLAY_RAW.read_text(encoding="utf-8"))
        raw_play_rows = len(raw_play)
        playgrounds = normalize_playgrounds(raw_play, valid)
        print(f"  원본 {raw_play_rows:,}행 → 중복 정리·지역매칭 {len(playgrounds):,}곳")

    OUT.write_text(json.dumps({"zones": zones, "playgrounds": playgrounds}, ensure_ascii=False, separators=(",", ":")),
                   encoding="utf-8")
    cctv_yes = sum(1 for z in zones if z["cy"] == "Y")
    cctv_total = sum(z["cn"] or 0 for z in zones)
    meta = {
        "fetched_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "zones": len(zones),
        "zones_cctv_installed": cctv_yes,
        "zones_cctv_total": cctv_total,
        "playgrounds": len(playgrounds),
        "playgrounds_raw_rows": raw_play_rows,
        "playgrounds_stale_removed": raw_play_rows - len(playgrounds),
        "by_kind": {},
        "sources": [
            {"title": "전국어린이보호구역표준데이터", "url": ZONE_PAGE, "pk": ZONE_PK, "rows": len(zones)},
            {"title": "행정안전부_전국어린이놀이시설정보서비스", "url": PLAY_OPENAPI_PAGE, "pk": PLAY_OPENAPI_PK,
             "endpoint": PLAY_API_URL, "status": play_status},
        ],
    }
    kinds: dict[str, int] = {}
    for z in zones:
        kinds[z["kd"]] = kinds.get(z["kd"], 0) + 1
    meta["by_kind"] = dict(sorted(kinds.items(), key=lambda kv: -kv[1]))
    if playgrounds:
        def _cnt(fld: str) -> dict:
            c: dict[str, int] = {}
            for p in playgrounds:
                c[p[fld]] = c.get(p[fld], 0) + 1
            return dict(sorted(c.items(), key=lambda kv: -kv[1]))
        by_sido: dict[str, int] = {}
        for p in playgrounds:
            by_sido[p["sido"]] = by_sido.get(p["sido"], 0) + 1
        meta["playgrounds_by_place"] = _cnt("place")
        meta["playgrounds_by_oper"] = _cnt("oper")
        meta["playgrounds_by_duty"] = _cnt("duty")
        meta["playgrounds_by_pub"] = _cnt("pub")
        meta["playgrounds_by_ino"] = _cnt("ino")
        meta["playgrounds_by_sido"] = {s: by_sido[s] for s in SIDO_ORDER if s in by_sido}
        meta["playgrounds_scope"] = "전국 전수 (API totalCnt 기준, pageIndex·recordCountPerPage=1000으로 86페이지 수집)"
        meta["playgrounds_no_coords"] = sum(1 for p in playgrounds if not p.get("lat"))
    OUT_META.write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"data/safety_extra.json  스쿨존 {len(zones):,}곳 (CCTV 설치 {cctv_yes:,}곳 · {cctv_total:,}대) · 놀이시설 {len(playgrounds):,}곳")


if __name__ == "__main__":
    main()
