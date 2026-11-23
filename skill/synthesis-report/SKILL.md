---
name: synthesis-report
description: 물질명 또는 SMILES로 약물 합성 경로를 탐색하고 단계별 조건·수율을 비교해, 구조식과 원본 출력에 근거한 한국어 Word/PDF 보고서를 작성한다.
---

# 합성 경로와 반응조건 보고서

입력한 물질의 합성 경로, 각 단계의 조건과 수율, 모델들이 지지하는 결론을 연결한다. 최종 제출용 본문은 Solar Pro 4가 이 파일과 해당 물질의 실행 근거를 읽고 작성한다. 사용자가 검토 자료까지만 요청했으면 `review`에서 마친다.

## 입력에서 경로까지

1. 이름만 받으면 PubChem 또는 약전에서 구조와 입체화학을 확인한다. 염·이성질체가 여럿이고 표적이 모호하면 후보를 보여 준다. 저장소 루트를 기준으로 새 `results/<물질>/input.json`에 `name`, `smiles`, `question`, `stereochemistry`, `source`를 기록한다. 비교 물질·문헌이 있으면 선택적으로 `comparison`, `references`를 둔다. 메토카르바몰 입력은 한 가지 사용 예다. 다른 물질에 예시의 수치·구조·결론을 복사하지 않는다.
2. [AiZynthFinder 실행 안내](scripts/aizynth_setup.md)에 따라 공개 정책과 재고로 탐색한다. 기본 재고에서 표적 자체의 포함 여부와 말단의 재고 상태를 확인한다. 재고를 바꾼 탐색에는 별도 출력 이름을 붙인다. [SynthEx 실행 안내](scripts/synthex/USAGE.md)에 따라 같은 표적을 탐색하고 체크포인트를 검증한다. 마지막 검토가 실패했더라도 앞 단계의 검증된 구조는 ‘후보’로 보고할 수 있다. Critic의 의견, 화학적 구조 검증, 재고 기록, 실험 성공은 각각의 근거를 적는다. [AiZynthFinder](https://github.com/MolecularAI/aizynthfinder) · [SynthEx submission](https://github.com/schwallergroup/synthex/tree/submission)
3. 대표 경로의 반응을 정방향으로 옮긴다. 가능한 경우 출발물질까지 재고가 확인된 경로를 우선하고, 다른 모델이 제안한 핵심 단계도 비교한다. 원자료에서 반응물의 순서를 포함한 반응 SMILES를 가져와 단계 ID로 연결한다. 단계가 없으면 문헌 비교안의 출처를 명시하고 모델이 해당 경로를 예측했다고 쓰지 않는다.

입력 파일을 새로 생성할 때는 `python skill/synthesis-report/scripts/study.py init --study results/<물질> --name "<이름>" --smiles "<확인된 구조>" --source "<구조 출처>"`를 사용한다. 필요하면 입체화학과 선택 근거를 추가한다. 탐색 후 `study.py steps --study results/<물질> --out results/<물질>/raw/predictions/inputs.json`을 실행하면 저장된 1순위 경로의 정방향 단계를 추출한다. 단계별 반응군과 학습 조건의 포함 여부를 검토한 뒤 수율 실행기에 넘긴다.

## 단계별 조건·수율

각 정방향 단계를 `raw/predictions/inputs.json`의 `reactions` 목록에 넣는다. 각 항목은 `id`, `kind`, `source`, `reaction_smiles`, `reaction_class`, `matches_buchwald_hartwig`, `contains_training_conditions`를 갖는다. 재현 명령과 모델 환경은 [조건·수율 실행 안내](scripts/predict_usage.md)를 따른다. 대상 단계와 별도로 생성물만 바꾼 시험은 `kind: structure_probe`로 표시한다.

- ASKCOS와 Parrot에 동일한 반응을 입력해 각각 상위 세 조건을 저장한다. 조건 조합 전체가 얼마나 겹치는지, 순위가 바뀌는지 비교한다. 온도 단위는 사용한 버전의 출력 정의를 확인한다. 켈빈을 변환할 때는 원래 값도 남긴다. Parrot에 온도 출력이 없으면 ‘미제공’으로 쓴다. 생성물 구조를 조건으로 받는 모델에서 선택비를 역산하지 않는다. [ASKCOS v2](https://gitlab.com/mlpds_mit/askcosv2/context_recommender) · [Parrot](https://github.com/wangxr0526/Parrot)
- Yield-BERT의 체크포인트와 DRFP 지문에 결합한 회귀기·학습 데이터를 명시한다. 원시 수치와 해당 반응의 보고 가능 수율을 각각 적는다. 범위 안 대조 반응의 실측·예측 오차는 퍼센트포인트로 쓴다. 대상 단계와 반응군 또는 조건 표현이 다르면 왜 수율을 채택할 수 없는지 화학적으로 설명한다. 값이 없는 단계까지 곱해 전체 수율을 만들지 않는다. [Yield-BERT](https://github.com/rxn4chemistry/rxn_yields) · [DRFP](https://github.com/reymond-group/drfp)
- 원본 출력, 모델 버전, 설정, 실패 이유를 `raw/`에 남긴다. 설비·인증 실패, 탐색 한도에 따른 미완결, 학습 범위 밖, 실험 미검증을 구별한다.

## 실험 관점에서 해석하기

구조에서 새로 생기는 결합과 끊어지는 결합을 확인한다. 같은 질량의 이성질체가 있으면 원자 연결을 추적한다. 특정 경로에서 생길 수 있는 대체 생성물이 문헌 불순물과 같은지 구조로 확인한다.

추천 온도를 순물질의 녹는점·용매의 상압 끓는점과 함께 표시한다. EPI Suite 추정치, 데이터베이스 수록값, 실측 문헌을 각각 표기하고, 혼합물의 조성·압력·용해도 정보가 부족하면 그 범위에서 판단한다. 극성을 설명할 때 수소 결합을 주고받는 작용기를 지목한다. 산성도 비교가 관련된 단계에서만 O–H에 `mopac_pka.py`를 적용한다. [MOPAC PM6 pKa](https://openmopac.net/Manual/pka.html)와 같은 산성도 척도·용매에서 염기 짝산과 비교한다. 3D 거리에는 사용 도구·배치·원자 번호·단위를 붙인다. 한 정지 구조나 pKa만으로 선택비를 단정하지 않는다. [EPI Suite](https://episuite.dev/)

## 검토본과 최종 작성

부가 분석을 채택하면 [EPI Web Suite·3D 실행 안내](scripts/physical.md)에 따라 원본 결과를 남긴다. MOPAC을 재실행하려면 [공식 실행 파일](https://openmopac.net/download/)을 준비하고 `python skill/synthesis-report/scripts/mopac_pka.py --smiles "<중성 분자의 SMILES>" --out "<새 출력 폴더>" --exe "<mopac 실행 파일>"`을 실행한다. 계산 조건과 초기 좌표를 결과 파일에서 확인한다. 최종 조판용 패키지는 [버전 목록](scripts/report-requirements.txt)에 있다.

1. `scripts/collect.py --study results/<물질>`로 원본에서 표와 그림 목록을 구축한다. 모델별 관찰과 문헌 대조를 추가할 때는 `case_notes.json`에 근거가 되는 파일 또는 출처를 연결한다. 수업 예시에 없는 반응이나 데이터 구조가 있으면 이 물질의 근거와 스크립트를 확인해 연결한다. 실패 시 누락 값을 수치로 대체하지 않는다.
2. `python skill/synthesis-report/scripts/publish.py review --study results/<물질> --out report/review`로 구조식, 표, Word 메모용 PDF·DOCX를 생성한다. Word 메모를 받을 때는 `publish.py comments <검토파일.docx>`로 선택된 문구와 메모를 읽고, 반복되는 가독성 문제를 이 파일의 작성 지침 또는 그림 생성기에 반영한다. 과학적 오류는 원본과 대조하고 수집 단계에서 바로잡는다.
3. 최종 작성 시 `UPSTAGE_API_KEY`가 설정된 환경에서 `python skill/synthesis-report/scripts/publish.py solar --study results/<물질> --out report/final-01`을 실행한다. 요청 본문에 이 스킬 전체와 해당 실행의 구조·표·해석 근거가 들어간다. 새 출력 폴더에는 요청, 응답 본문·모델 ID, 해시와 DOCX·PDF가 함께 저장된다. 원문과 같은 응답을 다시 조판하려면 `publish.py render --out report/final-01`을 쓴다. 본문이나 응답을 손으로 고치지 않는다. [Solar 모델과 API](https://console.upstage.ai/api/chat)

### Solar Pro 4 작성 지침

첫 문단에서 표적을 고른 이유, 실제 탐색 결과, 가장 중요한 미확인 사항을 한 문장씩 설명한다. 그림에는 독자가 따라갈 결합 위치를 지목한다. 단계 번호를 조건표와 수율표에 일관되게 사용한다. 같은 유사도나 점수도 모델마다 척도가 다르므로 서로 확률처럼 비교하지 않는다. 없는 온도·염기·수율·재고를 추측하지 않는다. 수치가 있는 문장은 근거 표나 출처를 독자가 바로 찾게 한다. 문헌 규격, 모델의 예측, 한정된 해석에 각각 주어를 붙여 자연스러운 한국어로 쓴다. 마지막에는 후속 검증이 필요한 반응과 그 이유를 특정한다. 이용 가능한 표·그림을 각 한 번 배치하고 표의 모든 숫자를 본문에 반복하지 않는다. 전체는 20쪽 이내다.

수율 절의 첫 문장에서 그 단계에 채택할 수 있는 예측 수율이 있는지 답한다. 두 모델 모두 반응군을 벗어났다면 원시값을 평균해도 적용 근거가 생기지 않는 이유를 밝힌다. 문헌 불순물과 특정 경로의 가상 부산물이 다를 때에는 나란히 그린 구조에서 어떤 탄소에 어느 작용기가 연결되는지 설명한다. 관측한 불순물과 가상 생성물에는 각각 출처와 지위를 캡션에 붙인다.
