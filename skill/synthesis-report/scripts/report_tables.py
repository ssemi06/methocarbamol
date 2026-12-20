"""Build the stage decisions and model inventory from the runs used by collect.py."""

MODEL_SOURCES = {
    "aizynth": ("AiZynthFinder", "경로", "https://github.com/MolecularAI/aizynthfinder"),
    "synthex": ("SynthEx", "경로", "https://github.com/schwallergroup/synthex/tree/submission"),
    "askcos": ("ASKCOS v2 FP", "조건", "https://gitlab.com/mlpds_mit/askcosv2/context_recommender"),
    "parrot": ("Parrot", "조건", "https://github.com/wangxr0526/Parrot"),
    "yieldbert": ("Yield-BERT", "수율", "https://github.com/rxn4chemistry/rxn_yields"),
    "drfp": ("DRFP 회귀", "수율", "https://github.com/reymond-group/drfp"),
    # The public https://askcos.mit.edu/openapi.json (as called on 2026-11-23) now returns 404.
    "askcos_quarc": ("ASKCOS 공개 QUARC", "조건", "https://gitlab.com/mlpds_mit/askcosv2/context_recommender"),
    "forward": ("ReactionT5v2", "생성물", "https://github.com/sagawatatsuya/ReactionT5v2"),
}


def run_setting(key, run):
    settings = run.get("settings", {})
    version = settings.get("revision", "")[:8]
    if key == "aizynth":
        config = run.get("search_settings", {})
        parts = [run.get("versions", {}).get("aizynthfinder"), config.get("expansion"), config.get("stock")]
    elif key == "synthex":
        # The manifest stores the model that was asked for; the service did not return an identifier.
        served = run.get("response_model") or run.get("model_response_identifier")
        requested = run.get("model")
        parts = [run.get("code_revision", "")[:8],
                 served or (f"요청 모델 {requested}" if requested else None)]
    elif key == "askcos":
        parts = [version, settings.get("configuration", "").split(",")[0]]
    elif key in ("parrot", "yieldbert"):
        parts = [version, settings.get("checkpoint")]
    elif key == "forward":
        parts = [run["revision"][:8], f"CPU · 빔 {settings['num_beams']}개"]
    elif key == "drfp":
        parts = [version, run.get("versions", {}).get("drfp")]
        if "training_rows" in settings and "test_rows" in settings:
            parts.append(f"학습 {settings['training_rows']}건 · 시험 {settings['test_rows']}건")
    else:
        k = run.get("parameters", {}).get("top_k")
        parts = ["서비스 버전 미기록", f"상위 {k}개" if k is not None else ""]
    return " · ".join(str(p) for p in parts if p) or "미기록"


def model_inventory(runs, missing_reasons):
    rows, links = [], []
    status_labels = {"completed": "완료", "partial": "부분 완료", "failed": "실행 실패",
                     "solved": "재고 기준 완결", "unsolved": "재고 기준 미완결"}
    for key, (name, role, url) in MODEL_SOURCES.items():
        run = runs.get(key)
        if key in ("askcos_quarc", "forward") and run is None:
            continue
        links.append(url)
        if run is None:
            status = "미실행 · " + missing_reasons[key] if key in missing_reasons else "실행 기록 없음"
            rows.append([name, role, "—", status])
            continue
        status = status_labels.get(run.get("status"), run.get("status") or "상태 미기록")
        if key == "synthex" and run.get("status") == "failed":
            stage = (run.get("failure") or {}).get("stage") or run.get("current_stage")
            if stage == "reviewed_routes" and "routes" in run.get("completed_stages", []):
                status = "후보 경로 생성 · 최종 검토 실패"
            elif stage:
                status += " · " + stage
        elif run.get("error_type"):
            status += " · " + str(run["error_type"])
        elif key in ("drfp", "yieldbert") and run.get("results") and all(
                r.get("applicable") is False for r in run["results"]):
            status += " · 입력 단계 수율 미채택"
        rows.append([name, role, run_setting(key, run), status])
    return {"title": "모델별 역할, 버전·설정 및 실행 결과", "columns": ["모델 (원문 링크)", "역할", "버전·설정", "실행 결과"],
            "rows": rows, "widths": [.23, .09, .40, .28], "row_source_urls": links, "keep_together": True}


def stage_decisions(steps, entries, reaction_key, conditions, yields):
    """Combine only equivalent route inputs with identical evidence in the displayed columns."""
    rows = []
    for step in steps:
        primary = step["label"].split(" · ", 1)[0]
        signature = reaction_key(step["reaction_smiles"])
        ids = [r["id"] for r in entries if r.get("kind") != "structure_probe"
               and reaction_key(r["reaction_smiles"]) == signature]
        if primary in ids:
            ids.insert(0, ids.pop(ids.index(primary)))
        reaction = " + ".join(step["reactants"]) + " → " + " + ".join(step["products"])
        groups = {}
        for rid in ids or [primary]:
            chosen = yields.get(rid, {})
            values = [f"{name} {value:.2f}%" for name, value in chosen.items() if value is not None]
            outcome = " / ".join(values) if values else ("미확정" if chosen else "실행 기록 없음")
            evidence = (conditions.get(("askcos", rid), "미제공"), conditions.get(("parrot", rid), "미제공"), outcome)
            groups.setdefault(evidence, []).append(rid)
        for evidence, group in groups.items():
            rows.append([" / ".join(group), reaction, *evidence])
    return {"title": "정방향 단계별 1순위 조건 후보와 보고 가능한 수율",
            "columns": ["단계", "반응물 → 생성물", "ASKCOS v2 FP", "Parrot", "보고 수율"],
            "rows": rows, "widths": [.11, .31, .25, .21, .12], "keep_together": len(rows) <= 4}
