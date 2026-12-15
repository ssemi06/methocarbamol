# AiZynthFinder 실행

Python 3.11 가상환경에서 실행한다. 아래 NumPy 1.x 고정이 보고서 조판 환경의 rdkit과 충돌하므로, `report-requirements.txt`를 설치한 환경과는 분리한다. 공개 USPTO 확장 정책, USPTO 가능성 필터, ZINC 재고를 사용한다. 모델과 재고는 로컬 데이터 폴더에 보관한다.

```text
python -m pip install "aizynthfinder==4.4.1" "reaction-utils==1.9.3" "boto3==1.42.5" "botocore==1.42.5" "numpy==1.26.4" "onnxruntime==1.23.2" "tables==3.10.1" "pyarrow==17.0.0"
mkdir aizynth-data
download_public_data aizynth-data
```

`pyarrow`를 함께 고정하지 않으면 최신 버전이 설치돼 `pyarrow requires NumPy 2.0 or newer`로 실행이 멈춘다. 17.0.0은 NumPy 1.x에 맞춰 빌드된 판이다. 윈도에서는 pyarrow의 런타임 DLL이 onnxruntime의 것을 가려 `DLL load failed while importing onnxruntime_pybind11_state`가 날 수 있어, 실행 스크립트가 onnxruntime을 먼저 불러온다.

서버가 전송을 중단하면 위 다운로드를 다시 실행하거나, 스크립트의 `PUBLIC_FILES`에 있는 네 파일만 내려받아 같은 이름으로 보관한다. 가장 큰 파일은 ZINC 재고(663,232,280바이트)다. 실행 스크립트가 각 파일의 MD5를 배포처 값과 대조한 뒤 검색을 시작한다.

저장소 루트에서 물질별 출력 경로와 SMILES를 지정한다. 메토카르바몰의 예시는 다음과 같다.

```text
python skill/synthesis-report/scripts/aizynth_run.py --data aizynth-data --smiles "COc1ccccc1OCC(O)COC(N)=O" --check-stock "COc1ccccc1OCC(O)CO" --output results/methocarbamol/raw/aizynth/baseline.json
```

출발물질 목록의 영향은 같은 검색 조건에서 `--exclude-stock "제외할 분자의 SMILES"`를 추가하고 출력 파일 이름을 바꿔 비교한다. `target_in_original_stock`과 `original_stock_queries`는 제외하기 전의 재고 조회 값이다. 표적 자체는 기본 검색에서 제외한다. 따라서 표적이 재고에 있어도 한 단계 이상의 경로를 탐색한다.

`routes`에는 순위별 역합성 트리, 실제 재고 기준 완결 여부, 전구체를 먼저 놓은 정방향 반응 SMILES가 들어간다. 분기에서 서로 독립인 단계 사이의 정렬은 실험 순서를 결정하지 않는다. 정책이 생략한 시약, 반응 조건과 수율은 이 출력에서 알 수 없다. 검색 중 발견한 경로 수와 결과 파일에 저장한 경로 수는 다를 수 있다.

입력, 시드, 탐색 한도, 파일별 SHA-256, 설치 버전을 출력에 기록한다. 동일한 입력에서도 시간 한도나 두 경로의 동점에 따라 결과 순서가 달라질 수 있으므로 비교할 때는 단계별 분자 구조도 대조한다.

[모델 저장소](https://github.com/MolecularAI/aizynthfinder/tree/v4.4.1) · [공개 데이터 다운로드 코드](https://github.com/MolecularAI/aizynthfinder/blob/v4.4.1/aizynthfinder/tools/download_public_data.py) · [USPTO 모델](https://zenodo.org/records/7797465) · [반응 템플릿](https://zenodo.org/records/7341155) · [ZINC 재고](https://doi.org/10.6084/m9.figshare.12334577)

## 이성질체를 표적으로 바꾼 탐색

표적 SMILES만 바꾸고 기본 실행과 같은 모델·재고·시드·한도·재고 조회를 사용한다. 별도 폴더에 저장하면 비교 물질의 단계를 목표 약물의 조건·수율 입력과 구분할 수 있다. 메토카르바몰과 약전 β-이성질체의 예시는 다음과 같다.

```powershell
python skill/synthesis-report/scripts/aizynth_run.py --data aizynth-data --smiles "COc1ccccc1OCC(OC(N)=O)CO" --check-stock "COc1ccccc1OCC(O)CO" --seed 42 --iterations 100 --time-limit 120 --output runs/beta/beta.json
python skill/synthesis-report/scripts/aizynth_compare.py --baseline results/methocarbamol/raw/aizynth/baseline.json --comparator runs/beta/beta.json --out runs/beta/route-comparison.json
```

비교기는 파일 해시와 검색 환경을 대조하고 저장된 완결 경로의 모든 쌍을 비교한다. 말단 출발물질, 표적을 만드는 마지막 단계의 직전 전구체 조합, 템플릿 해시, 동일한 기질·생성물을 쓰는 단계를 구분한다. 동점은 함께 기록한다. 보호기를 쓰는 경로는 어느 자리가 보호된 상태에서 어느 자리에 새 결합이 생기는지 기술한다. 보호기 없는 기질의 상대 반응성과 두 위치이성질체의 생성 비율은 별도의 실험 자료로 판단한다.
