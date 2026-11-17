"""P3 方法注册与参数边界。不启动进程、不联网、不使用浏览器。

这一层只验证「主进程放行的方法在 Python 端确实存在且参数被再校验」，
真实模型与界面链路由 P3-C 的实机验收负责。
"""
import asyncio

import pytest

import app.main as main
from app.protocol import Fault, Request
from app.runtime.service import TaskService
from app.workspace import Workspace


def make(tmp_path):
    work = Workspace(str(tmp_path / "data"), "nonce")
    work.task_service = TaskService(work)
    return work


def call(work, method, params):
    return asyncio.run(main.dispatch(Request(v=1, id="r1", method=method, params=params), {}, work))


@pytest.fixture()
def work(tmp_path):
    instance = make(tmp_path)
    try:
        yield instance
    finally:
        model = getattr(instance.task_service, "model", None)
        if model is not None and hasattr(model, "close"):
            model.close()
        instance.close()


def test_capabilities_advertise_every_task_method(work):
    health = call(work, "system.health", {})
    for method in main.TASK_METHODS:
        assert method in health["capabilities"], method
    assert health["phase"] == "P3"


def test_unknown_run_reports_run_not_found(work):
    with pytest.raises(Fault) as exc:
        call(work, "task.status", {"run_id": "does-not-exist"})
    assert exc.value.code == "RUN_NOT_FOUND"


@pytest.mark.parametrize(
    "method,params",
    [
        ("task.status", {"run_id": "x", "extra": 1}),
        ("task.apply", {"run_id": "x", "proposal_id": "p", "confirm_token": "t", "op": "rm"}),
        ("task.runs", {"installation_id": "i"}),
        ("task.start", {"project_id": "p", "mode": "collaborate", "intent": "generate", "shell": "x"}),
    ],
)
def test_params_outside_contract_are_rejected(work, method, params):
    with pytest.raises(Fault) as exc:
        call(work, method, params)
    assert exc.value.code == "INVALID_PARAMS"


def test_start_without_project_fails_before_touching_a_model(work):
    # 没有项目记录时先失败，绝不进入模型调用，也不产生半条 run 记录。
    with pytest.raises(Fault) as exc:
        call(work, "task.start", {"project_id": "missing", "mode": "collaborate", "intent": "generate"})
    assert exc.value.code in {"PROJECT_NOT_FOUND", "PROJECT_UNAVAILABLE", "REVISION_CONFLICT"}
    rows = work.db.execute("SELECT count(*) FROM runs").fetchone()[0]
    assert rows == 0


def test_api_key_requires_host_nonce(work):
    with pytest.raises(Fault) as exc:
        call(
            work,
            "task.start",
            {
                "project_id": "missing",
                "mode": "collaborate",
                "intent": "generate",
                "_api_key": "sk-not-a-real-key",
                "_host_nonce": "wrong",
            },
        )
    assert exc.value.code == "AUTHORIZATION_REQUIRED"
