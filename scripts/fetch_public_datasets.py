#!/usr/bin/env python3
"""교육청 학원·교습소 파일데이터 다운로더 (로그인 불필요).

공공데이터포털(data.go.kr) 파일데이터와 일부 시·도교육청 게시판 첨부를
`data/raw/` 에 내려받는다. 내려받은 원본은 용량이 커서 git 에는 넣지 않고
(.gitignore), `scripts/build_dataset.py` 가 학원 단위로 정제한다.

  python3 scripts/fetch_public_datasets.py            # 전체
  python3 scripts/fetch_public_datasets.py 15015227   # 특정 데이터셋만

2026-12-21 기준으로 실제 내려받아 확인한 경로다. (게시글 번호·첨부 ID 는
교육청 게시판이 갱신되면 바뀔 수 있으므로, 바뀌면 해당 페이지에서 다시 찾는다.)
"""
from __future__ import annotations

import re
import sys
import urllib.parse
from pathlib import Path

import requests

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"}
RAW = Path("data/raw")
PAGES = RAW / "pages"
SESSION = requests.Session()
SESSION.headers.update(UA)

# data.go.kr 파일데이터 중 "공공데이터포털에서 다운로드" 방식인 것들
DATA_GO_KR_DIRECT = [
    "15164656",  # 한국교육학술정보원_전국 교육 학원 및 체육시설 현황 (CSV, 138,242)
    "15015227",  # 부산광역시교육청 학원 및 교습소 현황
    "15015298",  # 충청남도교육청 학원 및 교습소 현황
    "15016662",  # 대구광역시교육청 학원 및 교습소 현황
    "15106705",  # 강원특별자치도교육청 학원현황
    "15029550",  # 강원특별자치도교육청 교습소현황
    "15053372",  # 전북특별자치도교육청 학원현황
    "15053373",  # 전북특별자치도교육청 교습소현황
    "3044494",   # 제주특별자치도교육청 학원현황
    "15124486",  # 제주특별자치도교육청 교습소현황
    "15048352",  # 경상북도교육청 학원 현황
    "15048353",  # 경상북도교육청 교습소 현황
    "15126454",  # 전남광주통합특별시교육청 학원교습소현황
    "15126426",  # 울산광역시교육청 학원 및 교습소 종합정보
    "3044325",   # 경기도교육청 학원 정보
    "15005177", "15015190", "15015504", "15045144", "15053529", "15053240",  # 대구·경북 지원청 단위 보충
]


def _save(pk: str, name: str, data: bytes) -> Path:
    safe = re.sub(r'[\\/:*?"<>|]+', "_", name).strip()
    out = RAW / f"{pk}__{safe}"
    out.write_bytes(data)
    print(f"  저장 {out} ({len(data) / 1e6:.1f}MB)")
    return out


def fetch_datagokr(pk: str) -> None:
    """data.go.kr 파일데이터 페이지에서 다운로드 메타를 얻어 원본을 받는다."""
    SESSION.headers["Referer"] = f"https://www.data.go.kr/data/{pk}/fileData.do"
    h = SESSION.get(f"https://www.data.go.kr/data/{pk}/fileData.do", timeout=60).text
    m = re.search(r"fn_fileDataDown\(\s*'([^']+)'\s*,\s*'([^']+)'\s*,\s*'([^']*)'\s*,\s*'([^']+)'\s*,\s*'([^']+)'\s*\)", h)
    title = re.search(r'property="og:title" content="([^"]+)"', h)
    if not m:
        print(f"  [{pk}] 직접 다운로드가 아닌 데이터셋 — 별도 경로 필요")
        return
    publicDataPk, uddi, atch, fsn, hist = m.groups()
    j = SESSION.post(
        "https://www.data.go.kr/tcs/dss/selectFileDataDownload.do",
        data={"publicDataPk": publicDataPk, "publicDataDetailPk": uddi, "atchFileId": atch, "fileDetailSn": fsn, "publicDataTyCode": "PR0051", "publicDataHistSn": hist},
        timeout=60,
    ).json()
    if not j.get("status"):
        print(f"  [{pk}] 메타 응답 실패: {str(j)[:200]}")
        return
    info = j.get("dataSetFileDetailInfo", {})
    name = info.get("dataNm") or info.get("publicDataSj") or (title.group(1) if title else pk)
    r = SESSION.get(
        "https://www.data.go.kr/cmm/cmm/fileDownload.do",
        params={"atchFileId": j.get("atchFileId"), "fileDetailSn": j.get("fileDetailSn"), "dataNm": name},
        timeout=300,
    )
    cd = r.headers.get("Content-Disposition", "")
    fn = re.search(r'filename="?([^";]+)', cd)
    fname = urllib.parse.unquote(fn.group(1)) if fn else (title.group(1) if title else pk)
    _save(pk, fname, r.content)


def fetch_gwangju_jeonnam() -> None:
    """15095323 — 광주광역시교육청 게시판 첨부 xlsx (gen.jge.go.kr)."""
    page = "https://gen.jge.go.kr/opengen/xboard/board.php?mode=view&number=112718&tbnum=30&sCat=0&page=1&keyset=&searchword="
    h = SESSION.get(page, timeout=60).text
    m = re.search(r'href="([^"]*mode=downpost[^"]*)"', h)
    if not m:
        print("  [15095323] 첨부 링크를 찾지 못했습니다.")
        return
    url = urllib.parse.urljoin(page, m.group(1).replace("&amp;", "&"))
    r = SESSION.get(url, timeout=120, headers={"Referer": page})
    _save("15095323", "전남광주통합특별시교육청_학원 및 교습소 현황_광주.xlsx", r.content)


def fetch_gyeongnam() -> None:
    """15023653 — 경상남도교육청 게시판 첨부 xlsx."""
    page = "https://www.gne.go.kr/user/bbs/BD_selectBbs.do?q_rowPerPage=10&q_currPage=1&q_sortName=&q_sortOrder=&q_bbsSn=1464&q_bbsDocNo=20260714201018268&q_menu=&q_ctgryCd=&q_clsfNo=1&q_lwrkCdId=13&q_searchKeyTy=ttl___1002&q_searchVal="
    h = SESSION.get(page, timeout=60).text
    m = re.search(r'href="([^"]*ND_fileDownload\.do[^"]*)"', h)
    if not m:
        print("  [15023653] 첨부 링크를 찾지 못했습니다.")
        return
    r = SESSION.get(urllib.parse.urljoin(page, m.group(1).replace("&amp;", "&")), timeout=120, headers={"Referer": page})
    _save("15023653", "경상남도교육청_학원 및 교습소 현황_20260630.xlsx", r.content)


def fetch_chungbuk() -> None:
    """15126367 — 충청북도교육청 게시판 첨부 xlsx (2026년 7월)."""
    page = "https://www.cbe.go.kr/dept-14/na/ntt/selectNttInfo.do?mi=11075&bbsId=1808&nttSn=1577281"
    h = SESSION.get(page, timeout=60).text
    m = re.search(r"'(/upload/dept-14/na/bbs_1808/[^']+\.xlsx)'", h)
    if not m:
        print("  [15126367] 첨부 링크를 찾지 못했습니다.")
        return
    r = SESSION.get("https://www.cbe.go.kr" + m.group(1), timeout=120, headers={"Referer": page})
    _save("15126367", "충청북도교육청_학원및교습소현황_202607.xlsx", r.content)


def fetch_daejeon() -> None:
    """15029333 — 대전광역시교육청 2026년 11월 학원·교습소 현황 (동부·서부 2개 파일)."""
    view = "https://www.dje.go.kr/boardCnts/view.do?boardID=10395&boardSeq=3369750&lev=0&searchType=S&statusYN=W&page=1&s=dje&m=031401&opType=N"
    h = SESSION.get(view, timeout=60).text
    seqs = re.findall(r"fileDown\.do\?m=031401&s=dje&fileSeq=([a-z0-9]+)", h)
    labels = ["동부", "서부"]
    for seq, lab in zip(seqs[:2], labels):
        r = SESSION.get(f"https://www.dje.go.kr/boardCnts/fileDown.do?m=031401&s=dje&fileSeq={seq}", timeout=120, headers={"Referer": view})
        _save("15029333", f"대전광역시교육청_{lab}교육지원청_학원 및 교습소 현황_20261130.xlsx", r.content)


def fetch_incheon_dongbu() -> None:
    """15053961·15053960 — 인천광역시동부교육지원청 2026년 12월 학원·교습소 현황."""
    detail = "https://dongbu.ice.go.kr/bbs/bbsMsgDetail.do?msg_seq=2986&keyfield=title&keyword=%ED%95%99%EC%9B%90&bcd=openlist&add1=03"
    for fileno, pk, lab in ((1, "15053961", "학원"), (2, "15053960", "교습소")):
        url = f"https://dongbu.ice.go.kr/bbs/bbsMsgFileDown.do?bcd=openlist&msg_seq=2986&fileno={fileno}"
        r = SESSION.get(url, timeout=120, headers={"Referer": detail})
        _save(pk, f"인천광역시동부교육지원청_{lab}현황_202612.xlsx", r.content)


def fetch_seoul() -> None:
    """3044370 — 서울특별시교육청 교습비 등 정보공개 (2026-01-01 기준, 학원 9개·교습소 2개 .xls)."""
    out = RAW / "seoul"
    out.mkdir(parents=True, exist_ok=True)
    posts = [
        ("20260130171732114", "2233296", [
            ("23d315d6-8c39-4ca4-bae0-85f669390b6e", "서울_학원_강남구1"),
            ("312efd28-9361-44e7-98a6-437f2879114a", "서울_학원_강남구2"),
            ("f2cd622d-ea3f-4a29-9c4b-92f511c30d80", "서울_학원_서초구"),
            ("9a11e0df-7aba-4006-9a6c-59482d64aab1", "서울_학원_강동송파"),
            ("384645f1-8d90-4593-8732-87f292c4d542", "서울_학원_성동광진_동부"),
        ]),
        ("20260130173322632", "2233297", [
            ("c7ad6b5f-6f7b-42f0-b278-c41d19ead5ef", "서울_학원_서부_중부"),
            ("d809d386-fa11-4186-b5fa-54211aedadc1", "서울_학원_남부_동작관악"),
            ("8410960d-7c2c-4589-88f9-3a5d47d91489", "서울_학원_성북강북_북부"),
            ("bcb175fb-4bf8-4cdc-93d3-97942d4759d6", "서울_학원_강서양천"),
        ]),
        ("20260130173553025", "2233298", [
            ("2c959409-02aa-40d9-a572-4c95b810ce62", "서울_교습소_강북권"),
            ("81c5b1f8-1166-455b-8934-9ba587f52dd6", "서울_교습소_강남권"),
        ]),
    ]
    for docno, sn, files in posts:
        ref = f"https://buseo.sen.go.kr/buseo/bu14/user/bbs/BD_selectBbs.do?q_bbsSn=1328&q_bbsDocNo={docno}"
        for fid, label in files:
            r = SESSION.get(f"https://buseo.sen.go.kr/component/file/ND_fileDownload.do?q_fileSn={sn}&q_fileId={fid}", timeout=180, headers={"Referer": ref})
            (out / f"{label}.xls").write_bytes(r.content)
            print(f"  저장 data/raw/seoul/{label}.xls ({len(r.content) / 1e6:.1f}MB)")


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    PAGES.mkdir(parents=True, exist_ok=True)
    want = set(sys.argv[1:])
    if not want or "seoul" in want or "3044370" in want:
        print("서울특별시교육청 .xls")
        fetch_seoul()
    if not want or "15095323" in want:
        print("전남광주통합특별시교육청(광주) xlsx")
        fetch_gwangju_jeonnam()
    if not want or "15023653" in want:
        print("경상남도교육청 xlsx")
        fetch_gyeongnam()
    if not want or "15126367" in want:
        print("충청북도교육청 xlsx")
        fetch_chungbuk()
    if not want or "15029333" in want:
        print("대전광역시교육청 xlsx")
        fetch_daejeon()
    if not want or "15053961" in want:
        print("인천광역시동부교육지원청 xlsx")
        fetch_incheon_dongbu()
    for pk in DATA_GO_KR_DIRECT:
        if want and pk not in want:
            continue
        print(f"data.go.kr {pk}")
        fetch_datagokr(pk)


if __name__ == "__main__":
    main()
