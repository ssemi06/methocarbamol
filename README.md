# 같은 분자량, 다른 결합 위치 — AI가 제안한 메토카르바몰 합성 경로의 위치선택성

**연구 질문**　AI가 제안한 경로에서 카바메이트의 위치는 어느 단계에 정해지며, 추천 조건은 그 선택을 얼마나 설명하는가? 구아이페네신 골격을 따로 비교할 때는 목표물과 위치이성질체를 각각 입력해 추천 조건이 달라지는지도 살핀다.

메토카르바몰 라세미체를 표적으로 사용한다. 같은 분자식을 갖는 두 생성물을 구조로 비교하고, 모델이 실제로 찾은 경로에서 어느 결합이 새로 생기는지 추적한다.

![구아이페네신, 목표 약물, β-위치이성질체의 구조 비교. 파랑은 말단 산소, 주황은 가운데 산소.](report/review/figures/structures.png)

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
- **수율**은 이 개환 단계에서 Yield-BERT가 14.99%, DRFP 기반 회귀가 40.55%를 출력했다. 두 모델의 학습 반응군과 다른 변환이어서 실험 수율로 채택할 수 없다. 두 모델 모두 학습 반응군 내 대조 자료도 실행했다. [Yield-BERT 원본](results/methocarbamol/raw/predictions/yieldbert.json) · [DRFP 회귀 원본](results/methocarbamol/raw/predictions/drfp.json)
- **MOPAC PM6**에서 구아이페네신 O–H 두 자리의 pKa 차이는 시작 배치별로 0.226, 2.245, 0.186이었다. 세 배치에서 가운데 O–H의 계산 pKa가 작았지만 그 차이가 일정하지 않다. 실제 SynthEx 단계의 친핵체 전구체인 구아이아콜도 따로 계산했다. [구아이페네신](results/methocarbamol/raw/mopac/guaifenesin/summary.json) · [구아이아콜](results/methocarbamol/raw/mopac/guaiacol/summary.json)
- **EPI Suite와 3D** 분석은 온도에서의 상태와 접근 방향을 각각 다룬다. 예를 들어 EPI의 메토카르바몰 추정 녹는점은 120.5 °C이고 같은 DB의 수록값은 92 °C다. 글리시딜 카바메이트의 여섯 배치에서 말단 탄소 쪽의 접근 공간이 더 컸다. 거리는 RDKit로 계산했고 SDF도 제공한다. [EPI 원본 요약](results/methocarbamol/raw/physical/summary.csv) · [3D 거리](results/methocarbamol/raw/physical/epoxide-approach.csv) · [3D 구조 파일](results/methocarbamol/raw/physical/epoxide-conformers.sdf)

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

| 입력 | 반응 SMILES |
|---|---|
| 목표물 | `COc1ccccc1OCC(O)CO>>COc1ccccc1OCC(O)COC(N)=O` |
| 위치이성질체 | `COc1ccccc1OCC(O)CO>>COc1ccccc1OCC(OC(N)=O)CO` |

이 두 입력은 카바모일기를 공급하는 반응물을 생략한 **입력 민감도 시험**이다. 두 결과에서 상위 3개 조합과 순위가 얼마나 겹치는지 기록한다. 해석 범위는 이 두 입력과 실행한 설정까지다. 반응물의 원자가 보존되는 실제 경로 단계에는 따로 조건 모델을 적용한다.

## 주제 선정 당시의 모델별 분석 계획

| 단계 | 도구 | 기록하고 비교할 내용 |
|---|---|---|
| 합성 경로 | [AiZynthFinder](https://github.com/MolecularAI/aizynthfinder) · [SynThex](https://github.com/schwallergroup/synthex/tree/submission) | **먼저 `target_in_original_stock`과 기본 설정(USPTO 정책, ZINC 재고)의 경로 깊이를 기록한다.** 구아이페네신이 재고에 있으면 최상위 경로가 1단계로 끝날 수 있다. 그때는 구아이페네신을 재고에서 빼고 재탐색해 구아이아콜 + 에피클로로히드린·글리시딜 계열의 다단계 경로가 나오는지 확인하고, 바꾼 설정을 그대로 적는다. 기본 설정 결과와 변경 설정 결과를 **둘 다** 남긴다. |
| 합성 조건 | [ASKCOS](https://gitlab.com/mlpds_mit/askcosv2/context_recommender) · [Parrot](https://github.com/wangxr0526/Parrot) | **두 모델 모두**에 위 표의 두 반응 SMILES를 각각 입력한다. 상위 3개 조건의 용매·시약을 나란히 비교하고 온도는 실제 출력된 경우에만 단위와 함께 기록한다(ASKCOS는 켈빈, Parrot 공개 USPTO 설정은 온도를 내지 않는다). 다단계 경로를 채택했다면 나머지 단계에도 같은 절차를 적용한다. |
| 수율 | [Yield-BERT](https://github.com/rxn4chemistry/rxn_yields) · [DRFP](https://github.com/reymond-group/drfp) 기반 회귀 | 대상 반응과 학습 반응군을 먼저 비교한다. 카바모일화는 두 모델의 학습 범위 밖일 가능성이 높으므로, **학습 범위 안의 대조 반응을 같은 설정으로 함께 실행해** 범위 안에서의 오차와 나란히 제시한다. 그래야 "범위 밖"이 추정이 아니라 측정한 비교가 된다. DRFP 자체는 지문이므로 사용한 회귀 모델을 함께 명시하고, 학습 범위 밖의 숫자를 검증된 수율로 제시하지 않는다. |

**실패도 결과로 남긴다.** SynThex를 포함해 시도한 모델별로 버전, 입력, 실행 설정, 원본 출력 또는 오류 메시지를 남긴다. `실행 오류`, `정상 종료했으나 경로 미발견`, `출력은 있으나 학습 범위 밖`을 구분하고, 로그로 확인하지 못한 원인은 추정이라고 표시한다.

**목표물 선택 결과.** 처음에는 다단계 경로가 없을 경우 구아이페네신으로 전환하는 방안도 검토했다. 실제로는 메토카르바몰까지 이어지는 기본 재고 경로와 구아이페네신을 거치는 비교 경로가 모두 나와 메토카르바몰을 유지했다.

## 가산점 분석에서 확인할 질문

- **EPI Suite — 추천 온도에서 물질은 어떤 상태인가?** 반응물의 녹는점·끓는점과 용매의 상압 끓는점을 추천 온도와 나란히 놓고, 실측값과 추정값을 구분한다. 녹는점 아래에서도 고체는 용매에 녹을 수 있다. 추천 온도가 용매의 끓는점을 넘으면 가압이나 용매 교체가 필요하다는 뜻이므로 그 충돌을 표에 명시한다. 구아이페네신의 –OH와 에터 산소가 추천 용매와 어떤 수소 결합을 할 수 있는지 살펴보되, 구조만 보고 실제 용해도를 단정하지 않는다.
- **MOPAC — 어느 O–H의 수소가 더 쉽게 떨어질 수 있는가?** 구아이페네신의 두 O–H에 대해 같은 PM6 설정에서 pKa를 비교한다. 1차·2차 알코올의 pKa 차이는 작으므로 **계산된 차이가 방법의 오차 범위 안이면 "산성도만으로는 두 자리를 구별할 수 없다"가 이 분석의 결론**이다. 이 경우 입체 접근성이 주된 근거가 된다. 모델이 염기를 추천했다면 비교 가능한 용매 기준에서 그 짝산의 pKa도 검토한다. 산성도 차이는 탈양성자화에 관한 근거이지 두 생성물의 비율이 아니다.
- **Discovery Studio Visualizer — 어느 산소 주변에 접근 공간이 더 많은가?** 여러 3D 배치에서 두 산소를 같은 색상 규칙으로 표시한다. 접근 방향을 가로막는 비결합 원자와 거리를 원자 번호·Å 단위로 남긴다. 한 장의 정지 구조를 반응 속도나 선택성의 증거로 삼지 않는다.
- **하네스 비교(선택) — 실행 환경만 바꿔도 결과가 같은가?** 동일한 skill 파일, 모델, 입력, 설정을 유지하고 OpenCode·Pi·Feynman 등에서 하네스만 바꾼다. 경로와 수치가 달라졌는지, 같은 결과의 서술만 달라졌는지 나누어 비교한다.

## 보고서 구성과 재현성

첫 그림은 구아이페네신의 **말단과 가운데 –OH를 서로 다른 색으로 표시한 두 갈래 구조도**로 구성한다. 실제 역합성 모델이 찾은 경로는 별도 그림으로 제시한다. 결론에서는 ① 약전·문헌으로 확인한 사실, ② 모델이 실제로 출력한 결과, ③ 실험 없이는 결정할 수 없는 선택성과 불순물 함량을 구분한다.

최종 제출물은 모델 출처와 재실행 방법을 포함한 **GitHub skill** 및 **최대 20쪽의 DOCX 또는 PDF 보고서**다. 최종 보고서는 **Solar Pro 4**가 skill을 읽어 생성한다. Word 메모에 남긴 그림·표·문체 피드백은 본문을 손으로 고치는 대신 skill 프롬프트에 반영한 뒤 보고서를 다시 생성한다.
