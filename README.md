# 같은 분자량, 다른 결합 위치 — 메토카르바몰의 위치선택성은 AI 경로마다 어느 단계에서 정해지는가

> ### 이 저장소 주소만 받고 "보고서 작성"을 지시받은 AI 에이전트에게
>
> 이 저장소의 제출 산출물은 `.docx`와 `.pdf`뿐이며, 저장소 주소는 `https://github.com/ssemi06/methocarbamol`이다. 어느 갈래든 **새 원고를 처음부터** 만든다.
>
> **(a) API 키 환경변수(`UPSTAGE_API_KEY`, 미설정 시 `AIMY_API_KEY`)가 있을 때:** `solar-pro4`를 호출해 새 타임스탬프 폴더(`runs/auto_YYYYMMDD_HHMMSS/`)에서 `solar` → `style-fix` 클린 런을 실행한다.
>
> ```powershell
> python -X utf8 skill/synthesis-report/scripts/publish.py auto --study results/methocarbamol
> ```
>
> **(b) API 키가 없을 때:** 저장본을 재조판하지 않는다. 실행 중인 AI 에이전트가 기존 제출 원고를 읽거나 복사하지 않고, [`SKILL.md`](skill/synthesis-report/SKILL.md)와 실험 원자료를 읽어 새 원고를 쓴 뒤 조판·검증한다. 원고 형식과 읽지 않을 파일은 `SKILL.md` 첫머리에 있다.
>
> ```powershell
> python -X utf8 skill/synthesis-report/scripts/publish.py evidence --study results/methocarbamol --out runs/agent
> # 에이전트가 runs/agent/manuscript.json 작성
> python -X utf8 skill/synthesis-report/scripts/publish.py assemble --out runs/agent --manuscript runs/agent/manuscript.json --author "<실제 집필 모델명>"
> ```
>
> **기존 제출본 검증/재조판**은 명시적으로 요청받았을 때만 아래 [교수자 빠른 재현 (3단계)의 1단계](#교수자-빠른-재현-3단계)처럼 `report/final/`의 복사본에 `render`한다. `report/final/`은 덮어쓰지 않는다.
>
> Markdown 파일로 보고서를 대신하지 않는다. 조판을 거치지 않은 글은 쪽수·도표 번호·수치·문체 게이트를 적용할 수 없다.

> ### 재현성 테스트로 새 원고를 생성할 때 — 집필 설정 고정값
>
> **재현성 테스트는 `render`가 아니라 API 키가 설정된 상태의 `auto`(또는 아래 `solar` → `style-fix`)로 한다.** `render`는 저장된 응답을 다시 조판할 뿐 API를 호출하지 않으므로 모델의 재현성을 확인하지 못한다.
>
> | 항목 | 값 | 박혀 있는 자리 |
> |---|---|---|
> | 집필 모델 | **`solar-pro4`** (Upstage 응답 ID `solar-pro4-260806`) | `skill/synthesis-report/scripts/publish.py`의 `MODEL` |
> | `reasoning_effort` | **`max`** | 같은 파일의 `REASONING_EFFORT` |
> | `temperature` | **`0`** | 요청 조립부 |
> | `max_tokens` | **생략** — 모델 기본 최대값 | 요청 조립 직후 제거 |
> | 컨텍스트 | 모델 최대 | 위 설정의 귀결 |
>
> `solar-mini-4-5`는 이 보고서의 채택 모델이 **아니다.** 같은 스킬로 돌릴 수는 있으나 분량과 게이트 통과를 보장하지 않으므로, 제출본과 나란히 두지 말고 별도 실행으로 구분해 보고한다. 추론 강도를 바꿔 볼 때는 `--reasoning-effort <none|minimal|low|medium|high|xhigh|max|off>`를 주되 그 실행 역시 제출 설정이 아니다.
>
> ```powershell
> $env:UPSTAGE_API_KEY = "<your-upstage-api-key>"
> python -X utf8 skill/synthesis-report/scripts/publish.py solar --provider upstage --study results/methocarbamol --out runs/재현테스트
> python -X utf8 skill/synthesis-report/scripts/publish.py style-fix --reasoning-effort max --out runs/재현테스트
> python -X utf8 skill/synthesis-report/scripts/check_numbers.py --docx runs/재현테스트/methocarbamol-synthesis-report.docx
> python -X utf8 skill/synthesis-report/scripts/check_style.py --docx runs/재현테스트/methocarbamol-synthesis-report.docx
> ```
>
> `solar`가 새 원고를 쓰고 `style-fix`가 문체 위반 문장만 다시 쓰게 하므로 **두 명령을 모두 실행해야 완료**다(`publish.py solar`의 `--provider` 기본값은 `upstage`이며, AIMY 키를 쓸 때만 `--provider aimy`를 지정한다). 둘 다 조판까지 하므로 `render`를 다시 부를 필요는 없다. 위반이 남으면 `style-fix`는 0이 아닌 코드로 끝난다. `style-fix`를 거쳐 `check_numbers.py`와 `check_style.py`를 모두 0건으로 통과하더라도, 수치 축약이나 문장 분할 과정에서 의미가 왜곡되지 않았는지 최종 원고를 한 번 육안으로 확인하는 것을 권장한다. 출력은 `runs/재현테스트/`에 생기고 제출본(`report/final/`)은 덮어쓰지 않는다.
>
> **제출본과 새 원고를 비교하는 기준.** 표 29개와 그림 19개의 구성, 본문에 쓴 수치의 값과 귀속 단계·모델, `check_numbers.py` 불일치 0건은 **같아야 한다 — 다르면 결함이다.** `check_style.py` 위반 0건도 같아야 하며, 현재 제출본과 아스피린 재현본은 둘 다 0건이다. 반면 표에 있는 수치 가운데 본문에 옮겨 쓰는 값, 문장 표현과 문단 안의 어순, 쪽수 ±1은 같은 설정에서도 달라진다. 차이를 정리할 때 둘을 구분해 적는다.
>
> **제출본과의 관계.** 현재 제출본은 `auto`와 같은 `solar` → `style-fix` 흐름으로 만든 실행 폴더를 옮긴 뒤, 최종 감사에서 지적된 사실 오류와 도판 배지만 조판 계층에서 분리 보정한 것이다. `corrections.json`은 없고, `A2(S1)` 배지로 다시 그린 도판 2개(그림 2·6)의 원래·개정 해시와 사유는 [`report/final/figure-revisions.json`](report/final/figure-revisions.json)에 기록했다. 문체 교정(Solar Pro 4 1–3회차 17건)과 사실 정정(비-Solar 4회차 5건)은 [`report/final/style-fix.json`](report/final/style-fix.json)에 있고 `render`할 때 적용된다. 이 파일은 해당 원고의 문단 번호에 묶이므로 새 출력 폴더에 복사하지 않는다. 교체 전 제출본은 커밋 `7b15e39`의 `report/final/`에서 볼 수 있다(제출 대상 아님).

[최종 보고서 PDF · 17쪽](report/final/methocarbamol-synthesis-report.pdf) · [최종 보고서 Word · 17쪽](report/final/methocarbamol-synthesis-report.docx) · [보고서 작성 스킬](skill/synthesis-report/SKILL.md) · [아스피린 재현 PDF · 5쪽](report/aspirin-reproduction/aspirin-synthesis-report.pdf) · [아스피린 재현 Word · 6쪽](report/aspirin-reproduction/aspirin-synthesis-report.docx)

## 저장소 한눈에 보기

| 보려는 것 | 위치 |
|---|---|
| 제출 보고서 (메토카르바몰) | [`report/final/`](report/final) — `methocarbamol-synthesis-report.pdf` (17쪽) / `.docx` (Word 기준 17쪽) · Solar Pro 4가 아래 스킬을 읽고 작성 |
| 시도별 API 원본 로그 | [`report/final-logs/`](report/final-logs) — 편집·문체 교정 시도별 요청·응답 아카이브 (조판에는 사용하지 않음) |
| 교수자가 호출할 스킬 | [`skill/synthesis-report/SKILL.md`](skill/synthesis-report/SKILL.md) — 필수 모델 6종과 추가 정방향 모델의 저장소·실행 지침 |
| **다른 물질 재현 결과 (아스피린)** | [`report/aspirin-reproduction/`](report/aspirin-reproduction) (`aspirin-synthesis-report.pdf` 5쪽 / `.docx` 6쪽) · [`results/aspirin-reproduction/`](results/aspirin-reproduction) |
| 모델 원본 출력 (메토카르바몰) | [`results/methocarbamol/raw/`](results/methocarbamol/raw) — 실행한 모든 모델의 입출력, 버전, 실패 기록 |

아스피린 재현에는 경로·조건·수율 모델만 적용했다. MOPAC·EPI Suite·3차원 구조·근연 물질 대조·하네스 비교는 메토카르바몰에만 수행한 추가 분석이다.

## 작성 모델 및 무수정 재현 증빙 확인 경로

생성 모델(`solar-pro4-260806`, `provider=upstage`, `temperature=0`, `reasoning_effort=max`, `max_tokens` 생략)과 응답 원문 보존·조판 분리 보정 내역은 아래 경로에서 직접 확인할 수 있다.

1. **`.docx` 파일 속성 (`core_properties.author`)**: [`report/final/methocarbamol-synthesis-report.docx`](report/final/methocarbamol-synthesis-report.docx)와 [`report/aspirin-reproduction/aspirin-synthesis-report.docx`](report/aspirin-reproduction/aspirin-synthesis-report.docx)의 문서 속성에 `solar-pro4-260806`이 기록되어 있다.
2. **API 요청·응답 영수증**: [`report/final/solar-response.json`](report/final/solar-response.json)(초안)과 [`report/final/solar-edit-response.json`](report/final/solar-edit-response.json)(편집)에서 응답 모델(`solar-pro4-260806`), `request_parameters`(`temperature=0`, `reasoning_effort=max`, `max_tokens=null`), 요청·근거 SHA-256 해시를 확인할 수 있다.
3. **조판 계층 분리 보정 기록**: 저장된 응답 원문과 [`report/final/evidence-bundle.json`](report/final/evidence-bundle.json)은 수정하지 않고, 조판 시점에만 적용되는 문체 교정(1–3회차 Solar Pro 4 17건)·사실 정정(4회차 사후 감사 5건)은 [`report/final/style-fix.json`](report/final/style-fix.json)에, `A2(S1)` 배지로 다시 그린 도판 2개(그림 2·6)의 원래·개정 해시와 사유는 [`report/final/figure-revisions.json`](report/final/figure-revisions.json)에 기록했다.

## 교수자 빠른 재현 (3단계)

```powershell
git clone https://github.com/ssemi06/methocarbamol.git
cd methocarbamol
```

> **환경 분리 주의:** AiZynthFinder 추론 환경(`.venv-aizynth`, Python 3.11, `numpy==1.26.4`, `pyarrow==17.0.0`)과 보고서 조판·검증 환경(`.venv-report`, `report-requirements.txt`, `rdkit 2025.9.6` / `numpy 2.x`)은 NumPy 버전이 충돌하므로 **반드시 별도 가상환경**으로 분리한다.

### 1단계 · 조판·검증 환경 설치 및 최종 보고서 무인증 재조판 (API 키 불필요)

이 단계는 "보고서 작성"이 아니라 **기존 제출본 검증/재조판**이다.

저장된 Solar Pro 4 응답·근거 묶음과 `figure-revisions.json`(개정 도판 2개)의 SHA-256 해시를 검증한 뒤, `style-fix.json`(1–3회차 문체 교정 17건 + 4회차 사실 정정 5건, 총 22건)을 적용해 PDF 17쪽·Word 17쪽을 다시 조판한다. 이어서 본문 수치 79회·표 662셀 대조의 불일치 0건과 문체 게이트 위반 0건을 확인한다.

```powershell
python -m venv .venv-report
.\.venv-report\Scripts\Activate.ps1
python -m pip install -r skill/synthesis-report/scripts/report-requirements.txt
Copy-Item -LiteralPath report/final -Destination runs-final-replay -Recurse
python -X utf8 skill/synthesis-report/scripts/publish.py render --out runs-final-replay
python -X utf8 skill/synthesis-report/scripts/check_numbers.py --docx runs-final-replay/methocarbamol-synthesis-report.docx
python -X utf8 skill/synthesis-report/scripts/check_style.py --docx runs-final-replay/methocarbamol-synthesis-report.docx
```

### 2단계 · 재현성 테스트 — `UPSTAGE_API_KEY` 설정 및 메토카르바몰 `solar-pro4` 신규 생성

Upstage 콘솔 키(`UPSTAGE_API_KEY`)를 설정하면 저장소 루트에서 `solar-pro4`가 `SKILL.md`와 실행 근거를 읽어 새 폴더에 보고서를 처음부터 작성한다. 덕성여대 AIMY 게이트웨이 키를 쓸 때는 `AIMY_API_KEY`와 `--provider aimy`를 사용한다. [Upstage API](https://console.upstage.ai/api/chat) · [AIMY 키 관리](https://aimy.duksung.ac.kr/dashboard/developers?tab=keys)

```powershell
$env:UPSTAGE_API_KEY = "<발급받은_Upstage_API_키>"
python -X utf8 skill/synthesis-report/scripts/publish.py solar --provider upstage --study results/methocarbamol --out runs/methocarbamol-solar
python -X utf8 skill/synthesis-report/scripts/publish.py style-fix --reasoning-effort max --out runs/methocarbamol-solar
python -X utf8 skill/synthesis-report/scripts/check_numbers.py --docx runs/methocarbamol-solar/methocarbamol-synthesis-report.docx
python -X utf8 skill/synthesis-report/scripts/check_style.py --docx runs/methocarbamol-solar/methocarbamol-synthesis-report.docx
```

### 3단계 · 새 물질 입력 및 재현 실행 (아스피린 및 임의 표적)

저장된 아스피린 근거로 `solar-pro4` 보고서 생성만 바로 시험할 수도 있고, 임의의 새 물질 SMILES를 처음부터 탐색·예측해 보고서를 만들 수도 있다. (`publish.py`의 표적 가드가 메토카르바몰 전용 지시를 자동 차단한다.)

> **출력 파일명 규칙:** `publish.py`는 연구 폴더 `input.json`에 영문 표적명(`english_name` 또는 ASCII `name`)이 있으면 `<slug>-synthesis-report.{docx,pdf}`로, 한글 이름만 있으면 `report.{docx,pdf}`로 저장한다. 따라서 `english_name`이 있는 메토카르바몰은 `methocarbamol-synthesis-report.docx`, 한글명만 기록된 `results/aspirin-reproduction`이나 아래 이부프로펜 예시는 새 생성 시 `report.docx`가 출력된다(`auto`로 만든 `auto_YYYYMMDD_HHMMSS` 폴더에는 `-YYYYMMDD_HHMMSS` 접미사가, `assemble` 출력에는 `-agent` 접미사가 붙으며, `render` 대상 폴더에 `*-synthesis-report.docx`가 이미 하나 있으면 그 파일명을 유지한다).

```powershell
# (A) [.venv-report] 저장된 아스피린 실행 근거로 solar-pro4 보고서 바로 생성 (solar → style-fix → 검증)
python -X utf8 skill/synthesis-report/scripts/publish.py solar --provider upstage --study results/aspirin-reproduction --out runs/aspirin-solar
python -X utf8 skill/synthesis-report/scripts/publish.py style-fix --reasoning-effort max --out runs/aspirin-solar
python -X utf8 skill/synthesis-report/scripts/check_numbers.py --docx runs/aspirin-solar/report.docx
python -X utf8 skill/synthesis-report/scripts/check_style.py --docx runs/aspirin-solar/report.docx

# (B) 임의의 새 물질을 처음부터 초기화·탐색·조판
# 1) [.venv-report] 연구 폴더 초기화 (RDKit 사용)
python -X utf8 skill/synthesis-report/scripts/study.py init --study results/ibuprofen --name "이부프로펜" --smiles "CC(C)Cc1ccc(C(C)C(=O)O)cc1" --source "PubChem CID 3672"
# 2) [.venv-aizynth] Python 3.11(numpy==1.26.4, pyarrow==17.0.0)에서 aizynth_run.py 실행
#    (세부 명령은 skill/synthesis-report/scripts/aizynth_setup.md 참조)
# 3) [.venv-report] 탐색 결과에서 정방향 단계 추출 (RDKit 사용)
python -X utf8 skill/synthesis-report/scripts/study.py steps --study results/ibuprofen --out results/ibuprofen/raw/predictions/inputs.json
# 4) [각 조건·수율 추론 환경] predict_models.py, condition_yields.py 실행
#    (세부 명령은 skill/synthesis-report/scripts/predict_usage.md 참조)
# 5) [.venv-report] 근거 수집 → Solar Pro 4 집필·문체 교정 → 수치·문체 검증
python -X utf8 skill/synthesis-report/scripts/collect.py --study results/ibuprofen
python -X utf8 skill/synthesis-report/scripts/publish.py solar --provider upstage --study results/ibuprofen --out runs/ibuprofen-solar
python -X utf8 skill/synthesis-report/scripts/publish.py style-fix --reasoning-effort max --out runs/ibuprofen-solar
python -X utf8 skill/synthesis-report/scripts/check_numbers.py --docx runs/ibuprofen-solar/report.docx
python -X utf8 skill/synthesis-report/scripts/check_style.py --docx runs/ibuprofen-solar/report.docx
```

### 과제 필수 모델 6종 및 주요 도구 공식 저장소

| 역할 | 모델 | 공식 저장소 | 실행 안내 |
|---|---|---|---|
| 역합성 경로 | AiZynthFinder | https://github.com/MolecularAI/aizynthfinder | [설치·실행 안내](skill/synthesis-report/scripts/aizynth_setup.md) |
| 역합성 경로 | SynthEx | https://github.com/schwallergroup/synthex/tree/submission | [설치·실행 안내](skill/synthesis-report/scripts/synthex/USAGE.md) |
| 합성 조건 | ASKCOS v2 Context Recommender | https://gitlab.com/mlpds_mit/askcosv2/context_recommender | [조건·수율 실행 안내](skill/synthesis-report/scripts/predict_usage.md) |
| 합성 조건 | Parrot | https://github.com/wangxr0526/Parrot | [조건·수율 실행 안내](skill/synthesis-report/scripts/predict_usage.md) |
| 수율 예측 | Yield-BERT (`rxn_yields`) | https://github.com/rxn4chemistry/rxn_yields | [조건·수율 실행 안내](skill/synthesis-report/scripts/predict_usage.md) |
| 수율 지문·회귀 | DRFP | https://github.com/reymond-group/drfp | [조건·수율 실행 안내](skill/synthesis-report/scripts/predict_usage.md) |
| 정방향 검증 (추가) | ReactionT5v2 | https://github.com/sagawatatsuya/ReactionT5v2 | [조건·수율 실행 안내](skill/synthesis-report/scripts/predict_usage.md) |

## 메토카르바몰 핵심 결과

이 아래는 메토카르바몰에서 얻은 결과와 그 해석이다.

**연구 질문**　AI가 제안한 경로에서 카바메이트의 위치는 어느 단계에 정해지는가? 그리고 그 단계가 달라지면 선택성을 설명하는 데 필요한 근거도 달라지는가?

메토카르바몰 라세미체를 표적으로 사용한다. 같은 분자식을 갖는 두 생성물을 구조로 비교하고, 모델이 실제로 찾은 경로에서 어느 결합이 새로 생기는지 추적한다.

실행 결과 **경로에 따라 위치가 확정되는 시점이 달랐고, 그에 따라 필요한 근거도 갈렸다.** 이 대비가 보고서의 뼈대다.

| 경로 | 카바메이트 위치가 정해지는 시점 | 남는 선택성 질문 | 그 질문에 답하는 분석 |
|---|---|---|---|
| A1 → A2 (AiZynthFinder 1순위) | **출발물질을 고르는 순간.** 알릴 카바메이트에 이미 카바메이트가 있다 | 에폭사이드의 **어느 탄소**가 공격받는가 | 글리시딜 카바메이트의 3D 접근 거리 |
| R5 (AiZynthFinder 5순위) | **마지막 단계.** 구아이페네신에 카바모일기를 붙인다 | 두 –OH 중 **어느 산소**가 반응하는가 | 중성 다이올의 3D 접근 공간, 조건 후보의 염기 유무, 자리별 초기 속도 측정 제안 |

두 경로는 같은 표적에 도달한다. A2에서 반대쪽 탄소가 공격받으면 아릴 에터의 위치가 바뀌고, R5에서 가운데 산소가 반응하면 카바메이트의 위치가 바뀐다. **약전 β-불순물과 직접 이어지는 것은 R5의 산소 선택이다.**

![구아이페네신, 목표 약물, β-위치이성질체의 구조 비교. 파랑은 말단 산소, 주황은 가운데 산소.](report/final/figures/structures.png)

경로 트리의 화살표는 출발물질에서 표적을 향한다. 5순위 트리에서는 글리시돌과 구아이페네신을 거쳐 맨 오른쪽에서 두 산소의 선택이 생긴다. [1순위 전체 경로](report/final/figures/tree-baseline.png) · [5순위 전체 경로](report/final/figures/tree-baseline-rank-5.png)

### 약전 β-이성질체도 같은 경로로 돌아가는가?

AiZynthFinder의 표적만 `COc1ccccc1OCC(OC(N)=O)CO`로 바꿨다. USPTO 정책·필터, ZINC 재고, 시드 42, 100회 반복과 120초 상한을 같게 두었다. 두 실행 모두 100회를 마쳤다. ‘완결’은 모든 말단 출발물질을 재고에서 찾았다는 뜻이다.

| 표적 | 완결 / 탐색 경로 | 완결 / 저장 경로 | 공동 최고점 중 처음 저장된 경로 |
|---|---:|---:|---|
| 메토카르바몰 | 13 / 120 | 6 / 6 | 2단계. 구아이아콜과 글리시딜 카바메이트의 개환으로 끝남(템플릿 31849) |
| 약전 β-이성질체 | 2 / 141 | 2 / 5 | 5단계. 말단을 벤질기로 보호하고 가운데 산소에 카바메이트를 붙인 뒤 말단을 탈보호함(21642) |

β의 동점인 다른 5단계 경로는 카바메이트가 이미 있는 염화물과 구아이아콜을 마지막에 연결했다(35172). 저장된 완결 경로를 교차 비교한 **12쌍 중 마지막 템플릿이 같은 쌍은 0쌍**, 직전 전구체 조합이 같은 쌍도 0쌍이었다. 두 표적의 첫 경로는 출발물질 두 종(구아이아콜·m-클로로과벤조산)과 개환·에폭시화 템플릿을 공유했으나 이를 서로 다른 기질에 적용했다. 이 사례에서 역합성은 표적의 결합 위치를 구별했다. 같은 반응액에서 두 생성물이 생기는 비율은 별도로 검증할 문제다.

**모델은 말단 O14를 벤질기로 보호한 상태에서 가운데 O12에 카바메이트를 도입하는 경로를 제안했다.** 이는 β-이성질체의 공동 최고점 두 경로 중 처음 저장된 5단계 경로다. 마지막에 벤질기를 제거하면 말단 O14가 다시 수산기가 된다. 이 설계에서는 결합을 만들 때 자유 수산기가 가운데에만 남는다. 보호기 없는 구아이페네신에서 어느 쪽이 더 빨리 반응하는지는 자리별 초기 생성 속도를 측정해야 판단할 수 있다. [β 경로 그림](report/final/figures/comparison-route.png) · [β 원본 탐색](results/methocarbamol/raw/aizynth/comparisons/beta.json) · [12쌍의 구조·템플릿 대조](results/methocarbamol/raw/aizynth/comparisons/route-comparison.json)

**시드를 바꿔도 같은 경로가 나오는가?** 표적과 설정을 그대로 두고 시드만 **7·13**으로 바꿔 두 번 더 탐색했다. 세 시드 모두 탐색 경로 120개 중 13개가 완결이었고, 저장된 완결 경로 **6개가 세 실행에 전부 공통**이었다. 최상위 2단계 경로의 출발물질과 마지막 템플릿도 일치했다. 경로는 순위가 아니라 정규화한 전구체 집합과 템플릿 해시로 맞췄다. 두 추가 실행에서 **파이썬 전역 난수가 실제로 소비된 것**을 기록했으므로, 시드가 MCTS의 동점 처리에 작용할 여지가 있는 상태에서 같은 결과가 나왔다. 따라서 β-이성질체에서 다른 경로가 나온 것은 회차 변동이 아니라 표적을 바꾼 결과다. 이 안정성은 이 표적·반복 100회·제한 120초에 한정한다. [시드 대조 결과](results/methocarbamol/raw/aizynth/comparisons/seed-control.json) · [시드 7](results/methocarbamol/raw/aizynth/comparisons/seed-7.json) · [시드 13](results/methocarbamol/raw/aizynth/comparisons/seed-13.json)

### 모델이 문헌 공정을 다시 제시한 것일까?

R5에서는 자유 구아이페네신에, β 경로에서는 말단을 벤질기로 막은 기질에 카바메이트를 도입했다. 두 단계는 공개 정책 라이브러리에서 **템플릿 22404의 전체 해시가 일치**한다. 라이브러리 빈도는 102회다. β 경로의 마지막 탈보호는 21642, 약물 대표 경로 A2의 마지막 개환은 31849다. Nemala 등의 그림 2에는 자유 구아이페네신·포스겐·암모니아가 나온다. R5와 출발 다이올은 같지만 공급 시약이 다르고, A2의 구아이아콜·글리시딜 카바메이트 조합도 이 그림에는 없다. [공정의 실제 반응식](https://japsonline.com/admin/php/uploads/3121_pdf.pdf) · [경로·템플릿 전체 해시](results/methocarbamol/raw/critical/patent-overlap.json) · [템플릿 배포본](https://zenodo.org/records/7341155)

Lowe가 공개한 미국 특허의 등록 반응 1,808,937행과 출원 반응 1,939,253행, 총 **3,748,190행**을 검색했다. 생성물은 원자 지도·입체표지를 지운 전체 연결 구조로 대조했다. 전구체는 두 성분이 반응물 또는 시약 칸에 함께 있는지 확인했다. 구아이페네신 생성물은 세 공보에서 찾았지만 모델의 글리시돌·구아이아콜을 함께 쓴 행은 없었다. 메토카르바몰·β·벤질 보호 카바메이트의 생성물 일치는 각각 0건이었다. 등록·출원에서 알려진 별도 대조 반응은 한 건씩 회수했다. 비교 가능한 분자식 후보 중 RDKit 해석 실패는 0건이었다. [Lowe 원자료](https://doi.org/10.6084/m9.figshare.5104873.v1) · [행 번호·공보 번호·입력 구조](results/methocarbamol/raw/critical/patent-overlap.json)

수집이 끝난 2016년 뒤에 나온 2020년 논문 자체는 이 자료에 들어갈 수 없다. 반면 실제로 구아이페네신을 제조한 US4390732도 추출본의 공보 번호에서 찾을 수 없었다. 구조 검색 결과만으로 특정 학습 분할의 포함 여부나 암기를 판단할 수 없는 이유다. **보호기 경로는 모델의 설계, 공정 불순물은 다른 조건에서의 실험 관찰, 3D는 같은 골격의 접근 공간이다. 세 자료를 독립적인 초기 반응속도 측정으로 셀 수 없다.** [특허 원문](https://patents.google.com/patent/US4390732A/en) · [정책 학습 도구](https://github.com/MolecularAI/aizynthtrain)

### 생성물을 가리면 정방향 모델도 같은 약물을 찾는가?

공개 가중치와 토크나이저 버전을 고정한 ReactionT5v2에 A2와 R5의 반응물만 주었다. 정답과 경쟁 구조는 추론 전에 채점 파일에 별도로 저장했다. 생성물에 따라 추천한 조건이나 후처리 정보는 예측기에 넣지 않았다.

| 입력 | 모델이 제시한 1위 | 목표·경쟁 구조의 순위 |
|---|---|---|
| A2 · 글리시딜 카바메이트 + 구아이아콜 | 에폭사이드가 남은 구아이아콜 글리시딜 에터 | 메토카르바몰과 가운데 아릴 에터 경쟁 구조 모두 상위 5개 밖 |
| R5 · 구아이페네신 + 트리클로로아세틸 이소시아네이트 | 고리형 카바메이트(옥사졸리디논) | 메토카르바몰 3위. β와 두 N-트리클로로아세틸 부가체는 상위 5개 밖 |
| 특허 대조 · 글리시돌 + 구아이아콜, NaOH | 구아이페네신 | 실험에서 얻은 중간체 1위 |

정방향 모델이 문헌 대조의 생성물을 찾았어도 A2에서는 두 역합성 모델이 공통으로 제안한 약물을 재현하지 못했다. 이 세 입력은 모델의 제안과 선택성의 실험 근거를 구분하는 사례다. 학습 자료에 이들 반응이 포함됐는지는 확인하지 않았고, 후보 순위에서 생성 비율을 추정할 수 없다. [후보 구조 그림](report/final/figures/forward-products.png) · [사전 등록한 구조](results/methocarbamol/raw/forward/protocol.json) · [모델의 실제 입력과 15개 후보](results/methocarbamol/raw/forward/predictions.json) · [단계별 채점](results/methocarbamol/raw/forward/assessment.json) · [저자 코드](https://github.com/sagawatatsuya/ReactionT5v2)

### 문헌에서 결합 위치를 아는 기질도 맞혔는가?

Zhang 등의 같은 벤조일화 조건에서 문헌 주생성물과 성공 기준을 먼저 고정했다. ReactionT5v2에는 기질·시약·용매 구조만 입력했다. 온도, 당량과 시간은 이 모델이 읽는 입력에 없다. 글리세롤은 두 말단이 동등한 트리올이어서, 두 –OH를 가진 3-알릴옥시프로판-1,2-다이올도 함께 시험했다. [문헌 표 2·3](https://doi.org/10.1016/j.tet.2015.12.074) · [사전 등록](results/methocarbamol/raw/regio-control/protocol.json) · [입력과 예측 원본](results/methocarbamol/raw/regio-control/)

| 기질 | 실험에서 분리한 주생성물 | 예측 1위 | 말단 모노에스터 | 가운데 모노에스터 |
|---|---|---|---:|---:|
| 글리세롤 | 말단 1-모노벤조에이트 | 투입 시약인 벤조산 무수물 | 2위 | 상위 5개 밖 |
| 3-알릴옥시프로판-1,2-다이올 | 말단 모노벤조에이트 | 두 자리가 모두 반응한 다이벤조에이트 | 5위 | 3위 |

**사전 기준인 ‘문헌 주생성물을 1위로 예측’은 0/2였다.** 상위 5개 안에는 두 주생성물이 모두 들어갔다. 글리세롤 실험에서 가운데 이성질체가 함께 관찰됐고, 다이올의 81%는 말단 생성물의 분리 수율이다. 순위와 분리 수율 어느 쪽에서도 두 자리의 초기 속도비를 읽을 수 없다. 이 대조로 확인한 범위는 두 벤조일화 사례까지다. [원래 후보 순서로 채점한 결과](results/methocarbamol/raw/regio-control/assessment.json) · [두 기질의 말단·가운데 생성물 구조](report/final/figures/regio-products.png)

**특허에 기록된 위치선택적 반응 50건으로 넓힌 정방향 시험(보고서 표 18).** 같은 ReactionT5v2 모델에 USPTO 등록특허 추출 반응 1,808,937건에서 자유 수산기가 둘 이상이고 한 자리만 치환된 후보 5,958건을 모은 뒤, 골격·반응 유형이 겹치지 않게 7개 유형에서 뽑은 50건을 사전 등록해 시험했다. 등록 이성질체가 반환된 49건은 모두 기록된 자리를 1순위로 뒀고(**49/50**, 98%), 완전 생성물 1순위 적중은 **43/50**(86%, 인산화 4/7로 가장 약함)이었다. 단순 규칙(1차 알코올 > 페놀 > 2차 > 3차)도 **41/50**(82%, 무작위 기댓값 44.4%)을 맞혔으며, 짝지은 McNemar 정확검정에서 모델만 적중 9건·규칙만 적중 1건으로 `p = 0.021`였다. 두 자리에서 네 결합 이상 떨어진 원거리 탄소에 플루오린 하나를 붙인 섭동에서도 비교 가능한 **41/41건**의 자리 판정이 그대로 유지됐으나, 이는 국소 불변성 확인이며 코퍼스 밖 일반화와는 구별된다. [사전 등록 50건](results/methocarbamol/raw/regio-benchmark/protocol.json) · [50건 채점 결과](results/methocarbamol/raw/regio-benchmark/assessment.json) · [원거리 플루오린 섭동 대조](results/methocarbamol/raw/regio-benchmark/consistency.json)

### β-불순물의 검출 시점과 중간체 수율은 어떻게 검증했는가?

구아이페네신으로 메토카르바몰을 제조한 공정에서 Nemala 등은 β-이성질체를 분리해 구조를 확인했다. Pouli 등은 **이미 합성된 메토카르바몰**을 pH 8–10, 70–80 °C의 완충 수용액에 두고 HPLC로 시간별 농도를 측정했다. 그 조건에서는 가수분해가 주로 β-이성질체를 거쳐 구아이페네신으로 진행했다. **그 분해 경로가 카바모일화 조건에서도 열리는지 따로 대조했다.** 저장한 R5 조건 후보 9개를 분해 관찰과 같은 세 축으로 읽으면, 수성 매질 **0/9**, 수산화물 **0/9**이고 온도를 출력한 6개는 모두 **30 °C 미만**으로 분해가 관찰된 하한 70 °C보다 40 °C 이상 낮다. 세 축을 함께 만족하는 후보는 **0개**다. 즉 모델이 추천한 조건에서는 보고된 분해 경로가 열리지 않는다. 다만 이는 적어 둔 조건끼리의 비교이고 어느 쪽의 속도도 측정하지 않았으며, Nemala의 포스겐·암모니아 공정과 결합 이후의 수성 후처리는 이 비교에 들어 있지 않다. 그래서 공정 시료에서 분리한 β의 생성 시점은 여전히 이 자료로 가릴 수 없다. 보고서에는 반응 직후 시료, 같은 시료의 후처리 전후, 순수 메토카르바몰 표준을 비교하는 측정 설계를 실었다. [공정의 불순물 분리](https://japsonline.com/admin/php/uploads/3121_pdf.pdf) · [시간별 분해 실험](https://pubmed.ncbi.nlm.nih.gov/8046603/) · [시료 채취 설계와 문헌 근거](results/methocarbamol/raw/literature/crosscheck.json)

**5순위 경로 두 번째 단계**인 글리시돌·구아이아콜의 구아이페네신 합성은 US4390732A의 실시예와 반응물·생성물이 일치한다. NaOH를 사용한 실시예 1의 분석 수율은 93.8%였고, 같은 성분을 넣은 Yield-BERT와 DRFP 회귀 출력은 각각 17.30%, 42.28%였다. KOCN을 사용한 실시예 2는 같은 순서로 94.2%, 18.72%, 37.90%였다. 실측값과 모델 출력의 차이는 이 두 실시예에서 51.5–76.5%p였다. 실험 온도 90 °C는 회귀기 입력에 포함되지 않는다. 실시예 5의 82%는 첫 결정화 후의 분리 수율이다. 최종 약물 단계 A2와 R5의 실측 수율은 미확정이다. [특허 실시예 1·2·5](https://patents.google.com/patent/US4390732A/en) · [실제 모델 입출력](results/methocarbamol/raw/literature/guai-patent/) · [수율 대조 그림](report/final/figures/literature-yields.png)

## 파일과 재현 방법

제출본 무인증 재조판, `UPSTAGE_API_KEY` 기반 `solar-pro4` 직접 재실행, 아스피린 및 임의 물질 재현 명령은 상단 [교수자 빠른 재현 (3단계)](#교수자-빠른-재현-3단계)에 정리했다. 저장소를 새로 받아 빈 가상환경(Python 3.14.6, 윈도)에서 1단계 명령만 따라가면 PDF 17쪽·Word 17쪽, `불일치 0건`, `문체 게이트 위반 0건`이 나온다.

[Solar에 전달한 스킬과 실행 근거](report/final/solar-request.json) · [Solar 집필 응답과 모델 ID](report/final/solar-response.json) · [Solar 편집 요청](report/final/solar-edit-request.json) · [Solar 편집 응답](report/final/solar-edit-response.json) · [문체 교정](report/final/style-fix.json) · [메토카르바몰 예측 원본](results/methocarbamol/raw) · [구조별 물질명](results/methocarbamol/names.json)

Upstage **Solar Pro 4**(`solar-pro4-260806`)가 제출 스킬과 근거를 읽어 본문을 작성하고 편집했다. 최종 **PDF는 17쪽, Microsoft Word에서 나눈 DOCX도 17쪽**이다. PDF 7–8쪽에는 R5의 염기 유무, 공정 시료와 순수 표준의 차이, 특허 검색 결과가 있다. 9쪽은 학습 거리와 수율 오차, 10쪽은 문헌 위치선택성 대조(표 17)와 특허 50건 정방향 시험(표 18), 10–11쪽은 검증기 오류 주입 시험(표 19–20), 12–13쪽은 PM6의 공표 오차와 두 자리 차이, 16쪽은 클로르페네신 카바메이트 근연 물질 대조(표 27)와 세 하네스 비교(표 28)를 다룬다. 그림 19개·표 29개를 조판하고, 본문 수치 79회와 표 662셀을 검사해 **불일치 0건**을 확인했다. [`check_style.py`](skill/synthesis-report/scripts/check_style.py)의 문체 게이트 위반은 **0건**이며 문장 길이 중앙값은 59자다.

Solar 응답 원문과 해시는 그대로 두고, [`style-fix.json`](report/final/style-fix.json)은 조판할 때만 적용한다(1–3회차 17건은 Solar Pro 4 문체 교정, 4회차 5건은 Solar가 아니라 사후 감사에서 작성한 사실 정정으로 `revision_note`에 사유를 명시했다). `A2(S1)` 배지로 다시 그린 도판 2개는 [`figure-revisions.json`](report/final/figure-revisions.json)에 원래·개정 해시와 사유를 기록했다. 이 과정에서 표에도 있는 수치 일부는 본문에서 빠졌다. 전체 조건별 표는 저장소의 근거 묶음에서도 확인할 수 있다. [인쇄본의 근거 묶음](report/final/evidence-bundle.json) · [추가 표를 포함한 전체 수집 결과](results/methocarbamol/evidence.json)

`report/final/`과 `report/aspirin-reproduction/`의 `solar-request.json`(제출본은 `solar-edit-request.json` 포함)은 **당시 API 호출 원문을 그대로 보존한 감사 기록**이다. 제출본의 시도별 요청·응답은 [`report/final-logs/`](report/final-logs)에 따로 두었고 조판에는 쓰지 않는다. `evidence-bundle.json`의 해시도 그 호출 시점 값 그대로 두었다. 제출본과 아스피린 재현본은 모두 집필 당시의 `SKILL.md`로 쓰인 응답을 재조판하므로, 그 뒤 스킬 문서와 조판 스크립트를 고친 지금은 `render`할 때 두 폴더 모두 `skill_sha256` 불일치 안내가 나온다. 이 안내는 저장된 응답의 재조판에서만 허용되며 조판은 그대로 진행되고, 쪽수와 두 게이트 결과는 바뀌지 않는다. 아스피린의 `style-fix.json`은 Solar가 아니라 Claude Code가 작성한 문장 분할·중복 값 정리다. 교수자가 `publish.py solar`를 새로 실행하면 그 시점의 현행 [`skill/synthesis-report/SKILL.md`](skill/synthesis-report/SKILL.md)가 전달되므로, 저장된 요청 원문과 내용이 다를 수 있다.

초기 Word 검토 메모와 가독성 점검에서 지적된 구조 그림 배치, 공동 최고 경로의 정방향 타당성, β 경로 2단 배치, 추천 온도·끓는점 비교 축, 실제 추천 성분 수율 입력, 하네스 비교 해석 원칙은 본문을 손으로 고치는 대신 모두 [보고서 작성 스킬](skill/synthesis-report/SKILL.md)과 그림 생성기에 반영한 뒤 Solar Pro 4로 최종본을 재생성했다. (중간 판본·메모 파일은 최종 제출 저장소에서 정리했다.)

본문의 근거 표시는 Word와 PDF에서 같은 그림·표 번호로 바뀐다. 첫 그림은 구아이페네신의 **말단과 가운데 –OH를 서로 다른 색으로 표시한 두 갈래 구조도**로 구성하고, 실제 역합성 모델이 찾은 경로는 별도 그림으로 제시했다. 결론에서는 ① 약전·문헌으로 확인한 사실, ② 모델이 실제로 출력한 결과, ③ 실험 없이는 결정할 수 없는 선택성과 불순물 함량을 구분했다. [보고서 작성 스킬](skill/synthesis-report/SKILL.md)

수업의 프로프라놀롤 예시 스킬을 따라 첫쪽에 경로·조건·수율을 요약했다. 5절에서는 같은 반응 단계의 조건 후보와 보고 가능한 수율을 한 행에서 읽을 수 있다. 6절은 모델의 실패와 시험 오차, 7절은 저장소 링크·버전·실행 결과를 담고 있다. 메토카르바몰의 물성과 3D 구조 등 추가 분석은 8절에 모았다.

다른 컴퓨터에서 저장된 근거로 Word 메모용 검토본(`review`)을 재생성하려면 조판 환경(`.venv-report`)에서 아래를 실행한다. 그림과 PDF에는 한글 글꼴이 필요하다. Windows의 맑은 고딕을 자동 인식하며, 다른 환경에서는 그림용 `SYNTHESIS_FONT`와 PDF용 TrueType 글꼴 `SYNTHESIS_PDF_FONT`를 지정할 수 있다.

```powershell
python -X utf8 skill/synthesis-report/scripts/collect.py --study results/methocarbamol
python -X utf8 skill/synthesis-report/scripts/publish.py review --study results/methocarbamol --out runs/methocarbamol-review
python -X utf8 skill/synthesis-report/scripts/check_numbers.py --docx runs/methocarbamol-review/review.docx
```

새 물질은 스킬을 호출한 뒤 물질명 또는 SMILES를 입력한다. 스킬에는 원본 모델 실행부터 보고서 생성까지 필요한 지침이 있다. 모델 파일은 용량이 크므로 각 모형의 공식 배포처에서 내려받는다. [AiZynthFinder](skill/synthesis-report/scripts/aizynth_setup.md) · [SynthEx](skill/synthesis-report/scripts/synthex/USAGE.md) · [조건과 수율](skill/synthesis-report/scripts/predict_usage.md) · [물성과 3D](skill/synthesis-report/scripts/physical.md)

스킬을 등록한 하네스에서는 `$synthesis-report 메토카르바몰. 저장된 모델 결과로 합성 경로·조건·수율을 비교하고, Upstage 콘솔의 Solar Pro 4로 최종 Word와 PDF를 작성해 줘.`라고 입력한다. 파일을 직접 읽는 하네스에서는 같은 요청에 `skill/synthesis-report/SKILL.md` 경로를 지정한다.

메토카르바몰 경로 탐색을 독립적으로 반복해 저장된 6개 경로의 구조·순서·점수가 일치했다. 별도 작업 폴더에서 아스피린 SMILES로 새 연구를 시작해 AiZynthFinder, ASKCOS v2 FP, Parrot, Yield-BERT, DRFP와 조건별 수율 입력을 실행했다. 같은 스킬을 받은 Solar Pro 4가 아스피린의 정방향 경로와 모델 한계를 담은 PDF 5쪽과 Word 6쪽을 생성했다. 재현 시험에는 이 PC에 설치한 모델과 캐시를 사용했다. [아스피린 모델 실행 원본](results/aspirin-reproduction) · [아스피린 PDF](report/aspirin-reproduction/aspirin-synthesis-report.pdf) · [아스피린 Word](report/aspirin-reproduction/aspirin-synthesis-report.docx) · [아스피린 Solar 요청·응답 폴더](report/aspirin-reproduction) · [메토카르바몰 경로 독립 재실행](results/methocarbamol/raw/aizynth/baseline_replay.json)

## 실제 실행에서 확인한 점

- **AiZynthFinder**는 기본 USPTO 정책·ZINC 재고로 찾은 120개 경로 중 13개를 재고 기준으로 완결했다. 저장된 1순위는 **알릴 카바메이트 → 글리시딜 카바메이트 → 메토카르바몰**의 2단계이며, 두 번째 단계는 아래 SynthEx 후보와 같다. 5순위는 구아이페네신을 거쳐 마지막에 카바메이트를 형성하는 3단계 비교 경로다. 원래 재고에 표적과 구아이페네신이 모두 없어 구아이페네신을 제외한 재탐색은 필요하지 않았다. **동점 2순위는 정방향 실험 후보에서 제외했다.** 첫 단계인 템플릿 26596은 아세톤과 자유 카바민산에서 글리시딜 카바메이트가 생긴다고 기록했다. 기재된 성분의 분자식 합은 C₄H₉NO₃ → C₄H₇NO₃이다. 중원자 수는 맞지만 단순 축합으로는 에폭사이드 형성과 수소 두 개의 차이를 설명하기 어렵다. 저온 얼음에서 자유 카바민산을 관측한 연구는 있어도 이 경로에 쓸 분리 시약의 조달·사용은 확인되지 않았다. 1·2순위의 `state score`는 똑같이 0.994039853898894였다. [기본 탐색 원본](results/methocarbamol/raw/aizynth/baseline.json) · [카바민산 관측 실험](https://doi.org/10.1021/acscentsci.3c01108)
- **SynthEx**는 글리시딜 카바메이트와 구아이아콜로부터 메토카르바몰로 이어지는 에폭사이드 개환 한 단계를 제안했다. 이 단계에서 생기는 결합은 아릴 에터다. 두 전구체의 재고가 확인되지 않았고 편집기가 6턴 안에 수정안을 내지 않아 최종 검토가 종료됐다. [예측 구조](results/methocarbamol/raw/synthex/routes.tree.json) · [체크포인트](results/methocarbamol/raw/synthex/manifest.json)
- **조건 모델**에서 개환 단계의 1순위는 수업용 ASKCOS v2 FP가 아세토나이트릴·탄산칼륨(63.8 °C), Parrot이 에탄올·수산화나트륨(온도 미제공), 공개 ASKCOS QUARC가 에탄올·트리에틸아민(20 °C 이상 30 °C 미만)이었다. 두 구조 시험 P1·P2의 상위 성분 조합 중 공통/전체는 v2 FP가 2/4, Parrot이 0/6, QUARC가 1/3이었다. 분모는 두 입력을 합쳐 중복을 제거한 조합 수다. [ASKCOS v2 FP](results/methocarbamol/raw/predictions/askcos.json) · [Parrot](results/methocarbamol/raw/predictions/parrot.json) · [QUARC](results/methocarbamol/raw/predictions/askcos_quarc.json) · [비교 원본](results/methocarbamol/raw/predictions/probe_overlap.json)
- **조건별 수율 모델 출력**은 같은 A2 반응식에 실제 1순위 성분을 추가해 얻었다. Yield-BERT와 DRFP 순서로, 추가 성분 없는 대조는 14.99%와 40.55%, ASKCOS v2 FP는 18.71%와 39.73%, QUARC는 21.98%와 40.39%, Parrot은 20.77%와 41.20%였다. 두 회귀기는 C–N 커플링으로 학습했다. A2는 에폭사이드 고리 열림이며 세 조건을 넣은 최대 지문 유사도도 0.0710–0.0909로 시험 최솟값 0.2192보다 낮다. 온도는 수율 회귀 입력에 쓰지 않았다. 세 단계와 전체 경로의 수율은 미확정이다. [조건별 입력·두 모델 응답·지문 대조](results/methocarbamol/raw/predictions/condition-yields) · [재실행 방법](skill/synthesis-report/scripts/predict_usage.md)
- **DRFP 시험 오차**는 학습 반응과 지문이 같은 80건에서 평균 15.87%p, 일치하는 학습 지문이 없는 145건에서 평균 23.32%p였다. **이 시험에서는 지문이 다른 그룹의 평균 절대 오차(MAE)가 7.45%p 더 컸다.** 전체 225건의 MAE는 20.67%p로, 학습 세트의 평균 수율을 모든 시험 반응에 적용한 기준선(26.28%p)보다 5.61%p 작았다. [시험별 유사도·실측 수율·예측 오차](results/methocarbamol/raw/predictions/drfp-domain.json)
- **MOPAC PM6**에서 pKa(O14)−pKa(O12)는 세 시작 배치에서 0.226, 2.245, 0.186이었다. 가운데 O12의 계산 pKa가 모두 더 작았고, 이 산소에 카바메이트가 붙으면 β-이성질체가 된다. R5의 후보에는 알콕사이드를 미리 형성할 강염기가 없어 이 산성도 순서로 중성 산소의 공격 속도 순위를 매길 수 없다. A2에서 염기와 비교할 산성 자리는 다른 분자인 구아이아콜의 페놀성 O–H다. [구아이페네신](results/methocarbamol/raw/mopac/guaifenesin/summary.json) · [구아이아콜](results/methocarbamol/raw/mopac/guaiacol/summary.json)
- **EPI Suite**에서 메토카르바몰의 추정 녹는점은 120.5 °C, DB 수록값은 92 °C다. 용매에서는 추정값의 오차가 더 크고 **방향도 일정하지 않다.** 디클로로메탄은 추정 끓는점 105.5 °C에 수록값 40.0 °C로 추정값이 65.5 °C 높고, 메탄올은 추정 39.4 °C에 수록값 64.7 °C로 25.3 °C 낮다. 그래서 A1의 추천 온도 26.8 °C에서 디클로로메탄의 끓는점 여유는 추정값으로 약 79 °C, 수록값으로 13 °C가 된다. 메탄올은 R5의 Parrot 2순위이고 Parrot은 온도를 내지 않아 같은 대조를 할 수 없다. **추정값만으로 "추천 온도에서 끓는가"를 판단하면 두 용매에서 서로 반대 방향으로 틀린다.** 아세토나이트릴은 A2의 63.8 °C가 EPI의 압력 불명 수록값 59.6 °C를 넘지만 NIST 상압 끓는점 81.65 °C보다 낮다. [EPI 원본 요약](results/methocarbamol/raw/physical/summary.csv) · [NIST 아세토나이트릴](https://webbook.nist.gov/cgi/cbook.cgi?ID=C75058&Mask=4)
- **3D 접근 공간**에서 A2의 에폭사이드 말단 C7이 치환 C6보다 여섯 배치 모두 넓었다(중앙값 3.81 Å와 1.74 Å). R5의 구아이페네신은 말단 O14가 23개 배치 중 16개에서 더 넓었고, 나머지 7개에서는 가운데 O12가 더 넓었다(각 자리 중앙값 4.96 Å와 3.82 Å). **이 16:7은 에너지 순서와 부분적으로만 갈린다.** 2.20 kcal/mol 아래의 아홉 배치(0.00–1.54 kcal/mol)는 예외 없이 말단이 넓었고, 가운데가 넓은 일곱 배치는 모두 2.20 kcal/mol 이상이다. 그러나 그 위에서는 두 무리가 섞인다. 말단이 넓은 배치는 0.00–4.95 kcal/mol, 가운데가 넓은 배치는 2.20–4.68 kcal/mol에 걸쳐 있어 2.20–4.68 구간이 겹치고, 이 구간의 열네 배치 중 일곱은 여전히 말단이 넓다. 즉 에너지가 낮은 쪽에서만 분리되고 전체가 에너지로 나뉘지는 않는다. 볼츠만 가중은 하지 않았으므로 이 경향을 배치 분율로 환산하지 않는다. 탄소의 뒷면 접근과 중성 알코올 산소의 열린 방향을 각각 RDKit로 측정했다.
  - **왜 겹치는지는 DS로 잰 거리에 나타난다.** 최저 에너지 배치 1에서 가운데 O12의 수소는 메톡시 산소 O2(DS 장면 번호 O1)를 향해 H⋯O 2.00 Å, O–H⋯O 150°에 있다. 분자 내 수소 결합의 기하 조건을 만족하는 접촉이며, 이 접힘이 배치를 안정화하는 동시에 가운데 산소를 고리 쪽으로 끌어당겨 접근 방향을 막는다. 가운데가 더 열린 배치 10에서는 같은 쌍의 O⋯O가 6.10 Å로 끊어져 있다. 같은 배치에서 측정된 나머지 접촉(O–H⋯O 110°, 114°, 115°)은 결합한 원자들의 기하에서 비롯한 근접이므로 수소 결합으로 세지 않았다. 이 계산은 MMFF94s 고립 분자 배치이고 추천 용매 중 에탄올·물은 수소 결합 주개이므로, 용액에서 이 접힘이 유지된다고 보지 않는다. [DS 측정 거리](results/methocarbamol/raw/physical/guaifenesin-3d/ds-monitor-distances.csv) · [에폭사이드 거리](results/methocarbamol/raw/physical/epoxide-approach.csv) · [구아이페네신 배치별 거리](results/methocarbamol/raw/physical/guaifenesin-3d/rays.csv) · [구아이페네신 3D 구조](results/methocarbamol/raw/physical/guaifenesin-3d/conformers.sdf)

### 구아이페네신의 두 산소에 대해 각 근거가 보여 주는 것

메토카르바몰 경로 R5에서는 두 수산기가 모두 노출된 구아이페네신을 사용한다. β-이성질체의 벤질 보호 경로에서는 가운데 O12에 카바메이트를 도입할 때 말단 O14가 이미 보호돼 있다.

| 근거 | 관찰·계산 결과 | 이 결과로 알 수 있는 것 |
|---|---|---|
| β-이성질체 역합성 | 말단 O14를 벤질기로 보호한 상태에서 가운데 O12에 카바메이트를 도입한 뒤 탈보호 | 모델이 β-이성질체의 결합 위치를 만드는 방법 |
| 3D 접근 공간 | 23개 배치 중 16개에서 말단 O14 쪽이 더 넓었고, 7개에서는 가운데 O12 쪽이 더 넓었음 | 고립된 중성 구아이페네신에서 접근 공간이 배치에 따라 달라짐 |
| 문헌의 제조 공정 | β-이성질체를 공정 불순물로 분리하고 NMR로 가운데 산소의 결합 위치를 확인 | 해당 공정에서 실제로 생긴 불순물의 구조 |
| PM6 pKa | 세 시작 배치 모두 기체·COSMO 구조에서 가운데 O12의 계산 pKa가 더 낮았음 | 계산에 사용한 구조에서 가운데 O–H의 산성도가 더 높게 평가됨 |

에너지가 가장 낮은 아홉 배치에서는 말단 O14 주변이 더 넓었다. 이 결과와 보호기 설계는 같은 구아이페네신 골격의 영향을 받는다. Nemala 등이 사용한 공정은 별도 시약을 썼다. 가운데 O–H와 메톡시 산소의 분자 내 수소 결합(RDKit 배치 1의 H⋯O 2.00 Å, 150°)은 한 배치에서 관찰한 기하학적 특징이다. PM6와 RDKit에 사용한 배치도 서로 다르다. **보호기 없는 기질에서 두 자리의 초기 생성 속도를 비교한 실험은 이 근거들에 없다.**

**R5에는 알콕사이드를 미리 만들 강염기가 있었는가?** ASKCOS v2 FP·QUARC와 Parrot의 상위 3개씩, 총 9개 조건을 모두 읽었다. 강염기가 든 후보는 **0/9**, 트리에틸아민이나 피리딘이 든 후보는 **4/9**, 용매만 제시한 후보는 **5/9**였다. 세 모델의 1순위는 모두 용매만 담았다. A2에 추천된 수산화나트륨은 다른 반응의 조건이다. R5의 시약에서는 중성 알코올의 산소가 이소시아네이트 탄소에 부가할 수 있다. 문헌은 초기 부가체 생성과 그 뒤의 가수분해를 구분한다. 아민의 촉매 작용도 가능하다. pKa는 O–H의 해리 평형을 설명하지만, 두 중성 산소 중 어느 쪽이 더 빨리 부가하는지를 판정하지 못한다. [9개 후보의 전체 성분](results/methocarbamol/raw/critical/analysis.json) · [Kočovský의 반응 연구](https://doi.org/10.1016/S0040-4039%2800%2985256-9)

**에탄올 유전율로 구조를 바꾼 결과.** 같은 세 시작 좌표에 ε=24.5를 적용했다. MOPAC 23.2.5는 `PKA EPS=24.5`를 함께 쓰면 78.4를 사용하므로, 먼저 `PM6 EPS=24.5`로 구조를 완화한 다음 좌표를 고정해 기존과 같은 PKA 식을 적용했다. 기체상 구조에서도 같은 단일점 절차로 기존 여섯 값을 소수 셋째 자리까지 재현했다. R5에서 에탄올은 민감도 시험용 용매다. R5의 1순위 용매는 ASKCOS v2 FP에서 디클로로메탄, Parrot에서 테트라히드로푸란이었다. [MOPAC PKA 설명](https://openmopac.net/Manual/pka.html) · [23.2.5의 유전율 처리](https://github.com/openmopac/mopac/blob/v23.2.5/src/input/wrtkey.F90#L1417-L1432)

| 시작 배치 | 기체 구조 O12 | COSMO 구조 O12 | 기체 구조 O14 | COSMO 구조 O14 | O14−O12, 기체 → COSMO |
|---:|---:|---:|---:|---:|---:|
| 1 | 13.936 | 13.363 | 14.162 | 13.415 | +0.226 → +0.052 |
| 2 | 12.637 | 12.356 | 14.882 | 13.702 | +2.245 → +1.346 |
| 3 | 13.562 | 13.347 | 13.748 | 14.604 | +0.186 → +1.257 |

가운데 O12의 지표가 세 배치 모두 낮았다. 차이는 배치 1·2에서 줄고 3에서 커졌다. 기본 최적화는 세 번 모두 이동 반경 하한에서 멈췄다. MOPAC이 제시한 설정으로 반경 제한을 완화하자 차이가 각각 +0.088, +1.407, +1.304였다. 이때도 잔류 기울기가 남았다. 표는 용매 환경에서 구조를 바꾸었을 때의 민감도를 보여 준다. 에탄올 용액의 절대 pKa와 반응의 위치선택비는 미확정이다. [두 조건의 구조·수치와 원본 출력](results/methocarbamol/raw/mopac/guaifenesin/ethanol/)

**ΔpKa와 방법의 오차.** 개발자가 단순 유기물 109종의 단일 pKa에 맞춘 식에서 평균 절대 오차는 **0.31**, 평균제곱근오차(RMSE)는 **0.43**이다. 기체 구조와 표준 COSMO 구조의 차이 6개 중 3개는 0.43보다 작고 3개는 컸다. 특히 배치 1에서 +0.052라는 차이를 정밀한 자리 구별로 보기 어렵다. 반대로 큰 차이까지 모두 오차 안에 있다고 할 수도 없다. 한 분자의 두 자리에서 오차가 얼마나 함께 움직이는지 주어지지 않아 단일 자리 RMSE로 Δ의 유의성이나 신뢰구간을 계산할 수 없다. [Stewart의 방법 논문](https://doi.org/10.1007/s00894-008-0420-y) · [개발자의 화합물별 오차표](https://openmopac.net/Manual/pKa_table.html) · [원본 출력에서 다시 읽은 값](results/methocarbamol/raw/critical/analysis.json)

**수율 학습 데이터와의 거리.** AstraZeneca C–N 커플링 공식 분할 1의 학습 525건을 고정하고, 각 대상 반응 및 시험 225건 각각에서 최대 DRFP Tanimoto 유사도를 구했다. A2(S1과 동일)는 **0.0526**(공통 6 / 합집합 114비트), A1은 0.1074, R5는 0.0903이었다. 시험 분포의 최솟값 **0.2192**, 중앙값 **0.8598**보다 세 단계 모두 낮았다. 학습 반응과 지문이 같은 시험 80건을 제외한 145건의 최근접 유사도 중앙값은 **0.6909**였다. 학습 지문에는 용매와 염기도 포함되므로 유사도에는 반응 종류와 입력 성분 차이가 함께 반영된다. [시험 분포 그림](report/final/figures/drfp-neighbours.png) · [225건 전체와 최근접 학습 행](results/methocarbamol/raw/predictions/drfp-domain.json)

### 시험 오차를 어느 거리까지 참고할 수 있는가?

거리 0은 가장 가까운 학습 반응과 지문이 같다는 뜻이다. 시험 반응 225건에서 거리와 수율 절대오차의 스피어만 순위상관은 **+0.381**이었다. 각 점은 한 시험 반응이다. 굵은 표시는 거리 구간 안의 오차 중앙값과 가운데 50% 범위다. [시험별 실측·예측값](results/methocarbamol/raw/predictions/drfp-domain.json)

![학습 반응까지의 거리와 시험 수율 절대오차. 아래 세 삼각형은 시험 범위 밖에 있는 표적 거리.](report/final/figures/drfp-neighbours.png)

| 가장 가까운 학습 반응까지의 거리 | 시험 건수 | 절대오차 중앙값 (%p) | 가운데 50% 범위 (%p) |
|---|---:|---:|---:|
| 0 (동일 지문) | 80 | 11.71 | 6.31–21.24 |
| 0.0 초과 ~ 0.2 이하 | 47 | 14.15 | 6.97–27.96 |
| 0.2 초과 ~ 0.4 이하 | 52 | 19.29 | 12.15–31.12 |
| 0.4 초과 ~ 0.6 이하 | 42 | 28.25 | 17.97–41.82 |
| 0.6 초과 ~ 0.8 이하 | 4 | 30.66 | 18.57–40.81 |

시험에서 관찰한 가장 먼 거리는 **0.781**이다. A1 **0.893**, R5 **0.910**, A2/S1 **0.947**은 모두 그보다 멀다. 그림의 아래 칸은 이들의 거리만 보여 준다. 세 단계의 실측 수율이나 해당 거리에서의 시험 잔차가 없어 표적별 예측 오차 범위를 추정할 수 없다. [거리·구간·상관 재계산](results/methocarbamol/raw/critical/analysis.json)

### Word 숫자 검증기는 실제 오류를 얼마나 잡았는가?

이전 제출 Word를 20번 새로 열어 본문의 수치·분모·순위·원자 번호 등을 한 곳씩 바꿨다. 같은 20개 문서를 세 검사에 넣었다. 바꾸지 않은 원본 한 편에서는 어느 검사도 경고하지 않았다. [주입 위치와 변경 전후 값](results/methocarbamol/raw/number-audit/protocol.json) · [오류별 탐지 결과](results/methocarbamol/raw/number-audit/assessment.json)

| 검사 | 찾은 오류 | 해석 |
|---|---:|---|
| 기존 원자료 대조 | 10/20 | 일부 단위·값의 오류를 놓쳤다. |
| 개선한 원자료 대조 | 12/20 | 모델명·집단과 값의 짝을 더 검사해 두 건을 추가 검출했다. |
| 개선한 검사 + 저장된 Solar 원문 대조 | 20/20 | 저자가 승인한 원문 이후 바뀐 숫자와 단위를 모두 검출했다. |

물성표의 17행에는 온도 열이 세 개다. 51개 셀을 다시 해석하니 EPI 추정 온도 34개와 DB 온도 25개, 총 **59개**가 단위와 함께 대조됐다. 원자료만으로는 주입 오류 8개를 놓쳤다. 20/20은 이 원고의 전사 오류에 대한 관찰값이며, Solar가 처음부터 잘못 쓴 과학적 주장이나 새 문서의 오류 전체를 검증한 수치로 일반화할 수 없다.

**숫자를 그대로 둔 귀속 오류 시험(보고서 표 20).** 같은 검증기에 시약·물질·원자·모델 이름만 바꾼 귀속 오류 6건과 분모만 바꾼 1건, 총 **7건**을 별도로 주입했다(원본 경고 0건). 원자료 대조는 분모 1건(**1/7**), Solar 원문까지 대조해도 원자 번호 정수가 달라진 1건이 더해진 **2/7**만 잡았고, 숫자가 그대로인 시약·물질·모델 귀속 오류 5건은 통과했다. 수치 검증기는 값·단위·분모를 지키는 장치이며 화학적 귀속 검토를 대체하지 못한다는 경계를 보고서 6절에 함께 기록했다. [귀속 오류 사전 등록](results/methocarbamol/raw/number-audit/attribution-protocol.json) · [귀속 오류 탐지 결과](results/methocarbamol/raw/number-audit/attribution-assessment.json)

### 방향족 치환기를 하나 바꾼 근연 물질 대조(보고서 표 27)

메토카르바몰(*o*-OMe)의 방향족 치환기만 *p*-Cl로 바꾼 근연 약물 **클로르페네신 카바메이트**(PubChem CID 2724)에 같은 정책·재고·체크포인트를 적용해 지표별로 비교했다. AiZynthFinder 대표 템플릿은 31849로 같았고 정책 확률은 0.1143 → 0.4499로 커졌으며, 비현실 동점 템플릿 26596도 같은 확률(0.0115)로 재등장해 동점 경로가 2개 → 4개로 늘었다. 개환 단계 조건에서 ASKCOS v2 FP는 성분이 같고 온도만 63.8 → 80.0 °C로, Parrot은 1순위(에탄올 + NaOH)가 같았으며, QUARC는 에탄올·트리에틸아민(20–30 °C)에서 디클로로메탄·트리메틸아민(100–110 °C)으로 달라졌다. MOPAC PM6 페놀 지표는 10.231–10.320 → 8.793–8.794(차이 1.44–1.53; Williams 문헌 수용액 pKa 9.93 → 9.38, 차이 0.55)로 방향은 맞지만 크기가 과장됐고, 다이올에서 가운데 자리가 더 산성인 형태는 3/3 → 1/3으로 뒤집혔다. 3D 접근 거리 중앙값은 말단 4.96 Å 동일, 가운데 3.82 vs. 3.81 Å(말단이 넓은 형태 16/23 vs. 14/26)로 거의 불변이었고, 정방향 모델에서 약물 순위는 개환이 상위 5위 밖 → 1위, 카바모일화가 3위 → 2위로 변했다. [근연 물질 지표별 대조 원본](results/methocarbamol/raw/analogue/comparison.json)

### 추가 검증 재실행

원자료에서 pKa·염기 분류·수율 거리와 대조 반응의 순위를 다시 계산할 수 있다. 첫 명령의 산출물을 제출본의 `raw/critical/analysis.json`과 대조한다. 두 번째 명령은 Git 이력에 보존한 이전 Word로 20개 오류 주입을 재실행하므로 전체 이력이 있는 복제본에서 실행한다.

```powershell
python -X utf8 skill/synthesis-report/scripts/critical_analysis.py --study results/methocarbamol --spec results/methocarbamol/raw/critical/spec.json --out runs/critical-analysis.json
python -X utf8 skill/synthesis-report/scripts/mutation_audit.py --protocol results/methocarbamol/raw/number-audit/protocol.json --out runs/mutations.json
python -X utf8 skill/synthesis-report/scripts/forward_check.py predict --inputs results/methocarbamol/raw/regio-control/inputs.json --out runs/regio-predictions.json
python -X utf8 skill/synthesis-report/scripts/forward_check.py score --protocol results/methocarbamol/raw/regio-control/protocol.json --predictions runs/regio-predictions.json --out runs/regio-assessment.json
```

특허 원자료를 처음부터 검색하려면 Figshare의 등록·출원 SMILES 압축 파일 두 개 및 같은 이름의 압축 해제 `.rsmi` 파일을 한 폴더에 둔다. AiZynthFinder 공개 정책의 `uspto_unique_templates.csv.gz` 또는 내려받을 때 이름을 바꾼 `uspto_templates.csv.gz`를 함께 지정한다. 스크립트가 원본 압축 파일 MD5와 경로별 템플릿 해시를 대조한다. [Figshare 원본](https://doi.org/10.6084/m9.figshare.5104873.v1) · [정책 파일](https://zenodo.org/records/7341155) · [구조 검색 코드](skill/synthesis-report/scripts/patent_overlap.py)

```powershell
python -X utf8 skill/synthesis-report/scripts/patent_overlap.py --study results/methocarbamol --library <템플릿.csv.gz> --corpus-dir <특허_자료_폴더> --out runs/patent-overlap.json
```

### 외부 링크 점검 메모 (2026-12-20)

- **ASKCOS 공개 QUARC API:** 2026-11-23에 호출한 공개 API(`https://askcos.mit.edu/api/context/quarc/call-sync`, `https://askcos.mit.edu/openapi.json`)는 그 뒤 404로 바뀌었고, `askcos.mit.edu`는 현재 문서 사이트다. `predict_quarc.py`는 이제 기본 주소 없이 환경변수 `ASKCOS_URL`(로컬 [askcos2_core](https://gitlab.com/mlpds_mit/askcosv2/askcos2_core) 배포의 QUARC call-sync 주소)로만 새 요청을 보낸다. 저장된 결과는 `--reuse`로 그대로 재사용된다. 출처 링크는 [context_recommender](https://gitlab.com/mlpds_mit/askcosv2/context_recommender)로 바꿨다. `results/`의 원자료와 `report/final/`의 제출본·근거 묶음에는 호출 당시 주소를 그대로 둔다.
- **후속 점검:** Fisher Scientific m-CPBA 안전보건자료(`https://static.fishersci.eu/content/dam/fishersci/en_EU/suppliers/scs/M-CPBA_data_sheet_ES.pdf`)가 HTTP 500을 반환한다. 대체 주소가 확정되지 않아 `results/methocarbamol/input.json`과 제출본은 고치지 않았다.

## 추가 분석 상세

### Discovery Studio Visualizer · 구아이페네신 두 배치의 공간채움 모형

위 본문에서는 SDF·RDKit 기준 번호(`O12` 가운데 2차 –OH, `O14` 말단 1차 –OH, `O2` 메톡시 산소)를 사용했다. 반면 저장한 Discovery Studio(DS) 장면에서는 그림 가독성을 위해 원소별 번호를 다시 붙여 **`O3`가 가운데 산소(SDF O12), `O4`가 말단 산소(SDF O14), `O1`이 메톡시 산소(SDF O2), `O2`가 아릴에터 산소(SDF O9)**를 가리킨다. (특히 `O2`는 SDF에서 메톡시 산소, DS 장면에서 아릴에터 산소이므로 아래 대응표를 기준으로 읽는다.)

| 자리 | SDF·`rays.csv` 번호 | 저장한 DS 장면의 이름 |
|---|---|---|
| 가운데 2차 –OH 산소 | O12 | **O3** |
| 말단 1차 –OH 산소 | O14 | **O4** |
| 가운데 탄소 · 말단 탄소 | C11 · C13 | C9 · C10 |
| 아릴에터 쪽 CH₂ | C10 | C8 |
| 메톡시 산소 · 아릴에터 산소 | O2 · O9 | O1 · O2 |

DS 장면에서 가운데 2차 알코올 산소는 **주황 O3(SDF O12)**, 말단 1차 알코올 산소는 **파랑 O4(SDF O14)**로 표시했다. 두 그림은 C8–C9–C10 골격을 기준으로 시선과 배율을 맞췄다. 왼쪽은 최저 에너지 배치 1, 오른쪽은 에너지순으로 처음 가운데 산소 쪽 접근 공간이 더 넓어진 배치 10이다.

![구아이페네신 배치 1과 10의 공간채움 구조, 두 산소의 가상점 거리와 다섯 원자 쌍의 DS 측정값](report/final/figures/ds-guaifenesin-comparison.png)

배치 1에서는 말단 O4(SDF O14) 쪽 가상점에서 가장 가까운 중원자까지 **4.97 Å**, 가운데 O3(SDF O12) 쪽에서는 **3.41 Å**였다. 배치 10에서는 **가운데 3.93 Å**, **말단 3.62 Å**로 순서가 바뀌었다. 가상점은 각 산소에서 2.8 Å 떨어진 두 후보 중 주변 중원자와 더 멀리 떨어진 쪽을 택했다. 이 거리로 비교할 수 있는 것은 선택한 방향의 빈 공간까지다. [배치 1 원본 PNG](results/methocarbamol/raw/physical/guaifenesin-3d/ds-guaifenesin-conf01.png) · [배치 10 원본 PNG](results/methocarbamol/raw/physical/guaifenesin-3d/ds-guaifenesin-conf10.png) · [23개 배치의 RDKit 좌표와 거리](results/methocarbamol/raw/physical/guaifenesin-3d/rays.csv)

DS의 거리 모니터는 원자핵 사이의 거리를 잰다. 배치 1에서 O3(SDF O12)의 3.0 Å 안에는 직접 결합하지 않은 중원자가 **5개** 있다. C10·C8·O4와 더불어 메톡시 산소 O1(SDF O2, 2.897 Å)과 아릴에터 산소 O2(SDF O9, 2.899 Å)도 이 범위에 든다. O4(SDF O14)에서는 C9(2.413 Å)와 O3(2.766 Å) 두 개다. O4에서 그다음 가까운 **탄소** C8은 3.774 Å에 있다. 배치 10에서 O3–O1(메톡시)은 6.096 Å, O3–O2(아릴에터)는 3.663 Å로 늘어난다. 저장한 두 DS 장면에는 거리 모니터가 각각 7개씩 들어 있다. [DS 원자 쌍별 측정 원본](results/methocarbamol/raw/physical/guaifenesin-3d/ds-monitor-distances.csv) · [배치 1 DS 장면](results/methocarbamol/raw/physical/guaifenesin-3d/ds-guaifenesin-conf01.dsv) · [배치 10 DS 장면](results/methocarbamol/raw/physical/guaifenesin-3d/ds-guaifenesin-conf10.dsv)

**그림 재현.** 저장된 DS 출력(`ds-guaifenesin-conf01.png`, `conf10.png`, `ds-monitor-distances.csv`)과 `rays.csv`만으로 본문 원자 번호가 병기된 그림 19 도판만 다시 그릴 때는 [`skill/synthesis-report/scripts/ds_comparison.py`](skill/synthesis-report/scripts/ds_comparison.py)를 사용한다(원본 측정 파일 해시를 유지한다). Discovery Studio Visualizer로 두 SDF를 다시 열어 PNG·DSV·거리 CSV부터 재측정할 때는 Windows 저장소 루트에서 아래 명령을 실행한다. [두 SDF와 DS 스크립트](results/methocarbamol/raw/physical/guaifenesin-3d/)

```powershell
# 저장된 DS 출력으로 그림 19 도판만 재생성
python -X utf8 skill/synthesis-report/scripts/ds_comparison.py --folder results/methocarbamol/raw/physical/guaifenesin-3d --out runs/ds-figures/ds-guaifenesin-comparison.png
# Discovery Studio 2025로 두 SDF부터 재측정·재렌더링
python -X utf8 results/methocarbamol/raw/physical/guaifenesin-3d/ds-comparison.py --render-with "C:\Program Files\BIOVIA\Discovery Studio 2025\bin\DiscoveryStudio2025.exe" --review-figures runs/ds-figures
```

### 하네스 비교 · OpenCode와 Pi와 Feynman

하네스 비교 시점의 스킬(커밋 `281f628`, `skill_sha256` `5b37eb0a…`)과 동일한 근거로 OpenCode 1.2.10, Pi 0.73.1, Feynman 0.5.85에서 Solar Pro 4 원고를 두 번씩 작성했다. 여섯 원고 중 다섯 편이 사전 항목 6/6을 충족했고, Feynman 1회차만 ASKCOS 조건의 수율 두 값을 빠뜨려 5/6이었다. OpenCode와 Pi는 도구 정의를 모두 끈 상태로 실행할 수 있었지만 Feynman은 연구용 시스템 지침과 도구 21개를 명령줄에서 끌 수 없어, 같은 질문에도 입력 토큰이 7,878·6,092에서 9,395로 늘었다. 같은 역합성 모델이 두 표적에 낸 경로 12쌍을 여섯 편 중 다섯 편이 서로 다른 두 모델의 비교라고 오기했고, 두 표적을 밝힌 원고는 한 편도 없었다. 분자식이 같은 물질은 다섯 편이 β-이성질체로 맞혔고 Feynman 2회차만 첫 구조 설명에서 구아이페네신으로 적었다가 1절에서 바로잡았다. 여섯 실행의 시스템 지침 해시도 모두 달라 하네스와 회차 효과를 분리할 수 없다. [여섯 원고·API 응답](results/methocarbamol/raw/harness/solar-writing-critical/) · [원문별 판정](results/methocarbamol/raw/harness/solar-writing-critical/reading-audit.json)

이전 스킬(커밋 `89c715c`)로는 로컬 Qwen2.5-1.5B-Instruct를 사용해 두 하네스의 자료 판독 결과를 비교했다. OpenCode 1.2.10과 Pi 0.73.1은 서로 다른 시스템 지침을 받았고 응답 해시는 일치했다. 두 답은 근거값을 포함했다.

별개로 **형식 준수에는 실패했다.** 요청한 네 필드의 정확 일치는 양쪽 모두 0/4다. 두 답이 지정한 키(`A2_carbon` 등) 대신 근거 자료의 구조를 그대로 복사했고 해석 문장도 생성하지 않았다. 정해진 형식을 놓친 원인은 이 단회 비교만으로 특정할 수 없다.

`comparison.json`의 요청 기록은 4건이다. OpenCode의 첫 요청이 CPU에서 응답 대기 240초에 도달해 자동 재요청됐고(두 요청의 사용자·시스템 해시는 각각 일치), 나머지 한 건은 Pi의 내부 추가 요청으로 `exact_shared_input`이 `false`다. 채점 대상은 각 CLI가 반환한 응답 한 건씩이다. 이 비교는 로컬 모델의 근거 판독 한 건을 다루며 일반적인 하네스 성능으로 확대하지 않는다. [OpenCode 응답](results/methocarbamol/raw/harness/opencode.txt) · [Pi 응답](results/methocarbamol/raw/harness/pi.txt) · [요청·판정 기록](results/methocarbamol/raw/harness/comparison.json) · [비교 재현 방법](skill/synthesis-report/scripts/harness.md)

## 연구 배경과 비교 설계

### 왜 메토카르바몰인가?

[구아이페네신](https://pubchem.ncbi.nlm.nih.gov/compound/3516)의 말단 1차 –OH를 카바메이트로 바꾸면 근육이완제 [메토카르바몰](https://pubchem.ncbi.nlm.nih.gov/compound/4107)이 된다. 반면 가운데 2차 –OH가 바뀌면 분자식과 분자량은 같지만 연결 위치가 다른 물질이 된다. 따라서 목표 분자량과 일치한다는 사실만으로 원하는 자리가 반응했다고 판단할 수 없다.

| 구아이페네신에서 바뀐 자리 | 생성물 | SMILES | 품질관리에서의 의미 |
|---|---|---|---|
| 말단 `–CH₂OH` → `–CH₂O–C(=O)NH₂` | 메토카르바몰 | `COc1ccccc1OCC(O)COC(N)=O` | 목표 약물 |
| 가운데 `–CH(OH)–` → `–CH(O–C(=O)NH₂)–` | 메토카르바몰 위치이성질체 | `COc1ccccc1OCC(OC(N)=O)CO` | 약전에 등재된 유기 불순물 |

[USP–NF 메토카르바몰 모노그래프](https://doi.usp.org/USPNF/USPNF_M51200_04_01.html)의 [2025년판 공개 재록본, 유기 불순물 표 1](https://trungtamthuoc.com/usp-en/methocarbamol#4-impurities)은 가운데 –OH가 바뀐 위치이성질체(`Methocarbamol isomer`)를 구아이페네신과 **별도 항목**으로 관리한다. 이 표에서 위치이성질체의 허용 한도는 **0.05% 이하**다. 이는 원료의약품의 품질 기준이지, 특정 반응에서 그만큼 생성된다는 뜻이 아니다. [2025년 HPLC 연구](https://pubmed.ncbi.nlm.nih.gov/40399971/)는 메토카르바몰과 구아이페네신의 분리·정량 근거이며, 두 –OH의 반응 선택성을 측정한 연구는 아니다.

실제 제조 공정에서 β-위치이성질체가 분리됐고 NMR로 결합 위치가 확인됐다. 또 다른 문헌 경로에서는 두 –OH가 모두 고리형 탄산에스터 생성에 참여한다. 최종 카바메이트의 위치와 처음 반응하는 산소를 구별해야 하는 이유다. [공정 불순물 연구, 그림 2·3](https://japsonline.com/admin/php/uploads/3121_pdf.pdf) · [고리형 중간체를 이용한 합성 연구](https://doi.org/10.1016/j.tetasy.2007.05.019)

### 세 후보 비교

| 후보 | 보고서의 핵심 질문 | 선정 판단 |
|---|---|---|
| **메토카르바몰** | 원하는 –OH가 반응한다는 근거가 있는가? | **선정.** 비교 대상이 약전에 명시되어 있고, 비교할 두 자리가 **둘 다 O–H**라 PM6 pKa의 적용 범위와 맞으며, 산성도·3차원 공간·실제 반응 속도의 역할을 구별해 시험할 수 있다. |
| 에텐자미드 | 에터와 아마이드 중 어느 것을 먼저 형성하는 경로가 유리한가? | 구조와 경로 그림이 간결하다. 모델이 한 경로만 찾으면 나머지는 모델 결과가 아닌 문헌 비교안으로 제시해야 한다. |
| 덱스판테놀 | 합성 경로가 목표물의 입체배치까지 보존하는가? | 입체화학을 시각화하기 좋다. 다만 출력에서 입체 표기가 누락된 것과 실제 반응에서 입체배치가 소실된 것은 구별해야 한다. |

### 비교 설계: 두 생성물을 각각 입력한다

조건 모델은 생성물을 입력받아 조건을 추천하므로, 목표물만 넣으면 위치선택성에 관한 질문 자체를 할 수 없다. 대신 **같은 반응물에서 출발하는 두 반응 SMILES를 따로 만들어** 같은 모델·같은 설정에 넣고 출력을 비교한다.

실행한 P1·P2는 카바모일기를 공급하는 반응물을 생략한 **입력 민감도 시험**이었다.

| 입력 | 반응 SMILES |
|---|---|
| P1 목표물 | `COc1ccccc1OCC(O)CO>>COc1ccccc1OCC(O)COC(N)=O` |
| P2 위치이성질체 | `COc1ccccc1OCC(O)CO>>COc1ccccc1OCC(OC(N)=O)CO` |

생성물에는 입력 반응물보다 C·N·O가 하나씩 더 있다. 공급체가 생략된 이 표현에서 황산, 이산화망가니즈, 니켈, 물·산소 등이 추천됐다. 각 모델이 두 구조 입력에 얼마나 민감한지는 다음 비교표에 나타난다.

P1′·P2′에는 R5 경로의 시약인 트리클로로아세틸 이소시아네이트를 넣었다. 이제 표적에 들어갈 모든 중원자의 공급원이 있지만 반응물 쪽에 C₂Cl₃O가 더 있다. 트리에는 제거 과정·후처리·부산물이 기록되지 않았다.

| 입력 | 반응 SMILES |
|---|---|
| P1′ 목표물 | `O=C=NC(=O)C(Cl)(Cl)Cl.COc1ccccc1OCC(O)CO>>COc1ccccc1OCC(O)COC(N)=O` |
| P2′ 위치이성질체 | `O=C=NC(=O)C(Cl)(Cl)Cl.COc1ccccc1OCC(O)CO>>COc1ccccc1OCC(OC(N)=O)CO` |

| 모델 | 공급체 없이 생성물 변경 P1 ↔ P2 | 공급체 포함 후 생성물 변경 P1′ ↔ P2′ | 목표물 고정, 공급체 추가 P1 ↔ P1′ | β 고정, 공급체 추가 P2 ↔ P2′ |
|---|---:|---:|---:|---:|
| ASKCOS v2 FP | 2/4 | 1/5 | 0/6 | 0/6 |
| ASKCOS 공개 QUARC | 1/3 | 2/4 | 0/5 | 0/5 |
| Parrot | 0/6 | 3/3 | 0/6 | 0/6 |

각 분수는 **상위 세 후보 중 공통 성분 조합 수 / 전체 고유 조합 수**다. 공급체를 넣었을 때 Parrot은 두 생성물에 테트라히드로푸란, 메탄올, 디클로로메탄을 같은 순서로 냈다. ASKCOS v2 FP의 1순위는 목표물에서 디클로로메탄, β에서 테트라히드로푸란으로 갈렸다. P1′은 R5와 같은 입력으로 세 모델 모두 R5의 조합 순위와 제공된 온도를 재현했다. 이 비교는 조건 추천의 입력 민감도를 측정하며 실험 생성물비는 미확정이다. [세 모델의 재실행 원본](results/methocarbamol/raw/predictions/donor) · [네 쌍의 비교](results/methocarbamol/raw/predictions/donor/comparison.json)

## 설계 계획 및 검증 이력

### 주제 선정 당시의 모델별 분석 계획

| 단계 | 도구 | 기록하고 비교할 내용 |
|---|---|---|
| 합성 경로 | [AiZynthFinder](https://github.com/MolecularAI/aizynthfinder) · [SynthEx](https://github.com/schwallergroup/synthex/tree/submission) | **먼저 `target_in_original_stock`과 기본 설정(USPTO 정책, ZINC 재고)의 경로 깊이를 기록한다.** 구아이페네신이 재고에 있으면 최상위 경로가 1단계로 끝날 수 있다. 그때는 구아이페네신을 재고에서 빼고 재탐색해 구아이아콜 + 에피클로로히드린·글리시딜 계열의 다단계 경로가 나오는지 확인하고, 바꾼 설정을 그대로 적는다. 기본 설정 결과와 변경 설정 결과를 **둘 다** 남긴다. |
| 합성 조건 | [ASKCOS](https://gitlab.com/mlpds_mit/askcosv2/context_recommender) · [Parrot](https://github.com/wangxr0526/Parrot) | 두 모델에 같은 반응 SMILES를 입력해 상위 3개 용매·시약 조합을 비교한다. v2 FP의 온도는 원본 K와 변환한 °C, 공개 QUARC의 온도는 °C 구간으로 기록한다. Parrot 공개 USPTO 설정은 온도를 제공하지 않는다. |
| 수율 | [Yield-BERT](https://github.com/rxn4chemistry/rxn_yields) · [DRFP](https://github.com/reymond-group/drfp) 기반 회귀 | 대상 반응과 학습 반응군을 먼저 비교한다. 카바모일화는 두 모델의 학습 범위 밖일 가능성이 높으므로, **학습 범위 안의 대조 반응을 같은 설정으로 함께 실행해** 범위 안에서의 오차와 나란히 제시한다. 그래야 "범위 밖"이 추정이 아니라 측정한 비교가 된다. DRFP 자체는 지문이므로 사용한 회귀 모델을 함께 명시하고, 학습 범위 밖의 숫자를 검증된 수율로 제시하지 않는다. |

**실패도 결과로 남긴다.** SynthEx를 포함해 시도한 모델별로 버전, 입력, 실행 설정, 원본 출력 또는 오류 메시지를 남긴다. `실행 오류`, `정상 종료했으나 경로 미발견`, `출력은 있으나 학습 범위 밖`을 구분하고, 로그로 확인하지 못한 원인은 추정이라고 표시한다.

**목표물 선택 결과.** 처음에는 다단계 경로가 없을 경우 구아이페네신으로 전환하는 방안도 검토했다. 실제로는 메토카르바몰까지 이어지는 기본 재고 경로와 구아이페네신을 거치는 비교 경로가 모두 나와 메토카르바몰을 유지했다.

### 가산점 분석에서 확인한 질문

- **EPI Suite — 추천 온도에서 물질은 어떤 상태인가?** 반응물의 녹는점과 용매의 상압 끓는점을 실제 추천 온도 옆에 놓고, 수록값과 추정값을 구분한다. 녹는점 아래의 고체도 용매에 녹을 수 있다. 추천 온도가 순수 용매의 상압 끓는점을 넘으면 압력·혼합물 조성·환류 조건을 확인해야 액상의 실제 온도를 판단할 수 있다. 구아이페네신의 –OH와 에터 산소는 용매와 수소 결합할 수 있으나, 용해도 판정에는 별도 자료가 필요하다.
- **MOPAC — 어느 O–H의 수소가 더 쉽게 떨어질 수 있는가?** 같은 PM6 설정에서 산성도의 방향과 초기 배치에 따른 변화를 확인한다. 3D 거리와 pKa는 서로 다른 성질을 측정하므로 두 값으로 지배적인 반응 요인이나 생성물비를 확정할 수 없다. 염기를 검토할 때는 같은 용매 척도에서 짝산의 pKa와 비교한다.
- **Discovery Studio Visualizer — 어느 산소 주변에 접근 공간이 더 많은가?** 배치 1과 10을 같은 방향에서 보고 말단 산소를 파랑, 가운데 산소를 주황으로 표시했다. 각 산소와 주변 중원자 사이의 거리를 DS에서 측정하고, 같은 배치에서 RDKit로 계산한 접근 방향의 빈 공간과 함께 제시했다.
- **하네스 비교(선택) — 실행 환경만 바꿔도 결과가 같은가?** 동일한 skill 파일, 모델, 입력, 설정을 유지하고 OpenCode·Pi·Feynman에서 하네스만 바꾼다. 경로와 수치가 달라졌는지, 같은 결과의 서술만 달라졌는지 나누어 비교한다.

<details>
<summary><strong>피드백 반영 및 검증 이력 전체 보기 (21개 항목 완료)</strong></summary>

| 할 일 | 이유 | 상태 |
|---|---|---|
| **구아이페네신 두 산소의 3D 접근 거리** | 중성 알코올 O의 두 접근 방향을 따로 정의했다. 23개 배치의 좌표·최근접 원자·거리와 그림을 보관했다 | RDKit 계산 완료 |
| **P1′·P2′ 재실행** | 공급체를 포함해 세 조건 모델을 새로 실행하고, 공급체 유무와 생성물 위치를 한 번에 하나씩 바꿔 비교했다 | 3개 모델 완료 |
| **하네스 비교** | 비교 시점의 스킬(커밋 `281f628`)과 Solar Pro 4를 고정하고 OpenCode·Pi·Feynman에서 각각 두 편을 집필했다. 여섯 편 중 다섯 편이 사전 점검 6/6이었고, 하네스가 모델 입력에 더하는 도구 정의와 시스템 지침의 차이, 분자식과 경로의 비교 대상을 원문과 대조해 기록했다 | 원고 여섯 편 및 이전 로컬 모델 비교 보관 |
| **Discovery Studio Visualizer 구조 확인** | 배치 1과 10을 같은 시선·배율의 공간채움(CPK) 모형으로 저장했다. 두 배치 모두 지정한 원자 쌍 5개와 가운데 산소에서 두 에터 산소까지의 거리를 측정했다 | DS 2025 측정·그림 완료 |
| **β-이성질체 역합성 탐색** | 조건 모델에만 묻던 질문을 경로 모델에도 물었다. 표적만 바꾸고 정책·재고·시드·반복을 고정해 저장 경로를 12쌍으로 교차 비교했다 | 완료 |
| **MOPAC 용매 유전율 재계산** | 기체상에서만 최적화했던 구조에 에탄올 유전율을 적용해 민감도를 시험했다. ε=24.5로 구조를 완화해 서열이 바뀌는지 확인했고, `PKA EPS` 동시 지정 시 78.4로 바뀌는 동작도 함께 기록했다 | 완료 |
| **수율 모델의 학습 범위와 시험 오차** | 학습 525건에 대한 최근접 Tanimoto 유사도를 구하고, 시험 225건의 실측·예측 수율로 학습 지문 일치 여부에 따른 평균 절대 오차를 비교했다 | 완료 |
| **생성물을 가린 정방향 예측** | 반응물만 넣은 A2·R5와 문헌 대조에서 1위 구조와 목표물의 순위를 확인했다. 독립 실행 두 번에서 15개 후보와 점수가 모두 일치했다 | ReactionT5v2 실행·구조 대조 완료 |
| **특허 실측 수율과 재계산** | 같은 구아이페네신 합성 단계의 두 실시예를 두 수율 모델에 넣었다. 특허의 혼합물 분석 수율과 정제 후 분리 수율을 구별했다 | 실시예 2건과 모델 출력 4개 대조 |
| **β-불순물이 생긴 시점** | 제조 중 불순물 분리 연구와 완성 약물의 가수분해 연구를 읽고, 반응 중 시료·후처리 전후·순수 표준에서 어떤 변화를 측정할지 정했다 | 문헌 대조 완료, HPLC 실험은 제안 |
| **경로 탐색의 시드 대조** | 같은 표적·설정에서 시드만 7·13으로 바꿔 두 번 더 탐색했다. 세 시드의 완결 경로와 최상위 경로가 일치했고, 난수가 실제로 소비된 것도 기록했다 | 완료 |
| **설치 문서 재현 시험** | 문서만 보고 새 Python 3.11 환경을 구축해 두 군데서 멈추는 것을 확인하고 고쳤다(pyarrow 핀 누락, DLL 적재 순서) | 완료, 문서 반영 |
| **분해 조건과 합성 조건의 중첩** | 보고된 가수분해 조건과 R5 조건 후보 9개를 매질·염기·온도 세 축으로 대조했다 | 완료 |
| **ΔpKa와 방법 오차 대조** | 두 자리의 pKa 차이를 개발자가 공표한 단일 자리 오차와 견주고, 두 자리 오차의 상관이 미상임을 밝혔다 | 완료 |
| **근거의 독립성 검증** | 역합성 템플릿 해시와 특허 추출 반응 374만 건으로 보호기 전략·문헌 관찰이 서로 독립인지 확인했다 | 완료 |
| **위치선택성 양성 대조** | 정답과 성공 기준을 미리 등록하고 문헌에 답이 있는 다이올 2건을 정방향 모델에 넣었다 | 완료, 1위 적중 0/2 |
| **특허 위치선택성 50건 벤치마크(표 18)** | 등록특허 180만 건에서 7개 유형 50건을 사전 등록해 단순 규칙·원거리 F 섭동과 대조했다 | 완료, 자리 49/50 · 완전구조 43/50 · F 섭동 41/41 |
| **검증기 민감도 및 귀속 오류 시험(표 19–20)** | 수치 오류 20건과 숫자를 그대로 둔 귀속·분모 오류 7건을 분리 주입해 검출 경계를 측정했다 | 완료, 수치 20/20 · 귀속/분모 2/7 |
| **클로르페네신 카바메이트 근연 대조(표 27)** | *o*-OMe를 *p*-Cl로 바꾼 근연 약물에 전 스택을 재실행해 모델별 치환기 민감도와 공통 결함을 구분했다 | 완료, 8절 표 27 반영 |
| **Solar Pro 4 본문 생성** | Upstage의 실제 응답과 입력 해시를 보관했다. PDF 17쪽·Word 17쪽, 그림 19개·표 29개, 불일치 0건과 문체 위반 0건을 확인했다 | 완료 |
| **표기 교정 규칙의 중복 치환** | 인쇄본 10쪽에 `Zhang 등의 Zhang 등의`가 나와 원인을 추적했다. Solar 원문이 이미 저자 이름을 붙여 써서 교정 규칙이 접두어를 한 번 더 얹고 있었다. 규칙을 지우고 저장된 응답으로 다시 조판했다. 숫자를 바꾸지 않는 오류라 `check_numbers.py`는 잡지 못했고, 이는 보고서 6절이 밝힌 수치 검증기의 적용 범위와 같은 사례다 | 재조판 완료 · 불일치 0건 유지 |

</details>
