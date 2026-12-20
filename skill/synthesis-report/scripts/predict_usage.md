# 합성 조건과 수율 모델 실행

DRFP 회귀 실행 후 아래 명령으로 데이터 파일·분할·라이브러리 버전을 원본과 대조하고 같은 설정의 회귀기를 학습 행으로 다시 훈련한다. 대상 반응과 시험 반응마다 학습 세트에서 가장 가까운 지문을 찾는다. 최대 Tanimoto 유사도, 동점인 최근접 학습 행, 공통·합집합 비트 수와 시험 분포를 저장한다. [공식 AstraZeneca 데이터와 분할](https://github.com/reymond-group/drfp/tree/f3b713446a3c869d56d1f40ae4884e5ade796c83/data/az)

결과 파일에는 시험 행마다 실측 수율, 예측 수율과 두 값의 절대 차이(%p)가 들어간다. 학습 지문과 일치하는 그룹(최대 유사도 = 1)과 일치하지 않는 그룹(최대 유사도 < 1)의 건수 및 평균 절대 오차를 보고한다. 전체 시험 MAE가 기존 회귀 원본과 일치하는지도 확인한다. 두 그룹의 오차 차이는 해당 시험 분할에 한정해서 해석한다. 대상 반응의 실제 오차를 구하려면 그 반응의 실측 수율이 필요하다.

```powershell
python skill/synthesis-report/scripts/drfp_domain.py --run results/methocarbamol/raw/predictions/drfp.json --cache model-cache --out runs/drfp-domain.json
```

각 실제 경로의 정방향 반응을 JSON의 `reactions` 배열에 넣는다. 각 항목에 `id`, `source`, `kind`, `reaction_smiles`를 적는다. 생성물만 바꾼 불완전한 변환은 `kind: structure_probe`로 표시한다. 이런 입력은 조건 모델만 처리한다. 예시는 저장소의 `results/methocarbamol/raw/predictions/inputs.json`에 있다.

각 모델의 공개 자료는 외부 캐시에 한 번 내려받는다. `--cache`에는 쓰기 가능한 경로를 넣는다. ASKCOS는 Git이 필요하다. GitLab 원본 코드와 같은 ASKCOS 개발팀이 GitHub에 올린 2048비트 FP 체크포인트를 사용한다. TensorFlow SavedModel의 연산 그래프와 공식 인덱스를 불러온다. 가중치 파일은 네 그래프가 참조하는 추론 텐서까지 내려받고, 수집한 범위를 SHA-256으로 확인하고 TensorFlow로 개별 텐서를 읽는다. 완전한 원본 가중치 파일이 캐시에 있으면 공식 Git LFS SHA-256을 대조해 재사용한다. Parrot은 개발팀이 공개한 모델과 조건 사전을 사용한다. 점수와 용매 순위를 수업 예시 반응으로 점검한 뒤 대상 반응을 추론한다.

```text
python skill/synthesis-report/scripts/predict_assets.py --model parrot --cache <cache>
python skill/synthesis-report/scripts/predict_models.py --model parrot --cache <cache> --input <inputs.json> --out <predictions/parrot.json>
```

`--model`을 `askcos`, `parrot`, `yieldbert`, `drfp`로 각각 바꾸어 실행한다. 다운로드 스크립트에는 `requests`가 필요하다. 추론용 Python 환경은 보고서 조판 환경과 분리한다. AiZynthFinder 환경은 `numpy==1.26.4`로 고정하지만 `report-requirements.txt`의 rdkit 2025.9.6은 NumPy 2.x를 함께 설치하므로, 한 가상환경에 둘을 같이 넣으면 한쪽이 적재되지 않는다.

| 실행기 | Python 패키지 |
|---|---|
| ASKCOS v2 FP | Python 3.11, tensorflow 2.15.1, numpy<2, rdkit 2024.9.6, scipy 1.13.1 |
| Parrot, Yield-BERT | Python 3.11+, torch≥2.6, transformers≥4.46,<5, rdkit, pandas, openpyxl |
| DRFP | Python 3.11+, drfp 0.3.7, scikit-learn, pandas, rdkit, numpy |

ASKCOS는 원본 Python 모델의 추천 결과를 보존한다. 요약에는 함께 추천한 성분, 온도(K·°C), 모델 점수가 들어간다. Parrot은 원본 PyTorch 가중치를 불러오는 배치 크기 1의 CPU 추론 구현이다. 공개 USPTO 설정은 다섯 슬롯(촉매, 용매 2개, 시약 2개)을 예측한다. 수업 자료의 프로프라놀롤 전구체 반응에서 상위 세 용매의 순위와 점수 허용 오차(절대 차이 0.01)를 확인한다. ASKCOS FP도 같은 대조 입력에서 상위 세 성분 조합과 각 온도(0.1 K 이내) 및 점수(0.0001 이내)를 점검한다.

ASKCOS QUARC는 로컬 FP 체크포인트와 별도 버전이다. 기존 실행에 쓴 MIT 공개 QUARC API는 2026-11-23 호출 이후 404를 반환한다. 새로 요청하려면 [askcos2_core](https://gitlab.com/mlpds_mit/askcosv2/askcos2_core)를 로컬에 배포하고 `ASKCOS_URL` 환경변수에 그 QUARC call-sync 주소를 지정한 뒤 `python skill/synthesis-report/scripts/predict_quarc.py --input <inputs.json> --out <predictions/askcos_quarc.json>`을 실행한다. 이 스크립트는 반응 입력과 후보 개수만 지정한 서비스에 보낸다. 저장된 결과를 다시 쓰려면 `ASKCOS_URL` 없이 `--reuse`를 붙여 기존 `--out` 파일에서 같은 요청의 완료된 응답을 재사용한다. 원 응답, 호출 시점, 순위, 성분 및 예측 온도 구간을 기록한다. 서비스 운영자가 모델을 갱신할 수 있어 논문·보고서 재현 시 기록된 JSON도 보관한다. 구조 비교 시 `predict_compare.py`의 입력에 이 파일을 추가할 수 있다.

Yield-BERT는 FullCV_01 훈련 행의 평균과 표준편차로 출력을 역변환하고 홀드아웃 대조 반응 세 건에서 실측값과 비교한다. DRFP는 AstraZeneca 공식 분할 1의 고유 학습 행으로 1,000개 결정나무를 학습하고, 분리된 시험 반응으로 MAE와 R²를 계산한다. 수율 적용 판정은 각 단계 입력의 `matches_buchwald_hartwig` 및 `contains_training_conditions`를 근거로 한다. 이 두 공통값은 양쪽 학습 입력을 모두 확인한 경우에만 참으로 설정한다. 모델별 판정이 다르면 해당 단계의 `yield_checks`에 `yieldbert`와 `drfp` 각각의 `class_match`, `input_match`를 지정한다. 기본값에서는 수치를 진단용 표에만 표시한다.

## 추천 조건을 실제로 넣은 수율 비교

아래 명령은 각 단계의 원래 반응식을 대조로 보관하고, 같은 반응물·생성물에 조건 모델의 1순위 성분을 원본 순서대로 추가한다. 온도·시간·당량은 이 두 회귀기의 입력 변수가 아니다. ASKCOS가 지정하지 않은 성분 역할을 추정하지 않는다. 모델별 Python 환경과 캐시는 위 표를 따른다.

```powershell
$pred = "results/methocarbamol/raw/predictions"
$pair = "$pred/condition-yields"
python skill/synthesis-report/scripts/condition_yields.py --predictions $pred --stages A1 A2 R5 --models askcos askcos_quarc parrot --out "$pair/inputs.json"
python skill/synthesis-report/scripts/predict_models.py --model yieldbert --cache <cache> --input "$pair/inputs.json" --out "$pair/yieldbert.json"
python skill/synthesis-report/scripts/predict_models.py --model drfp --cache <cache> --input "$pair/inputs.json" --out "$pair/drfp.json"
python skill/synthesis-report/scripts/drfp_domain.py --cache <cache> --run "$pair/drfp.json" --out "$pair/drfp-domain.json"
```

다른 물질에서는 그 연구에 있는 단계·조건 모델을 지정한다. 온도까지 같더라도 입력 성분 문자열의 순서에 따라 Yield-BERT 출력이 달라질 수 있다. DRFP는 지문을 회귀 입력으로 사용한다. 모델별 학습 표현과 반응군을 실제로 확인한 조합만 입력의 `condition_yield_checks[추천 모델][수율 모델]`에 `class_match`, `input_match`로 기록한다. 소수점 둘째 자리 원시 출력과 수율 채택 여부를 구분한다.

두 구조 프로브의 상위 세 후보에서 같은 성분 조합이 몇 건인지 다음 명령으로 확인한다. 단위와 의미가 다른 두 모델의 점수는 비교 대상에서 제외한다.

```text
python skill/synthesis-report/scripts/predict_compare.py --inputs <predictions/askcos.json> <predictions/parrot.json> --pair P1 P2 --out <predictions/probe_overlap.json>
```

## 공급체 유무와 생성물 위치를 따로 바꾸는 시험

예제의 기본 입력은 `raw/predictions/inputs.json`, 공급체 포함 입력은 `raw/predictions/donor/inputs.json`이다. 두 폴더의 입력을 각각 동일한 v2 FP·QUARC·Parrot 실행기에 넘기고 결과 폴더도 구분한다. QUARC를 새로 호출할 때는 `ASKCOS_URL`을 설정하고 `--reuse`를 생략한다. 다음 명령은 저장된 상위 세 조합을 비교한다. `--replay R5`는 같은 반응식의 기존 R5와 새 P1′의 순위·온도 재현도 대조한다.

```powershell
$p = "results/methocarbamol/raw/predictions"
python -X utf8 skill/synthesis-report/scripts/predict_donor_compare.py --original $p --added "$p/donor" --old-ids P1 P2 --new-ids 'P1′' 'P2′' --replay R5 --out "$p/donor/comparison.json"
```

모델의 점수나 온도 구간과 별개로, 완전한 성분 조합을 RDKit로 정규화해 교집합과 합집합을 센다. 같은 조합이 여러 순위에 있어도 한 번만 센다. 공급체를 넣기 전후 두 생성물이 각각 그대로인지, 비교 쌍의 반응물이 같은지, 실제 추가된 반응물이 하나인지도 확인한다. 결과에는 반응 양변의 중원자 원소별 차이와 입력 파일 해시가 남는다.

## 문헌 실험과 정방향 생성물 대조

메토카르바몰 연구의 `raw/literature/crosscheck.json`에는 문헌의 출발 시료·측정 시점과 제안한 시료 대조가 들어 있다. `guai-patent/inputs.json`은 예측 경로의 반응물·생성물에 특허 실시예의 촉매를 더한 입력이다. 수율 실행기는 `reaction_smiles`만 모델에 건넨다. 같은 환경에서 아래 명령을 실행하면 문헌값을 보관한 입력과 원래의 두 수율 모델을 대조할 수 있다. `collect.py`는 경로 원본, 예측에 사용된 구조, 체크포인트, 홀드아웃 결과를 확인한 뒤 수율 그림을 생성할 자료를 모은다. [특허 실시예](https://patents.google.com/patent/US4390732A/en) · [Pouli 등의 시간별 HPLC 실험](https://pubmed.ncbi.nlm.nih.gov/8046603/)

```powershell
$scripts = "skill/synthesis-report/scripts"
$case = "results/methocarbamol/raw/literature/guai-patent"
python "$scripts/predict_models.py" --model yieldbert --cache <cache> --input "$case/inputs.json" --out runs/patent-yieldbert.json
python "$scripts/predict_models.py" --model drfp --cache <cache> --input "$case/inputs.json" --out runs/patent-drfp.json
```

생성물을 가린 시험은 `forward/inputs.json`에 반응물·시약만, `protocol.json`에 사전에 선정한 목표·경쟁 구조와 채점 규칙을 따로 보관한다. 예측 명령은 채점 파일을 읽지 않는다. 조건 모델이 목표물을 보고 추천한 시약도 표적 시험 입력에서 제외했다. 라세미 표적을 위해 입체 표기만 제외한 전체 생성물 그래프를 대조하고, 중복·유효하지 않은 후보는 원래 순위 자리에 남긴다. 같은 프로그램으로 다른 물질을 시험하려면 두 입력 파일의 구조와 근거를 그 연구에 맞게 지정한다.

```powershell
$case = "results/methocarbamol/raw/forward"
python "$scripts/forward_check.py" predict --inputs "$case/inputs.json" --out runs/forward.json
python "$scripts/forward_check.py" score --protocol "$case/protocol.json" --predictions runs/forward.json --out runs/assessment.json
```

정방향 추론은 RDKit·PyTorch·Transformers·huggingface_hub가 필요하다. 처음 실행하면 저자 배포본에서 고정 리비전의 체크포인트와 토크나이저를 받는다. 같은 파일이 있으면 `--model-dir`로 지정한다. `predictions.json`에는 실제 모델 입력 문자열, 다섯 원시 후보와 점수, 환경 버전, 파일 SHA-256이 저장된다. `assessment.json`은 목표별 일치 순위와 서로 다른 유효 구조 수를 보관한다. [저자 코드](https://github.com/sagawatatsuya/ReactionT5v2/blob/76eb08068e10fe255cae5d563a91e1c1e9abac54/task_forward/prediction.py) · [고정 체크포인트](https://huggingface.co/sagawa/ReactionT5v2-forward-USPTO_MIT/tree/260cf4aa7e6f55b1a9db1e328f48701cd3fd7cfc)
