"""
Single-file JSON data store for the AI Job Application Assistant.

Everything the app needs lives in ONE local JSON file (data_store.json):
- current_profile_state : the evolving candidate profile (the living document)
- profile_history       : what changed after each rejection analysis
- applications          : every application with status history, notes, analysis

No database is used by design — a well-structured JSON file is sufficient.
"""

import json
import os

DATA_FILE = "data_store.json"


def _empty_state():
    return {
        "current_profile_state": None,   # set when a profile is first uploaded
        "profile_uploaded": False,
        "profile_raw_text": "",
        "reference_style": None,         # style guide extracted from reference resume
        "profile_history": [],           # list of {timestamp, change, details}
        "applications": [],              # list of application objects
        "global_analysis": None,         # last computed Tab-4 result
    }


def load_data():
    """Load the JSON store, creating an empty one if it does not exist."""
    if not os.path.exists(DATA_FILE):
        data = _empty_state()
        save_data(data)
        return data
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        data = _empty_state()
        save_data(data)
    # Backfill any missing top-level keys (forward compatibility)
    base = _empty_state()
    for k, v in base.items():
        data.setdefault(k, v)
    return data


def save_data(data):
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def clear_all_data():
    """Wipe the JSON file completely back to the empty state."""
    data = _empty_state()
    save_data(data)
    return data


# ----------------------------------------------------------------------------
# PROFILE STATE (the living document)
# ----------------------------------------------------------------------------
def set_initial_profile(data, profile_state, raw_text, timestamp):
    """Install the first profile state from the uploaded document analysis."""
    data["current_profile_state"] = profile_state
    data["profile_uploaded"] = True
    data["profile_raw_text"] = raw_text
    data["profile_history"].append({
        "timestamp": timestamp,
        "change": "Initial profile loaded from uploaded document.",
        "details": {
            "skills": [s["name"] for s in profile_state.get("skills", [])],
            "experience_level": profile_state.get("experience_level"),
        },
    })
    save_data(data)
    return data


def apply_profile_update(data, rejection_result, company, timestamp):
    """
    Evolve current_profile_state using a rejection analysis result:
    - downgrade named skills to their new level
    - append new learning areas
    - record the change in profile_history
    """
    state = data.get("current_profile_state") or {
        "skills": [], "tools": [], "experience_level": "junior",
        "projects": [], "domains": [], "learning_areas": [],
    }
    skills = state.setdefault("skills", [])
    name_index = {s["name"].lower(): s for s in skills}

    applied_downgrades = []
    for dg in rejection_result.get("downgrades", []):
        name = dg.get("name", "")
        new_level = dg.get("new_level", "weak")
        existing = name_index.get(name.lower())
        if existing:
            old = existing.get("level")
            # only ever move downward: strong > moderate > weak
            order = {"strong": 3, "moderate": 2, "weak": 1}
            if order.get(new_level, 1) < order.get(old, 2):
                existing["level"] = new_level
                applied_downgrades.append(f"{name}: {old} -> {new_level}")
        else:
            # skill surfaced by the rejection but absent from profile: add it weak
            skills.append({"name": name, "level": new_level})
            applied_downgrades.append(f"{name}: added as {new_level}")

    learning = state.setdefault("learning_areas", [])
    added_learning = []
    for area in rejection_result.get("new_learning_areas", []):
        if area and area not in learning:
            learning.append(area)
            added_learning.append(area)

    data["current_profile_state"] = state
    data["profile_history"].append({
        "timestamp": timestamp,
        "change": f"Profile updated after rejection from {company}.",
        "details": {
            "downgrades": applied_downgrades,
            "new_learning_areas": added_learning,
            "analysis_summary": rejection_result.get("analysis_summary", ""),
        },
    })
    save_data(data)
    return data


# ----------------------------------------------------------------------------
# APPLICATIONS
# ----------------------------------------------------------------------------
def add_application(data, app_obj):
    data["applications"].append(app_obj)
    save_data(data)
    return data


def get_application(data, app_id):
    for app in data["applications"]:
        if app["id"] == app_id:
            return app
    return None


def update_application(data, app_id, **fields):
    app = get_application(data, app_id)
    if app:
        app.update(fields)
        save_data(data)
    return app


def set_status(data, app_id, status, timestamp):
    app = get_application(data, app_id)
    if app:
        app["status"] = status
        app.setdefault("status_history", []).append(
            {"status": status, "timestamp": timestamp}
        )
        save_data(data)
    return app


def active_applications(data):
    """Applications still in the tracking pipeline (not rejected)."""
    return [a for a in data["applications"] if a.get("status") != "Not Selected"]


def rejected_applications(data):
    return [a for a in data["applications"] if a.get("status") == "Not Selected"]
