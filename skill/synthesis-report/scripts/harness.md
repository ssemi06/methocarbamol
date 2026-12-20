# 같은 스킬을 OpenCode·Pi·Feynman으로 읽기

## 제출 스킬로 Solar Pro 4 원고 비교

세 CLI가 동일한 스킬·근거·집필 과제를 입력받고 Upstage의 같은 모델로 독립적인 한국어 요약 보고서를 작성한다. `UPSTAGE_API_KEY`는 실행 프로세스 환경에 설정한다. 메토카르바몰 시험은 OpenCode → Pi → Feynman → Feynman → Pi → OpenCode 순서로 진행했다. 공통 생성 설정은 온도 0과 낮은 추론 강도다. 실제 API 호출이 발생한다.

OpenCode와 Pi는 도구 정의를 모두 끈 상태로 실행하지만 **Feynman은 연구용 시스템 지침과 도구 21개를 명령줄에서 끌 수 없다.** 같은 질문에도 모델이 받는 입력이 달라지므로 중계기는 도구 정의를 거부하지 않고 그 개수를 실행 기록의 `tool_count`에 남긴다. 사용자 메시지가 등록한 과제와 한 글자라도 다르면 거부하는 규칙은 세 하네스에 그대로 적용한다. Feynman은 `FEYNMAN_HOME` 아래 `.feynman/agent`를 Pi의 설정 폴더로 쓰므로 같은 `models.json`을 복사해 둔다.

```powershell
python -X utf8 skill/synthesis-report/scripts/harness_writing.py --opencode <opencode.exe> --pi-cli <cli.js> --feynman <bin/feynman.js> --study results/methocarbamol --task results/methocarbamol/raw/harness/solar-task.json --out runs/solar-harness --repeats 2
```

로컬 중계기는 실제 CLI가 보낸 사용자 텍스트가 등록한 입력과 같은지 확인하고 각 CLI의 시스템 메시지를 유지한다. API가 반환한 원고와 화면에 출력된 원고의 해시도 대조한다. 여섯 항목의 조건은 실행 전 과제 파일에 기록되어 있다. `--feynman`을 빼면 OpenCode와 Pi만 비교한다. 글자 수는 공백을 뺀 원본 Markdown 문자 수다. 구조·문맥에 대한 사후 평가는 원고와 대조해 별도로 보관했다. [과제와 채점 기준](../../../results/methocarbamol/raw/harness/solar-task.json) · [제출 스킬의 네 원고·API 응답·원문 대조](../../../results/methocarbamol/raw/harness/solar-writing-critical/)

## 이전 스킬의 로컬 자료 판독 시험

비교 대상은 동일한 근거에서 네 항목과 한 문장 해석을 뽑는 검토 과제다. 두 하네스에 같은 스킬·질문·근거를 한 사용자 메시지로 직접 전달한다. 두 프로그램의 고유 시스템 지침은 유지한다. 스킬의 자동 탐색, 조건 모델 재실행, 최종 보고서 작성은 이 시험의 범위 밖이다.

저장된 비교는 작성 지침을 개정하기 전 커밋 `89c715c9deef9d19a815ab4c63d069563840dd9f`의 스킬을 사용했다. 해당 실행을 재현하려면 그 커밋을 별도 폴더에 체크아웃한 뒤 아래 명령을 실행한다. 현재 작업 폴더에서 실행하면 개정된 스킬을 두 하네스에 전달한다. 당시 두 하네스가 받은 전체 입력도 저장돼 있다. [당시 공통 입력](../../../results/methocarbamol/raw/harness/shared-input.txt) · [입력 해시와 두 응답의 판정](../../../results/methocarbamol/raw/harness/comparison.json)

## 준비

1. Node.js와 Python 3.11 이상, Python 패키지 `requests`를 준비한다. 예제에서는 OpenCode 1.2.10, Pi 0.73.1, Feynman 0.5.85를 썼다. 빈 폴더에 `npm install --prefix <폴더> opencode-ai@1.2.10 @mariozechner/pi-coding-agent@0.73.1 @companion-ai/feynman@0.5.85`로 설치할 수 있다. Windows에서 `--feynman`에는 `node_modules/@companion-ai/feynman/bin/feynman.js`를 전달한다. [OpenCode CLI](https://opencode.ai/docs/cli/) · [Pi 코딩 에이전트](https://github.com/earendil-works/pi/tree/main/packages/coding-agent) · [Feynman CLI](https://github.com/companion-inc/feynman)
2. llama.cpp b6500의 CPU 서버와 Qwen2.5-1.5B-Instruct GGUF Q4_K_M을 내려받는다. 모델 리비전은 `91cad51170dc346986eccefdc2dd33a9da36ead9`다. 비교 실행기는 `task.json`의 SHA-256으로 파일을 확인한다. [llama.cpp b6500](https://github.com/ggml-org/llama.cpp/releases/tag/b6500) · [Qwen 모델 파일](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/blob/91cad51170dc346986eccefdc2dd33a9da36ead9/qwen2.5-1.5b-instruct-q4_k_m.gguf)

## 실행

Windows에서 `--opencode`에는 설치 폴더 아래 `node_modules/opencode-windows-x64/bin/opencode.exe`를, `--pi-cli`에는 `node_modules/@mariozechner/pi-coding-agent/dist/cli.js`를 전달한다.

```powershell
python -X utf8 skill/synthesis-report/scripts/harness_compare.py --opencode <opencode.exe> --pi-cli <cli.js> --llama-server <llama-server.exe> --gguf <모델.gguf> --task results/methocarbamol/raw/harness/task.json --out runs/harness-new
```

두 하네스는 빈 작업 폴더에서 같은 로컬 CPU 서버로 연결한다. 중계기는 전달된 사용자 텍스트의 해시와 도구 수를 확인한 뒤 공통 생성 설정을 적용한다. 온도 0, top-k 1, top-p 1, 시드 42, 최대 출력 384토큰, 컨텍스트 16,384토큰이다. 스킬·근거 메시지를 실제로 받았는지와 하네스별 시스템 메시지의 해시는 `comparison.json`에 남는다. 저장된 `shared-input.txt`, `opencode.txt`, `pi.txt`로 응답을 직접 대조할 수 있다. 네 항목은 JSON의 필드·값 완전 일치로 채점하고 해석 문장은 따로 비교한다. 사람의 1문장 평가와 단회 결과를 일반적인 하네스 성능으로 확대하지 않는다.

저장된 실행에서 OpenCode의 첫 CPU 요청은 응답 대기 240초에 도달해 자동 재요청을 거쳤다. 두 요청의 사용자·시스템 메시지 해시는 각각 일치했다. 재현 실행기는 큰 입력의 첫 계산을 고려해 로컬 응답 대기를 600초로 늘렸다. Pi의 추가 내부 요청도 요청 기록에 보존했다. 결과 파일에는 각 CLI가 사용자에게 반환한 한 응답을 담았다.
