# 우리동네좋은학원 — 전국 교육·돌봄·안전 6탭 통합 플랫폼

전국 17개 시·도교육청에 등록된 학원·교습소 **138,459곳**의 교습비·교습과정·주소·정원을
시·군·구별로 찾아보고 비교하는 정적 사이트입니다. (사이트: https://academy.jeonnampost.kr)

전남포스트가 운영합니다. (본지: https://jeonnampost.kr)

> **디자인**: **모눈 공책 학군 매거진** 테마(`scripts/notebook_theme.css`) — 배경 `#FFFDF7` + 24px 옅은 모눈 패턴, 메인 스쿨 블루 `#1D4ED8` · 포인트 노트 옐로우 `#F59E0B` · 스쿨존 코랄 `#FB7185`, 제목 `Gowun Dodum` + 본문 `Pretendard`(tabular-nums). 열린 책·학사모 SVG 로고, 손그림풍 북일러스트 히어로(`assets/brand/hero-notebook.svg`, 텍스트 0), 대상 연령 탭(영유아·유치원 | 초등 | 중·고등 | 예체능·어학), 지역/동별 탭 + 과목별 평균 대비 교습비 막대 피드(`data/tuition_feed.json`), 돌봄·도서관·스쿨존 안전 브리핑 스트립, 과목별 컬러 인덱스 라벨의 포스트잇 탭형 카드(radius 12px · `box-shadow: 0 3px 0 #E5E7EB`). 모바일 390px: 상단 고정 연령대 칩(유·초·중·고, `--hdrtop`), 하단 스티키 6탭 전환 바, 교습비 **월 총액 ↔ 시간당 단가** 원클릭 토글. (2026-12-22 Phase 3 리디자인 — 이전 네이비·앰버 캠퍼스 테마 교체)


## 6탭 통합 플랫폼 (2026-12-21 확장)
| 탭 | 경로 | 데이터 | 수록 |
|---|---|---|---|
| 🎓 학원·교습비 | `/` · `/region/{시도}-{시군구}.html` | NEIS 학원·교습소 + 시·도교육청 파일데이터 | 138,459곳 (235개 시군구) |
| 🏫 학교·급식·학사 | `/schools/` · `/schools/{slug}.html` | NEIS `schoolInfo`·`mealServiceDietInfo`·`SchoolSchedule`·`classInfo`·`schoolMajorinfo`·`els/mis/his/spsTimetable` + 학교알리미 OpenAPI(정보공시 정형) | 학교 12,533곳 전국 · 학사일정 12,533곳(이번 달·다음 달, 시험·방학 D-day) · 급식 식단 전남·광주 1,132곳(이번 주, 알레르기 회피 체크·⚠️ 경고) · 학급 편성 12,413곳 · 학과 2,646교(고교 2,399/2,402) · 시간표(이번 주, 학년별 대표 학급) · 학교알리미 공시(학생·학급·교원·동아리·방과후·급식 운영·수업시수) 12,367곳 |
| 🧸 유치원 | `/kids/` · `/kids/{slug}.html` | 유치원알리미 Open API `basicInfo2`·`schoolBus`·`afterSchoolPresent`·`teachersInfo`·`schoolMeal` | 전국 유치원 8,111곳 |
| 📚 도서관·열람실 | `/library/` · `/library/{slug}.html` | 공공데이터포털 표준데이터 `tn_pubr_public_lbrry_api` | 전국 도서관 3,627곳 |
| 🧸 돌봄·아동센터 | `/care/` · `/care/{slug}.html` | `tn_pubr_public_local_child_center_api`(중복 정리) + 학교알리미 `schoolinfo` 방과후(59) 초등돌봄교실 + 한국건강가정진흥원 전국 공동육아나눔터·아이돌봄서비스 제공기관 + 교육부 틈새돌봄(거점형) + `tn_pubr_public_teen_training_fclt_api`(중복 정리) | 돌봄·아동센터 9,628 (지역아동센터 2,488 · 초등돌봄교실 5,990 · 공동육아나눔터 430 · 아이돌봄서비스 232 · 틈새돌봄 164 · 청소년수련시설 324) |
| ⚽ 체육시설 (구 탭·호환 유지) | `/care-sports/` · `/care-sports/{slug}.html` | 서울올림픽기념국민체육진흥공단 전국체육시설 정보(정상운영) + 지역아동센터·청소년수련시설(기존 데이터 유지) | 체육시설 117,958 · 지역아동센터 2,568 · 청소년수련시설 325 |
| 🚸 안전·놀이터 | `/safety/` · `/safety/{slug}.html` | 공공데이터포털 표준데이터「전국어린이보호구역표준데이터」(data.go.kr 15012891) + 행정안전부 전국어린이놀이시설정보서비스(오픈API 15124519 `pfc3/getPfctInfo3`, 전국 전수) | 어린이보호구역 14,162곳(초등학교 6,767 · 유치원 4,175 · 어린이집 2,932 · 특수학교 177 · 기타 111) · CCTV 설치 11,369곳(80%) · CCTV 31,171대 · 어린이놀이시설 85,547곳(주택단지 46,357 · 도시공원 12,539 · 유치원 7,179 · 학교 6,954 · 어린이집 6,846 · 의무 58,102 · 실내 6,795 · 이용금지 499) |

- 공통: 상단 `ptabs`(6탭) · 모바일 하단 6탭(학교·학원·돌봄·안전·도서관·유치원 — 상단 6탭과 같은 순서) · 50px 큰 검색창(통합 검색 `AHub`: `data/search_hub.json`) ·
  `AGeo` 내 위치 기준 가까운 순(`data/regions_geo.json` — 235개 시군구 중심 좌표) · 시·군·구 235개 정적 페이지 + 지역 JSON lazy fetch.
- 통합 검색: `search.js` 의 `ASearch`(학원 인덱스 `data/search_index.json`) + `AHub`(학교·유치원·도서관·체육돌봄 인덱스 `data/search_hub.json`).
- 파일 수: 약 3,303개 (Cloudflare Pages 무료 한도 20,000개 이내), dist 약 269MB.
- 상단 탭 바: 🎓 학원·교습비 · 🧸 돌봄·아동센터 · 🏫 학교·급식·학사 · 🌱 유치원 · 📚 도서관·열람실 · 🚸 안전·놀이터 (6탭). 체육시설은 `/care-sports/` URL 로 호환 유지하며 돌봄 탭·홈에서 연결.

### 📍 내 위치 즉시 목록 (`scripts/instant.js` · `AInstant`)
- 내 위치(`AGeo` near)가 켜져 있으면 홈(`/`)과 6개 탭 허브(`/library/`·`/schools/`·`/kids/`·`/care/`·`/safety/`·`/care-sports/`)에서 `목포시 도서관 25곳 →` 버튼만 띄우지 않고, 가장 가까운 시·군·구 페이지의 목록을 그 자리에서 바로 펼쳐 보여 줍니다(`📍 내 위치 기준 · 목포시 도서관·열람실 25곳 · 가까운 순`).
- 시·군·구 페이지 `#main` 의 목록 마크업·스크립트를 그대로 가져와 실행하므로 필터·정렬·찜·상세 모달이 지역 페이지와 똑같이 동작합니다(유치원·도서관에 `📍 내 위치 가까운 순` 정렬 옵션 추가, 즉시 목록은 이 정렬을 기본으로 씀).
- `전국 보기 전환` 또는 위치 권한이 없으면 즉시 목록은 숨고 기존 시·군·구 선택 그리드가 먼저 보입니다. `다른 시·군·구 선택 ↓` 링크와 정적 시·군·구 링크(SEO)는 그대로 유지됩니다.
- 즉시 목록이 펼쳐진 허브에서는 히어로의 `📍 목포시 … 보기`(`.tab-cta`)를 숨기고(`body.instant-on`), 배너의 `목포시 … 25곳 →` 중복 버튼 대신 `지역 페이지에서 보기 ↗` 링크만 둡니다. 학교 탭은 좌표가 없어 이름순으로 보여 주므로 배너에 `가까운 순`을 쓰지 않습니다(`dist:false`).
- 검증: `python3 scripts/verify_instant.py` (로컬) · `--base https://academy.jeonnampost.kr --tag live` (라이브).

### 🧸 돌봄·아동센터 전용 탭 (2026-12-21 신규)
- `/care/` 전용 탭: 유형 칩(`전체` · `지역아동센터` · `초등돌봄교실` · `공동육아나눔터` · `아이돌봄서비스` · `틈새돌봄` · `청소년수련시설`) + 시·군·구 235개 지역 + 내 위치 가까운 순 + ★ 찜(`dolbom:…`) + 상세 모달(전화·주소·지도·운영시간·정원/인원).
- 데이터: `python3 scripts/fetch_care_dolbom.py` → `data/dolbom_extra.json`(공동육아나눔터 430 · 아이돌봄서비스 232 · 틈새돌봄 164) + 기존 `child_centers.json`(중복 80건 정리 2,488) · `schoolinfo.json` 초등돌봄교실(5,990교) · `teen_facilities.json`(중복 1건 정리 324).
- 지역아동센터 표준데이터 원본에 일부 시군구(예: 목포시)가 빠져 있어 해당 지역은 0곳으로 표시될 수 있습니다(원본 결측).

### 🚸 안전·놀이터 탭 (2026-12-21 신규 · 2026-12-25 어린이놀이시설 연동)
- `/safety/` 전용 탭(상단 6번째 탭 · 홈 탭 카드): 시설종류 칩(`전체`·`초등학교`·`유치원`·`어린이집`·`특수학교`·`기타`·`🧸 놀이시설`) + `📹 CCTV 설치 구역만`(스쿨존) + 정렬(이름순·내 위치 가까운 순·CCTV 많은 순) + ★ 찜(`safety:…`) + 상세 모달 + 시·도별 스쿨존·CCTV·놀이시설 보유 현황 표.
- **🧸 어린이놀이시설 하위 필터(2026-12-25)**: `🧸 놀이시설` 칩을 고르면 **설치장소** 칩(지역별 상위 8개: 주택단지·도시공원·유치원·학교·어린이집·놀이제공영업소 … + 기타)과 **운영상태** 칩(`전체`·`운영`·`이용금지`)이 펼쳐지고, 검색창은 놀이시설명·주소·설치장소·행정동까지 찾습니다. 카드 배지 `🧸 놀이시설` + `실내/실외`(+ `⛔ 이용금지`), 상세 모달은 설치장소·도로명/지번주소·행정동·위경도·실내외·설치 의무·공공/민간·운영 상태·설치일·관리번호를 표시합니다. 목포시는 스쿨존 96곳 + 놀이시설 423곳 = 519곳(주택단지 240 · 도시공원 68 · 유치원 35 · 학교 34 · 어린이집 27 · 이용금지 4).
- **학교·유치원 연동 배지**: 같은 시·군·구 스쿨존을 이름 일치 → 없으면 좌표 반경 150m 이내로 매칭해 학교(`/schools/`)·유치원(`/kids/`) 카드와 상세 모달에 `🚸 어린이보호구역 · CCTV N대` 배지 + 관할경찰서·도로폭·좌표를 표시합니다. 목포시는 학교 34곳(73곳 중)·유치원 37곳(46곳 중)이 연결됩니다.
- 데이터: `python3 scripts/fetch_safety.py` → `data/safety_extra.json` (전국 스쿨존 14,162곳 + 어린이놀이시설 85,547곳) + `data/safety_meta.json`. 스쿨존은 data.go.kr 표준데이터 배포 API(`/download/columList.json`→`/download/standard.json`)로 로그인 없이 수집.
- **어린이놀이시설 수집(2026-12-25)**: 행정안전부_전국어린이놀이시설정보서비스(오픈API 15124519, `https://apis.data.go.kr/1741000/pfc3/getPfctInfo3`, 활용신청 자동승인 완료). 이 API 는 `pageNo`·`numOfRows`·`pageUnit` 을 **무시**하고(항상 1페이지 10건), 페이지는 **`pageIndex`**, 페이지 크기는 **`recordCountPerPage`**(최대 1000, 2000 이상은 1000으로 잘림)로 넘깁니다. 지역 필터 파라미터는 없어 **전국 전수 85,549행**을 `recordCountPerPage=1000`으로 86페이지 수집(페이지당 1초 간격·3회 재시도, `data/raw/safety_raw/playground_pages/page_NNNN.json` 재개 가능 캐시, `--budget` 초 단위 시간 예산으로 나눠 받기) → 같은 `pfctSn` 중복 2행(검사설계일만 다른 행) 정리 후 **85,547곳**을 시·군·구 233곳에 매칭(미매칭 0). 좌표 없는 시설 79곳은 위경도 `-`로 표시.

### 통합 탭 수집 스크립트
```bash
python3 scripts/fetch_schools.py        # NEIS 학교기본정보 (전국) → data/neis_schools.json
python3 scripts/fetch_schedule.py       # NEIS 학사일정 (SCHED_SCOPE=nation 전국 / priority 전남·광주)
python3 scripts/fetch_meals.py          # NEIS 급식식단 (전남·광주 우선, 이번 주)
python3 scripts/fetch_classes.py        # NEIS 학급정보 classInfo (전남·광주 우선 → 전국)
python3 scripts/fetch_majors.py         # NEIS 학과정보 schoolMajorinfo (교육청 단위 일괄)
python3 scripts/fetch_timetable.py      # NEIS 시간표 els/mis/his/spsTimetable (이번 주, 학년별 대표 학급)
python3 scripts/fetch_schoolinfo.py     # 학교알리미 OpenAPI 공시정보 (시도·시군구 파라미터 필수, 전남·광주 우선 → 전국)
python3 scripts/fetch_kids.py           # 유치원알리미 공시정보 (전국 261개 시군구) → data/kinder.json
python3 scripts/fetch_library.py        # 도서관·지역아동센터·청소년수련시설·전국체육시설 → data/*.json
python3 scripts/fetch_care_dolbom.py    # 전국 공동육아나눔터·아이돌봄서비스 제공기관·틈새돌봄 파일데이터 → data/dolbom_extra.json
python3 scripts/fetch_safety.py         # 전국 어린이보호구역(스쿨존·CCTV) 표준데이터 + 어린이놀이시설 85,547곳(15124519, 전국 전수) → data/safety_extra.json
python3 scripts/build_academy_site.py   # dist/ 통합 탭 전체 빌드 (build_extra.py 가 6개 탭 + 학원 생성)
```

## 데이터(학원 탭)
| 출처 | 내용 |
|---|---|
| 교육부 나이스(NEIS) `acaInsTiInfo` | 전국 17개 시·도교육청 학원·교습소 현황 + 실시간 교습비(과정별) |
| 한국교육학술정보원 「전국 교육 학원 및 체육시설 현황」(2026-04-30) | 전국 시설 현황 교차 확인 |
| 시·도교육청 파일데이터(공공데이터포털·교육청 게시판) | 서울·부산·대구·인천(동부)·대전·울산·경기·강원·충북·충남·전북·전남광주·경북·경남·제주 교습비 |

- 수록: **138,459곳** (학원 95,260 · 교습소 43,199) · 교습비 공개 **118,877곳(85.9%)** · **235개 시·군·구**
- 정제 결과: `data/academies.json.gz` (학원 1곳 = 1레코드), 통계 `data/dataset_meta.json`
- 시·군·구 중심 좌표: `data/region_coords.json` (235개, 내 위치 기준 가까운 순 자동 매칭용)

## 제공 기능
- **🎒 모눈 공책 학군 매거진 (홈)**:
  - 경쾌한 3색 헤더 + 인기 검색어 + 큰 검색창(52px) + 내 위치 가까운 순.
  - **대상 연령 탭**: `영유아·유치원 | 초등 | 중·고등 | 예체능·어학` (아무것도 안 누르면 전체, 다시 누르면 해제).
  - **교습비 비교 피드** `#tuitionFeed`: 지역 탭 33개(전남·광주 27 + 전국 대표 6) · 동별 탭(상위 8개 동네) · 과목 7종(수학·영어·국어·과학·예체능·코딩·외국어)의 **과목별 평균 대비 교습비 막대 리스트**(막대 세로선 = 전국 평균, `+/-%`, 과정 수). 초기 상태는 서버 렌더(목포시·전체)이고 탭 조작 시 `/data/tuition_feed.json`(143KB)을 받아 다시 그립니다. 과목을 누르면 해당 지역 페이지의 과목 검색·분류로 이동.
  - **돌봄·도서관·스쿨존 안전 브리핑 스트립**: 돌봄·아동센터 9,628 · 도서관 3,627 · 어린이보호구역 14,162(CCTV 11,369곳·31,171대) 매거진 카드 3장.
- **지역 페이지(235곳) 과목 차트·가격 토글**: `과목별 평균 대비 교습비` 막대(전국 평균 대비, 클릭 시 필터 이동) + 기존 `분야별 교습비 시세` 차트 유지. 두 차트 박스는 검색 결과 목록(`더 보기` 아래) 아래에 배치하며, 모바일(390px)에서는 분류 라벨의 `N곳`·`세로선 = 전국 평균` 배지가 한 줄로 유지되도록 `white-space:nowrap`·`max-content` 그리드를 쓴다(2026-12-24). 결과 바의 **`월 총액 / 시간당 단가`** 토글로 카드·상세 모달 금액을 단일 클릭 전환(선택은 `localStorage aa_price_mode`에 저장). 시간당 단가는 과정명의 `주N회·M분`(없으면 주 2회·60분 가정)으로 월 4.345주 환산한 **참고값**이며 상세 모달 과정 표에 `시간당(환산)` 열(＊가정 표시)로 표시합니다.
- **공통 상단 헤더 + 큰 검색창(48px 이상)**: 돋보기·× 지우기 버튼·검색창 너비에 맞춘 드롭다운.
  지역·과목·동네 조합 검색(`목포 수학`, `수학`, `피아노`, `독서실`, `옥암동`, `강남구 영어`)을
  `/region/{시도}-{시군구}.html?q=…` 딥링크로 바로 연결. 전국 13만 곳 전체는 내려받지 않고
  `/data/search_index.json`(지역·동네·과목 통계) + 지역 JSON lazy fetch 구조를 유지한다.
- **📍 내 위치 기준 가까운 순**: `localStorage` 좌표 저장·재사용 + `navigator.permissions` 무음 자동 갱신.
  검색창 아래 `📍 내 위치 기준` 버튼 / 활성 시 `📍 현재 위치 기준 가까운 순 · {시군구}` + `전국 보기 전환`.
  지역 페이지에서는 가까운 시·군·구 바로가기와 내 위치 시·군·구 이동 링크를 보여 준다.
- **전남·광주 우선 지역 칩**: 전남 22개 시·군 + 광주 5개 구를 홈 상단에 우선 배치.
- **시·군·구 페이지**:
  - **분야별 교습비 시세 차트**: 입시·보습 / 영어·수학 / 예체능 / 외국어·국제화 / 코딩·컴퓨터 / 직업·자격
    (분류별 학원 수 + 교습비 중위값 막대, 독서실 일일권 제외)
  - **동네(읍·면·동) 필터 칩**(주소에서 추출한 상위 10개 동네)
  - **스마트 필터**: `유아·초등`, `중·고등`, `영어·수학`, `예체능`, `코딩`, `독서실 제외`
  - 분류 필터 · 교습비/이름/정원 정렬 · 교습비 공개만 · 더 보기 · 스켈레톤 로딩
- **⚖️ 학원 나란히 비교(최대 4곳)**: 카드·상세 모달의 `⚖️ 비교` → 하단 비교 바 → 비교 모달
  (분류·과정 수·교습비 최저/중위/최고·정원·동네·주소·전화·출처·네이버/카카오 지도). `localStorage` 유지.
- **★ 찜한 곳 모아보기 (6탭 통합): 학원·학교·유치원·도서관·체육·돌봄 **모든 탭의 카드·상세 모달**에서 `★ 찜`.
  항목은 `type + id` 키(`academy:…`·`schools:…`·`kids:…`·`library:…`·`care:…`)로 `localStorage`(`aa_fav_v2`)에 저장되어
  다른 탭의 같은 이름·번호와 충돌하지 않는다(기존 학원 전용 `aa_fav_v1` 은 첫 로드 때 자동 이전).
  상단 `★ 찜`(모바일 헤더 포함, 전체 합계 배지)을 열면 5종 찜을 **탭 구분 배지·구분 칩**과 함께 모아 보여 주고
  상세 열기(같은 페이지면 모달 즉시 열림, 다른 탭이면 해당 페이지 `#id` 딥링크)·전화·지도·빼기를 바로 할 수 있다.
  학원은 상담 메모·⚖️ 비교 담기를 함께 쓴다.
- **상세 모달**: 과정별 교습비 표, **교습비 해석 안내**(독서실 일일권·직업과정 총액·월 환산),
  네이버 지도·카카오맵·전화 걸기(`tel:`)·링크 공유/복사, **학원 상담 전 체크리스트 5가지**.
- **모바일 하단 고정 6탭**(학교·학원·돌봄·안전·도서관·유치원 — 상단 6탭과 같은 순서) + 스켈레톤 + 대비·여백 개선 + 푸터 본지 `전남포스트` 링크·`champ8@naver.com`.
- **PWA**: `manifest.webmanifest`(`우리동네좋은학원 — 전국 학원·교습소 교습비 비교`), 전용 SVG/PNG 아이콘, `og-card.png`.

## 학교 탭 풀세트 (2026-12-21 보강)
- **급식 알레르기 회피 체크**: 시·군·구 학교 페이지 상단 `🚨 내 아이 알레르기 체크`(19종, `localStorage` `aa_allergy_v1`)에서 고르면 해당 재료가 든 메뉴에 `⚠️` 경고·요약 배너, 번호 배지는 옅은 칩으로 두고 마우스 오버·탭(포커스) 시 재료명 툴팁(`data-tip`, `.al::after`). `오늘 급식에 고른 알레르기가 있는 학교 숨기기`(회피 필터) 제공.
- **시험·방학 D-day 배지**: 학사일정에서 시험(📝)·방학·개학(🏖️)·행사(🎉)를 골라 카드·모달·일정 목록에 `D-N`/`D-day` 배지 표시.
- **학급·학생·교원**: NEIS `classInfo` 학년별 반 수·총 학급 수, `schoolMajorinfo` 계열·학과, 학교알리미 `09` 학년별 학생·학급·학급당 학생 수(교사 수·교원 1인당 학생 수)·`22` 직위별 교원·`63` 성별 학생 수.
- **이번 주 시간표**: NEIS 초등 `elsTimetable` / 중 `misTimetable` / 고 `hisTimetable` / 특수 `spsTimetable`(없으면 다른 API 대체) → 학년별 대표 학급의 요일별 과목 목록(모달에서 초등은 3학년부터 접기).
- **학교알리미 공시정보**: `56` 동아리, `59` 방과후(초등돌봄 포함), `34` 급식 실시 현황(운영방식·급식률·영양사·조리사·조리원·배식장소), `08` 수업일수·수업시수. 카드에 `학생·학급·교원` 요약과 `학급 수` 배지.
- 데이터: `data/neis_classes.json`, `data/neis_majors.json`, `data/neis_timetable.json`, `data/schoolinfo.json`(압축, 학교 id=나이스 id로 연결) + 각 `*_meta.json`·`data/schoolinfo_regions.json`(시도·시군구 코드표, 시 산하 구는 합산 조회, `대구-군위군` 예외 매핑). `schoolinfo` `58` 도서관·`04`·`67` 등 depthNo 항목은 OpenAPI 에서 '해당 연도 미공시'로 내려와 수집하지 않았다.

## 구조
```
scripts/
  fetch_academies.py        NEIS API 전수 수집 (pSize=1000, 17개 교육청, 페이지 제한 없음)
  fetch_public_datasets.py  data.go.kr·교육청 게시판 파일데이터 다운로드 → data/raw/
  public_datasets.py        파일데이터 공통 파서
  build_dataset.py          NEIS + 파일데이터 병합 → data/academies.json(.gz)
  build_academy_site.py     정적 사이트 빌드 → dist/
  search.js                 AGeo(현재 위치)·ASearch(통합 검색) 공용 모듈 (dist/js/search.js)
  app.js                    AStore(통합 탭 ★ 찜·상담 메모·⚖️ 비교함·모달·토스트) 공용 모듈 (dist/js/app.js)
  make_brand_assets.py      PWA 아이콘·파비콘·OG 카드 생성 (Pillow)
  verify_site.py            Playwright 실브라우저 검증·스크린샷 (로컬/라이브, 240항목)
  verify_notebook.py        Phase 3 모눈 공책 리디자인 검증 (로컬/라이브, 77항목: 색·폰트·SVG·피드·가격 토글·모바일 스티키 칩·터치 44px+)
  deploy_pages.py           Cloudflare Pages Direct Upload 배포
assets/                     icons/ · og/ · brand/jeonnampost-h.png
data/                       정제 데이터(압축) · 통계 · region_coords.json (data/raw, 중간 JSON은 git 제외)
tests/                      pytest 회귀 테스트 (dist 산출물 계약)
dist/                       빌드 산출물 (Cloudflare Pages Direct Upload 대상)
```

## 빌드·검증
```bash
pip install -r requirements.txt
python3 scripts/fetch_academies.py            # NEIS_API_KEY 환경변수 필요 (볼트 값)
python3 scripts/fetch_public_datasets.py      # 선택: 파일데이터 원본 다시 받기
python3 scripts/build_dataset.py              # data/academies.json(.gz) 생성
python3 scripts/make_brand_assets.py          # 선택: 아이콘·OG 다시 만들기
python3 scripts/build_academy_site.py         # dist/ 생성 (약 494개 파일, 약 76MB)
python3 -m pytest -q                          # 정적 빌드 회귀 테스트
python3 scripts/verify_site.py                # 로컬 Playwright 검증 → screenshots/upgrade-1221/
python3 scripts/verify_site.py --base https://academy.jeonnampost.kr --tag live
python3 scripts/verify_notebook.py            # Phase 3 모눈 공책 검증(로컬, 77항목) → screenshots/notebook-v7-local/
python3 scripts/verify_notebook.py https://academy.jeonnampost.kr live
```
> 검증 환경의 Playwright 는 번들 Chromium(`/workspace/.pw/...`)을
> `LD_LIBRARY_PATH=/workspace/.libs/usr/lib/x86_64-linux-gnu:/workspace/.sysroot/usr/lib/x86_64-linux-gnu`
> 로 실행해야 동작합니다(`verify_site.py` 가 자동 지정).

## 배포
Cloudflare Pages 프로젝트 `academy-archive` (production branch `main`, https://academy.jeonnampost.kr).
`CLOUDFLARE_API_TOKEN` 환경변수(볼트)로 `python3 scripts/deploy_pages.py dist --project academy-archive` 를 실행한다.
`.github/` 는 GitHub App 권한(workflows 403) 문제로 추적하지 않는다.

## 설계 메모
- Cloudflare Pages 무료 플랜 파일 한도(20,000개) 안에 들도록 학원별 개별 페이지 대신
  **시·군·구 235개 정적 페이지 + 지역별 경량 JSON 235개 + 검색 인덱스·좌표** 구조를 쓴다(약 494개 파일).
- 지역 페이지는 정적 요약(총계·분류별 시세 차트·동네 칩)을 HTML에 담고, 목록은
  `/data/{시도}-{시군구}.json` 을 불러와 실시간 검색·필터·정렬·비교·찜·상세 모달을 제공한다.
- `ADSENSE_CLIENT` 가 없으면 광고 영역을 아예 출력하지 않는다. 더미 광고 박스·가짜 제휴 링크·`example.com` 없음.

## 2026-12-21 전수 검수·고도화 (디테일 패스)
- **모바일 하단 6탭**: 빠져 있던 🚸 안전 탭을 하단 내비게이션에 추가(학원·돌봄·학교·유치원·도서관·안전).
- **즉시 목록 중복 CTA 정리**: 내 위치 즉시 목록이 펼쳐진 허브·홈에서 히어로 `📍 목포시 … 보기` 버튼을 숨기고, 배너의 `목포시 … 25곳 →` 버튼을 `지역 페이지에서 보기 ↗`로 바꿔 바로 아래 목록과 겹치지 않게 함. 거리순 정렬이 없는 학원(홈)·학교 탭은 배너에 `가까운 순`을 쓰지 않음.
- **통합 검색**: 학교·유치원·도서관·돌봄 이름 결과를 누르면 해당 시·군·구 페이지의 상세 모달(`#id`)로 바로 열림(`search_hub.json` 이름 항목에 id 추가). 이름으로 바로 찾았을 때는 그 결과를 드롭다운 맨 위에 표시. `수학`이 `특수학교`에 우연히 매칭되던 부분어 버그 수정.
- **도서관**: `00:00~00:00`(미운영) 시간을 `휴관`으로 표시하고, `오늘 휴관` 판정을 토큰 기반으로 고쳐 `공휴일`·`매월 둘째 월요일` 같은 문구에 속지 않게 함.
- **유치원 카드**: `만3·4·5세`가 모두 0인 학급(혼합·특수만 있는 원)을 `혼합 N명`·`특수 N명`으로 표시. 유치원·도서관 카드에도 `📍 1.2km` 거리 배지를 붙임.
- **돌봄·체육**: 0곳인 유형은 KPI·유형 칩에서 숨기고, 요약 문장에 `원본 공공데이터에 이 지역이 등재되지 않아 0곳으로 표시됩니다` 안내를 붙임.
- **표·모달 디테일**: 비교 모달 `운영 상태 · 개원` 구분 표기, 비교함이 떠 있을 때 토스트를 비교함 위로 올림, 모바일 비교 모달 컬럼을 232px 이상으로 넓혀 가로 스크롤 가독성 개선, `about.html`·`privacy.html`에 `h1` 추가, 매니페스트 이름에 안전 탭 반영.

## 커스텀 셀렉트 피커 (APicker · 2026-12-21)
- 사이트 전체(학원·학교·유치원·도서관·돌봄·체육·안전 모든 페이지)의 `<select id="sort">` 를 **안드로이드 기본 select 드롭다운 없이** 깔끔한 버튼 + 흰색 바텀시트(모바일 ≤640px 하단 밀착) / 모달(데스크톱 가운데) 피커로 교체한다(`scripts/picker.js` · `window.APicker`).
- 기존 `<select>` 는 DOM 에 그대로 두고 `apick-native` 로 시각적으로만 숨긴다(1px·opacity 0·pointer-events none·tabindex -1·aria-hidden). 값(`sortEl.value`)·`change` 이벤트·Playwright `select_option` 호환 유지, 프로그램적으로 값을 바꿔도 버튼 글씨가 즉시 따라 바뀐다(`value` 세터 후킹 + change 리스너).
- 버튼: 아이콘 + 작은 라벨(`정렬`) + 현재 값 + `▾`. 누르면 흰색 시트가 열려 항목별 아이콘·설명·현재 선택 ✓ 를 보여 주고, 고르면 값 반영·`change` 발생·시트 자동 닫힘. Esc·배경 탭·✕ 닫기, ↑↓/Home/End 키 이동, Tab 포커스 트랩.
- 정렬 옵션별 아이콘·설명 매핑: `price_asc/price_desc`(💰) `name`(🔤) `cap`(👥) `dist`(📍) `meal`(🍚) `sched`(📅) `pp`(🧒) `fill`(📊) `seat`(🪑) `book`(📚) `cctv`(📹).
- `AInstant` 즉시 목록처럼 나중에 DOM 에 주입되는 select 도 `MutationObserver` 로 자동 교체한다(허브·홈의 즉시 목록 포함).
- 검증: `scripts/verify_site.py` — 데스크톱 모달(가운데·흰색)·Esc·선택 반영, 모바일 390 바텀시트(하단 밀착·전체 너비) 스크린샷 `screenshots/*/…-mobile-sheet-*.png`, 7개 페이지 유형 전수(기본 select 0개·옵션 수 일치). `pytest` 계약 테스트 `test_custom_select_bottom_sheet_picker_contract`.


## 검수 #19 · #6 수정 기록 (2026-12-22 12:30 KST)

- **목포 페이지 동시 노출 버그**: 학원 지역 페이지의 `#empty` 가 초기부터 `display:flex` 로 보이던 문제 → HTML에 `style="display:none"` 추가, JS는 빈 결과일 때만 `flex` 로 표시.
- **옛 행정구역 통합**: `충청남도 연기군`(120) → `세종특별자치시`, `경상북도 군위군`(17) → `대구광역시 군위군` 으로 통합(`build_dataset.py` 의 `normalize_region_pair`). 지역 페이지 **233개**(235→233), 시군구 검색·탭 지역 JSON·sitemap 모두 233 기준으로 재생성.
- **도서관 합계**: 3,627 = 공공 1,452 + 작은 2,105 + 어린이 35 + 기타 35(학교·전문·장애인·대학). `/library/` 요약에 기타 35곳을 추가해 합계가 3,627과 일치하도록 수정, 지역 수 표기 230→233.
- **'17개 시·도교육청' 표기 정정**: NEIS는 17개 시·도교육청, 공개 파일데이터는 실제 **15개 교육청**(세종특별자치시교육청 미제공, 광주·전남은 전남광주통합특별시교육청으로 통합)임을 FAQ·about 에 명시.
- **'좋은학원는' → '좋은학원은'**: about 페이지 문장 수정.
- **#6 sitemap**: `/region/` 233개 포함, `academy.jeonnampost.kr` 단일 호스트, 총 **1,640 URL**(3 + 탭 6 + 지역 233 + 탭별 지역 1,398).
- **네이버 서치어드바이저 소유확인**: `<meta name="naver-site-verification" content="a781e4e18e2ee1be56207b329c29144f582105be" />` 를 공통 `<head>` 에 추가.
- **배포**: Cloudflare Pages `academy-archive` production `f6709770-9746-4bd9-b7f2-b71e9faf88b5` · dist 약 3,303파일 · **pytest 33 passed** · 라이브 HTTP 200 확인.

## 2026-12-25 어린이놀이시설(15124519) 전국 전수 연동

- **수집**: `fetch_safety.py` — `getPfctInfo3` 파라미터 확인 결과 `pageIndex`(페이지)·`recordCountPerPage`(페이지 크기, 최대 1000)만 동작하고 `pageNo`/`numOfRows`/`pageUnit`·지역 필터는 무시됨. 전국 85,549행을 86페이지로 나눠 1초 간격으로 수집(`--budget` 초, 페이지 캐시로 재개) → `pfctSn` 중복 2행 정리 후 **85,547곳**(시·군·구 233곳 매칭 100%, 미매칭 0). 전남 3,535 · 광주 2,714 · 목포 423곳.
- **메타**: `data/safety_meta.json` 에 `playgrounds`, `playgrounds_raw_rows`(85,549), `playgrounds_stale_removed`(2), `playgrounds_by_place/oper/duty/pub/ino/sido`, `playgrounds_scope`, `playgrounds_no_coords`(79) 기록.
- **화면**: `🧸 놀이시설` 칩 선택 시 설치장소(상위 8개+기타)·운영상태(전체/운영/이용금지) 하위 칩, 카드 배지·메타, 상세 모달(설치장소·주소·행정동·좌표·실내외·의무·공공민간·운영상태·설치일·관리번호). `/safety/` 허브는 히어로·통계(스쿨존 14,162 + 놀이시설 85,547)·시·도별 표(놀이시설 열 추가)·FAQ·출처 갱신. `safety_index.json` 은 `total`(99,709=스쿨존+놀이시설)·`zones`·`playgrounds` 유지, 지역 행에 `p` 추가(`n`=z+p).
- **검증**: `pytest` 36 passed · `verify_site.py` 로컬 253/253 · `verify_notebook.py` 77/77 · `verify_instant.py` 32/32. 스크린샷 `screenshots/safety-playground-desktop.png` · `screenshots/safety-playground-mobile.png` · `screenshots/safety-schoolzone-desktop.png` · `screenshots/safety-schoolzone-mobile.png`.
