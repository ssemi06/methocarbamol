# 같은 분자량, 다른 결합 위치 — 메토카르바몰의 위치선택성은 AI 경로마다 어느 단계에서 정해지는가

**연구 질문**　AI가 제안한 경로에서 카바메이트의 위치는 어느 단계에 정해지는가? 그리고 그 단계가 달라지면 선택성을 설명하는 데 필요한 근거도 달라지는가?

메토카르바몰 라세미체를 표적으로 사용한다. 같은 분자식을 갖는 두 생성물을 구조로 비교하고, 모델이 실제로 찾은 경로에서 어느 결합이 새로 생기는지 추적한다.

실행 결과 **경로에 따라 위치가 확정되는 시점이 달랐고, 그에 따라 필요한 근거도 갈렸다.** 이 대비가 보고서의 뼈대다.

| 경로 | 카바메이트 위치가 정해지는 시점 | 남는 선택성 질문 | 그 질문에 답하는 분석 |
|---|---|---|---|
| A1 → A2 (AiZynthFinder 1순위) | **출발물질을 고르는 순간.** 알릴 카바메이트에 이미 카바메이트가 있다 | 에폭사이드의 **어느 탄소**가 공격받는가 | 글리시딜 카바메이트의 3D 접근 거리 |
| R5 (AiZynthFinder 5순위) | **마지막 단계.** 구아이페네신에 카바모일기를 붙인다 | 두 –OH 중 **어느 산소**가 반응하는가 | 구아이페네신 두 O–H의 PM6 pKa, 3D 접근 거리 |

두 경로는 같은 표적에 도달한다. A2에서 반대쪽 탄소가 공격받으면 아릴 에터의 위치가 바뀌고, R5에서 가운데 산소가 반응하면 카바메이트의 위치가 바뀐다. **약전 β-불순물과 직접 이어지는 것은 R5의 산소 선택이다.**

![구아이페네신, 목표 약물, β-위치이성질체의 구조 비교. 파랑은 말단 산소, 주황은 가운데 산소.](report/review/figures/structures.png)

경로 트리의 화살표는 출발물질에서 표적을 향한다. 5순위 트리에서는 글리시돌과 구아이페네신을 거쳐 맨 오른쪽에서 두 산소의 선택이 생긴다. [1순위 전체 경로](report/review/figures/tree-baseline.png) · [5순위 전체 경로](report/review/figures/tree-baseline-rank-5.png)

## 파일과 재현 방법

[Word 검토본](report/review/review.docx) · [PDF 검토본](report/review/review.pdf) · [교수님이 호출할 스킬](skill/synthesis-report/SKILL.md) · [메토카르바몰 원본 출력](results/methocarbamol/raw)

**검토본**은 실행자료를 Word·PDF로 조판한 문서다. 최종 본문을 작성하는 Solar Pro 4 단계는 마지막 확인을 위해 보류했다. [첫 Word 검토 메모](report/feedback/round1.docx)를 읽고 수율 판정을 먼저 제시하도록 스킬을 수정했으며, 가상 개환 생성물과 실제 약전 불순물을 나란히 그린 그림을 추가했다.

다른 컴퓨터에서 저장된 근거로 검토본을 재생성하려면 저장소 루트에서 아래를 실행한다. 그림과 PDF에는 한글 글꼴이 필요하다. Windows의 맑은 고딕을 자동 인식하며, 다른 환경에서는 그림용 `SYNTHESIS_FONT`와 PDF용 TrueType 글꼴 `SYNTHESIS_PDF_FONT`를 지정할 수 있다.

```powershell
python -m pip install -r skill/synthesis-report/scripts/report-requirements.txt
python -X utf8 skill/synthesis-report/scripts/collect.py --study results/methocarbamol
python -X utf8 skill/synthesis-report/scripts/publish.py review --study results/methocarbamol --out report/review-new
python -X utf8 skill/synthesis-report/scripts/publish.py comments report/feedback/round1.docx
```

새 물질은 스킬을 호출한 뒤 물질명 또는 SMILES를 입력한다. 스킬에는 원본 모델 실행부터 보고서 생성까지 필요한 지침이 있다. 모델 파일은 용량이 크므로 각 모형의 공식 배포처에서 내려받는다. [AiZynthFinder](skill/synthesis-report/scripts/aizynth_setup.md) · [SynthEx](skill/synthesis-report/scripts/synthex/USAGE.md) · [조건과 수율](skill/synthesis-report/scripts/predict_usage.md) · [물성과 3D](skill/synthesis-report/scripts/physical.md)

재현 점검에서 메토카르바몰 기본 탐색을 별도 프로세스로 반복해 저장된 6개 경로의 구조·순서·점수가 일치함을 확인했다. 별도 폴더에 아스피린을 입력한 시험에서도 경로 탐색, ASKCOS v2 FP 조건 3개, 검토용 DOCX·PDF 생성까지 확인했다. [메토카르바몰 독립 재실행](results/methocarbamol/raw/aizynth/baseline_replay.json)

## 실제 실행에서 확인한 점

- **AiZynthFinder**는 기본 USPTO 정책·ZINC 재고로 찾은 120개 경로 중 13개를 재고 기준으로 완결했다. 저장된 1순위는 **알릴 카바메이트 → 글리시딜 카바메이트 → 메토카르바몰**의 2단계이며, 두 번째 단계는 아래 SynthEx 후보와 같다. 5순위는 구아이페네신을 거쳐 마지막에 카바메이트를 형성하는 3단계 비교 경로다. 원래 재고에 표적과 구아이페네신이 모두 없어 구아이페네신을 제외한 재탐색은 필요하지 않았다. [기본 탐색 원본](results/methocarbamol/raw/aizynth/baseline.json)
- **SynthEx**는 글리시딜 카바메이트와 구아이아콜로부터 메토카르바몰로 이어지는 에폭사이드 개환 한 단계를 제안했다. 이 단계에서 생기는 결합은 아릴 에터다. 두 전구체의 재고가 확인되지 않았고 편집기가 6턴 안에 수정안을 내지 않아 최종 검토가 종료됐다. [예측 구조](results/methocarbamol/raw/synthex/routes.tree.json) · [체크포인트](results/methocarbamol/raw/synthex/manifest.json)
- **조건 모델**에서 개환 단계의 1순위는 수업용 ASKCOS v2 FP가 아세토나이트릴·탄산칼륨(63.8 °C), Parrot이 에탄올·수산화나트륨(온도 미제공), 공개 ASKCOS QUARC가 에탄올·트리에틸아민(20 °C 이상 30 °C 미만)이었다. 두 구조 시험 P1·P2의 상위 성분 조합 중 공통/전체는 v2 FP가 2/4, Parrot이 0/6, QUARC가 1/3이었다. 분모는 두 입력을 합쳐 중복을 제거한 조합 수다. [ASKCOS v2 FP](results/methocarbamol/raw/predictions/askcos.json) · [Parrot](results/methocarbamol/raw/predictions/parrot.json) · [QUARC](results/methocarbamol/raw/predictions/askcos_quarc.json) · [비교 원본](results/methocarbamol/raw/predictions/probe_overlap.json)
- **수율**은 세 단계 모두 미확정이다. 개환 단계 A2에서 Yield-BERT는 14.99%, DRFP 회귀는 40.55%를 출력했으나 두 모델의 학습 반응군과 다르다. 학습 반응군에서 따로 고른 Yield-BERT 대조 세 건 중 세 번째는 예측 56.70%, 실측 27.05%로 원시값에서 계산한 절대 오차가 29.66 %p였다. DRFP의 시험 225건에서 평균 절대 오차(MAE)는 20.67 %p로, 학습 평균만 예측하는 기준선(26.28 %p)보다 5.61 %p 작았다. 이 오차를 A2의 예상 오차로 환산할 근거는 없다. [Yield-BERT 원본](results/methocarbamol/raw/predictions/yieldbert.json) · [DRFP 회귀 원본](results/methocarbamol/raw/predictions/drfp.json)
- **MOPAC PM6**에서 pKa(O14)−pKa(O12)는 세 시작 배치에서 0.226, 2.245, 0.186이었다. 가운데 O12의 계산 pKa가 모두 더 작았고, 이 산소에 카바메이트가 붙으면 β-이성질체가 된다. 산성도 계산만으로 R5에서 말단 목표물이 우세할지를 설명하기 어렵다. A2에서 염기와 비교할 산성 자리는 다른 분자인 구아이아콜의 페놀성 O–H다. [구아이페네신](results/methocarbamol/raw/mopac/guaifenesin/summary.json) · [구아이아콜](results/methocarbamol/raw/mopac/guaiacol/summary.json)
- **EPI Suite**에서 메토카르바몰의 추정 녹는점은 120.5 °C, DB 수록값은 92 °C다. 디클로로메탄의 A1 추천 온도 26.8 °C는 추정 끓는점 105.5 °C와 수록값 40.0 °C보다 모두 낮지만, 끓는점까지의 여유가 약 79 °C에서 13 °C로 줄어든다. 메탄올은 R5의 Parrot 2순위로 온도가 미제공이다. 아세토나이트릴은 A2의 63.8 °C가 EPI의 압력 불명 수록값 59.6 °C를 넘지만 NIST 상압 끓는점 81.65 °C보다 낮다. [EPI 원본 요약](results/methocarbamol/raw/physical/summary.csv) · [NIST 아세토나이트릴](https://webbook.nist.gov/cgi/cbook.cgi?ID=C75058&Mask=4)
- **3D 접근 공간**에서 A2의 에폭사이드 말단 C7이 치환 C6보다 여섯 배치 모두 넓었다(중앙값 3.81 Å와 1.74 Å). R5의 구아이페네신은 말단 O14가 23개 배치 중 16개에서 더 넓었고, 나머지 7개에서는 가운데 O12가 더 넓었다(각 자리 중앙값 4.96 Å와 3.82 Å). 탄소의 뒷면 접근과 중성 알코올 산소의 열린 방향을 각각 RDKit로 측정했다. [에폭사이드 거리](results/methocarbamol/raw/physical/epoxide-approach.csv) · [구아이페네신 배치별 거리](results/methocarbamol/raw/physical/guaifenesin-3d/rays.csv) · [구아이페네신 3D 구조](results/methocarbamol/raw/physical/guaifenesin-3d/conformers.sdf)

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
- **Discovery Studio Visualizer — 어느 산소 주변에 접근 공간이 더 많은가?** 여러 3D 배치에서 두 산소를 같은 색상 규칙으로 표시한다. 접근 방향을 가로막는 비결합 원자와 거리를 원자 번호·Å 단위로 남긴다. 한 장의 정지 구조를 반응 속도나 선택성의 증거로 삼지 않는다.
- **하네스 비교(선택) — 실행 환경만 바꿔도 결과가 같은가?** 동일한 skill 파일, 모델, 입력, 설정을 유지하고 OpenCode·Pi·Feynman 등에서 하네스만 바꾼다. 경로와 수치가 달라졌는지, 같은 결과의 서술만 달라졌는지 나누어 비교한다.

## 피드백 반영 현황

| 할 일 | 이유 | 상태 |
|---|---|---|
| **구아이페네신 두 산소의 3D 접근 거리** | 중성 알코올 O의 두 접근 방향을 따로 정의했다. 23개 배치의 좌표·최근접 원자·거리와 그림을 보관했다 | RDKit 계산 완료 |
| **P1′·P2′ 재실행** | 공급체를 포함해 세 조건 모델을 새로 실행하고, 공급체 유무와 생성물 위치를 한 번에 하나씩 바꿔 비교했다 | 3개 모델 완료 |
| **하네스 비교** | 같은 스킬·근거·로컬 Qwen2.5-1.5B-Instruct로 OpenCode와 Pi에서 한 번씩 근거 판독 과제를 실행했다. 두 답이 동일했고 지정 필드는 모두 누락됐다 | 사전 검토 비교 완료 |
| **Solar Pro 4 본문 생성** | 검토본까지만 작성했다. 최종 본문은 스킬을 읽은 Solar Pro 4가 쓴다 | 보류 |

OpenCode 1.2.10과 Pi 0.73.1의 응답은 바이트 단위로 일치했다. 두 답 모두 C7·O12, 공통 3개/전체 3개와 채택 수율 미확정을 원래 자료 형식으로 복사했다. 요청한 네 필드의 정확 일치는 양쪽 모두 0/4였고, 해석 문장도 생성하지 않았다. 이 비교는 로컬 모델의 근거 판독 한 건을 다룬다. [OpenCode 응답](results/methocarbamol/raw/harness/opencode.txt) · [Pi 응답](results/methocarbamol/raw/harness/pi.txt) · [요청·판정 기록](results/methocarbamol/raw/harness/comparison.json) · [비교 재현 방법](skill/synthesis-report/scripts/harness.md)

## 보고서 구성과 재현성

첫 그림은 구아이페네신의 **말단과 가운데 –OH를 서로 다른 색으로 표시한 두 갈래 구조도**로 구성한다. 실제 역합성 모델이 찾은 경로는 별도 그림으로 제시한다. 결론에서는 ① 약전·문헌으로 확인한 사실, ② 모델이 실제로 출력한 결과, ③ 실험 없이는 결정할 수 없는 선택성과 불순물 함량을 구분한다.

최종 제출물은 모델 출처와 재실행 방법을 포함한 **GitHub skill** 및 **최대 20쪽의 DOCX 또는 PDF 보고서**다. 최종 보고서는 **Solar Pro 4**가 skill을 읽어 생성한다. Word 메모에 남긴 그림·표·문체 피드백은 본문을 손으로 고치는 대신 skill 프롬프트에 반영한 뒤 보고서를 다시 생성한다.
