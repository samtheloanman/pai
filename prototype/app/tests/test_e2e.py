"""End-to-end check against a live server + fake LiteLLM. Run with ./run-e2e.sh (sets PAI_E2E=1)."""
import os
import socket
import subprocess
import sys
import time

import httpx
import pytest

pytestmark = [pytest.mark.e2e, pytest.mark.skipif(os.getenv("PAI_E2E") != "1", reason="set PAI_E2E=1 (see run-e2e.sh)")]

BASE = os.getenv("PAI_E2E_BASE", "http://127.0.0.1:8099")
FAKE = os.getenv("PAI_E2E_FAKE", "http://127.0.0.1:4999")
ANSWERS = {"name": "Zorblax", "work": "Quillwright of lanterns", "apps": "Frobnicator and Glimmer",
           "help": "Sorting my wibble schedule", "off_limits": "Never mention the plinth",
           "tone": "short and direct", "schedule": "Nine to five on Tuesdays", "people": "Gwendolyn is my cousin"}
CARD = "4111 1111 1111 1111 12/27"


def fake_requests():
    return httpx.get(f"{FAKE}/requests").json()["requests"]


def cloud_requests():
    return [r for r in fake_requests() if r.get("model") == "pai-cloud"]


def test_full_flow():
    c = httpx.Client(base_url=BASE, timeout=60)
    assert c.get("/api/memories").status_code == 401  # nothing is reachable before the owner exists
    assert c.post("/api/auth/setup", json={"passphrase": "e2e owner passphrase"}).status_code == 200

    def chat(message, history=(), **kw):
        r = c.post("/api/chat", json={"message": message, "history": list(history), **kw})
        assert r.status_code == 200, r.text
        return r.json()["reply"]

    # 1 interview: answer first 3, verify resume on a fresh server process against the same DATA_DIR
    items = list(ANSWERS.items())
    for k, v in items[:3]:
        assert c.post("/api/interview", json={"key": k, "value": v}).status_code == 200
    iv = c.get("/api/interview").json()
    assert iv["done"] is False and iv["answered"] == 3 and iv["key"] == items[3][0]

    data_dir = os.getenv("PAI_E2E_DATA_DIR")
    if data_dir:
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port2 = s.getsockname()[1]
        env2 = {**os.environ, "DATA_DIR": data_dir, "PAI_SHARED_DIR": data_dir, "PAI_EMBED": "off",
                "PAI_VAULT_KEY": "e2e-test-key", "LITELLM_URL": FAKE, "LITELLM_MASTER_KEY": "sk-test", "AUDIT_CONTENT": "0"}
        proc2 = subprocess.Popen([sys.executable, "-m", "uvicorn", "main:app", "--port", str(port2), "--log-level", "warning"], env=env2)
        try:
            c2 = httpx.Client(base_url=f"http://127.0.0.1:{port2}", timeout=30)
            for _ in range(40):
                try:
                    if c2.get("/api/health").status_code == 200:
                        break
                except httpx.HTTPError:
                    pass
                time.sleep(0.25)
            assert c2.post("/api/auth/login", json={"passphrase": "e2e owner passphrase"}).status_code == 200
            iv2 = c2.get("/api/interview").json()
            assert iv2["done"] is False and iv2["answered"] == 3 and iv2["key"] == items[3][0]
            ob2 = c2.get("/api/onboarding").json()
            saved = {q["key"]: q["answer"] for q in ob2["questions"] if q["answer"]}
            assert saved == dict(items[:3])
        finally:
            proc2.terminate()
            proc2.wait(timeout=10)

    for k, v in items[3:]:
        assert c.post("/api/interview", json={"key": k, "value": v}).status_code == 200
    assert c.get("/api/interview").json()["done"] is True
    # 2 rules: draft + edit + verify GET /api/rules reflects stored rules
    assert c.post("/api/rules/draft").json()["text"] == "fake model reply"
    assert c.get("/api/rules").json()["text"] == "fake model reply"
    assert c.put("/api/rules", json={"text": "I will stay local. I won't send without approval."}).status_code == 200
    assert c.get("/api/rules").json()["text"] == "I will stay local. I won't send without approval."
    # 3 chat
    assert chat("hello there") == "fake model reply"
    # 4 remember + edit memory + verify updated text in list and prompt
    assert chat("remember my cat is called Miso") == "Saved to memory on this box."
    mems = c.get("/api/memories").json()
    mem = next(m for m in mems if "Miso" in m["text"])
    assert c.put(f"/api/memories/{mem['id']}", json={"text": "   "}).status_code == 400
    assert c.put("/api/memories/999999", json={"text": "nope"}).status_code == 404
    assert c.put(f"/api/memories/{mem['id']}", json={"text": "my cat is called Miso Whiskers"}).status_code == 200
    assert any(m["id"] == mem["id"] and m["text"] == "my cat is called Miso Whiskers" for m in c.get("/api/memories").json())
    # 5 memory search reaches the prompt
    n = len(fake_requests())
    chat("what is my cat called Miso?")
    sent = fake_requests()[n:]
    assert any("Miso Whiskers" in str(r["messages"][0]["content"]) for r in sent if r["messages"][0]["role"] == "system")
    # 6 delete is only proposed
    assert "Approvals" in chat(f"delete memory {mem['id']}")
    assert any(m["id"] == mem["id"] for m in c.get("/api/memories").json())
    # 7 exactly one pending action, no payload
    acts = c.get("/api/actions").json()
    assert len(acts) == 1 and set(acts[0]) == {"id", "kind", "summary", "created", "expires"}
    # 8 confirm -> done, memory gone; 9 second confirm -> already_done
    assert c.post(f"/api/actions/{acts[0]['id']}/confirm").json()["status"] == "done"
    assert not any(m["id"] == mem["id"] for m in c.get("/api/memories").json())
    assert c.post(f"/api/actions/{acts[0]['id']}/confirm").json()["status"] == "already_done"
    # 10 audit
    assert c.get("/api/activity/verify").json()["intact"] is True
    log = c.get("/api/activity?limit=500").json()
    kinds = {e["kind"] for e in log}
    assert {"model_call", "route", "action_proposed", "action_confirmed", "memory_added", "memory_updated", "memory_deleted", "config_changed"} <= kinds
    blob = str(log)
    assert "Miso" not in blob and not any(v in blob for v in ANSWERS.values())
    # a second memory that stays, to make the cloud negative checks meaningful
    assert chat("remember my lucky number is 7319") == "Saved to memory on this box."
    n = len(fake_requests())
    chat("what is my lucky number 7319?")  # local: memory must be retrievable
    assert any("7319" in str(r["messages"][0]["content"]) for r in fake_requests()[n:] if r["messages"][0]["role"] == "system")
    # 11 cloud off: per-request flag alone never reaches pai-cloud
    chat("hello", cloud=True)
    assert cloud_requests() == [] and not [e for e in c.get("/api/activity?kind=outbound").json()]
    # 12 cloud on: blocked content stays local, harmless content goes out minimally
    assert c.put("/api/providers", json={"name": "openrouter", "key": "test-key-123"}).status_code == 200
    assert c.put("/api/providers/cloud", json={"enabled": True}).status_code == 200
    assert chat(f"please check {CARD}", cloud=True).startswith("I kept that on this box:")
    assert cloud_requests() == []
    # a history turn with a card number keeps the whole request local
    assert chat("hi", history=[{"role": "user", "content": CARD}], cloud=True).startswith("I kept that on this box:")
    assert cloud_requests() == []
    chat("what is the capital of France", history=[{"role": "user", "content": "marker-hist-5521"}], cloud=True)
    sent = cloud_requests()
    assert len(sent) == 1
    payload = str(sent[0])
    assert "marker-hist-5521" in payload
    assert not any(v in payload for v in ANSWERS.values()) and "7319" not in payload and "fake model reply" not in payload
    assert "7319" not in str(c.get("/api/activity?limit=500").json())
    out = c.get("/api/activity?kind=outbound").json()
    assert len(out) == 1 and set(out[0]["fields"]) <= {"pai.provider", "chars", "pai.masked_fields"}
    assert out[0]["fields"]["pai.provider"] == "openrouter"
    # 13 the key is never returned
    assert "test-key-123" not in c.get("/api/providers").text
