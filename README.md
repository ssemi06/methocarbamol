# 같은 분자량, 다른 결합 위치 — 메토카르바몰의 위치선택성은 AI 경로마다 어느 단계에서 정해지는가

[최종 보고서 PDF · 20쪽](report/final/report.pdf) · [최종 보고서 Word · 20쪽](report/final/report.docx) · [보고서 작성 스킬](skill/synthesis-report/SKILL.md)

### 이 저장소를 처음 여는 사람에게

| 보려는 것 | 위치 |
|---|---|
| 제출 보고서 (메토카르바몰) | [`report/final/`](report/final) — Solar Pro 4가 아래 스킬을 읽고 작성했다 |
| 교수자가 호출할 스킬 | [`skill/synthesis-report/SKILL.md`](skill/synthesis-report/SKILL.md) — 필수 모델 6종과 추가 정방향 모델의 저장소·실행 지침 |
| **다른 물질에서도 되는지** | [`report/reproduction/aspirin/`](report/reproduction/aspirin) — 아스피린을 새로 입력해 경로·조건·수율·보고서까지 생성한 결과 |
| 모델 원본 출력 | [`results/methocarbamol/raw/`](results/methocarbamol/raw) — 실행한 모든 모델의 입출력, 버전, 실패 기록 |
| 재현 절차 | 아래 "파일과 재현 방법" |

아스피린 재현에는 경로·조건·수율 모델만 적용했다. MOPAC·EPI Suite·3차원 구조·하네스 비교는 메토카르바몰에만 수행한 추가 분석이다.

이 아래는 메토카르바몰에서 얻은 결과와 그 해석이다.

**연구 질문**　AI가 제안한 경로에서 카바메이트의 위치는 어느 단계에 정해지는가? 그리고 그 단계가 달라지면 선택성을 설명하는 데 필요한 근거도 달라지는가?

메토카르바몰 라세미체를 표적으로 사용한다. 같은 분자식을 갖는 두 생성물을 구조로 비교하고, 모델이 실제로 찾은 경로에서 어느 결합이 새로 생기는지 추적한다.

실행 결과 **경로에 따라 위치가 확정되는 시점이 달랐고, 그에 따라 필요한 근거도 갈렸다.** 이 대비가 보고서의 뼈대다.

| 경로 | 카바메이트 위치가 정해지는 시점 | 남는 선택성 질문 | 그 질문에 답하는 분석 |
|---|---|---|---|
| A1 → A2 (AiZynthFinder 1순위) | **출발물질을 고르는 순간.** 알릴 카바메이트에 이미 카바메이트가 있다 | 에폭사이드의 **어느 탄소**가 공격받는가 | 글리시딜 카바메이트의 3D 접근 거리 |
| R5 (AiZynthFinder 5순위) | **마지막 단계.** 구아이페네신에 카바모일기를 붙인다 | 두 –OH 중 **어느 산소**가 반응하는가 | 구아이페네신 두 O–H의 PM6 pKa, 3D 접근 거리 |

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

**모델은 말단 O14를 벤질기로 보호한 상태에서 가운데 O12에 카바메이트를 도입하는 경로를 제안했다.** 이는 β-이성질체의 공동 최고점 두 경로 중 처음 저장된 5단계 경로다. 마지막에 벤질기를 제거하면 말단 O14가 다시 수산기가 된다. 이 설계는 말단이 먼저 반응하거나 가운데 자리와 경쟁할 가능성을 차단한다. 보호기 없는 구아이페네신에서 어느 쪽이 더 빨리 반응하는지는 자리별 초기 생성 속도를 측정해야 판단할 수 있다. [β 경로 그림](report/final/figures/comparison-route.png) · [β 원본 탐색](results/methocarbamol/raw/aizynth/comparisons/beta.json) · [12쌍의 구조·템플릿 대조](results/methocarbamol/raw/aizynth/comparisons/route-comparison.json)

### 생성물을 가리면 정방향 모델도 같은 약물을 찾는가?

공개 가중치와 토크나이저 버전을 고정한 ReactionT5v2에 A2와 R5의 반응물만 주었다. 정답과 경쟁 구조는 추론 전에 채점 파일에 별도로 저장했다. 생성물에 따라 추천한 조건이나 후처리 정보는 예측기에 넣지 않았다.

| 입력 | 모델이 제시한 1위 | 목표·경쟁 구조의 순위 |
|---|---|---|
| A2 · 글리시딜 카바메이트 + 구아이아콜 | 에폭사이드가 남은 구아이아콜 글리시딜 에터 | 메토카르바몰과 가운데 아릴 에터 경쟁 구조 모두 상위 5개 밖 |
| R5 · 구아이페네신 + 트리클로로아세틸 이소시아네이트 | 고리형 카바메이트(옥사졸리디논) | 메토카르바몰 3위. β와 두 N-트리클로로아세틸 부가체는 상위 5개 밖 |
| 특허 대조 · 글리시돌 + 구아이아콜, NaOH | 구아이페네신 | 실험에서 얻은 중간체 1위 |

정방향 모델이 문헌 대조의 생성물을 찾았어도 A2에서는 두 역합성 모델이 공통으로 제안한 약물을 재현하지 못했다. 이 세 입력은 모델의 제안과 선택성의 실험 근거를 구분하는 사례다. 학습 자료에 이들 반응이 포함됐는지는 확인하지 않았고, 후보 순위에서 생성 비율을 추정할 수 없다. [후보 구조 그림](report/final/figures/forward-products.png) · [사전 등록한 구조](results/methocarbamol/raw/forward/protocol.json) · [모델의 실제 입력과 15개 후보](results/methocarbamol/raw/forward/predictions.json) · [단계별 채점](results/methocarbamol/raw/forward/assessment.json) · [저자 코드](https://github.com/sagawatatsuya/ReactionT5v2)

### β-불순물의 검출 시점과 중간체 수율은 어떻게 검증했는가?

구아이페네신으로 메토카르바몰을 제조한 공정에서 Nemala 등은 β-이성질체를 분리해 구조를 확인했다. Pouli 등은 **이미 합성된 메토카르바몰**을 pH 8–10, 70–80 °C의 완충 수용액에 두고 HPLC로 시간별 농도를 측정했다. 그 조건에서는 가수분해가 주로 β-이성질체를 거쳐 구아이페네신으로 진행했다. 실제 추천 용매에서 β가 언제 생기는지는 아직 열려 있다. 보고서에는 반응 직후 시료, 같은 시료의 후처리 전후, 순수 메토카르바몰 표준을 비교하는 측정 설계를 실었다. [공정의 불순물 분리](https://japsonline.com/admin/php/uploads/3121_pdf.pdf) · [시간별 분해 실험](https://pubmed.ncbi.nlm.nih.gov/8046603/) · [시료 채취 설계와 문헌 근거](results/methocarbamol/raw/literature/crosscheck.json)

**5순위 경로 두 번째 단계**인 글리시돌·구아이아콜의 구아이페네신 합성은 US4390732A의 실시예와 반응물·생성물이 일치한다. NaOH를 사용한 실시예 1의 분석 수율은 93.8%였고, 같은 성분을 넣은 Yield-BERT와 DRFP 회귀 출력은 각각 17.30%, 42.28%였다. KOCN을 사용한 실시예 2는 같은 순서로 94.2%, 18.72%, 37.90%였다. 실측값과 모델 출력의 차이는 이 두 실시예에서 51.5~76.5%p였다. 실험 온도 90 °C는 회귀기 입력에 포함되지 않는다. 실시예 5의 82%는 첫 결정화 후의 분리 수율이다. 최종 약물 단계 A2와 R5의 실측 수율은 미확정이다. [특허 실시예 1·2·5](https://patents.google.com/patent/US4390732A/en) · [실제 모델 입출력](results/methocarbamol/raw/literature/guai-patent/) · [수율 대조 그림](report/final/figures/literature-yields.png)

## 파일과 재현 방법

교수자가 새 물질을 입력할 때는 저장소 루트에서 `skill/synthesis-report/SKILL.md`를 하네스에 읽힌 뒤 물질명 또는 SMILES를 지정한다. 사용 예시는 아래에 있다. 이미 제출된 메토카르바몰 원고는 인증 없이 다시 조판할 수 있다. 먼저 `python -m pip install -r skill/synthesis-report/scripts/report-requirements.txt`를 실행한 뒤, 새 출력 폴더를 지정한다.

```powershell
Copy-Item -LiteralPath report/final -Destination runs-final-replay -Recurse
python -X utf8 skill/synthesis-report/scripts/publish.py render --out runs-final-replay
python -X utf8 skill/synthesis-report/scripts/check_numbers.py --docx runs-final-replay/report.docx
```

[Solar에 전달한 스킬과 실행 근거](report/final/solar-request.json) · [Solar 집필 응답과 모델 ID](report/final/solar-response.json) · [Solar 편집 응답](report/final/solar-edit-response.json) · [메토카르바몰 예측 원본](results/methocarbamol/raw) · [구조별 물질명](results/methocarbamol/names.json)

Upstage 콘솔의 **Solar Pro 4**(`solar-pro4-260806`)가 스킬과 연구 근거를 읽고 본문을 썼고, 같은 모델이 초안을 편집했다. PDF 5–6쪽의 그림 10·표 5에서는 반응물만 보고 예측한 구조를, 7쪽의 그림 11·표 8에서는 A2의 조건별 수율 모델 출력을 확인할 수 있다. 8쪽 표 9는 단계별 실험 판단을 모았다. 9쪽에는 특허 중간체의 실측·예측 수율과 β-불순물의 생성 시점을 가릴 세 시료의 분석 설계를 함께 실었다. 추천 염기의 근거는 14쪽 표 19, 두 하네스의 원고 비교는 16쪽 표 21, 세부 조건 부록은 17쪽부터다. Word와 PDF는 각각 20쪽이며, 그림 18개·표 30개와 본문 수치 82곳·표 720셀을 점검했다. [최종 근거 묶음](report/final/evidence-bundle.json)

첫 Word 메모를 반영해 수율 판정을 절 앞에 놓고 가상 개환 생성물과 약전 불순물의 구조를 나란히 제시했다. 첫 Solar 응답에서 구조 그림 다섯 개가 빠져 스킬에서 절별 그림과 표를 배정했다. 두 번째 응답에서 수율·모델 설정 절에 집필 지시가 섞인 점을 수정해 세 번째 원고를 만들었다. [Word 검토 메모](report/feedback/round1.docx) · [첫 Solar 응답](report/feedback/solar-01/solar-response.json) · [두 번째 Solar 응답](report/feedback/solar-02/solar-response.json) · [초기 Word 검토본](report/review/review.docx) · [세 번째 원고](report/feedback/solar-03/report.docx)

네 번째 원고에서는 공동 최고 경로의 정방향 타당성과 β 경로의 보호기 해석을 보강했다. 다섯 번째 원고에서는 하네스가 같은 내용을 답했다는 점과 요청 형식을 놓쳤다는 점을 각각 설명했다. [네 번째 원고](report/feedback/solar-04/report.docx) · [다섯 번째 원고](report/feedback/solar-05/report.docx)

다섯 번째 원고의 가독성 메모에 따라 β 경로를 두 줄로 나누고 추천 온도와 용매 끓는점을 한 축에 표시했다. 다음 검토에서는 실제 추천 성분을 두 수율 모델에 넣고, 첫쪽의 카바모일기 명칭과 추천 염기의 수용액 근거를 보강했다. 스킬을 수정한 뒤 Solar가 다시 쓴 문장에서 본문을 구성하고 근거 표지를 실제 표·그림 번호로 바꿨다. [가독성 메모](report/feedback/readability.docx) · [제출 전 검토 메모](report/feedback/professor-review.docx) · [직전 원고](report/feedback/solar-09/report.docx) · [Solar 편집 요청](report/final/solar-edit-request.json)

보고서 작성 지침은 AAAlab Research Manuscript Harness의 원자료·조판 대조, Claude Scientific Writer의 주장과 출처 연결, Scientific Agent Skills의 동료검토·그림 가독성 원칙을 참고했다. 본문의 근거 표시는 Word와 PDF에서 같은 그림·표 번호로 바뀐다. 참고한 원문과 버전은 스킬의 작성 지침에 있다. [Solar Pro 4 작성 지침과 참고 출처](skill/synthesis-report/SKILL.md#solar-pro-4-작성-지침)

수업의 프로프라놀롤 예시 스킬을 따라 첫쪽에 경로·조건·수율을 요약했다. 5절에서는 같은 반응 단계의 조건 후보와 보고 가능한 수율을 한 행에서 읽을 수 있다. 6절은 모델의 실패와 시험 오차, 7절은 저장소 링크·버전·실행 결과를 담고 있다. 메토카르바몰의 물성과 3D 구조 등 추가 분석은 8절에 모았다.

다른 컴퓨터에서 저장된 근거로 검토본을 재생성하려면 저장소 루트에서 아래를 실행한다. 그림과 PDF에는 한글 글꼴이 필요하다. Windows의 맑은 고딕을 자동 인식하며, 다른 환경에서는 그림용 `SYNTHESIS_FONT`와 PDF용 TrueType 글꼴 `SYNTHESIS_PDF_FONT`를 지정할 수 있다.

```powershell
python -m pip install -r skill/synthesis-report/scripts/report-requirements.txt
python -X utf8 skill/synthesis-report/scripts/collect.py --study results/methocarbamol
python -X utf8 skill/synthesis-report/scripts/publish.py review --study results/methocarbamol --out report/review-new
python -X utf8 skill/synthesis-report/scripts/check_numbers.py --docx report/review-new/review.docx
python -X utf8 skill/synthesis-report/scripts/publish.py comments report/feedback/round1.docx
```

새 물질은 스킬을 호출한 뒤 물질명 또는 SMILES를 입력한다. 스킬에는 원본 모델 실행부터 보고서 생성까지 필요한 지침이 있다. 모델 파일은 용량이 크므로 각 모형의 공식 배포처에서 내려받는다. [AiZynthFinder](skill/synthesis-report/scripts/aizynth_setup.md) · [SynthEx](skill/synthesis-report/scripts/synthex/USAGE.md) · [조건과 수율](skill/synthesis-report/scripts/predict_usage.md) · [물성과 3D](skill/synthesis-report/scripts/physical.md)

스킬을 등록한 하네스에서는 `$synthesis-report 메토카르바몰. 저장된 모델 결과로 합성 경로·조건·수율을 비교하고, Upstage 콘솔의 Solar Pro 4로 최종 Word와 PDF를 작성해 줘.`라고 입력한다. 파일을 직접 읽는 하네스에서는 같은 요청에 `skill/synthesis-report/SKILL.md` 경로를 지정한다.

메토카르바몰 경로 탐색을 독립적으로 반복해 저장된 6개 경로의 구조·순서·점수가 일치했다. 별도 작업 폴더에서 아스피린 SMILES로 새 연구를 시작해 AiZynthFinder, ASKCOS v2 FP, Parrot, Yield-BERT, DRFP와 조건별 수율 입력을 실행했다. 같은 스킬을 받은 Solar Pro 4가 아스피린의 정방향 경로와 모델 한계를 담은 PDF 5쪽과 Word 6쪽을 생성했다. 재현 시험에는 이 PC에 설치한 모델과 캐시를 사용했다. [아스피린 모델 실행 원본](results/reproduction/aspirin) · [아스피린 PDF](report/reproduction/aspirin/report.pdf) · [Solar 요청·응답과 Word](report/reproduction/aspirin) · [메토카르바몰 경로 독립 재실행](results/methocarbamol/raw/aizynth/baseline_replay.json)

## 실제 실행에서 확인한 점

- **AiZynthFinder**는 기본 USPTO 정책·ZINC 재고로 찾은 120개 경로 중 13개를 재고 기준으로 완결했다. 저장된 1순위는 **알릴 카바메이트 → 글리시딜 카바메이트 → 메토카르바몰**의 2단계이며, 두 번째 단계는 아래 SynthEx 후보와 같다. 5순위는 구아이페네신을 거쳐 마지막에 카바메이트를 형성하는 3단계 비교 경로다. 원래 재고에 표적과 구아이페네신이 모두 없어 구아이페네신을 제외한 재탐색은 필요하지 않았다. **동점 2순위는 정방향 실험 후보에서 제외했다.** 첫 단계인 템플릿 26596은 아세톤과 자유 카바민산에서 글리시딜 카바메이트가 생긴다고 기록했다. 기재된 성분의 분자식 합은 C₄H₉NO₃ → C₄H₇NO₃이다. 중원자 수는 맞지만 단순 축합으로는 에폭사이드 형성과 수소 두 개의 차이를 설명하기 어렵다. 저온 얼음에서 자유 카바민산을 관측한 연구는 있어도 이 경로에 쓸 분리 시약의 조달·사용은 확인되지 않았다. 1·2순위의 `state score`는 똑같이 0.994039853898894였다. [기본 탐색 원본](results/methocarbamol/raw/aizynth/baseline.json) · [카바민산 관측 실험](https://doi.org/10.1021/acscentsci.3c01108)
- **SynthEx**는 글리시딜 카바메이트와 구아이아콜로부터 메토카르바몰로 이어지는 에폭사이드 개환 한 단계를 제안했다. 이 단계에서 생기는 결합은 아릴 에터다. 두 전구체의 재고가 확인되지 않았고 편집기가 6턴 안에 수정안을 내지 않아 최종 검토가 종료됐다. [예측 구조](results/methocarbamol/raw/synthex/routes.tree.json) · [체크포인트](results/methocarbamol/raw/synthex/manifest.json)
- **조건 모델**에서 개환 단계의 1순위는 수업용 ASKCOS v2 FP가 아세토나이트릴·탄산칼륨(63.8 °C), Parrot이 에탄올·수산화나트륨(온도 미제공), 공개 ASKCOS QUARC가 에탄올·트리에틸아민(20 °C 이상 30 °C 미만)이었다. 두 구조 시험 P1·P2의 상위 성분 조합 중 공통/전체는 v2 FP가 2/4, Parrot이 0/6, QUARC가 1/3이었다. 분모는 두 입력을 합쳐 중복을 제거한 조합 수다. [ASKCOS v2 FP](results/methocarbamol/raw/predictions/askcos.json) · [Parrot](results/methocarbamol/raw/predictions/parrot.json) · [QUARC](results/methocarbamol/raw/predictions/askcos_quarc.json) · [비교 원본](results/methocarbamol/raw/predictions/probe_overlap.json)
- **조건별 수율 모델 출력**은 같은 A2 반응식에 실제 1순위 성분을 추가해 얻었다. Yield-BERT와 DRFP 순서로, 추가 성분 없는 대조는 14.99%와 40.55%, ASKCOS v2 FP는 18.71%와 39.73%, QUARC는 21.98%와 40.39%, Parrot은 20.77%와 41.20%였다. 두 회귀기는 C–N 커플링으로 학습했다. A2는 에폭사이드 고리 열림이며 세 조건을 넣은 최대 지문 유사도도 0.0710~0.0909로 시험 최솟값 0.2192보다 낮다. 온도는 수율 회귀 입력에 쓰지 않았다. 세 단계와 전체 경로의 수율은 미확정이다. [조건별 입력·두 모델 응답·지문 대조](results/methocarbamol/raw/predictions/condition-yields) · [재실행 방법](skill/synthesis-report/scripts/predict_usage.md)
- **DRFP 시험 오차**는 학습 반응과 지문이 같은 80건에서 평균 15.87 %p, 일치하는 학습 지문이 없는 145건에서 평균 23.32 %p였다. **이 시험에서는 지문이 다른 그룹의 평균 절대 오차(MAE)가 7.45 %p 더 컸다.** 전체 225건의 MAE는 20.67 %p로, 학습 세트의 평균 수율을 모든 시험 반응에 적용한 기준선(26.28 %p)보다 5.61 %p 작았다. [시험별 유사도·실측 수율·예측 오차](results/methocarbamol/raw/predictions/drfp-domain.json)
- **MOPAC PM6**에서 pKa(O14)−pKa(O12)는 세 시작 배치에서 0.226, 2.245, 0.186이었다. 가운데 O12의 계산 pKa가 모두 더 작았고, 이 산소에 카바메이트가 붙으면 β-이성질체가 된다. 산성도 계산만으로 R5에서 말단 목표물이 우세할지를 설명하기 어렵다. A2에서 염기와 비교할 산성 자리는 다른 분자인 구아이아콜의 페놀성 O–H다. [구아이페네신](results/methocarbamol/raw/mopac/guaifenesin/summary.json) · [구아이아콜](results/methocarbamol/raw/mopac/guaiacol/summary.json)
- **EPI Suite**에서 메토카르바몰의 추정 녹는점은 120.5 °C, DB 수록값은 92 °C다. 용매에서는 추정값의 오차가 더 크고 **방향도 일정하지 않다.** 디클로로메탄은 추정 끓는점 105.5 °C에 수록값 40.0 °C로 추정값이 65.5 °C 높고, 메탄올은 추정 39.4 °C에 수록값 64.7 °C로 25.3 °C 낮다. 그래서 A1의 추천 온도 26.8 °C에서 디클로로메탄의 끓는점 여유는 추정값으로 약 79 °C, 수록값으로 13 °C가 된다. 메탄올은 R5의 Parrot 2순위이고 Parrot은 온도를 내지 않아 같은 대조를 할 수 없다. **추정값만으로 "추천 온도에서 끓는가"를 판단하면 두 용매에서 서로 반대 방향으로 틀린다.** 아세토나이트릴은 A2의 63.8 °C가 EPI의 압력 불명 수록값 59.6 °C를 넘지만 NIST 상압 끓는점 81.65 °C보다 낮다. [EPI 원본 요약](results/methocarbamol/raw/physical/summary.csv) · [NIST 아세토나이트릴](https://webbook.nist.gov/cgi/cbook.cgi?ID=C75058&Mask=4)
- **3D 접근 공간**에서 A2의 에폭사이드 말단 C7이 치환 C6보다 여섯 배치 모두 넓었다(중앙값 3.81 Å와 1.74 Å). R5의 구아이페네신은 말단 O14가 23개 배치 중 16개에서 더 넓었고, 나머지 7개에서는 가운데 O12가 더 넓었다(각 자리 중앙값 4.96 Å와 3.82 Å). **이 16:7은 에너지 순서와 부분적으로만 갈린다.** 2.20 kcal/mol 아래의 아홉 배치(0.00–1.54 kcal/mol)는 예외 없이 말단이 넓었고, 가운데가 넓은 일곱 배치는 모두 2.20 kcal/mol 이상이다. 그러나 그 위에서는 두 무리가 섞인다. 말단이 넓은 배치는 0.00–4.95 kcal/mol, 가운데가 넓은 배치는 2.20–4.68 kcal/mol에 걸쳐 있어 2.20–4.68 구간이 겹치고, 이 구간의 열네 배치 중 일곱은 여전히 말단이 넓다. 즉 에너지가 낮은 쪽에서만 분리되고 전체가 에너지로 나뉘지는 않는다. 볼츠만 가중은 하지 않았으므로 이 경향을 배치 분율로 환산하지 않는다. 탄소의 뒷면 접근과 중성 알코올 산소의 열린 방향을 각각 RDKit로 측정했다.
  - **왜 겹치는지는 DS로 잰 거리에 나타난다.** 최저 에너지 배치 1에서 가운데 O12의 수소는 메톡시 산소 O2를 향해 H⋯O 2.00 Å, O–H⋯O 150°에 있다. 분자 내 수소 결합의 기하 조건을 만족하는 접촉이며, 이 접힘이 배치를 안정화하는 동시에 가운데 산소를 고리 쪽으로 끌어당겨 접근 방향을 막는다. 가운데가 더 열린 배치 10에서는 같은 쌍의 O⋯O가 6.10 Å로 끊어져 있다. 같은 배치에서 측정된 나머지 접촉(O–H⋯O 110°, 114°, 115°)은 결합한 원자들의 기하에서 비롯한 근접이므로 수소 결합으로 세지 않았다. 이 계산은 MMFF94s 고립 분자 배치이고 추천 용매 중 에탄올·물은 수소 결합 주개이므로, 용액에서 이 접힘이 유지된다고 보지 않는다. [DS 측정 거리](results/methocarbamol/raw/physical/guaifenesin-3d/ds-monitor-distances.csv) [에폭사이드 거리](results/methocarbamol/raw/physical/epoxide-approach.csv) · [구아이페네신 배치별 거리](results/methocarbamol/raw/physical/guaifenesin-3d/rays.csv) · [구아이페네신 3D 구조](results/methocarbamol/raw/physical/guaifenesin-3d/conformers.sdf)

### 구아이페네신의 두 산소에 대해 각 근거가 보여 주는 것

메토카르바몰 경로 R5에서는 두 수산기가 모두 노출된 구아이페네신을 사용한다. β-이성질체의 벤질 보호 경로에서는 가운데 O12에 카바메이트를 도입할 때 말단 O14가 이미 보호돼 있다.

| 근거 | 관찰·계산 결과 | 이 결과로 알 수 있는 것 |
|---|---|---|
| β-이성질체 역합성 | 말단 O14를 벤질기로 보호한 상태에서 가운데 O12에 카바메이트를 도입한 뒤 탈보호 | 모델이 β-이성질체의 결합 위치를 만드는 방법 |
| 3D 접근 공간 | 23개 배치 중 16개에서 말단 O14 쪽이 더 넓었고, 7개에서는 가운데 O12 쪽이 더 넓었음 | 고립된 중성 구아이페네신에서 접근 공간이 배치에 따라 달라짐 |
| 문헌의 제조 공정 | β-이성질체를 공정 불순물로 분리하고 NMR로 가운데 산소의 결합 위치를 확인 | 해당 공정에서 실제로 생긴 불순물의 구조 |
| PM6 pKa | 세 시작 배치 모두 기체·COSMO 구조에서 가운데 O12의 계산 pKa가 더 낮았음 | 계산에 사용한 구조에서 가운데 O–H의 산성도가 더 높게 평가됨 |

에너지가 가장 낮은 아홉 배치에서는 말단 O14 쪽의 접근 공간이 모두 더 넓었다. PM6 계산에서는 에탄올 유전율을 넣어 구조를 완화한 뒤에도 가운데 O12의 pKa가 더 낮았다. 접근 공간과 산성도는 서로 다른 성질을 나타낸다. 두 자리의 반응 장벽과 PM6 pKa의 오차 범위는 이 연구에서 구하지 않았다. **R5에서 두 자리의 상대 반응성을 판단하려면 보호기 없는 구아이페네신을 같은 조건에서 반응시켜 위치이성질체별 초기 생성 속도를 비교해야 한다.**

가운데 O–H와 메톡시 산소 사이의 분자 내 수소 결합은 두 지표가 엇갈리는 이유 중 하나일 수 있다(RDKit 배치 1의 H⋯O 2.00 Å, 150°). PM6 산성도와 RDKit 접근 거리는 서로 다른 좌표 집합에서 얻었으므로 이 배치 하나로 인과관계를 확인할 수 없다.

**에탄올 유전율로 구조를 바꾼 결과.** 같은 세 시작 좌표에 ε=24.5를 적용했다. MOPAC 23.2.5는 `PKA EPS=24.5`를 함께 쓰면 78.4를 사용하므로, 먼저 `PM6 EPS=24.5`로 구조를 완화한 다음 좌표를 고정해 기존과 같은 PKA 식을 적용했다. 기체상 구조에서도 같은 단일점 절차로 기존 여섯 값을 소수 셋째 자리까지 재현했다. R5에서 에탄올은 민감도 시험용 용매다. R5의 1순위 용매는 ASKCOS v2 FP에서 디클로로메탄, Parrot에서 테트라히드로푸란이었다. [MOPAC PKA 설명](https://openmopac.net/Manual/pka.html) · [23.2.5의 유전율 처리](https://github.com/openmopac/mopac/blob/v23.2.5/src/input/wrtkey.F90#L1417-L1432)

| 시작 배치 | 기체 구조 O12 | COSMO 구조 O12 | 기체 구조 O14 | COSMO 구조 O14 | O14−O12, 기체 → COSMO |
|---:|---:|---:|---:|---:|---:|
| 1 | 13.936 | 13.363 | 14.162 | 13.415 | +0.226 → +0.052 |
| 2 | 12.637 | 12.356 | 14.882 | 13.702 | +2.245 → +1.346 |
| 3 | 13.562 | 13.347 | 13.748 | 14.604 | +0.186 → +1.257 |

가운데 O12의 지표가 세 배치 모두 낮았다. 차이는 배치 1·2에서 줄고 3에서 커졌다. 기본 최적화는 세 번 모두 이동 반경 하한에서 멈췄다. MOPAC이 제시한 설정으로 반경 제한을 완화하자 차이가 각각 +0.088, +1.407, +1.304였다. 이때도 잔류 기울기가 남았다. 표는 용매 환경에서 구조를 바꾸었을 때의 민감도를 보여 준다. 에탄올 용액의 절대 pKa와 반응의 위치선택비는 미확정이다. [두 조건의 구조·수치와 원본 출력](results/methocarbamol/raw/mopac/guaifenesin/ethanol/)

**수율 학습 데이터와의 거리.** AstraZeneca C–N 커플링 공식 분할 1의 학습 525건을 고정하고, 각 대상 반응 및 시험 225건 각각에서 최대 DRFP Tanimoto 유사도를 구했다. A2(S1과 동일)는 **0.0526**(공통 6 / 합집합 114비트), A1은 0.1074, R5는 0.0903이었다. 시험 분포의 최솟값 **0.2192**, 중앙값 **0.8598**보다 세 단계 모두 낮았다. 학습 반응과 지문이 같은 시험 80건을 제외한 145건의 최근접 유사도 중앙값은 **0.6909**였다. 학습 지문에는 용매와 염기도 포함되므로 유사도에는 반응 종류와 입력 성분 차이가 함께 반영된다. [시험 분포 그림](report/final/figures/drfp-neighbours.png) · [225건 전체와 최근접 학습 행](results/methocarbamol/raw/predictions/drfp-domain.json)

## 왜 메토카르바몰인가?

[구아이페네신](https://pubchem.ncbi.nlm.nih.gov/compound/3516)의 말단 1차 –OH를 카바메이트로 바꾸면 근육이완제 [메토카르바몰](https://pubchem.ncbi.nlm.nih.gov/compound/4107)이 된다. 반면 가운데 2차 –OH가 바뀌면 분자식과 분자량은 같지만 연결 위치가 다른 물질이 된다. 따라서 목표 분자량과 일치한다는 사실만으로 원하는 자리가 반응했다고 판단할 수 없다.

| 구아이페네신에서 바뀐 자리 | 생성물 | SMILES | 품질관리에서의 의미 |
|---|---|---|---|
| 말단 `–CH₂OH` → `–CH₂O–C(=O)NH₂` | 메토카르바몰 | `COc1ccccc1OCC(O)COC(N)=O` | 목표 약물 |
| 가운데 `–CH(OH)–` → `–CH(O–C(=O)NH₂)–` | 메토카르바몰 위치이성질체 | `COc1ccccc1OCC(OC(N)=O)CO` | 약전에 등재된 유기 불순물 |

[USP–NF 메토카르바몰 모노그래프](https://doi.usp.org/USPNF/USPNF_M51200_04_01.html)의 [2025년판 공개 재록본, 유기 불순물 표 1](https://trungtamthuoc.com/usp-en/methocarbamol#4-impurities)은 가운데 –OH가 바뀐 위치이성질체(`Methocarbamol isomer`)를 구아이페네신과 **별도 항목**으로 관리한다. 이 표에서 위치이성질체의 허용 한도는 **0.05% 이하**다. 이는 원료의약품의 품질 기준이지, 특정 반응에서 그만큼 생성된다는 뜻이 아니다. [2025년 HPLC 연구](https://pubmed.ncbi.nlm.nih.gov/40399971/)는 메토카르바몰과 구아이페네신의 분리·정량 근거이며, 두 –OH의 반응 선택성을 측정한 연구는 아니다.

실제 제조 공정에서 β-위치이성질체가 분리됐고 NMR로 결합 위치가 확인됐다. 또 다른 문헌 경로에서는 두 –OH가 모두 고리형 탄산에스터 생성에 참여한다. 최종 카바메이트의 위치와 처음 반응하는 산소를 구별해야 하는 이유다. [공정 불순물 연구, 그림 2·3](https://japsonline.com/admin/php/uploads/3121_pdf.pdf) · [고리형 중간체를 이용한 합성 연구](https://doi.org/10.1016/j.tetasy.2007.05.019)

## 세 후보 비교

| 후보 | 보고서의 핵심 질문 | 선정 판단 |
|---|---|---|
| **메토카르바몰** | 원하는 –OH가 반응한다는 근거가 있는가? | **선정.** 비교 대상이 약전에 명시되어 있고, 비교할 두 자리가 **둘 다 O–H**라 PM6 pKa의 적용 범위와 맞으며, 산성도와 3차원 접근성이 같은 질문으로 모인다. |
| 에텐자미드 | 에터와 아마이드 중 어느 것을 먼저 형성하는 경로가 유리한가? | 구조와 경로 그림이 간결하다. 모델이 한 경로만 찾으면 나머지는 모델 결과가 아닌 문헌 비교안으로 제시해야 한다. |
| 덱스판테놀 | 합성 경로가 목표물의 입체배치까지 보존하는가? | 입체화학을 시각화하기 좋다. 다만 출력에서 입체 표기가 누락된 것과 실제 반응에서 입체배치가 소실된 것은 구별해야 한다. |

## 비교 설계: 두 생성물을 각각 입력한다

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

각 분수는 **상위 세 후보 중 공통 성분 조합 수 / 전체 고유 조합 수**다. 공급체를 넣었을 때 Parrot은 두 생성물에 테트라하이드로푸란, 메탄올, 디클로로메탄을 같은 순서로 냈다. ASKCOS v2 FP의 1순위는 목표물에서 디클로로메탄, β에서 테트라하이드로푸란으로 갈렸다. P1′은 R5와 같은 입력으로 세 모델 모두 R5의 조합 순위와 제공된 온도를 재현했다. 이 비교는 조건 추천의 입력 민감도를 측정하며 실험 생성물비는 미확정이다. [세 모델의 재실행 원본](results/methocarbamol/raw/predictions/donor) · [네 쌍의 비교](results/methocarbamol/raw/predictions/donor/comparison.json)

## 주제 선정 당시의 모델별 분석 계획

| 단계 | 도구 | 기록하고 비교할 내용 |
|---|---|---|
| 합성 경로 | [AiZynthFinder](https://github.com/MolecularAI/aizynthfinder) · [SynThex](https://github.com/schwallergroup/synthex/tree/submission) | **먼저 `target_in_original_stock`과 기본 설정(USPTO 정책, ZINC 재고)의 경로 깊이를 기록한다.** 구아이페네신이 재고에 있으면 최상위 경로가 1단계로 끝날 수 있다. 그때는 구아이페네신을 재고에서 빼고 재탐색해 구아이아콜 + 에피클로로히드린·글리시딜 계열의 다단계 경로가 나오는지 확인하고, 바꾼 설정을 그대로 적는다. 기본 설정 결과와 변경 설정 결과를 **둘 다** 남긴다. |
| 합성 조건 | [ASKCOS](https://gitlab.com/mlpds_mit/askcosv2/context_recommender) · [Parrot](https://github.com/wangxr0526/Parrot) | 두 모델에 같은 반응 SMILES를 입력해 상위 3개 용매·시약 조합을 비교한다. v2 FP의 온도는 원본 K와 변환한 °C, 공개 QUARC의 온도는 °C 구간으로 기록한다. Parrot 공개 USPTO 설정은 온도를 제공하지 않는다. |
| 수율 | [Yield-BERT](https://github.com/rxn4chemistry/rxn_yields) · [DRFP](https://github.com/reymond-group/drfp) 기반 회귀 | 대상 반응과 학습 반응군을 먼저 비교한다. 카바모일화는 두 모델의 학습 범위 밖일 가능성이 높으므로, **학습 범위 안의 대조 반응을 같은 설정으로 함께 실행해** 범위 안에서의 오차와 나란히 제시한다. 그래야 "범위 밖"이 추정이 아니라 측정한 비교가 된다. DRFP 자체는 지문이므로 사용한 회귀 모델을 함께 명시하고, 학습 범위 밖의 숫자를 검증된 수율로 제시하지 않는다. |

**실패도 결과로 남긴다.** SynThex를 포함해 시도한 모델별로 버전, 입력, 실행 설정, 원본 출력 또는 오류 메시지를 남긴다. `실행 오류`, `정상 종료했으나 경로 미발견`, `출력은 있으나 학습 범위 밖`을 구분하고, 로그로 확인하지 못한 원인은 추정이라고 표시한다.

**목표물 선택 결과.** 처음에는 다단계 경로가 없을 경우 구아이페네신으로 전환하는 방안도 검토했다. 실제로는 메토카르바몰까지 이어지는 기본 재고 경로와 구아이페네신을 거치는 비교 경로가 모두 나와 메토카르바몰을 유지했다.

## 가산점 분석에서 확인할 질문

- **EPI Suite — 추천 온도에서 물질은 어떤 상태인가?** 반응물의 녹는점과 용매의 상압 끓는점을 실제 추천 온도 옆에 놓고, 수록값과 추정값을 구분한다. 녹는점 아래의 고체도 용매에 녹을 수 있다. 추천 온도가 순수 용매의 상압 끓는점을 넘으면 압력·혼합물 조성·환류 조건을 확인해야 액상의 실제 온도를 판단할 수 있다. 구아이페네신의 –OH와 에터 산소는 용매와 수소 결합할 수 있으나, 용해도 판정에는 별도 자료가 필요하다.
- **MOPAC — 어느 O–H의 수소가 더 쉽게 떨어질 수 있는가?** 같은 PM6 설정에서 산성도의 방향과 초기 배치에 따른 변화를 확인한다. 3D 거리와 pKa는 서로 다른 성질을 측정하므로 두 값으로 지배적인 반응 요인이나 생성물비를 확정할 수 없다. 염기를 검토할 때는 같은 용매 척도에서 짝산의 pKa와 비교한다.
- **Discovery Studio Visualizer — 어느 산소 주변에 접근 공간이 더 많은가?** 배치 1과 10을 같은 방향에서 보고 말단 산소를 파랑, 가운데 산소를 주황으로 표시했다. 각 산소와 주변 중원자 사이의 거리를 DS에서 측정하고, 같은 배치에서 RDKit로 계산한 접근 방향의 빈 공간과 함께 제시했다.
- **하네스 비교(선택) — 실행 환경만 바꿔도 결과가 같은가?** 동일한 skill 파일, 모델, 입력, 설정을 유지하고 OpenCode·Pi·Feynman 등에서 하네스만 바꾼다. 경로와 수치가 달라졌는지, 같은 결과의 서술만 달라졌는지 나누어 비교한다.

## 피드백 반영 현황

| 할 일 | 이유 | 상태 |
|---|---|---|
| **구아이페네신 두 산소의 3D 접근 거리** | 중성 알코올 O의 두 접근 방향을 따로 정의했다. 23개 배치의 좌표·최근접 원자·거리와 그림을 보관했다 | RDKit 계산 완료 |
| **P1′·P2′ 재실행** | 공급체를 포함해 세 조건 모델을 새로 실행하고, 공급체 유무와 생성물 위치를 한 번에 하나씩 바꿔 비교했다 | 3개 모델 완료 |
| **하네스 비교** | 제출 스킬과 Solar Pro 4를 고정하고 OpenCode·Pi에서 각각 두 편을 집필했다. 네 편이 사전 점검 6/6이었고, 분자식과 경로의 비교 대상을 원문과 대조해 과학적 차이를 기록했다 | 원고 네 편 및 이전 로컬 모델 비교 보관 |
| **Discovery Studio Visualizer 구조 확인** | 배치 1과 10을 같은 시선·배율의 공간채움(CPK) 모형으로 저장했다. 두 배치 모두 지정한 원자 쌍 5개와 가운데 산소에서 두 에터 산소까지의 거리를 측정했다 | DS 2025 측정·그림 완료 |
| **β-이성질체 역합성 탐색** | 조건 모델에만 묻던 질문을 경로 모델에도 물었다. 표적만 바꾸고 정책·재고·시드·반복을 고정해 저장 경로를 12쌍으로 교차 비교했다 | 완료 |
| **MOPAC 용매 유전율 재계산** | 추천 용매가 에탄올·물인데 기체상 구조로만 비교하고 있었다. ε=24.5로 구조를 완화해 서열이 바뀌는지 확인했고, `PKA EPS` 동시 지정 시 78.4로 바뀌는 동작도 함께 기록했다 | 완료 |
| **수율 모델의 학습 범위와 시험 오차** | 학습 525건에 대한 최근접 Tanimoto 유사도를 구하고, 시험 225건의 실측·예측 수율로 학습 지문 일치 여부에 따른 평균 절대 오차를 비교했다 | 완료 |
| **생성물을 가린 정방향 예측** | 반응물만 넣은 A2·R5와 문헌 대조에서 1위 구조와 목표물의 순위를 확인했다. 독립 실행 두 번에서 15개 후보와 점수가 모두 일치했다 | ReactionT5v2 실행·구조 대조 완료 |
| **특허 실측 수율과 재계산** | 같은 구아이페네신 합성 단계의 두 실시예를 두 수율 모델에 넣었다. 특허의 혼합물 분석 수율과 정제 후 분리 수율을 구별했다 | 실시예 2건과 모델 출력 4개 대조 |
| **β-불순물이 생긴 시점** | 제조 중 불순물 분리 연구와 완성 약물의 가수분해 연구를 읽고, 반응 중 시료·후처리 전후·순수 표준에서 어떤 변화를 측정할지 정했다 | 문헌 대조 완료, HPLC 실험은 제안 |
| **Solar Pro 4 본문 생성** | Upstage의 실제 응답과 입력 해시를 보관했다. Word와 PDF에서 20쪽 제한과 도표 수를 확인했다 | 완료 |

### 구아이페네신 두 배치의 공간채움 모형

가운데 2차 알코올의 산소는 **주황 O3**, 말단 1차 알코올의 산소는 **파랑 O4**다. 두 그림은 C8–C9–C10 골격을 기준으로 시선과 배율을 맞췄다. 왼쪽은 최저 에너지 배치, 오른쪽은 에너지순으로 처음 가운데 산소 쪽의 접근 공간이 더 넓어진 배치다.

![구아이페네신 배치 1과 10의 공간채움 구조, 두 산소의 가상점 거리와 다섯 원자 쌍의 DS 측정값](report/review/figures/ds-guaifenesin-comparison.png)

배치 1에서는 말단 O4 쪽 가상점에서 가장 가까운 중원자까지 **4.97 Å**, 가운데 O3 쪽에서는 **3.41 Å**였다. 배치 10에서는 **가운데 3.93 Å**, **말단 3.62 Å**로 순서가 바뀌었다. 가상점은 각 산소에서 2.8 Å 떨어진 두 후보 중 주변 중원자와 더 멀리 떨어진 쪽을 택했다. 이 거리로 비교할 수 있는 것은 선택한 방향의 빈 공간까지다. [배치 1 원본 PNG](report/review/figures/ds-guaifenesin-conf01.png) · [배치 10 원본 PNG](report/review/figures/ds-guaifenesin-conf10.png) · [23개 배치의 RDKit 좌표와 거리](results/methocarbamol/raw/physical/guaifenesin-3d/rays.csv)

DS의 거리 모니터는 원자핵 사이의 거리를 잰다. 배치 1에서 O3의 3.0 Å 안에는 직접 결합하지 않은 중원자가 **5개** 있다. C10·C8·O4와 더불어 두 에터 산소 O1(2.897 Å)과 O2(2.899 Å)도 이 범위에 든다. O4에서는 C9(2.413 Å)와 O3(2.766 Å) 두 개다. O4에서 그다음 가까운 **탄소** C8은 3.774 Å에 있다. 배치 10에서 O3–O1은 6.096 Å, O3–O2는 3.663 Å로 늘어난다. [DS 원자 쌍별 측정 원본](results/methocarbamol/raw/physical/guaifenesin-3d/ds-monitor-distances.csv)

DS로 SDF를 처음 열면 가운데·말단 산소의 이름은 O12·O14다. 저장한 DS 장면에서는 그림에 맞춰 원소별로 번호를 붙였다. 두 장면에는 거리 모니터가 각각 7개씩 들어 있다. [배치 1 DS 장면](results/methocarbamol/raw/physical/guaifenesin-3d/ds-guaifenesin-conf01.dsv) · [배치 10 DS 장면](results/methocarbamol/raw/physical/guaifenesin-3d/ds-guaifenesin-conf10.dsv)

| 자리 | SDF·`rays.csv` 번호 | 저장한 DS 장면의 이름 |
|---|---|---|
| 가운데 2차 –OH 산소 | O12 | **O3** |
| 말단 1차 –OH 산소 | O14 | **O4** |
| 가운데 탄소 · 말단 탄소 | C11 · C13 | C9 · C10 |
| 아릴에터 쪽 CH₂ | C10 | C8 |
| 메톡시 산소 · 아릴에터 산소 | O2 · O9 | O1 · O2 |

**그림 재현.** Windows의 저장소 루트에서 다음 명령을 실행하면 Visualizer가 임시 폴더에서 두 SDF를 열어 다시 측정한다. PNG·DSV 두 쌍과 거리 CSV가 생기고, 비교판은 기존 `rays.csv`의 가상점 거리와 새 측정값을 사용한다. 이미 저장된 DS 그림으로 비교판만 만들 때는 `--render-with`와 실행 파일 경로를 생략한다. [두 SDF와 DS 스크립트](results/methocarbamol/raw/physical/guaifenesin-3d/)

```powershell
python -X utf8 results/methocarbamol/raw/physical/guaifenesin-3d/ds-comparison.py --render-with "C:\Program Files\BIOVIA\Discovery Studio 2025\bin\DiscoveryStudio2025.exe" --review-figures report/review/figures
```

### OpenCode와 Pi 비교

최신 제출 스킬과 같은 근거를 고정해 OpenCode와 Pi에서 Solar Pro 4 요약 원고를 각각 두 번 썼다. 네 편 모두 사전 기준 6/6을 충족했고 β-이성질체를 분자식 비교 대상으로 지목했다. 두 하네스 모두 두 번째 원고에서 붙는 카바모일 조각의 구조식에 연결 산소까지 포함했다. OpenCode 첫 원고와 Pi 두 번째 원고는 동일한 역합성 모델의 두 표적을 비교한 12쌍을 모델 간 비교라고 썼고, 나머지 두 편은 두 표적을 명시하지 않았다. 하네스가 붙인 시스템 지침이 같은 하네스의 두 회차를 포함해 네 번 모두 달라, 원고 차이를 하네스와 회차 중 하나에 귀속할 수 없다. [이번 원고 네 편과 응답 기록](results/methocarbamol/raw/harness/solar-writing-dec/) · [판정 기준과 근거](results/methocarbamol/raw/harness/solar-writing-dec/reading-audit.json) · [직전 스킬의 원고](results/methocarbamol/raw/harness/solar-writing/)

이전 스킬(커밋 `89c715c`)로는 로컬 Qwen2.5-1.5B-Instruct를 사용해 두 하네스의 자료 판독 결과를 비교했다. OpenCode 1.2.10과 Pi 0.73.1은 서로 다른 시스템 지침을 받았고 응답 해시는 일치했다. 두 답은 근거값을 포함했다.

별개로 **형식 준수에는 실패했다.** 요청한 네 필드의 정확 일치는 양쪽 모두 0/4다. 두 답이 지정한 키(`A2_carbon` 등) 대신 근거 자료의 구조를 그대로 복사했고 해석 문장도 생성하지 않았다. 정해진 형식을 놓친 원인은 이 단회 비교만으로 특정할 수 없다.

`comparison.json`의 요청 기록은 4건이다. OpenCode의 첫 요청이 CPU에서 응답 대기 240초에 도달해 자동 재요청됐고(두 요청의 사용자·시스템 해시는 각각 일치), 나머지 한 건은 Pi의 내부 추가 요청으로 `exact_shared_input`이 `false`다. 채점 대상은 각 CLI가 반환한 응답 한 건씩이다. 이 비교는 로컬 모델의 근거 판독 한 건을 다루며 일반적인 하네스 성능으로 확대하지 않는다. [OpenCode 응답](results/methocarbamol/raw/harness/opencode.txt) · [Pi 응답](results/methocarbamol/raw/harness/pi.txt) · [요청·판정 기록](results/methocarbamol/raw/harness/comparison.json) · [비교 재현 방법](skill/synthesis-report/scripts/harness.md)

## 보고서 구성과 재현성

첫 그림은 구아이페네신의 **말단과 가운데 –OH를 서로 다른 색으로 표시한 두 갈래 구조도**로 구성한다. 실제 역합성 모델이 찾은 경로는 별도 그림으로 제시한다. 결론에서는 ① 약전·문헌으로 확인한 사실, ② 모델이 실제로 출력한 결과, ③ 실험 없이는 결정할 수 없는 선택성과 불순물 함량을 구분한다.

최종 제출물은 모델 출처와 재실행 방법을 포함한 **GitHub skill** 및 **최대 20쪽의 DOCX 또는 PDF 보고서**다. 최종 보고서는 **Solar Pro 4**가 skill을 읽어 생성한다. Word 메모에 남긴 그림·표·문체 피드백은 본문을 손으로 고치는 대신 skill 프롬프트에 반영한 뒤 보고서를 다시 생성한다.

Upstage 콘솔에서 발급한 키를 환경 변수 `UPSTAGE_API_KEY`에 설정한 뒤 저장소 루트에서 아래 명령을 실행한다. 학교 AIMY 발급 키를 사용하는 경우에는 `AIMY_API_KEY`와 `--provider aimy`를 사용한다. 새 출력 폴더에는 작성 요청, Solar Pro 4의 응답·모델 ID, Word와 PDF가 함께 저장된다. [AIMY 키 관리](https://aimy.duksung.ac.kr/dashboard/developers?tab=keys) · [보고서 스킬](skill/synthesis-report/SKILL.md)

```powershell
python -X utf8 skill/synthesis-report/scripts/publish.py solar --provider upstage --study results/methocarbamol --out report/final-new
```

같은 원고를 다시 조판할 때는 `report/final` 폴더 전체를 새 폴더에 복사한 뒤 `python -X utf8 skill/synthesis-report/scripts/publish.py render --out <복사한 폴더>`를 실행한다. 저장된 집필·편집 응답과 그림의 해시를 확인한 뒤 Word와 PDF를 다시 만든다. 이 과정은 API 키 없이 실행할 수 있다.
