# SynthEx 경로 실행 및 검증

이 폴더의 `course/`는 12주 실습의 Codex SDK 어댑터와 체크포인트 실행기를 포함한다. SynthEx는 표적 구조에서 경로를 예측하고, 최종 보고서의 본문 생성은 상위 스킬의 Solar Pro 4 단계가 맡는다. 사용한 SynthEx 소스와 프롬프트의 라이선스는 `upstream-LICENSE.txt`에 있다. [고정한 SynthEx 소스](https://github.com/schwallergroup/synthex/tree/e4ff392ef0e9bdd58799922444901d6e76e5e6fd)

저장소 루트에서 PowerShell로 실행한다. 준비물은 Git, uv, Codex CLI 및 이 경로 모델을 사용할 수 있는 ChatGPT 계정이다. `setup`은 사용자 캐시에 지정 커밋과 Python 3.11 환경을 준비한다. `codex login status`에서 로그인이 필요하다고 나오면 `codex login`을 실행한다.

```powershell
$runner = './skill/synthesis-report/scripts/synthex/run.ps1'
& $runner setup
codex login status
& $runner plan -Smiles 'COc1ccccc1OCC(O)COC(N)=O' -TargetId methocarbamol -Output './runs/methocarbamol-synthex-01'
& $runner validate -Output './runs/methocarbamol-synthex-01'
```

다른 물질에는 검증한 SMILES, 해당 물질의 식별자, 새 출력 디렉터리를 지정한다. 이미 설치한 동일 버전의 실습 환경은 `plan` 및 `validate`의 `-Python`으로 해당 가상환경의 Python 실행 파일을 지정한다. `validate`에는 모델 로그인이나 새 추론이 필요하지 않다. 제출된 체크포인트를 검증하려면 다음을 실행한다.

```powershell
& $runner validate -Output './results/methocarbamol/raw/synthex'
```

`execution.json`은 환경·모델·실제 시도 횟수를, `manifest.json`은 완료 단계·산출물 해시·실패 정보를 기록한다. `routes.tree.json`은 정방향 반응 SMILES를 담으며 `routes.json`에서 유래한다. 최종 단계에서 경로가 수정되면 해당 단계에서 내보낸 트리와 검토 결과를 함께 확인한다. `codex/`의 응답은 실제 모델의 최종 출력이다. 전략 1개, 경로 최대 3단계, 모델 호출 최대 20회, 실행당 600초를 적용한다. 같은 설정에서 재추론해도 생성 결과가 달라질 수 있다.
