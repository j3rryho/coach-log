"""Context report: data-source status and a few add-on reminders.

Design adapted from training-advisor (≈ /Users/se-iauho/Documents/Vibe-Coding/training-advisor,
HEAD f835ea8 plus uncommitted work as of 2026-10-06; the files below were not committed there):
  - training_advisor/domain/models.py      Capability → here SOURCES with a status, not just "file exists"
  - training_advisor/domain/engine.py      rules whose required data is missing are disabled with a reason
  - training_advisor/evidence/registry.py  each rule carries an id, version, source and review date
  - training_advisor/domain/rules/body.py  R-BIO-01 (InBody noise band) → CL-BIO-01 here
No code was copied verbatim; none of its 18 rules is enabled as-is. Pace adjustments, heat
prescriptions, nutrition, injury and load prescriptions are deliberately not ported.

Every rule only reads the built site data and appends reminders. It never edits a Coach
workout, a snapshot or any computed value (tests check this).
"""

from __future__ import annotations

import datetime as dt

STALE_AFTER_DAYS_INBODY = 30

# audience: "runner" reminders appear on the home page; "system" ones explain how the site
# reads the data (UUID changes, missing snapshots) and are listed only on the sources page.
AUDIENCES = {"runner", "system"}

RULES = [
    {
        "id": "CL-DATA-01", "version": 1, "title": "課表快照不是今天擷取的", "audience": "runner",
        "requires": {"coach_plan": {"ok", "stale"}},
        "source": {"kind": "observation", "text": "實測：Coach 每天凌晨重排（created_date 時間為 00:16），10/5 23:34 與 10/6 11:45 兩次快照中，沒跑步的 10/6 Base 也換了 UUID。",
                   "date": "2026-10-06"},
        "limits": "只看擷取時間，不知道 Coach 實際改了什麼；改了多少要重新擷取後才知道。",
        "reviewed": "2026-10-06",
    },
    {
        "id": "CL-DATA-02", "version": 1, "title": "同一天的課表 UUID 改過", "audience": "system",
        "requires": {"coach_plan": {"ok", "stale"}},
        "source": {"kind": "observation", "text": "實測：10/5 跑完 Sprint 後，Coach 立刻換掉當天課表的 UUID，completed 仍是 false。", "date": "2026-10-05"},
        "limits": "UUID 改變不代表內容改變；只提醒以跑前保存的版本為準。",
        "reviewed": "2026-10-06",
    },
    {
        "id": "CL-DATA-03", "version": 1, "title": "FIT 內嵌課表和課前快照不一致", "audience": "runner",
        "requires": {"coach_plan": {"ok", "stale"}, "fit": {"ok", "partial"}},
        "source": {"kind": "principle", "text": "課前快照是當時 Coach 給的版本，FIT 內嵌的是手錶實際執行的版本，兩者可能不同（例如手錶上改過、或用了複本）。"},
        "limits": "只比對步驟數、時長／距離與重複次數，不比對目標值。",
        "reviewed": "2026-10-06",
    },
    {
        "id": "CL-DATA-04", "version": 1, "title": "跑步日沒有課表快照", "audience": "system",
        "requires": {"activities": {"ok", "stale", "partial"}},
        "source": {"kind": "principle", "text": "Coach API 只回傳當週；沒在當天擷取的日子，課表永久缺失。沒有快照不等於休息日或輕鬆跑。"},
        "limits": "只看最近 14 天。",
        "reviewed": "2026-10-06",
    },
    {
        "id": "CL-PLAN-01", "version": 1, "title": "今天的課表還沒有課前解說", "audience": "runner",
        "requires": {"coach_plan": {"ok"}},
        "source": {"kind": "principle", "text": "課前解說要在跑步前、依當天的課表快照產生，才算課前。"},
        "limits": "需要今天擷取的課表；快照過期時停用，避免對舊版本下結論。",
        "reviewed": "2026-10-06",
    },
    {
        "id": "CL-ENV-01", "version": 1, "title": "熱天提醒", "audience": "runner",
        "requires": {"weather_forecast": {"ok"}},
        "source": {"kind": "ported", "text": "training-advisor R-ENV-01（露點分級）的提醒概念；配速放寬處方不移植。",
                   "ported_from": "training-advisor/training_advisor/domain/rules/environment.py（未提交）"},
        "limits": "只會提醒「熱」，不調整課表或配速。",
        "reviewed": "2026-10-06",
    },
    {
        "id": "CL-BIO-01", "version": 1, "title": "InBody 變化在量測誤差內", "audience": "runner",
        "requires": {"inbody": {"ok", "stale", "partial"}},
        "source": {"kind": "ported", "text": "training-advisor R-BIO-01（InBody 誤差帶）；誤差帶改為由本資料集的同日重複量測計算，不寫死個人數字。",
                   "ported_from": "training-advisor/training_advisor/domain/rules/body.py（未提交）"},
        "limits": "只說明變化是否大於同日重複量測的差距；不推斷任何一次訓練或表現的原因。量測條件（空腹、時間、運動後）沒有資料，視為未知。",
        "reviewed": "2026-10-06",
    },
]


def _t(text):
    """Same parsing as build.parse_time (passed in by report(), so there is no import cycle)."""
    return _parse(text)


_parse = None


def _source(id_, label, status, reason, as_of=None, checks=None):
    return {"id": id_, "label": label, "status": status, "reason": reason, "as_of": as_of, "checks": checks or []}


def source_status(site: dict, now: dt.datetime) -> list:
    today = now.date().isoformat()
    out = []

    plan = site.get("plan")
    if not plan:
        out.append(_source("coach_plan", "Garmin Coach 課表", "missing", "沒有任何 Coach 課表快照。"))
    else:
        snaps = {s["id"]: s for s in site["workout_snapshots"]}
        days = [snaps[d["snapshot_id"]] for d in plan["days"]]
        no_detail = [d["date"] for d in days if not d["rest"] and d["detail_status"] != "ok"]
        no_uuid = [d["date"] for d in days if not d["garmin_uuid"]]
        checks = [f"課表日數 {len(days)}", f"缺步驟明細 {len(no_detail)} 天", f"缺 UUID {len(no_uuid)} 天"]
        captured = _t(plan["captured_at"]).date().isoformat()
        covers = any(d["date"] == today for d in days)
        if no_uuid or no_detail:
            status, reason = "partial", f"必要欄位不完整：{'、'.join(no_detail + no_uuid)} 沒有步驟明細或 UUID。"
        elif captured < today:
            status, reason = "stale", f"最近一次擷取是 {captured}，不是今天；Coach 每天凌晨會重排。"
        elif not covers:
            status, reason = "stale", "最近的快照不含今天。"
        else:
            status, reason = "ok", "今天擷取，含今天的課表與步驟明細。"
        out.append(_source("coach_plan", "Garmin Coach 課表", status, reason, plan["captured_at"], checks))

    lists = [s for s in site["sources"] if s["tool"] == "get_activities_by_date"]
    if not lists:
        out.append(_source("activities", "Garmin 活動清單", "missing", "沒有活動清單快照。"))
    else:
        newest_end = max(s["args"].get("end_date", "") for s in lists)
        latest = max((s["fetched_at"] for s in lists), key=_t)
        if newest_end < today:
            status, reason = "stale", f"活動清單只涵蓋到 {newest_end}；之後的活動不在網站上。"
        else:
            status, reason = "ok", f"涵蓋到 {newest_end}。"
        out.append(_source("activities", "Garmin 活動清單", status, reason, latest, [f"清單快照 {len(lists)} 份"]))

    runs = [a for a in site["activities"] if a["kind"] == "run"]
    with_fit = [a for a in runs if a["has_analysis"]]
    if not with_fit:
        out.append(_source("fit", "FIT 內嵌課表與每圈資料", "missing", "沒有從課表啟動、且有 FIT 快照的活動。"))
    else:
        out.append(_source("fit", "FIT 內嵌課表與每圈資料", "partial" if len(with_fit) < len(runs) else "ok",
                           f"{len(with_fit)}／{len(runs)} 筆跑步有 FIT 內嵌課表；其餘只有摘要。",
                           checks=[f"有 FIT 課表 {len(with_fit)} 筆"]))

    historical = sum(1 for s in site["sources"] if s["tool"] == "get_activity_weather")
    out.append(_source("weather_forecast", "天氣預報", "missing",
                       f"沒有預報來源。現有 {historical} 份是活動當下的歷史天氣（get_activity_weather），不能當作未來預報。"))

    body = site.get("body")
    if not body or not body["latest"]:
        out.append(_source("inbody", "InBody 身體組成", "missing", "沒有 InBody 量測快照。"))
    else:
        latest = body["latest"]["date"]
        age = (now.date() - dt.date.fromisoformat(latest)).days
        status = "stale" if age > STALE_AFTER_DAYS_INBODY else "partial"
        reason = (f"最近量測 {latest}（{age} 天前）。" +
                  "量測條件（空腹、時段、是否運動後）沒有資料，視為未知。")
        checks = [f"量測 {len(body['scans'])} 筆", f"無資料欄位：{'、'.join(body['unavailable_fields']) or '無'}"]
        out.append(_source("inbody", "InBody 身體組成", status, reason, latest, checks))

    races = site.get("races") or []
    out.append(_source("races", "賽事行事曆", "ok" if races else "missing",
                       f"{len(races)} 場賽事。" if races else "沒有賽事行事曆快照。"))
    return out


def _alert(level, text, refs=None):
    return {"level": level, "text": text, "refs": refs or []}


def _evaluate(rule_id: str, site: dict, now: dt.datetime, sources: dict) -> list:
    today = now.date().isoformat()
    snaps = {s["id"]: s for s in site["workout_snapshots"]}
    if rule_id == "CL-DATA-01":
        src = sources["coach_plan"]
        if src["status"] == "stale":
            return [_alert("warn", f"{src['reason']}網站上的本週課表可能已不是 Garmin 現在的版本，請先重新擷取。", [site["plan"]["src"]])]
        return []
    if rule_id == "CL-DATA-02":
        out = []
        changed = []
        for day in site["plan"]["days"]:
            if len(day["uuids_seen"]) > 1:
                names = []
                for sid in day["history"]:
                    name = snaps[sid]["name"] or "休息"
                    if not names or names[-1] != name:
                        names.append(name)
                changed.append(f"{day['date']}（{len(day['uuids_seen'])} 個 UUID{'，' + '→'.join(names) if len(names) > 1 else ''}）")
        if changed:
            out.append(_alert("info", f"本週有 {len(changed)} 天的課表在不同擷取之間換過 UUID：{'、'.join(changed)}。"
                                      "配對與課前解說以跑步前保存的版本為準，舊版本保留不覆蓋。"))
        week = {d["date"] for d in site["plan"]["days"]}
        done = set()
        for p in site["pairings"]:
            if p["uuid_changed"] and p["activity_id"] and p["date"] not in week and p["date"] not in done:
                done.add(p["date"])
                out.append(_alert("info", f"{p['date']} 的課表 UUID 在跑步後改變；配對使用跑步前的 {p['snapshot_id']}。", [p["snapshot_id"]]))
        return out
    if rule_id == "CL-DATA-03":
        return [_alert("warn", f"{p['date']} 活動 {p['activity_id']}：FIT 內嵌「{p['fit_workout']}」和課前快照的步驟不一致，只列為候選配對。",
                       [p["snapshot_id"]])
                for p in site["pairings"] if "fit_steps_differ" in p["issues"] or "fit_name_differs" in p["issues"]]
    if rule_id == "CL-DATA-04":
        since = (now.date() - dt.timedelta(days=14)).isoformat()
        missing = [p for p in site["pairings"] if p["activity_id"] and "no_snapshot_for_date" in p["issues"] and p["date"] >= since]
        if not missing:
            return []
        dates = sorted({p["date"] for p in missing})
        return [_alert("info", f"{len(missing)} 筆跑步（{'、'.join(dates)}）當天沒有 Coach 課表快照：課表未知，網站不推定為休息日或輕鬆跑。")]
    if rule_id == "CL-PLAN-01":
        day = next((d for d in site["plan"]["days"] if d["date"] == today), None)
        if not day or snaps[day["snapshot_id"]]["rest"]:
            return []
        has = any(i["meta"]["kind"] == "pre_run" and i["meta"].get("date") == today for i in site["insights"])
        return [] if has else [_alert("info", f"今天的 {snaps[day['snapshot_id']]['name']} 還沒有課前解說。", [day["snapshot_id"]])]
    if rule_id == "CL-ENV-01":
        return []  # unreachable while no forecast source exists; kept so the disabled state is visible
    if rule_id == "CL-BIO-01":
        body = site["body"]
        daily = [d for d in body["daily"] if d.get("percent_body_fat") is not None]
        band = body["max_same_day_spread"].get("percent_body_fat") or 0
        if len(daily) < 2 or band <= 0:
            return []
        prev, last = daily[-2], daily[-1]
        delta = round(last["percent_body_fat"] - prev["percent_body_fat"], 2)
        inside = abs(delta) <= band
        return [_alert("info", f"體脂率日平均 {prev['date']} {prev['percent_body_fat']}% → {last['date']} {last['percent_body_fat']}%（{delta:+.2f}）"
                               f"{'在' if inside else '超出'}同日重複量測最大差距 {band} 的範圍{'內，不視為趨勢' if inside else '，可能是實際變化'}。"
                               "不用來解釋任何一次訓練表現。")]
    raise KeyError(rule_id)


def _disabled_reason(rule: dict, site: dict, sources: dict):
    for source_id, accepted in rule["requires"].items():
        src = sources[source_id]
        if src["status"] not in accepted:
            return f"需要「{src['label']}」（{'／'.join(sorted(accepted))}），目前是 {src['status']}：{src['reason']}"
    if rule["id"] == "CL-BIO-01":
        body = site["body"]
        if len([d for d in body["daily"] if d.get("percent_body_fat") is not None]) < 2:
            return "少於兩天的體脂率量測，無法比較。"
        if not body["max_same_day_spread"].get("percent_body_fat"):
            return "沒有同日重複量測，無法估計誤差帶。"
    return None


def report(site: dict, now: dt.datetime, parse_time) -> dict:
    global _parse
    _parse = parse_time
    sources = source_status(site, now)
    by_id = {s["id"]: s for s in sources}
    rules = []
    for rule in RULES:
        entry = {k: rule[k] for k in ("id", "version", "title", "audience", "source", "limits", "reviewed")}
        entry["requires"] = {k: sorted(v) for k, v in rule["requires"].items()}
        reason = _disabled_reason(rule, site, by_id)
        if reason:
            entry.update(status="disabled", reason=reason, alerts=[])
        else:
            alerts = _evaluate(rule["id"], site, now, by_id)
            entry.update(status="triggered" if alerts else "clear", reason=None, alerts=alerts)
        rules.append(entry)
    return {
        "as_of": now.isoformat(timespec="minutes"),
        "sources": sources,
        "rules": rules,
        "note": "情境提醒只附加說明，不修改 Garmin 原課表、快照或程式計算值；通過測試不代表規則有科學或醫療上的效力。",
    }
