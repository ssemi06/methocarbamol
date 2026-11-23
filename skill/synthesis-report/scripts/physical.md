# 물성 및 3차원 접근성 재현

저장소 루트에서 다음을 실행한다. `physical.py`는 EPI Web Suite의 공개 `physicalProperties` 모듈에 CAS 번호 또는 SMILES를 전달한다. 물질을 직접 지정하려면 입력 JSON에 `id`와 `cas` 또는 `smiles`를 넣는다. CAS가 제공되면 데이터베이스의 구조와 물성을 함께 조회한다. `summary.csv`에는 MPBPWIN 계산값과 EPI 데이터베이스 수록값 및 출처를 따로 기록한다. 데이터베이스 수록값의 출처에 `analogy`가 있으면 유추값으로 해석한다. [EPA EPI Suite 안내](https://www.epa.gov/tsca-screening-tools/epi-suitetm-estimation-program-interface) · [공식 HTTP API 명세](https://episuite.dev/api)

```powershell
python skill/synthesis-report/scripts/physical.py --input results/methocarbamol/raw/physical/inputs.json --output runs/epi-new
```

에폭사이드가 있는 경로라면 다음 명령으로 두 탄소의 뒷면 접근 공간을 비교할 수 있다. 예제는 라세미 기질의 한 거울상 이성질체인 (R)-글리시딜 카바메이트다. 한쪽만 포함된 고립 분자의 기하 분석이며 거울상으로 반사해도 원자 사이 거리는 같다. 수업 결과에는 RDKit 2025.09.6을 사용했다. 그림 생성에는 Matplotlib가 필요하다.

```powershell
python skill/synthesis-report/scripts/physical_epoxide_3d.py --smiles 'NC(=O)OC[C@H]1CO1' --output runs/epoxide-3d --figure
```

`epoxide-conformers.sdf`는 BIOVIA Discovery Studio Visualizer 등 SDF 뷰어에서 열 수 있다. 파일에서 6번은 치환된 탄소, 7번은 말단 탄소, 8번은 고리 산소다. 표의 거리는 고리 O–C 결합을 C 쪽으로 연장해 C로부터 2.8 Å 떨어진 점에서 가장 가까운 다른 중원자 핵까지의 거리다. 고리 산소와 접근 대상 탄소를 제외하고 수소는 세지 않는다. 용매와 실제 친핵체의 상호작용, 전이 상태 에너지 및 생성물 비율은 계산 범위 밖이다. 수록된 거리와 그림은 RDKit로 생성했다.
