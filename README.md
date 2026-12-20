# ACADEMY ARCHIVE — 전국 학원·교습소 교습비 아카이브

전국 17개 시·도교육청에 등록된 학원·교습소 **138,459곳**의 교습비·교습과정·주소·정원을
시·군·구별로 찾아보는 정적 사이트입니다. (사이트: https://academy-archive-34d.pages.dev)

## 데이터
| 출처 | 내용 |
|---|---|
| 교육부 나이스(NEIS) `acaInsTiInfo` | 전국 17개 시·도교육청 학원·교습소 현황 + 실시간 교습비(과정별) |
| 한국교육학술정보원 「전국 교육 학원 및 체육시설 현황」(2026-04-30) | 전국 시설 현황 교차 확인 |
| 시·도교육청 파일데이터(공공데이터포털·교육청 게시판) | 서울·부산·대구·인천(동부)·대전·울산·경기·강원·충북·충남·전북·전남광주·경북·경남·제주 교습비 |

- 수록: **138,459곳** (학원 95,260 · 교습소 43,199) · 교습비 공개 **118,877곳(85.9%)** · **235개 시·군·구**
- 정제 결과: `data/academies.json.gz` (학원 1곳 = 1레코드), 통계 `data/dataset_meta.json`

## 구조
```
scripts/
  fetch_academies.py        NEIS API 전수 수집 (pSize=1000, 17개 교육청, 페이지 제한 없음)
  fetch_public_datasets.py  data.go.kr·교육청 게시판 파일데이터 다운로드 → data/raw/
  public_datasets.py        파일데이터 공통 파서(머리글 자동 인식 → 학원 단위 집계)
  build_dataset.py          NEIS + 파일데이터 병합 → data/academies.json(.gz)
  build_academy_site.py     정적 사이트 빌드 → dist/ (메인 + 지역 235 + 지역 JSON 235)
  verify_site.py            Playwright 실브라우저 검증·스크린샷 (로컬/라이브)
data/                       정제 데이터(압축) · 통계 (원본 data/raw, 중간 JSON은 git 제외)
dist/                       빌드 산출물 (Cloudflare Pages Direct Upload 대상)
```

## 빌드
```bash
pip install -r requirements.txt
python3 scripts/fetch_academies.py            # NEIS_API_KEY 환경변수 필요 (볼트 값)
python3 scripts/fetch_public_datasets.py      # 선택: 파일데이터 원본 다시 받기
python3 scripts/build_dataset.py              # data/academies.json(.gz) 생성
python3 scripts/build_academy_site.py         # dist/ 생성 (476개 파일, 약 68MB)
python3 scripts/verify_site.py                # 로컬 Playwright 검증 (29개 항목)
```

## 배포
Cloudflare Pages 프로젝트 `academy-archive` (production branch `main`, https://academy-archive-34d.pages.dev).
`scripts/deploy_pages.py` 로 `dist/` 를 Direct Upload 한다. `CLOUDFLARE_API_TOKEN` 환경변수 필요.

## 설계 메모
- Cloudflare Pages 무료 플랜 파일 한도(20,000개) 안에 들도록 학원별 개별 페이지 대신
  **시·군·구 235개 정적 페이지 + 지역별 경량 JSON 235개** 구조를 쓴다(총 476개 파일).
- 지역 페이지는 정적 요약(총계·중위 교습비·분류별 개수)을 HTML에 담고, 목록은
  `/data/{시도}-{시군구}.json` 을 불러와 실시간 검색·분류 필터·교습비/정원 정렬·상세 모달을 제공한다.
- `ADSENSE_CLIENT` 가 없으면 광고 영역을 아예 출력하지 않는다. 더미 광고 박스·가짜 제휴 링크·`example.com` 없음.
