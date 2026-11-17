"""预算与 schema 修复上限。"""
from __future__ import annotations

import pytest

from app.runtime import TaskService
from app.runtime.model import FakeModel, ProviderError

from test_runtime_support import (
    create_project,
    file_text,
    make_desk,
    make_policy,
    run_start,
)


@pytest.fixture
def desk(tmp_path):
    work = make_desk(tmp_path)
    yield work, tmp_path
    work.close()


BAD_SCHEMA = {"summary": 1, "changes": "not-a-list"}


def test_schema_invalid_after_two_repairs(desk):
    work, tmp_path = desk
    project = create_project(work, tmp_path)
    before = file_text(project, "styles.css")
    model = FakeModel([BAD_SCHEMA, BAD_SCHEMA, BAD_SCHEMA, BAD_SCHEMA])
    service = TaskService(work, model=model, policy=make_policy())

    started = run_start(service, project)
    assert started["status"] == "failed"
    assert started["reason"] == "schema_invalid"
    assert len(model.calls) == 3
    assert service.status(started["run_id"])["repairs"] == 2
    assert file_text(project, "styles.css") == before
    result = service.status(started["run_id"])["result"]
    assert result["errors"] and result["draft"] == BAD_SCHEMA


def test_model_call_budget_exceeded_preserves_draft(desk):
    work, tmp_path = desk
    project = create_project(work, tmp_path)
    before = file_text(project, "styles.css")
    model = FakeModel([BAD_SCHEMA, BAD_SCHEMA, BAD_SCHEMA])
    service = TaskService(
        work,
        model=model,
        policy=make_policy(limits={"model_calls": 1, "tool_calls": 30}),
    )

    started = run_start(service, project)
    assert started["status"] == "failed"
    assert started["reason"] == "budget_exceeded"
    assert len(model.calls) == 1
    assert started["budget"]["used"]["model_calls"] == 1
    assert file_text(project, "styles.css") == before
    result = service.status(started["run_id"])["result"]
    assert result["draft"] == BAD_SCHEMA
    assert result["reason"] == "budget_exceeded"


def test_provider_error_maps_to_provider_unavailable(desk):
    work, tmp_path = desk
    project = create_project(work, tmp_path)
    model = FakeModel([ProviderError("provider_unavailable", "模拟 429", retryable=True)])
    service = TaskService(work, model=model, policy=make_policy())

    started = run_start(service, project)
    assert started["status"] == "failed"
    assert started["reason"] == "provider_unavailable"
    assert service.status(started["run_id"])["error"]["details"]["retryable"] is True
