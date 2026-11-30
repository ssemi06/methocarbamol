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

## 기체 구조와 COSMO 구조의 O–H 비교

기존 PM6 PKA 실행에서 보존한 입력 좌표로 두 계산을 짝짓는다. MOPAC 23.2.5에서는 `PKA`와 `EPS=24.5`를 함께 입력하면 78.4가 적용된다. 예제 실행기는 첫 배치에서 이 동작을 검사한다. 실제 ε=24.5 구조 계산은 `PKA` 없이 수행하고, 그 좌표를 고정한 `1SCF PKA`에서 각 수소를 같은 식으로 평가한다. 기체상 최적화 좌표에 대한 단일점 대조도 포함한다. `--out`에 새 폴더를 지정한다.

```powershell
python skill/synthesis-report/scripts/mopac_solvent.py --baseline results/methocarbamol/raw/mopac/guaifenesin --epsilon 24.5 --exe mopac --out runs/ethanol-geometry
```

원본 `.out`의 유전율, 최적화 종료 사유와 기울기를 함께 확인한다. 이동 반경 제한을 완화하는 두 번째 계산도 같은 시작 좌표를 사용한다. 기체 구조에 대해 보정된 PKA 식을 다른 구조에 적용하는 비교는 배치 민감도를 나타낸다. 에탄올의 절대 pKa, 용액에서의 배치 점유율, 생성물비를 정하려면 별도 근거가 필요하다. [MOPAC PKA](https://openmopac.net/Manual/pka.html) · [EPS 키워드](https://openmopac.net/Manual/eps.html) · [23.2.5 유전율 설정](https://github.com/openmopac/mopac/blob/v23.2.5/src/input/wrtkey.F90#L1417-L1432)

## 구아이페네신의 두 알코올 산소

같은 ETKDGv3 시드로 (R)-구아이페네신의 배치 80개를 만든 뒤 MMFF94s로 최적화한다. 최저 에너지와의 차이 5 kcal/mol 이내에서 중원자 정렬 RMSD가 0.35 Å 미만인 중복 배치를 제거한다. 예제 SMILES 기준 가운데 산소는 O12, 말단 산소는 O14이다. 다른 SMILES 표기를 쓰면 원자 번호도 다시 확인한다.

```powershell
python -X utf8 skill/synthesis-report/scripts/physical_hydroxyl_3d.py --smiles 'COc1ccccc1OC[C@H](O)CO' --oxygens 12 14 --output runs/guaifenesin-3d --figure
```

각 중성 O에서 C–O–H 각의 바깥쪽으로 109.47° 벌어진 두 방향을 잡아 2.8 Å에 가상점을 놓는다. 각 점에서 접근 대상 O와 바로 붙은 C를 제외한 가장 가까운 중원자 핵까지의 거리를 구하고, 두 방향 중 공간이 더 넓은 쪽을 그 자리의 값으로 사용한다. `rays.csv`에는 두 방향의 좌표와 최근접 원자 번호가 모두 남는다. `conformers.sdf`에서 같은 번호와 좌표를 확인할 수 있다. 배치 수는 구조 표본 수이며 용액에서의 존재 비율을 뜻하지 않는다. 이 지표는 중성 알코올 주변의 빈 공간을 근사한다. 염에 의한 탈양성자화, 실제 시약의 크기, 용매화와 반응 장벽은 별도로 검토한다.
