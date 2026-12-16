"""Compare actual OpenCode, Pi and Feynman manuscripts under the same Solar Pro 4 writing task."""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading

import requests

from harness_compare import SKILL, digest, file_hash, result_text, run_client, write


MODEL = "solar-pro4"
ENDPOINT = "https://api.upstage.ai/v1/chat/completions"


def content_text(value):
    if isinstance(value, str):
        return value
    return "\n".join(p["text"] for p in value if p.get("type") == "text")


def compare(opencode, pi_cli, feynman, study, task_file, out, repeats):
    task = json.loads(task_file.read_text("utf-8-sig"))
    for name, expected in task["study_source_sha256"].items():
        if file_hash(study / name) != expected:
            raise ValueError(f"Changed evidence for the harness task: {name}")
    key = os.environ["UPSTAGE_API_KEY"]
    prompt = SKILL.read_text("utf-8") + "\n\n" + task["request"] + "\n" + json.dumps(task["evidence"], ensure_ascii=False, indent=2)
    out.mkdir(parents=True, exist_ok=True)
    skill_hash, prompt_hash = file_hash(SKILL), digest(prompt)
    common = out / "shared-input.txt"
    if common.exists() and file_hash(common) != prompt_hash:
        raise ValueError("Use a new output directory for a changed writing task.")
    common.write_text(prompt, encoding="utf-8", newline="\n")
    active = {}

    class Relay(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            if self.path != "/v1/chat/completions":
                self.send_error(404)
                return
            payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            messages = payload["messages"]
            user = "\n".join(content_text(m["content"]) for m in messages if m["role"] == "user").strip().replace("\r\n", "\n")
            if user != prompt or payload["model"] != MODEL:
                self.send_error(422, "Not the registered writing task.")
                return
            upstream = {"model": MODEL, "messages": messages, "temperature": 0, "reasoning_effort": "low"}
            try:
                response = requests.post(ENDPOINT, headers={"Authorization": "Bearer " + key}, json=upstream, timeout=240)
                response.raise_for_status()
                data = response.json()
                answer = data["choices"][0]["message"]["content"]
                if data["choices"][0]["finish_reason"] != "stop" or not answer:
                    raise ValueError("Incomplete upstream manuscript")
            except (requests.RequestException, ValueError) as exc:
                active["failure"] = str(exc)
                self.send_error(502, "Upstage writing request failed.")
                return
            system = [m for m in messages if m["role"] in ("system", "developer")]
            active["receipt"] = {"model": data["model"], "id": data["id"], "user_sha256": digest(user),
                                 "system_sha256": digest(json.dumps(system, ensure_ascii=False)),
                                 "answer_sha256": digest(answer.strip()), "usage": data.get("usage"),
                                 "finish_reason": "stop", "tool_count": len(payload.get("tools") or [])}
            # Both clients consume OpenAI chat streams. Repackage the unchanged visible upstream text.
            if payload.get("stream"):
                header = {"id": data["id"], "object": "chat.completion.chunk", "created": data.get("created", 0), "model": data["model"]}
                parts = [dict(header, choices=[{"index": 0, "delta": {"role":"assistant", "content": answer}, "finish_reason": None}]),
                         dict(header, choices=[{"index": 0, "delta": {}, "finish_reason": "stop"}])]
                raw = ("".join("data: " + json.dumps(p, ensure_ascii=False) + "\n\n" for p in parts) + "data: [DONE]\n\n").encode()
                media = "text/event-stream"
            else:
                raw, media = json.dumps(data, ensure_ascii=False).encode(), "application/json"
            self.send_response(200)
            self.send_header("Content-Type", media)
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

    node = shutil.which("node")
    clients = {"OpenCode": [str(opencode.resolve())], "Pi": [node, str(pi_cli.resolve())]}
    if feynman:
        clients["Feynman"] = [node, str(feynman.resolve())]
    versions = {k:subprocess.check_output(v+["--version"],stderr=subprocess.STDOUT,text=True).strip() for k,v in clients.items()}
    records = []
    with tempfile.TemporaryDirectory(prefix="solar-harness-") as tmp, ThreadingHTTPServer(("127.0.0.1",0), Relay) as server:
        folder = Path(tmp)
        url = f"http://127.0.0.1:{server.server_port}/v1"
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            order = list(clients)
            for repeat in range(1, repeats+1):
                # Rotate the order so a harness is not always first or last.
                for harness in (order if repeat % 2 else order[::-1]):
                    tag = f"{harness.lower()}-{repeat}"
                    result_file, log_file = out/(tag+".md"), out/(tag+".json")
                    if log_file.is_file() and result_file.is_file():
                        log = json.loads(log_file.read_text("utf-8"))
                        if log["user_sha256"] != prompt_hash or log["answer_sha256"] != digest(result_file.read_text("utf-8").strip()):
                            raise ValueError(f"Changed manuscript or prompt: {tag}")
                        records.append(log)
                        continue
                    work = folder/tag
                    work.mkdir()
                    agent = work/"pi"; agent.mkdir()
                    local = {"npm":"@ai-sdk/openai-compatible", "name":"Course Solar", "options":{"baseURL":url,"apiKey":"local-only"},
                             "models":{MODEL:{"name":"Solar Pro 4","limit":{"context":65536,"output":4096}}}}
                    write(work/"opencode.json", {"provider":{"course":local},"enabled_providers":["course"],"model":"course/"+MODEL,
                          "small_model":"course/"+MODEL,"share":"disabled","autoupdate":False,"permission":{"*":"deny"},
                          "tools":{"*":False},"agent":{"title":{"disable":True},"summary":{"disable":True}}})
                    write(agent/"models.json", {"providers":{"course":{"baseUrl":url,"api":"openai-completions","apiKey":"local-only",
                          "compat":{"supportsDeveloperRole":False,"supportsReasoningEffort":False},
                          "models":[{"id":MODEL,"name":"Solar Pro 4","contextWindow":65536,"maxTokens":4096,"reasoning":False}]}}})
                    # Feynman runs its own Pi build and reads the same provider file from
                    # <FEYNMAN_HOME>/.feynman/agent. It carries a fixed research system prompt
                    # and its bundled tools; neither can be switched off from the command line.
                    research = work/".feynman"/"agent"
                    research.mkdir(parents=True)
                    shutil.copyfile(agent/"models.json", research/"models.json")
                    env = {**os.environ, "PI_CODING_AGENT_DIR":str(agent),"PI_OFFLINE":"1","PI_TELEMETRY":"0",
                           "FEYNMAN_HOME":str(work),"FEYNMAN_TELEMETRY":"off","DO_NOT_TRACK":"1","PI_SKIP_VERSION_CHECK":"1",
                           "OPENCODE_CONFIG":str(work/"opencode.json"),"OPENCODE_DISABLE_AUTOUPDATE":"1",
                           "OPENCODE_DISABLE_DEFAULT_PLUGINS":"1","OPENCODE_DISABLE_EXTERNAL_SKILLS":"1",
                           **{"XDG_"+s+"_HOME":str(work/s) for s in ["DATA","CACHE","CONFIG","STATE"]},"NO_COLOR":"1"}
                    env.pop("UPSTAGE_API_KEY", None)
                    options = {"OpenCode": ["run","--format","json","--model","course/"+MODEL,"--title","Research report"],
                               "Pi": ["--print","--mode","text","--model","course/"+MODEL,"--thinking","off","--no-tools",
                                      "--no-extensions","--no-skills","--no-prompt-templates","--no-session"],
                               "Feynman": ["--model","course/"+MODEL,"--thinking","off","--no-session","--no-themes"]}[harness]
                    active.clear()
                    answer = result_text(run_client(clients[harness]+options,env,work,prompt),harness).strip()
                    log = active.get("receipt")
                    if not log or log["answer_sha256"] != digest(answer):
                        raise ValueError(f"CLI output differs from the authenticated response: {tag}")
                    compact = "".join(answer.split())
                    tests = {name: all(any("".join(fragment.split()) in compact for fragment in group) for group in groups)
                             for name, groups in task["criteria"].items()}
                    log.update(harness=harness,repeat=repeat,characters=len(compact),tests=tests,manuscript=result_file.name)
                    result_file.write_text(answer+"\n",encoding="utf-8",newline="\n")
                    write(log_file,log)
                    records.append(log)
                    print(tag,log["model"],sum(tests.values()),"/",len(tests),flush=True)
        finally:
            server.shutdown()
            thread.join()
    write(out/"comparison.json",{"skill_sha256":skill_hash,"shared_input_sha256":prompt_hash,"task_sha256":file_hash(task_file),
          "model":MODEL,"endpoint":ENDPOINT,"versions":versions,"sampling":{"temperature":0,"reasoning_effort":"low"},
          "criteria":list(task["criteria"]),"runs":records})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ["opencode","pi-cli","study","task","out"]:
        parser.add_argument("--"+flag,type=Path,required=True)
    parser.add_argument("--feynman",type=Path,help="bin/feynman.js of an installed Feynman CLI")
    parser.add_argument("--repeats",type=int,default=2)
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error("Specify at least one paired run.")
    compare(args.opencode,args.pi_cli,args.feynman,args.study,args.task,args.out,args.repeats)
