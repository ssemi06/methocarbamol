# 합성 조건과 수율 모델 실행

각 실제 경로의 정방향 반응을 JSON의 `reactions` 배열에 넣는다. 각 항목에 `id`, `source`, `kind`, `reaction_smiles`를 적는다. 생성물만 바꾼 불완전한 변환은 `kind: structure_probe`로 표시한다. 이런 입력은 조건 모델만 처리한다. 예시는 저장소의 `results/methocarbamol/raw/predictions/inputs.json`에 있다.

각 모델의 공개 자료는 외부 캐시에 한 번 내려받는다. `--cache`에는 쓰기 가능한 경로를 넣는다. ASKCOS는 Git이 필요하다. GitLab 원본 코드와 같은 ASKCOS 개발팀이 GitHub에 올린 2048비트 FP 체크포인트를 사용한다. TensorFlow SavedModel의 연산 그래프와 공식 인덱스를 불러온다. 가중치 파일은 네 그래프가 참조하는 추론 텐서까지 내려받고, 수집한 범위를 SHA-256으로 확인하고 TensorFlow로 개별 텐서를 읽는다. 완전한 원본 가중치 파일이 캐시에 있으면 공식 Git LFS SHA-256을 대조해 재사용한다. Parrot은 개발팀이 공개한 모델과 조건 사전을 사용한다. 점수와 용매 순위를 수업 예시 반응으로 점검한 뒤 대상 반응을 추론한다.

```text
python skill/synthesis-report/scripts/predict_assets.py --model parrot --cache <cache>
python skill/synthesis-report/scripts/predict_models.py --model parrot --cache <cache> --input <inputs.json> --out <predictions/parrot.json>
```

`--model`을 `askcos`, `parrot`, `yieldbert`, `drfp`로 각각 바꾸어 실행한다. 다운로드 스크립트에는 `requests`가 필요하다. 추론용 Python 환경은 서로 분리할 수 있다.

| 실행기 | Python 패키지 |
|---|---|
| ASKCOS v2 FP | Python 3.11, tensorflow 2.15.1, numpy<2, rdkit 2024.9.6, scipy 1.13.1 |
| Parrot, Yield-BERT | Python 3.11+, torch≥2.6, transformers≥4.46,<5, rdkit, pandas, openpyxl |
| DRFP | Python 3.11+, drfp 0.3.7, scikit-learn, pandas, rdkit, numpy |

ASKCOS는 원본 Python 모델의 추천 결과를 보존한다. 요약에는 함께 추천한 성분, 온도(K·°C), 모델 점수가 들어간다. Parrot은 원본 PyTorch 가중치를 불러오는 배치 크기 1의 CPU 추론 구현이다. 공개 USPTO 설정은 다섯 슬롯(촉매, 용매 2개, 시약 2개)을 예측한다. 수업 자료의 프로프라놀롤 전구체 반응에서 상위 세 용매의 순위와 점수 허용 오차(절대 차이 0.01)를 확인한다. ASKCOS FP도 같은 대조 입력에서 상위 세 성분 조합과 각 온도(0.1 K 이내) 및 점수(0.0001 이내)를 점검한다.

MIT의 공개 서비스가 제공하는 ASKCOS QUARC는 별도 버전이다. `python skill/synthesis-report/scripts/predict_quarc.py --input <inputs.json> --out <predictions/askcos_quarc.json>`은 반응 입력과 후보 개수만 공식 서비스에 보낸다. 원 응답, 호출 시점, 순위, 성분 및 예측 온도 구간을 기록한다. 서비스 운영자가 모델을 갱신할 수 있어 논문·보고서 재현 시 기록된 JSON도 보관한다. 구조 비교 시 `predict_compare.py`의 입력에 이 파일을 추가할 수 있다.

Yield-BERT는 FullCV_01 훈련 행의 평균과 표준편차로 출력을 역변환하고 홀드아웃 대조 반응 세 건에서 실측값과 비교한다. DRFP는 AstraZeneca 공식 분할 1의 고유 학습 행으로 1,000개 결정나무를 학습하고, 분리된 시험 반응으로 MAE와 R²를 계산한다. 수율 적용 판정은 각 단계 입력의 `matches_buchwald_hartwig` 및 `contains_training_conditions`를 근거로 한다. 이 두 공통값은 양쪽 학습 입력을 모두 확인한 경우에만 참으로 설정한다. 모델별 판정이 다르면 해당 단계의 `yield_checks`에 `yieldbert`와 `drfp` 각각의 `class_match`, `input_match`를 지정한다. 기본값에서는 수치를 진단용 표에만 표시한다.

두 구조 프로브의 상위 세 후보에서 같은 성분 조합이 몇 건인지 다음 명령으로 확인한다. 단위와 의미가 다른 두 모델의 점수는 비교 대상에서 제외한다.

```text
python skill/synthesis-report/scripts/predict_compare.py --inputs <predictions/askcos.json> <predictions/parrot.json> --pair P1 P2 --out <predictions/probe_overlap.json>
```

## 공급체 유무와 생성물 위치를 따로 바꾸는 시험

예제의 기본 입력은 `raw/predictions/inputs.json`, 공급체 포함 입력은 `raw/predictions/donor/inputs.json`이다. 두 폴더의 입력을 각각 동일한 v2 FP·QUARC·Parrot 실행기에 넘기고 결과 폴더도 구분한다. QUARC를 새로 호출할 때는 `--reuse`를 생략한다. 다음 명령은 저장된 상위 세 조합을 비교한다. `--replay R5`는 같은 반응식의 기존 R5와 새 P1′의 순위·온도 재현도 대조한다.

```powershell
$p = "results/methocarbamol/raw/predictions"
python -X utf8 skill/synthesis-report/scripts/predict_donor_compare.py --original $p --added "$p/donor" --old-ids P1 P2 --new-ids 'P1′' 'P2′' --replay R5 --out "$p/donor/comparison.json"
```

모델의 점수나 온도 구간과 별개로, 완전한 성분 조합을 RDKit로 정규화해 교집합과 합집합을 센다. 같은 조합이 여러 순위에 있어도 한 번만 센다. 공급체를 넣기 전후 두 생성물이 각각 그대로인지, 비교 쌍의 반응물이 같은지, 실제 추가된 반응물이 하나인지도 확인한다. 결과에는 반응 양변의 중원자 원소별 차이와 입력 파일 해시가 남는다.
