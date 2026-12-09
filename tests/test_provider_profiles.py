"""Offline coverage of model switching and the host-to-sidecar credential binding."""
import asyncio
from types import SimpleNamespace

import pytest

from app import main
from app.protocol import Fault, Request
from app.workspace import Workspace

OTHER = "00000000-0000-4000-8000-000000000002"


def save(work, id="primary", host="one", model="chat"):
    return work.provider_save({"id": id, "base_url": f"https://{host}.invalid/v1",
                               "model": model, "_host_nonce": "test-host"})


def binding(config):
    return {field: config[field] for field in ("id", "base_url", "model", "native_schema")}


def test_legacy_primary_add_switch_and_restart(tmp_path):
    work = Workspace(tmp_path, "test-host")
    # Existing v8 databases have a primary and a Windows credential, no active_provider setting.
    work.db.execute("INSERT INTO providers VALUES('primary','https://one.invalid/v1','chat',1,'windows-credential:primary','{}')")
    work.db.commit()
    assert work.dispatch("provider.list", {})["active"]["id"] == "primary"
    second = save(work, OTHER, "two")
    assert second["secret_reference"] == f"windows-credential:{OTHER}"
    assert work.provider_get()["id"] == OTHER
    switched = work.dispatch("provider.select", {"id": "primary"})
    assert switched["active"]["secret_reference"] == "windows-credential:primary"
    assert [p["id"] for p in switched["profiles"]] == ["primary", OTHER]
    work.close()
    work = Workspace(tmp_path, "test-host")
    try:
        assert work.provider_get()["id"] == "primary"
        assert work.provider_get(OTHER) == second
        with pytest.raises(Fault): work.provider_select({"id": "../other"})
        with pytest.raises(Fault): work.provider_select({"id": "00000000-0000-4000-8000-000000000003"})
        assert work.provider_get()["id"] == "primary"
    finally:
        work.close()


def test_inflight_snapshot_never_pairs_key_with_another_endpoint(tmp_path, monkeypatch):
    work = Workspace(tmp_path, "test-host")
    try:
        config = save(work)
        save(work, OTHER, "two")
        captured = []
        monkeypatch.setattr(main, "CompatibleChatClient", lambda *args, **kwargs: captured.append(args))
        service = SimpleNamespace(model=None)
        params = {"_provider": binding(config), "_api_key": "fixture-only", "_host_nonce": "test-host"}
        main._attach_task_model(params, work, service)
        assert captured == [("https://one.invalid/v1", "chat", "fixture-only")]
        save(work, "primary", "changed")
        with pytest.raises(Fault) as changed: main._attach_task_model(params, work, service)
        assert changed.value.code == "PROVIDER_CHANGED"
        with pytest.raises(Fault) as missing: main._attach_task_model({**params, "_api_key": ""}, work, service)
        assert missing.value.code == "PROVIDER_NOT_CONFIGURED"
        assert len(captured) == 1
    finally:
        work.close()


def test_probe_uses_snapshot_and_updates_only_that_profile(tmp_path, monkeypatch):
    work = Workspace(tmp_path, "test-host")
    try:
        first = save(work)
        save(work, OTHER, "two")
        async def offline_probe(base, model, secret, schema):
            assert (base, model, secret, schema) == ("https://one.invalid/v1", "chat", "fixture-only", True)
            return {"status": "ok", "capabilities": {"fixture": True}}
        monkeypatch.setattr(main, "probe", offline_probe)
        req = Request(v=1, id="profile_test", method="provider.probe", params={
            "_host_nonce": "test-host", "_api_key": "fixture-only", "_provider": binding(first)})
        asyncio.run(main.dispatch(req, {}, work))
        assert work.provider_get()["capabilities"] == {}  # second is still active
        assert work.provider_get("primary")["capabilities"] == {"fixture": True}
    finally:
        work.close()


def test_rotated_key_reference_must_belong_to_profile(tmp_path):
    work = Workspace(tmp_path, "test-host")
    try:
        params = {"id": OTHER, "base_url": "https://two.invalid/v1", "model": "m", "_host_nonce": "test-host"}
        ref = f"windows-credential:{OTHER}/00000000-0000-4000-8000-000000000003"
        assert work.provider_save({**params, "secret_reference": ref})["secret_reference"] == ref
        for bad_ref in ("windows-credential:primary", f"windows-credential:{OTHER}/../primary"):
            with pytest.raises(Fault):
                work.provider_save({**params, "secret_reference": bad_ref})
        assert work.provider_get()["secret_reference"] == ref
    finally:
        work.close()
