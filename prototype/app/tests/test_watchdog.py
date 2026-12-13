"""The watchdog mini-agent: reads with an agent-scope token, reports, never writes."""
import importlib.util
import io
import json
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

import main
from pai import audit

PROTO = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("watchdog", PROTO / "agents" / "watchdog" / "watchdog.py")
watchdog = importlib.util.module_from_spec(spec)
spec.loader.exec_module(watchdog)


@pytest.fixture
def agent_get(client):
    """`get` backed by the real API, signed in with a freshly paired agent token."""
    code = client.post("/api/devices/pairing", json={"scope": "agent"}).json()["code"]
    token = TestClient(main.app).post("/api/auth/pair", json={"code": code, "name": "watchdog"}).json()["token"]
    bot = TestClient(main.app)

    def get(path):
        r = bot.get(path, headers={"Authorization": f"Bearer {token}"})
        if r.status_code != 200:
            raise OSError(f"{path} -> {r.status_code}")
        return r.json()
    return get


def run(get):
    out = io.StringIO()
    return watchdog.run_once(get, out), json.loads(out.getvalue())


def test_reports_an_intact_log_and_no_pending_actions(agent_get):
    assert run(agent_get) == (0, {"intact": True, "first_broken": None, "pending_actions": 0})


def test_reports_a_tampered_log_with_exit_code_1(agent_get, monkeypatch):
    monkeypatch.setattr(audit, "verify", lambda: 7)
    code, report = run(agent_get)
    assert code == 1 and report["intact"] is False and report["first_broken"] == 7


@pytest.mark.parametrize("pending,expected", [([], 0), ([{"id": "a"}], 1), ([{"id": "a"}, {"id": "b"}], 2)])
def test_counts_pending_actions(pending, expected):
    bodies = {"/api/activity/verify": {"intact": True, "first_broken": None}, "/api/actions": pending}
    assert run(bodies.__getitem__)[1]["pending_actions"] == expected


def test_a_refused_or_unreachable_box_is_exit_code_2():
    def get(path):
        raise OSError("401")
    code, report = run(get)
    assert code == 2 and report["error"] == "OSError"


def test_a_malformed_reply_is_exit_code_2_not_a_false_all_clear():
    code, report = run({"/api/activity/verify": {}, "/api/actions": []}.__getitem__)
    assert code == 2 and "error" in report


def test_watchdog_service_is_boxed_in():
    svc = yaml.safe_load((PROTO / "docker-compose.yml").read_text())["services"]["watchdog"]
    assert svc["profiles"] == ["agents"], "agents never start unless the owner asks"
    assert svc["networks"] == ["internal"] and "ports" not in svc
    assert svc["read_only"] is True and svc["cap_drop"] == ["ALL"]
    assert svc["secrets"] == ["agent_token"] and "environment" not in svc
    assert all(v.endswith(":ro") for v in svc["volumes"])
