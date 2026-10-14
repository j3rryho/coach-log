"""Post-run review written by Claude from build.py's numbers (the 「AI 回顧」 button).

Two ways to get a review, both starting from the same prompt:
  - generate(): calls the Claude API with the site's key (ANTHROPIC_API_KEY or an `ant auth login`
    profile) and saves an insight file. Needs the project venv (anthropic SDK).
  - prompt_text(): the same prompt as plain text, for users who paste it into their own
    Claude / ChatGPT / Gemini subscription. Nothing is saved or verified in that case.

The model only sees values build.py computed, each with an id. Its answer must cite those ids;
the saved insight copies the values from build.py (not from the model) and build.py re-checks
every one on the next build. A review whose text contains a number that is not one of the cited
values is rejected instead of saved.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import re
from pathlib import Path

# Sonnet 5.5 is plenty for rewriting program-computed numbers into a short note, at half
# Opus 5.5's price ($2 / $10 vs $4 / $20 per million tokens) and faster for a live demo.
# Override with COACH_LOG_AI_MODEL (for example claude-opus-5-5).
MODEL = os.environ.get("COACH_LOG_AI_MODEL", "claude-sonnet-5-5")
TZ = dt.timezone(dt.timedelta(hours=8))

SYSTEM = """你是跑步訓練紀錄網站 Coach Log 的解說員，用台灣正體中文寫一份簡短的練後回顧給跑者本人看。

規則：
- 只能使用使用者訊息裡列出的數值；每個數字都必須照列出的格式寫，不能自己換算、四捨五入或推估新的數字。
- 每一句觀察都要在 evidence 欄位列出它用到的數值 id。
- 執行分數與「在目標內／比課表快」等判定是程式算的，你負責用白話解釋它代表什麼。
- 課表沒有跑到的時間算 0 分；Garmin 自己的執行分數（若有列出）算法未公開，不要猜它怎麼算，也不要說兩個分數哪個對。
- Garmin 不公開排課理由；說到這堂課的目的時，要寫明是推論。
- 不做醫療判斷，不推論受傷或疾病；不改 Garmin Coach 的課表；不用身體組成解釋這次表現。
- 語氣像教練的簡短筆記：summary 一到兩句，points 二到四點，next 零到兩點（下一次可以怎麼做）。"""

SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {"type": "string"},
        "points": {"type": "array", "items": {"$ref": "#/$defs/claim"}},
        "next": {"type": "array", "items": {"$ref": "#/$defs/claim"}},
    },
    "required": ["summary", "points", "next"],
    "additionalProperties": False,
    "$defs": {
        "claim": {
            "type": "object",
            "properties": {"text": {"type": "string"}, "evidence": {"type": "array", "items": {"type": "string"}}},
            "required": ["text", "evidence"],
            "additionalProperties": False,
        }
    },
}


class AIError(Exception):
    pass


def configured() -> bool:
    return bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"))


def key_problems(key: str) -> list:
    """What is visibly wrong with an API key string (without revealing it)."""
    if not key:
        return ["沒有設定 ANTHROPIC_API_KEY"]
    problems = []
    if key != key.strip() or " " in key:
        problems.append("前後或中間有空白")
    if any(c in key for c in "\"'“”‘’"):
        problems.append("含有引號（文字編輯可能把直引號換成彎引號）")
    elif not key.isascii():
        problems.append("含有英數字以外的字元")
    if not key.strip().startswith("sk-ant-"):
        problems.append("開頭不是 sk-ant-（請從 Claude Console 的 API Keys 建立）")
    return problems


def check_key(key=None) -> dict:
    """Format checks plus one free call (list models); the key itself is never returned."""
    key = os.environ.get("ANTHROPIC_API_KEY", "") if key is None else key
    out = {"tail": key.strip()[-4:] if key else None, "length": len(key), "problems": key_problems(key), "api": None}
    if not key or out["problems"]:
        return out
    import anthropic

    try:
        anthropic.Anthropic(api_key=key.strip()).models.list(limit=1)
        out["api"] = "ok"
    except anthropic.AuthenticationError:
        out["api"] = "金鑰無效（401）：請到 Claude Console 重新建立一把 API key"
    except anthropic.PermissionDeniedError:
        out["api"] = "這把金鑰沒有權限（403）"
    except anthropic.APIConnectionError:
        out["api"] = "連不到 Claude API"
    except anthropic.APIStatusError as e:
        out["api"] = f"Claude API 回應錯誤（{e.status_code}）"
    return out


def _pace(seconds) -> str:
    total = int(seconds + 0.5)
    return f"{total // 60}:{total % 60:02d}/km"


def evidence_items(site: dict, activity_id) -> list:
    """Values build.py computed for this run, each with an id, a label, a display text and a path."""
    aid = str(activity_id)
    detail = site["details"].get(aid) or {}
    execution, analysis, weather = detail.get("execution"), detail.get("analysis"), detail.get("weather")
    if not execution:
        raise AIError("這次跑步沒有課表可比，沒有可以解說的執行分數")
    items = []

    def add(eid, label, of, path, value, shown=None):
        if value is None:
            return
        items.append({"id": eid, "kind": "computed", "label": label, "activity_id": int(aid), "of": of, "path": path,
                      "value": value, "shown": shown if shown is not None else str(value)})

    add("score", "執行分數（%）", "execution", "score", execution["score"], f"{execution['score']}%")
    add("grade", "執行分數等級", "execution", "grade", execution["grade"])
    add("garmin_score", "Garmin 自己的執行分數（%，算法未公開）", "execution", "garmin_score", execution.get("garmin_score"),
        f"{execution['garmin_score']}%" if execution.get("garmin_score") is not None else None)
    for k, st in enumerate(execution["steps"]):
        if st["status"] in ("rest", "open"):
            continue
        i = st["index"]
        add(f"s{i}_status", f"{st['label']} 判定", "execution", f"steps[{k}].status", st["status"],
            {"in": "在目標內", "fast": "比課表快", "slow": "比課表慢", "high": "心率偏高", "low": "心率偏低",
             "mixed": "時快時慢" if st["target"]["type"] == "pace" else "心率時高時低", "missing": "沒有跑到",
             "partial": "沒跑完"}[st["status"]])
        if st.get("off_laps"):
            add(f"s{i}_laps", f"{st['label']} 圈數", "execution", f"steps[{k}].laps", st["laps"])
            add(f"s{i}_off", f"{st['label']} 超出目標的圈數", "execution", f"steps[{k}].off_laps", st["off_laps"])
        if st["status"] == "partial":
            if st.get("reps_done") is not None:
                add(f"s{i}_done", f"{st['label']} 跑完的趟數", "execution", f"steps[{k}].reps_done", st["reps_done"])
            else:
                add(f"s{i}_done", f"{st['label']} 跑完的比例", "execution", f"steps[{k}].completion", st["completion"],
                    f"{round(st['completion'] * 100)}%")
        add(f"s{i}_score", f"{st['label']} 分數", "execution", f"steps[{k}].score", st["score"], f"{st['score']:g}")
        step = analysis["steps"][i]
        actual, target = step["actual"] or {}, step["planned"]["target"] or {}
        if step["planned"].get("repeat"):
            add(f"s{i}_repeat", f"{st['label']} 趟數", "analysis", f"steps[{i}].planned.repeat", step["planned"]["repeat"])
        if target.get("type") == "pace":
            add(f"s{i}_pace", f"{st['label']} 平均配速", "analysis", f"steps[{i}].actual.pace_s_per_km", actual.get("pace_s_per_km"),
                _pace(actual["pace_s_per_km"]) if actual.get("pace_s_per_km") else None)
            add(f"s{i}_fast", f"{st['label']} 目標快端", "analysis", f"steps[{i}].planned.target.fast_s_per_km", target["fast_s_per_km"], _pace(target["fast_s_per_km"]))
            add(f"s{i}_slow", f"{st['label']} 目標慢端", "analysis", f"steps[{i}].planned.target.slow_s_per_km", target["slow_s_per_km"], _pace(target["slow_s_per_km"]))
            if actual.get("lap_pace_fastest"):
                add(f"s{i}_best", f"{st['label']} 最快一圈", "analysis", f"steps[{i}].actual.lap_pace_fastest", actual["lap_pace_fastest"], _pace(actual["lap_pace_fastest"]))
        elif target.get("type") == "hr":
            add(f"s{i}_hr_low", f"{st['label']} 目標心率下限", "analysis", f"steps[{i}].planned.target.low", target["low"])
            add(f"s{i}_hr_high", f"{st['label']} 目標心率上限", "analysis", f"steps[{i}].planned.target.high", target["high"])
        if actual.get("avg_hr"):
            add(f"s{i}_hr", f"{st['label']} 平均心率", "analysis", f"steps[{i}].actual.avg_hr", actual["avg_hr"], f"{round(actual['avg_hr'])}")
    if weather:
        add("w_temp", "氣溫（°C）", "weather", "temp_c", weather.get("temp_c"), f"{weather.get('temp_c')}°C")
        add("w_hum", "相對濕度（%）", "weather", "humidity", weather.get("humidity"), f"{weather.get('humidity')}%")
        add("w_dew", "露點（°C）", "weather", "dew_point_c", weather.get("dew_point_c"), f"{weather.get('dew_point_c')}°C")
        add("w_wind", "風速（km/h）", "weather", "wind_kmh", weather.get("wind_kmh"), f"{weather.get('wind_kmh')} km/h")
    return items


def prompt_text(site: dict, activity_id) -> str:
    activity = next(a for a in site["activities"] if str(a["id"]) == str(activity_id))
    execution = site["details"][str(activity_id)]["execution"]
    lines = [f"- {e['id']}：{e['label']} = {e['shown']}" for e in evidence_items(site, activity_id)]
    return (
        f"這是 {activity['date']} 的一次跑步：{execution.get('workout') or activity['name']}。\n"
        f"程式的判定：{execution['headline']}。{execution['summary']}\n\n"
        "可以使用的數值（只能用這些，並照這個格式寫）：\n" + "\n".join(lines) + "\n\n"
        "請寫練後回顧：summary 一到兩句；points 二到四點觀察；next 零到兩點下次的做法。每點附上用到的數值 id。"
    )


NUMBER = re.compile(r"\d+:\d{2}|\d+(?:\.\d+)?")


def check_numbers(review: dict, items: list) -> list:
    """Every number written in the review must be one of the listed values (as shown or raw)."""
    allowed = set()
    for e in items:
        allowed.update(NUMBER.findall(e["shown"]))
        if isinstance(e["value"], (int, float)):
            allowed.add(f"{e['value']:g}")
    texts = [review["summary"]] + [c["text"] for c in review["points"] + review["next"]]
    return sorted({n for t in texts for n in NUMBER.findall(t) if n not in allowed})


def _ask(system: str, prompt: str):
    """One structured-output call; returns (parsed answer, model that answered)."""
    import anthropic

    client = anthropic.Anthropic()
    try:
        # the server-side refusal fallback is an Opus 5 / Fable 5 feature; other models just report a refusal
        fallback = {"betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"} if MODEL.startswith(("claude-opus-5", "claude-fable-5")) else {}
        response = client.beta.messages.create(
            model=MODEL,
            max_tokens=16000,
            **fallback,
            output_config={"effort": "medium", "format": {"type": "json_schema", "schema": SCHEMA}},
            system=system,
            messages=[{"role": "user", "content": prompt}],
        )
    except anthropic.AuthenticationError:
        raise AIError("Claude API 金鑰無效或沒有設定") from None
    except anthropic.RateLimitError:
        raise AIError("Claude API 使用量達到上限，稍後再試") from None
    except anthropic.APIStatusError as e:
        if "credit" in str(e).lower():
            raise AIError("Claude API 帳戶沒有額度（credit）：請先在 Claude Console 儲值，或改用「複製提示到你的 AI」") from None
        raise AIError(f"Claude API 回應錯誤（{e.status_code}）") from None
    except anthropic.APIConnectionError:
        raise AIError("連不到 Claude API") from None
    if response.stop_reason == "refusal":
        raise AIError("模型拒絕產生這份解說")
    if response.stop_reason == "max_tokens":
        raise AIError("解說太長被截斷，請再試一次")
    text = next((b.text for b in response.content if b.type == "text"), None)
    return json.loads(text), response.model


def _save(insight: dict, insights_dir: Path) -> Path:
    insights_dir.mkdir(parents=True, exist_ok=True)
    path = insights_dir / f"{insight['id']}.json"
    path.write_text(json.dumps(insight, ensure_ascii=False, indent=2) + "\n")
    return path


def generate(site: dict, activity_id, insights_dir: Path) -> Path:
    """Ask Claude for the review, check it, and save it as an insight file for build.py."""
    items = evidence_items(site, activity_id)
    review, model = _ask(SYSTEM, prompt_text(site, activity_id))
    return _save(insight_from_review(site, activity_id, review, items, model), insights_dir)


def _check(review: dict, items: list) -> list:
    """Every cited id must be listed, every claim must cite something, every number must be a listed value."""
    ids = {e["id"] for e in items}
    for claim in review["points"] + review["next"]:
        unknown = [c for c in claim["evidence"] if c not in ids]
        if unknown:
            raise AIError(f"解說引用了不存在的數值：{unknown}")
        if not claim["evidence"]:
            raise AIError(f"這句沒有附依據：{claim['text']}")
    stray = check_numbers(review, items)
    if stray:
        raise AIError(f"解說裡有程式沒有算出的數字（{'、'.join(stray)}），沒有發布")
    return sorted({c for claim in review["points"] + review["next"] for c in claim["evidence"]})


def insight_from_review(site: dict, activity_id, review: dict, items: list, model: str) -> dict:
    """Check the model's answer against the listed values and turn it into an insight file."""
    cited = _check(review, items)
    activity = next(a for a in site["activities"] if str(a["id"]) == str(activity_id))
    return {
        "id": f"ai-{activity['date']}-{activity_id}",
        "language": "zh-TW",
        "subject": {"type": "activity", "activity_id": int(activity_id)},
        "kind": "post_run",
        "generated": {"by": f"Claude API ({model})", "at": dt.datetime.now(TZ).isoformat(timespec="minutes"),
                      "method": "網頁「AI 回顧」按鈕呼叫 Claude API；模型只拿到 build.py 算好的數值，數字與引用由程式核對後才發布。"},
        "summary": {"text": review["summary"], "evidence": cited or [items[0]["id"]]},
        "review": {"metrics": [], "points": review["points"], "next": review["next"]},
        "evidence": [{k: v for k, v in e.items() if k != "shown"} for e in items],
    }


# ── Pre-run briefing for a Garmin Coach workout (the plan page's button) ──

SYSTEM_PRE = """你是跑步訓練紀錄網站 Coach Log 的解說員，用台灣正體中文，在跑步前替跑者解說一堂 Garmin Coach 課表。

規則：
- 只能使用使用者訊息裡列出的數值；每個數字都必須照列出的格式寫，不能自己換算、加總、四捨五入或推估新的數字。
- 不要寫步驟編號（例如「第 1 步」），用熱身、主課、休息、緩和稱呼各段。
- 每一句都要在 evidence 欄位列出它用到的數值 id。
- 說明每一段怎麼跑（熱身、主課、恢復或休息、緩和）以及要注意什麼；配速或心率目標是一個範圍，落在範圍內比追快端重要。
- 說到這堂課的目的時，要寫明是推論（例如「可能的目的（AI 推論）」）；Garmin 不公開排課理由，不要說成 Garmin 的意思。
- 沒有天氣預報資料，不判斷當天熱不熱；不做醫療判斷；不建議修改 Garmin Coach 的課表。
- 語氣像教練的課前叮嚀：summary 一到兩句說這堂課在做什麼；points 二到四點說怎麼跑、注意什麼；next 零到兩點說跑完可以看什麼。"""

STEP_WORD = {"warmup": "熱身", "cooldown": "緩和", "interval": "主課", "active": "主課", "recovery": "恢復", "rest": "休息"}


def _duration_words(seconds) -> str:
    seconds = float(seconds)
    if seconds < 60:
        return f"{seconds:g} 秒"
    minutes = seconds / 60
    return f"{minutes:g} 分" if minutes == int(minutes) else f"{int(seconds // 60)} 分 {int(seconds % 60)} 秒"


def _pace_words(mps) -> str:
    return _pace(1000 / mps)


def evidence_items_pre(site: dict, snapshot_id: str, data_dir: Path) -> tuple:
    """(snapshot, values read from its Garmin files, step outline). Values carry the file and path build.py re-reads."""
    import build

    snap = next((s for s in site["workout_snapshots"] if s["id"] == snapshot_id), None)
    if snap is None:
        raise AIError("找不到這份課表快照")
    if snap["rest"] or not snap["detail"]:
        raise AIError("這天是休息日或快照沒有步驟明細，沒有可以解說的課表")
    snaps = build.Snapshots(data_dir / "raw")
    window_ref, detail_ref, date = snap["src"], snap["detail"]["src"], snap["date"]
    docs = {window_ref: snaps.doc(window_ref), detail_ref: snaps.doc(detail_ref)}
    items, outline = [], []

    def add(eid, label, ref, path, shown=None):
        try:
            value = build.resolve(docs[ref], path)
        except (KeyError, IndexError, TypeError):
            return None
        if value is None or value == "":
            return None
        items.append({"id": eid, "kind": "garmin", "label": label, "snapshot": ref, "path": path, "value": value,
                      "shown": shown(value) if shown else str(value)})
        return value

    add("ws_name", "課表名稱", window_ref, f"workouts[date={date}].name")
    add("ws_type", "Garmin 排課代碼", window_ref, f"workouts[date={date}].workout_type")
    add("ws_est", "Garmin 預估時間", window_ref, f"workouts[date={date}].estimated_duration_seconds", _duration_words)
    add("d_desc", "Coach 課表摘要", detail_ref, "description")
    add("d_te_label", "預估主要效益", detail_ref, "training_effect_label")
    add("d_te", "預估訓練效果", detail_ref, "estimated_training_effect")
    main = snap["detail"].get("main_label") or "主課"
    counter = iter(range(1, 100))

    def walk(steps, base):
        for i, step in enumerate(steps):
            path = f"{base}[{i}]"
            if step.get("type") == "repeat":
                n = next(counter)
                count = add(f"r{n}_count", f"第 {n} 組重複次數", detail_ref, f"{path}.repeat_count")
                outline.append(f"重複 {count} 次（r{n}_count）：")
                walk(step.get("steps", []), f"{path}.steps")
                outline.append("（重複結束）")
                continue
            n = next(counter)
            word = main if step.get("type") in ("interval", "active") else STEP_WORD.get(step.get("type"), step.get("type"))
            ids = []
            if step.get("end_condition") == "time":
                ids.append(add(f"s{n}_time", f"第 {n} 步 {word} 時間", detail_ref, f"{path}.end_condition_value", _duration_words) and f"s{n}_time")
            elif step.get("end_condition") == "distance":
                ids.append(add(f"s{n}_dist", f"第 {n} 步 {word} 距離", detail_ref, f"{path}.end_condition_value", lambda v: f"{v:g} m") and f"s{n}_dist")
            if step.get("target_type") == "pace.zone":
                # Coach sends m/s and its "low" is the faster end
                ids.append(add(f"s{n}_fast", f"第 {n} 步 {word} 目標快端", detail_ref, f"{path}.target_value_low", _pace_words) and f"s{n}_fast")
                ids.append(add(f"s{n}_slow", f"第 {n} 步 {word} 目標慢端", detail_ref, f"{path}.target_value_high", _pace_words) and f"s{n}_slow")
            elif step.get("target_type") == "heart.rate.zone":
                ids.append(add(f"s{n}_hr_low", f"第 {n} 步 {word} 目標心率下限", detail_ref, f"{path}.target_value_low") and f"s{n}_hr_low")
                ids.append(add(f"s{n}_hr_high", f"第 {n} 步 {word} 目標心率上限", detail_ref, f"{path}.target_value_high") and f"s{n}_hr_high")
            outline.append(f"第 {n} 步 {word}（{'、'.join(i for i in ids if i) or '沒有時間或目標'}）")

    detail_doc = docs[detail_ref]
    for si, seg in enumerate(detail_doc.get("segments", [])):
        walk(seg.get("steps", []), f"segments[{si}].steps")
    return snap, items, outline


def prompt_text_pre(site: dict, snapshot_id: str, data_dir: Path) -> str:
    snap, items, outline = evidence_items_pre(site, snapshot_id, data_dir)
    lines = [f"- {e['id']}：{e['label']} = {e['shown']}" for e in items]
    return (
        f"這是 {snap['date']} 的 Garmin Coach 課表：{snap['name']}（還沒跑或剛擷取）。\n"
        "步驟順序：\n" + "\n".join(outline) + "\n\n"
        "可以使用的數值（只能用這些，並照這個格式寫）：\n" + "\n".join(lines) + "\n\n"
        "請寫課前解說：summary 一到兩句；points 二到四點怎麼跑與注意事項；next 零到兩點跑完可以看什麼。每點附上用到的數值 id。"
    )


def briefing_kind(site: dict, snap: dict, now: dt.datetime) -> str:
    """pre_run while no run that day has started yet; afterwards the same text can only be retrospective."""
    started = {str(a["id"]): a.get("start_local") for a in site["activities"]}
    for p in site["pairings"]:
        if p["date"] == snap["date"] and p.get("activity_id") and started.get(str(p["activity_id"])):
            start = dt.datetime.fromisoformat(started[str(p["activity_id"])]).replace(tzinfo=TZ)
            if start <= now:
                return "retrospective"
    return "pre_run"


def insight_from_pre(site: dict, snapshot_id: str, review: dict, items: list, model: str, now=None) -> dict:
    cited = _check(review, items)
    snap = next(s for s in site["workout_snapshots"] if s["id"] == snapshot_id)
    now = now or dt.datetime.now(TZ)
    kind = briefing_kind(site, snap, now)
    uuid = (snap.get("garmin_uuid") or "nouuid").replace("-", "")[:8]
    return {
        "id": f"ai-pre-{snap['date']}-{uuid}",
        "language": "zh-TW",
        "schema": 3,
        "subject": {"type": "workout_snapshot", "snapshot_id": snapshot_id},
        "kind": kind,
        "generated": {"by": f"Claude API ({model})", "at": now.isoformat(timespec="minutes"),
                      "method": "網頁「課前 AI 解說」按鈕呼叫 Claude API；模型只拿到這份 Coach 課表快照裡的數值，數字與引用由程式核對後才發布。",
                      "note": f"根據 {snap['captured_at'][5:16].replace('T', ' ')} 擷取的課表；Coach 每天會重排，跑步當天課表若改了，這份解說只適用於舊版本。"},
        "data_as_of": snap["captured_at"],
        "summary": {"text": review["summary"], "evidence": cited or [items[0]["id"]]},
        "briefing": {"points": review["points"] + review["next"]},
        "evidence": [{k: v for k, v in e.items() if k != "shown"} for e in items],
    }


def generate_pre(site: dict, snapshot_id: str, data_dir: Path) -> Path:
    snap, items, _ = evidence_items_pre(site, snapshot_id, data_dir)
    review, model = _ask(SYSTEM_PRE, prompt_text_pre(site, snapshot_id, data_dir))
    return _save(insight_from_pre(site, snapshot_id, review, items, model), data_dir / "insights")


# ── Automatic briefings after a sync (the sync page's 「AI 自動解說」 switch) ──

def todo(site: dict, new_runs, today: str) -> tuple:
    """(runs that need a post-run review, Coach snapshots that need a pre-run briefing) after a sync.

    Reviews: new runs with an execution score and no insight yet. Briefings: today's and tomorrow's
    Coach workouts that have steps, no briefing for that version (date + UUID) yet, and no run yet."""
    reviewed = {str(a["id"]) for a in site["activities"] if a.get("insight")}
    runs = [aid for aid in new_runs
            if (site["details"].get(str(aid)) or {}).get("execution") and str(aid) not in reviewed]
    tomorrow = (dt.date.fromisoformat(today) + dt.timedelta(days=1)).isoformat()
    briefed = {(i["meta"].get("date"), i["meta"].get("garmin_uuid")) for i in site["insights"]
               if i["meta"]["subject"]["type"] == "workout_snapshot"}
    ran = {p["date"] for p in site["pairings"] if p.get("activity_id")}
    by_id = {w["id"]: w for w in site["workout_snapshots"]}
    snapshots = []
    for day in (site.get("plan") or {}).get("days", []):
        w = by_id.get(day.get("snapshot_id"))
        if not w or w["date"] not in (today, tomorrow) or w["rest"] or not w["detail"]:
            continue
        if (w["date"], w["garmin_uuid"]) in briefed or w["date"] in ran:
            continue
        snapshots.append(w["id"])
    return runs, snapshots
