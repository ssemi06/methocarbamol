# 같은 스킬을 OpenCode와 Pi로 읽기

비교 대상은 동일한 근거에서 네 항목과 한 문장 해석을 뽑는 검토 과제다. 두 하네스에 같은 스킬·질문·근거를 한 사용자 메시지로 직접 전달한다. 두 프로그램의 고유 시스템 지침은 유지한다. 스킬의 자동 탐색, 조건 모델 재실행, 최종 보고서 작성은 이 시험의 범위 밖이다.

## 준비

1. Node.js와 Python 3.11 이상, Python 패키지 `requests`를 준비한다. 예제에서는 OpenCode 1.2.10과 Pi 0.73.1을 썼다. 빈 폴더에 `npm install --prefix <폴더> opencode-ai@1.2.10 @mariozechner/pi-coding-agent@0.73.1`로 설치할 수 있다. [OpenCode CLI](https://opencode.ai/docs/cli/) · [Pi 코딩 에이전트](https://github.com/badlogic/pi-mono/tree/main/packages/coding-agent)
2. llama.cpp b6500의 CPU 서버와 Qwen2.5-1.5B-Instruct GGUF Q4_K_M을 내려받는다. 모델 리비전은 `91cad51170dc346986eccefdc2dd33a9da36ead9`다. 비교 실행기는 `task.json`의 SHA-256으로 파일을 확인한다. [llama.cpp b6500](https://github.com/ggml-org/llama.cpp/releases/tag/b6500) · [Qwen 모델 파일](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/blob/91cad51170dc346986eccefdc2dd33a9da36ead9/qwen2.5-1.5b-instruct-q4_k_m.gguf)

## 실행

Windows에서 `--opencode`에는 설치 폴더 아래 `node_modules/opencode-windows-x64/bin/opencode.exe`를, `--pi-cli`에는 `node_modules/@mariozechner/pi-coding-agent/dist/cli.js`를 전달한다.

```powershell
python -X utf8 skill/synthesis-report/scripts/harness_compare.py --opencode <opencode.exe> --pi-cli <cli.js> --llama-server <llama-server.exe> --gguf <모델.gguf> --task results/methocarbamol/raw/harness/task.json --out runs/harness-new
```

두 하네스는 빈 작업 폴더에서 같은 로컬 CPU 서버로 연결한다. 중계기는 전달된 사용자 텍스트의 해시와 도구 수를 확인한 뒤 공통 생성 설정을 적용한다. 온도 0, top-k 1, top-p 1, 시드 42, 최대 출력 384토큰, 컨텍스트 16,384토큰이다. 스킬·근거 메시지를 실제로 받았는지와 하네스별 시스템 메시지의 해시는 `comparison.json`에 남는다. 저장된 `shared-input.txt`, `opencode.txt`, `pi.txt`로 응답을 직접 대조할 수 있다. 네 항목은 JSON의 필드·값 완전 일치로 채점하고 해석 문장은 따로 비교한다. 사람의 1문장 평가와 단회 결과를 일반적인 하네스 성능으로 확대하지 않는다.

저장된 실행에서 OpenCode의 첫 CPU 요청은 응답 대기 240초에 도달해 자동 재요청을 거쳤다. 두 요청의 사용자·시스템 메시지 해시는 각각 일치했다. 재현 실행기는 큰 입력의 첫 계산을 고려해 로컬 응답 대기를 600초로 늘렸다. Pi의 추가 내부 요청도 요청 기록에 보존했다. 결과 파일에는 각 CLI가 사용자에게 반환한 한 응답을 담았다.
