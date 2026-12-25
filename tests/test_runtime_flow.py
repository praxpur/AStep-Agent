"""主流程：happy path、越界、取消、诊断、基线冲突与票据。"""
from __future__ import annotations

import asyncio
import json
import threading

import pytest

import app.main as main_mod
from app.main import dispatch, task_dispatch
from app.protocol import Fault, Request
from app.runtime import TaskService
from app.runtime.model import FakeModel
from app.runtime.state import NODES

from test_runtime_support import (
    HOST,
    create_project,
    css_proposal,
    diagnostic_report,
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


def completed_code_plan(service, project, assignment_id="P04"):
    model = service.model
    service.model = FakeModel([{
        "summary": "先确定哪些代码需要调整",
        "change_plan": {"kind": "code", "instructions": "只调整页面的指定内容"},
    }])
    try:
        result = service.start(project['project_id'], 'test', assignment_id, 'collaborate', 'design', {
            'student_request': '页面的指定内容应怎样调整？',
        })
        assert result['status'] == 'completed'
        return result['run_id']
    finally:
        service.model = model


def test_happy_path_writes_file_and_completes(desk):
    work, tmp_path = desk
    project = create_project(work, tmp_path)
    model = FakeModel([css_proposal()])
    service = TaskService(work, model=model, policy=make_policy())

    started = run_start(service, project)
    assert started["status"] == "waiting_apply"
    assert started["step"] == "await_apply"
    assert started["policy_hash"] == "a" * 64
    assert file_text(project, "styles.css") != "body { color: #173d4c; }\n"

    proposal = service.proposal(started["run_id"])
    assert proposal["proposal_id"]
    assert proposal["policy_hash"] == "a" * 64
    assert "+body { color: #173d4c; }" in proposal["diff"][0]["diff"]
    assert proposal["confirm_token"]

    applied = service.apply(started["run_id"], proposal["proposal_id"], proposal["confirm_token"])
    assert applied["status"] == "completed"
    assert applied["verified"] is True
    assert applied["paths"] == ["styles.css"]
    assert file_text(project, "styles.css") == "body { color: #173d4c; }\n"

    status = service.status(started["run_id"])
    assert status["status"] == "completed"
    assert status["step"] == "finish"
    assert status["reason"] is None
    assert status["result"]["revision"] == applied["revision"]
    assert status["result"]["evidence"]["checks"] == ["schema", "policy", "policy_recheck", "apply", "verify"]

    events = work.db.execute(
        "SELECT node,kind FROM run_events WHERE run_id=? ORDER BY seq", (started["run_id"],)
    ).fetchall()
    starts = [row["node"] for row in events if row["kind"] == "node.start"]
    assert starts == list(NODES)

    history = service.runs(project["project_id"])["runs"]
    assert [item["run_id"] for item in history] == [started["run_id"]]
    record = service.run(started["run_id"])
    assert record["status"] == "completed"
    assert any(item["kind"] == "evidence.recorded" for item in record["events"])


@pytest.mark.parametrize('line_ending', ['\n', '\r\n'], ids=['lf', 'crlf'])
@pytest.mark.parametrize('accept_heading', [True, False])
def test_rpc_requires_plan_and_reviews_each_independent_change(desk, accept_heading, line_ending):
    from pathlib import Path

    work, tmp_path = desk
    project = create_project(work, tmp_path)
    index = Path(project['root']) / 'index.html'
    before = '<div class="poem">\n  <h2>望庐山瀑布</h2>\n  <p>飞流直下三千尺</p>\n</div>\n'
    baseline = before.replace('\n', line_ending).encode('utf-8')
    index.write_bytes(baseline)
    target = before.replace('div', 'article').replace('h2', 'h1')
    service = TaskService(work, model=FakeModel([css_proposal(target, 'index.html')]), policy=make_policy())
    work.task_service = service
    request = {'project_id': project['project_id'], 'installation_id': 'test', 'assignment_id': 'P04', 'intent': 'generate'}
    with pytest.raises(Fault) as missing_plan:
        task_dispatch('task.start', request, work)
    assert missing_plan.value.code == 'PLAN_REQUIRED'
    assert service.model.calls == []

    plan_id = completed_code_plan(service, project)
    started = task_dispatch('task.start', {**request, 'source_run_id': plan_id}, work)
    assert started['status'] == 'waiting_apply'
    profile = work.memory.list_all(assignment_id='P04')['portrait']['metrics']
    assert profile['review_completion_rate'] == 0
    assert profile['counts']['ai_generation'] == profile['counts']['ai_proposal'] == 1
    proposal = task_dispatch('task.proposal', {'run_id': started['run_id']}, work)
    grouped, independent = proposal['review']
    assert [edit['before_line'] for edit in grouped['edits']] == [1, 4]
    assert [edit['before_line'] for edit in independent['edits']] == [2]
    params = {'run_id': started['run_id'], 'proposal_id': proposal['proposal_id'], 'confirm_token': proposal['confirm_token']}
    with pytest.raises(Fault) as missing_review:
        task_dispatch('task.apply', params, work)
    assert missing_review.value.code == 'REVIEW_REQUIRED'
    with pytest.raises(Fault) as incomplete_review:
        task_dispatch('task.apply', {**params, 'review_decisions': {independent['id']: 'accept'}}, work)
    assert incomplete_review.value.code == 'REVIEW_REQUIRED'
    assert index.read_bytes() == baseline

    decisions = {grouped['id']: 'reject', independent['id']: 'accept' if accept_heading else 'reject'}
    operations_before = work.db.execute("SELECT COUNT(*) FROM operations").fetchone()[0]
    applied = task_dispatch('task.apply', {**params, 'review_decisions': decisions}, work)
    assert applied['status'] == 'completed'
    assert applied['verified']
    assert applied['paths'] == (['index.html'] if accept_heading else [])
    assert bool(applied['operation_id']) is accept_heading
    expected = baseline.replace(b'h2', b'h1') if accept_heading else baseline
    assert index.read_bytes() == expected
    reapplied = task_dispatch('task.apply', {**params, 'review_decisions': decisions}, work)
    assert reapplied['paths'] == applied['paths']
    assert reapplied['operation_id'] == applied['operation_id']
    assert reapplied['idempotent']
    assert work.db.execute("SELECT COUNT(*) FROM operations").fetchone()[0] == operations_before + int(accept_heading)
    assert index.read_bytes() == expected
    profile = work.memory.list_all(assignment_id='P04')['portrait']['metrics']
    assert profile['review_completion_rate'] == 1
    assert profile['accepted_units'] == int(accept_heading)
    assert profile['rejected_units'] == 2 - int(accept_heading)
    assert profile['counts']['ai_review'] == 1
    submitted = [event for event in service.run(started['run_id'])['events'] if event['kind'] == 'review.submitted']
    assert len(submitted) == 1 and submitted[0]['data']['decisions'] == decisions
    assert len(submitted[0]['data']['units']) == 2
    assert profile['ai_chars'] > 0 if accept_heading else profile['ai_chars'] == 0

def test_policy_denied_leaves_project_untouched(desk):
    work, tmp_path = desk
    project = create_project(work, tmp_path)
    before = file_text(project, "styles.css")
    grid = {
        "summary": "使用 grid",
        "changes": [
            {"path": "styles.css", "content": "body { display: grid; }\n", "rationale": "布局"}
        ],
        "handoff": None,
    }
    service = TaskService(work, model=FakeModel([grid]), policy=make_policy())

    started = run_start(service, project)
    assert started["status"] == "failed"
    assert started["reason"] == "policy_denied"
    assert file_text(project, "styles.css") == before
    assert work.db.execute("SELECT COUNT(*) FROM proposals").fetchone()[0] == 0
    result = service.status(started["run_id"])["result"]
    assert result["verdict"]["status"] == "fail"
    assert result["verdict"]["issues"][0]["code"] == "CSS_PROPERTY_DENIED"


def test_cancel_after_model_call_discards_late_result(desk):
    work, tmp_path = desk
    project = create_project(work, tmp_path)
    before = file_text(project, "styles.css")
    holder: dict = {}

    def cancel_on_call(index, model):
        row = work.db.execute(
            "SELECT run_id FROM runs ORDER BY created_at DESC LIMIT 1"
        ).fetchone()
        assert row is not None
        holder["service"].cancel(row["run_id"])

    service = TaskService(
        work,
        model=FakeModel([css_proposal()], on_call=cancel_on_call),
        policy=make_policy(),
    )
    holder["service"] = service

    started = run_start(service, project)
    assert started["status"] == "cancelled"
    assert file_text(project, "styles.css") == before
    assert work.db.execute("SELECT COUNT(*) FROM proposals").fetchone()[0] == 0
    assert service.status(started["run_id"])["reason"] == "cancelled_by_user"

    with pytest.raises(Fault) as error:
        service.decide(started["run_id"], "d1", "x")
    assert error.value.code in {"INVALID_STATE", "CANCELLED"}


def test_diagnose_completes_without_staging(desk):
    work, tmp_path = desk
    project = create_project(work, tmp_path)
    before = file_text(project, "index.html")
    service = TaskService(
        work, model=FakeModel([diagnostic_report()]), policy=make_policy()
    )

    started = service.start(
        project["project_id"], "", "P03", "collaborate", "diagnose"
    )
    assert started["status"] == "completed"
    assert file_text(project, "index.html") == before
    assert work.db.execute("SELECT COUNT(*) FROM proposals").fetchone()[0] == 0
    result = service.status(started["run_id"])["result"]
    assert result["diagnostic"]["summary"] == "页面结构基本完整"
    assert result["evidence"]["checks"] == ["schema", "policy"]
    starts = [
        row["node"]
        for row in work.db.execute(
            "SELECT node,kind FROM run_events WHERE run_id=? ORDER BY seq",
            (started["run_id"],),
        )
        if row["kind"] == "node.start"
    ]
    assert "stage" not in starts and "transactional_apply" not in starts
    assert starts[-2:] == ["record_evidence", "finish"]


def test_automatic_history_stops_at_latest_fresh_conversation(desk):
    work, tmp_path = desk
    project = create_project(work, tmp_path)
    model = FakeModel([diagnostic_report() for _ in range(4)])
    service = TaskService(work, model=model, policy=make_policy())
    # No explicit conversation_context: exercise the backend's persisted history.
    requests = [
        {"student_request": "old-session-heading"},
        {"student_request": "old-session-followup"},
        {"student_request": "new-session-image", "fresh_conversation": "1"},
        {"student_request": "new-session-followup"},
    ]
    for decisions in requests:
        row = service.start(
            project["project_id"], "", "P03", "collaborate", "diagnose", decisions
        )
        assert row["status"] == "completed"

    assert "old-session-heading" in model.calls[1]["messages"][1]["content"]
    assert "old-session-heading" not in model.calls[2]["messages"][1]["content"]
    followup = model.calls[3]["messages"][1]["content"]
    assert "new-session-image" in followup
    assert "old-session-heading" not in followup
    assert "old-session-followup" not in followup


def test_stale_revision_blocks_apply_without_overwrite(desk):
    work, tmp_path = desk
    project = create_project(work, tmp_path)
    service = TaskService(work, model=FakeModel([css_proposal()]), policy=make_policy())
    started = run_start(service, project)
    proposal = service.proposal(started["run_id"])

    from pathlib import Path

    Path(project["root"], "styles.css").write_text("/* 外部修改 */\n", encoding="utf-8")
    result = service.apply(started["run_id"], proposal["proposal_id"], proposal["confirm_token"])
    assert result["status"] == "failed"
    assert result["reason"] == "revision_conflict"
    assert file_text(project, "styles.css") == "/* 外部修改 */\n"


def test_scope_denied_stops_before_model(desk):
    work, tmp_path = desk
    project = create_project(work, tmp_path)
    model = FakeModel([css_proposal()])
    service = TaskService(work, model=model, policy=make_policy(scopes=()))
    started = run_start(service, project)
    assert started["status"] == "failed"
    assert started["reason"] == "scope_denied"
    assert model.calls == []


def test_wrong_confirm_token_fails_before_invoking(desk):
    work, tmp_path = desk
    project = create_project(work, tmp_path)
    before = file_text(project, "styles.css")
    service = TaskService(work, model=FakeModel([css_proposal()]), policy=make_policy())
    started = run_start(service, project)
    proposal = service.proposal(started["run_id"])

    with pytest.raises(Fault) as error:
        service.apply(started["run_id"], proposal["proposal_id"], "not-the-token")
    assert error.value.code == "CONFIRMATION_REQUIRED"
    assert file_text(project, "styles.css") == before
    assert service.status(started["run_id"])["status"] == "waiting_apply"


def test_student_choice_waits_then_resumes_to_specialist(desk):
    work, tmp_path = desk
    project = create_project(work, tmp_path)
    work.db.execute(
        "INSERT INTO courses VALUES(?,?,?,?,?,?,?,?,?,?,?)",
        ("inst-1", "demo", "0.3.0", 1, "示例课程", "0" * 64, "maintainer_fixture", "store-1", 0.0, "not_approved", "{}"),
    )
    work.db.execute(
        "INSERT INTO course_chapters VALUES(?,?,?,?)",
        ("inst-1", "ch03", 3, "{}"),
    )
    assignment = {
        "id": "P03",
        "title": "颜色练习",
        "required_decisions": [
            {"id": "palette", "prompt": "选择配色", "kind": "choice", "options": ["冷色", "暖色"]}
        ],
    }
    import json

    work.db.execute(
        "INSERT INTO course_assignments VALUES(?,?,?,?)",
        ("inst-1", "P03", "ch03", json.dumps(assignment, ensure_ascii=False)),
    )
    work.db.commit()

    service = TaskService(work, model=FakeModel([css_proposal()]), policy=make_policy())
    started = service.start(
        project["project_id"], "inst-1", "P03", "collaborate", "generate"
    )
    assert started["status"] == "waiting_student"
    waiting = service.status(started["run_id"])
    assert waiting["waiting"]["decision"]["id"] == "palette"
    assert waiting["budget"]["elapsed_seconds"] < 5

    resumed = service.decide(started["run_id"], "palette", "冷色")
    assert resumed["status"] == "waiting_apply"
    assert resumed["proposal_id"]
    assert service.status(started["run_id"])["result"]["proposal_id"] == resumed["proposal_id"]


def test_slow_model_keeps_ipc_responsive_and_discards_cancelled_result(desk):
    work, tmp_path = desk
    project = create_project(work, tmp_path)
    before = file_text(project, "styles.css")
    entered = threading.Event()
    release = threading.Event()

    def slow_response(messages, schema):
        entered.set()
        assert release.wait(10)
        return css_proposal()

    service = TaskService(work, model=FakeModel([slow_response]), policy=make_policy())
    plan_id = completed_code_plan(service, project)
    work.task_service = service
    work.background_task_dispatch = True

    async def call(method, **params):
        return await dispatch(Request(v=1, id=method.replace(".", "-"), method=method, params=params), {}, work)

    async def verify():
        started = await call(
            "task.start", project_id=project["project_id"], installation_id="test",
            assignment_id="P04", mode="collaborate", intent="generate", source_run_id=plan_id,
        )
        run_id = started["run_id"]
        try:
            assert await asyncio.to_thread(entered.wait, 3)
            assert (await call("task.status", run_id=run_id))["status"] == "running"
            assert not release.is_set()
            assert (await call("task.cancel", run_id=run_id))["cancelled"]
            assert (await call("task.status", run_id=run_id))["status"] == "cancelled"
        finally:
            release.set()
            await service.drain()
        assert (await call("task.status", run_id=run_id))["status"] == "cancelled"
        assert file_text(project, "styles.css") == before
        assert work.db.execute("SELECT COUNT(*) FROM proposals").fetchone()[0] == 0

        service.model.push(css_proposal())
        followup = await call(
            "task.start", project_id=project["project_id"], installation_id="test",
            assignment_id="P04", mode="collaborate", intent="generate", source_run_id=plan_id,
        )
        await service.drain()
        next_id = followup["run_id"]
        assert (await call("task.status", run_id=next_id))["status"] == "waiting_apply"
        assert file_text(project, "styles.css") == before
        proposal = await call("task.proposal", run_id=next_id)
        result = await call(
            "task.apply", run_id=next_id, proposal_id=proposal["proposal_id"],
            confirm_token=proposal["confirm_token"], review_decisions={unit['id']: 'accept' for unit in proposal['review']},
        )
        assert result["status"] == "completed"
        assert file_text(project, "styles.css") == "body { color: #173d4c; }\n"

    asyncio.run(verify())


def test_model_context_omits_sensitive_source_and_redacts_user_input(desk):
    from pathlib import Path

    work, tmp_path = desk
    project = create_project(work, tmp_path)
    source_secret = "sk-" + "a" * 24
    user_secret = "sk-" + "b" * 24
    configured_key = "custom-provider-token"
    root = Path(project["root"])
    (root / "index.html").write_text(
        f"<!-- API_KEY = '{source_secret}' -->", encoding="utf-8",
    )
    model = FakeModel([css_proposal()])
    model.api_key = configured_key
    service = TaskService(work, model=model, policy=make_policy())
    started = service.start(
        project["project_id"], "test", "P04", "collaborate", "generate",
        {"student_request": f"我的凭据有 {user_secret} 和 {configured_key}"},
    )
    assert started["status"] == "waiting_apply"
    sent = "\n".join(message["content"] for message in model.calls[0]["messages"])
    assert source_secret not in sent
    assert user_secret not in sent
    assert configured_key not in sent
    assert "styles.css" in sent

def test_unsupported_request_can_finish_without_a_proposal(desk):
    work, tmp_path = desk
    project = create_project(work, tmp_path)
    before = file_text(project, "styles.css")
    service = TaskService(work, model=FakeModel([{"summary": "本章不支持此功能", "changes": []}]), policy=make_policy())
    started = run_start(service, project)
    assert started["status"] == "completed"
    status = service.status(started["run_id"])
    assert status["result"]["diagnostic"]["summary"] == "本章不支持此功能"
    assert status["proposal_id"] is None
    assert file_text(project, "styles.css") == before


def test_model_boundary_reply_discards_unrelated_findings_and_plan(desk):
    work, tmp_path = desk
    project = create_project(work, tmp_path)
    model = FakeModel([{
        "chapter_boundary": True,
        "summary": "本章先练习静态布局。可以用固定宽度对比排列效果。",
        "findings": [{"code": "UNRELATED", "message": "无关诊断"}],
        "suggestions": ["无关建议"],
        "change_plan": {"kind": "code", "instructions": "编写媒体查询"},
    }])
    service = TaskService(work, model=model, policy=make_policy())
    started = service.start(project["project_id"], "test", "P03", "collaborate", "diagnose",
                            {"student_request": "帮我增加媒体查询"})
    status = service.status(started["run_id"])
    assert status["status"] == "completed"
    assert status["change_plan"] is None
    assert status["proposal_id"] is None
    assert status["result"]["diagnostic"] == {
        "chapter_boundary": True,
        "summary": "本章先练习静态布局。可以用固定宽度对比排列效果。",
    }


def test_diagnostic_anchors_source_and_excludes_reference_answers(desk):
    from pathlib import Path

    work, tmp_path = desk
    project = create_project(work, tmp_path)
    root = Path(project["root"])
    (root / "参考答案").mkdir()
    (root / "参考答案" / "index.html").write_text("<p>private solution</p>", encoding="utf-8")
    (root / "questionnaire.html").write_text("<main>\n<input type='email'>\n</main>", encoding="utf-8")
    findings = [
        {"code": "FORM_LABEL", "path": "questionnaire.html", "line": 99, "message": "需要标签",
         "evidence": "<input&#x20;type='email'>"},
        {"code": "UNKNOWN", "path": "questionnaire.html", "line": 3, "message": "证据缺失", "evidence": " "},
        {"code": "FORM_LABEL", "path": "invented.html", "line": 8, "message": "无法定位", "evidence": "<input type='email'>"},
    ]
    model = FakeModel([{"summary": "检查表单", "findings": findings}])
    service = TaskService(work, model=model, policy=make_policy())
    started = service.start(project["project_id"], "test", "P03", "collaborate", "diagnose",
                            {"student_request": "查看 questionnaire.html"})
    actual = service.status(started["run_id"])["result"]["diagnostic"]["findings"]
    assert actual[0]["line"] == 2 and actual[0]["location_verified"]
    assert actual[0]["evidence"] == "<input type='email'>"
    for finding in actual[1:]:
        assert "line" not in finding and not finding["location_verified"] and not finding["evidence"]
    sent = "\n".join(message["content"] for message in model.calls[0]["messages"])
    assert "private solution" not in sent and "参考答案/index.html" not in sent
    assert "2 | <input" in sent

def test_apply_rechecks_legacy_deletion_proposal(desk):
    from app.policy import compile_policy
    from test_runtime_support import load_candidate_policy

    work, tmp_path = desk
    project = create_project(work, tmp_path)
    before = file_text(project, "styles.css")
    service = TaskService(work, model=FakeModel([css_proposal()]), policy=compile_policy(load_candidate_policy()))
    started = run_start(service, project)
    proposal = service.proposal(started["run_id"])
    # Simulate a pending deletion produced before the stricter policy.
    service.staging.get(proposal["proposal_id"]).changes = {"styles.css": None}
    result = service.apply(started["run_id"], proposal["proposal_id"], proposal["confirm_token"])
    assert result["status"] == "failed"
    assert result["reason"] == "policy_denied"
    assert file_text(project, "styles.css") == before


def _seed_waiting_student_run(work, tmp_path):
    project = create_project(work, tmp_path)
    work.db.execute(
        "INSERT INTO courses VALUES(?,?,?,?,?,?,?,?,?,?,?)",
        ("inst-1", "demo", "0.3.0", 1, "示例课程", "0" * 64, "maintainer_fixture", "store-1", 0.0, "not_approved", "{}"),
    )
    work.db.execute(
        "INSERT INTO course_chapters VALUES(?,?,?,?)",
        ("inst-1", "ch03", 3, "{}"),
    )
    assignment = {
        "id": "P03",
        "title": "颜色练习",
        "required_decisions": [
            {"id": "palette", "prompt": "选择配色", "kind": "choice", "options": ["冷色", "暖色"]}
        ],
    }
    work.db.execute(
        "INSERT INTO course_assignments VALUES(?,?,?,?)",
        ("inst-1", "P03", "ch03", json.dumps(assignment, ensure_ascii=False)),
    )
    work.db.commit()
    service = TaskService(work, model=FakeModel([]), policy=make_policy())
    started = service.start(project["project_id"], "inst-1", "P03", "collaborate", "generate")
    assert started["status"] == "waiting_student"
    return project, started


def test_task_decide_after_restart_injects_model_and_enforces_host_nonce(desk, monkeypatch):
    work, tmp_path = desk
    _, started = _seed_waiting_student_run(work, tmp_path)
    work.provider_save(
        {
            "base_url": "https://provider.invalid/v1",
            "model": "offline-test",
            "native_schema": True,
            "secret_reference": "windows-credential:primary",
            "_host_nonce": HOST,
        }
    )

    restarted = TaskService(work, model=None, policy=make_policy())
    work.task_service = restarted
    assert restarted.model is None

    for bad_params in (
        {
            "run_id": started["run_id"],
            "decision_id": "palette",
            "value": "冷色",
            "_api_key": "sk-test-decide-secret",
        },
        {
            "run_id": started["run_id"],
            "decision_id": "palette",
            "value": "冷色",
            "_api_key": "sk-test-decide-secret",
            "_host_nonce": "wrong-nonce",
        },
    ):
        with pytest.raises(Fault) as exc:
            task_dispatch("task.decide", bad_params, work)
        assert exc.value.code == "AUTHORIZATION_REQUIRED"
        assert restarted.model is None
        assert restarted.status(started["run_id"])["status"] == "waiting_student"

    captured = {}

    class StubClient(FakeModel):
        def __init__(self, base_url: str, model: str, api_key: str, *, native_schema: bool = True):
            captured["args"] = (base_url, model, api_key, native_schema)
            super().__init__([css_proposal()])

        def close(self) -> None:
            captured["closed"] = True

    monkeypatch.setattr(main_mod, "CompatibleChatClient", StubClient)
    resumed = task_dispatch(
        "task.decide",
        {
            "run_id": started["run_id"],
            "decision_id": "palette",
            "value": "冷色",
            "_api_key": "sk-test-decide-secret",
            "_host_nonce": HOST,
        },
        work,
    )
    assert isinstance(restarted.model, StubClient)
    assert captured["args"] == ("https://provider.invalid/v1", "offline-test", "sk-test-decide-secret", True)
    assert resumed["status"] == "waiting_apply"
    assert resumed["proposal_id"]
    assert restarted.status(started["run_id"])["result"]["proposal_id"] == resumed["proposal_id"]


def test_task_decide_busy_background_slot_keeps_running_model(desk, monkeypatch):
    work, tmp_path = desk
    _, started = _seed_waiting_student_run(work, tmp_path)
    work.provider_save(
        {
            "base_url": "https://provider.invalid/v1",
            "model": "offline-test",
            "native_schema": True,
            "secret_reference": "windows-credential:primary",
            "_host_nonce": HOST,
        }
    )

    class RunningModel(FakeModel):
        def __init__(self):
            super().__init__([])
            self.closed = False

        def close(self) -> None:
            self.closed = True

    active_model = RunningModel()
    service = TaskService(work, model=active_model, policy=make_policy())
    work.task_service = service

    created = []

    class UnexpectedReplacement(FakeModel):
        def __init__(self, *args, **kwargs):
            created.append(args)
            super().__init__([])

    monkeypatch.setattr(main_mod, "CompatibleChatClient", UnexpectedReplacement)

    async def verify_busy():
        blocker = asyncio.Event()
        service._active_task = asyncio.create_task(blocker.wait())
        try:
            with pytest.raises(Fault) as exc:
                task_dispatch(
                    "task.decide",
                    {
                        "run_id": started["run_id"],
                        "decision_id": "palette",
                        "value": "冷色",
                        "_api_key": "sk-test-decide-secret",
                        "_host_nonce": HOST,
                    },
                    work,
                    background=True,
                )
            assert exc.value.code == "BUSY"
            assert service.model is active_model
            assert active_model.closed is False
            assert created == []
        finally:
            blocker.set()
            await service.drain()

    asyncio.run(verify_busy())


def test_edits_apply_sequentially_and_preserve_crlf(desk):
    from pathlib import Path

    work, tmp_path = desk
    project = create_project(work, tmp_path)
    root = Path(project["root"])
    original = "body {\r\n  color: #111111;\r\n}\r\np {\r\n  color: #222222;\r\n}\r\n"
    (root / "styles.css").write_bytes(original.encode("utf-8"))

    proposal_payload = {
        "summary": "局部修改正文与段落颜色",
        "changes": [
            {
                "path": "styles.css",
                "edits": [
                    {
                        "search": "body {\n  color: #111111;\n}",
                        "replace": "body {\n  color: #173d4c;\n}",
                    },
                    {
                        "search": "color: #173d4c;",
                        "replace": "color: #184a5c;",
                    },
                ],
                "rationale": "局部精确替换",
            }
        ],
        "handoff": None,
    }
    service = TaskService(work, model=FakeModel([proposal_payload]), policy=make_policy())
    started = run_start(service, project)
    assert started["status"] == "waiting_apply"
    proposal = service.proposal(started["run_id"])
    applied = service.apply(started["run_id"], proposal["proposal_id"], proposal["confirm_token"])
    assert applied["status"] == "completed"
    actual = (root / "styles.css").read_bytes().decode("utf-8")
    assert actual == "body {\r\n  color: #184a5c;\r\n}\r\np {\r\n  color: #222222;\r\n}\r\n"


def test_edits_self_repair_on_ambiguous_truncation_marker_and_exhaustion(desk):
    from pathlib import Path

    work, tmp_path = desk
    project = create_project(work, tmp_path)
    root = Path(project["root"])
    (root / "styles.css").write_text(
        "h1 { color: #111; }\np { color: #111; }\n",
        encoding="utf-8",
    )

    ambiguous_edit = {
        "summary": "改标题颜色",
        "changes": [
            {
                "path": "styles.css",
                "edits": [{"search": "color: #111;", "replace": "color: #173d4c;"}],
                "rationale": "改颜色",
            }
        ],
        "handoff": None,
    }
    trunc_marker_edit = {
        "summary": "带截断标记",
        "changes": [
            {
                "path": "styles.css",
                "edits": [{"search": "h1 { color: #111; }", "replace": "h1 { color: #173d4c; }\n…（已截断）"}],
                "rationale": "改颜色",
            }
        ],
        "handoff": None,
    }
    fixed_edit = {
        "summary": "精确改 h1 颜色",
        "changes": [
            {
                "path": "styles.css",
                "edits": [{"search": "h1 { color: #111; }", "replace": "h1 { color: #173d4c; }"}],
                "rationale": "精确替换",
            }
        ],
        "handoff": None,
    }
    model = FakeModel([ambiguous_edit, trunc_marker_edit, fixed_edit])
    service = TaskService(work, model=model, policy=make_policy())
    started = run_start(service, project)
    assert started["status"] == "waiting_apply"
    status = service.status(started["run_id"])
    assert status["repairs"] == 2
    assert len(model.calls) == 3
    assert "匹配到 2 处" in model.calls[1]["messages"][1]["content"]
    assert "…（已截断）" in model.calls[2]["messages"][1]["content"]

    proposal = service.proposal(started["run_id"])
    service.apply(started["run_id"], proposal["proposal_id"], proposal["confirm_token"])
    assert file_text(project, "styles.css") == "h1 { color: #173d4c; }\np { color: #111; }\n"

    # 用尽 repair_limit 后仍失败应中止为 policy_denied
    missing_edit = {
        "summary": "不存在的片段",
        "changes": [
            {
                "path": "styles.css",
                "edits": [{"search": "not-in-file", "replace": "x"}],
                "rationale": "测试失败",
            }
        ],
        "handoff": None,
    }
    exhaust_model = FakeModel([missing_edit, missing_edit, missing_edit])
    exhaust_service = TaskService(work, model=exhaust_model, policy=make_policy())
    failed = run_start(exhaust_service, project)
    assert failed["status"] == "failed"
    assert failed["reason"] == "policy_denied"


def test_truncated_file_blocks_full_content_overwrite_and_repairs_with_edits(desk):
    from pathlib import Path

    work, tmp_path = desk
    project = create_project(work, tmp_path)
    root = Path(project["root"])
    body_padding = "\n".join(f"<p>保留第 {i:04d} 行正文内容，确保超过一万两千字符阈值。</p>" for i in range(420))
    long_html = f"<!doctype html>\n<html><body><h1>原标题</h1>\n{body_padding}\n<p>尾部锚点</p>\n</body></html>\n"
    assert len(long_html) > 12000
    (root / "index.html").write_text(long_html, encoding="utf-8")

    overwrite_attempt = {
        "summary": "整篇覆盖 index.html",
        "changes": [
            {
                "path": "index.html",
                "content": "<!doctype html>\n<html><body><h1>新标题</h1></body></html>\n",
                "rationale": "直接覆盖",
            }
        ],
        "handoff": None,
    }
    edits_repair = {
        "summary": "改为局部替换标题",
        "changes": [
            {
                "path": "index.html",
                "edits": [{"search": "<h1>原标题</h1>", "replace": "<h1>新标题</h1>"}],
                "rationale": "保留尾部内容",
            }
        ],
        "handoff": None,
    }
    model = FakeModel([overwrite_attempt, edits_repair])
    service = TaskService(work, model=model, policy=make_policy())
    started = run_start(service, project)
    assert started["status"] == "waiting_apply"
    detail = service.run(started["run_id"])
    assert "index.html" in detail["state"]["context"]["truncated_files"]
    assert "必须使用 edits" in model.calls[0]["messages"][1]["content"]
    assert "TRUNCATED_FILE_REQUIRES_EDITS" in model.calls[1]["messages"][1]["content"]

    proposal = service.proposal(started["run_id"])
    applied = service.apply(started["run_id"], proposal["proposal_id"], proposal["confirm_token"])
    assert applied["status"] == "completed"
    updated = file_text(project, "index.html")
    assert "<h1>新标题</h1>" in updated
    assert "<p>尾部锚点</p>" in updated
    assert len(updated) == len(long_html)


def test_handoff_context_passes_prior_summary_and_reason_to_next_role(desk):
    from test_runtime_support import FakePolicy

    work, tmp_path = desk
    project = create_project(work, tmp_path)
    policy = FakePolicy(
        policy_id="open-roles",
        chapter_id="",
        role_id="semantic",
        course_version="0.3.0",
        hash="b" * 64,
        rules={
            "html": {"tags": frozenset({"html", "body", "main", "h1", "p"}), "attributes": frozenset({"class"}), "url_kinds": frozenset({"relative"})},
            "css": {"properties": {"color": None}, "at_rules": frozenset()},
            "js": {"node_types": frozenset(), "globals": frozenset(), "member_access": "deny", "allowed_members": frozenset()},
        },
        write_scopes=("**",),
        protected_files=frozenset(),
        limits={"model_calls": 12, "tool_calls": 30},
    )
    first_draft = {
        "summary": "已完成结构评估，建议由视觉设计调整主色调",
        "changes": [],
        "handoff": {"role": "visual", "reason": "需要统一页面对比度配色"},
    }
    second_draft = css_proposal()
    model = FakeModel([first_draft, second_draft])
    service = TaskService(work, model=model, policy=policy)
    started = service.start(
        project["project_id"], "", "P03", "collaborate", "generate",
        {"preferred_role": "semantic"},
    )
    assert started["status"] == "waiting_apply"
    assert started["role_id"] == "visual"
    assert len(model.calls) == 2
    second_prompt = model.calls[1]["messages"][1]["content"]
    assert "semantic -> visual" in second_prompt
    assert "需要统一页面对比度配色" in second_prompt
    assert "已完成结构评估，建议由视觉设计调整主色调" in second_prompt
    detail = service.run(started["run_id"])
    assert detail["state"]["context"]["handoff_notes"] == [
        {
            "from": "semantic",
            "to": "visual",
            "reason": "需要统一页面对比度配色",
            "summary": "已完成结构评估，建议由视觉设计调整主色调",
        }
    ]


def test_cancel_releases_background_slot_immediately_and_exposes_stream_progress(desk):
    work, tmp_path = desk
    project = create_project(work, tmp_path)
    entered = threading.Event()
    release = threading.Event()

    class StreamingMockModel:
        def __init__(self):
            self.closed = False
            self.calls = 0

        def close(self) -> None:
            self.closed = True

        def complete(self, messages, schema=None, *, cancel_event=None, on_progress=None):
            self.calls += 1
            if self.calls == 1:
                assert cancel_event is not None and on_progress is not None
                on_progress(128, '{"summary":"流式生成中...')
                entered.set()
                assert release.wait(10)
                return css_proposal()
            return css_proposal("body { color: #0f3a4a; }\n")

    model = StreamingMockModel()
    service = TaskService(work, model=model, policy=make_policy())
    plan_id = completed_code_plan(service, project)
    work.task_service = service
    work.background_task_dispatch = True

    async def call(method, **params):
        return await dispatch(Request(v=1, id=method.replace(".", "-"), method=method, params=params), {}, work)

    async def verify():
        started = await call(
            "task.start", project_id=project["project_id"], installation_id="test",
            assignment_id="P04", mode="collaborate", intent="generate", source_run_id=plan_id,
        )
        run_id = started["run_id"]
        try:
            assert await asyncio.to_thread(entered.wait, 3)
            st = await call("task.status", run_id=run_id)
            assert st["status"] == "running"
            assert st["stream_progress"] == {"chars": 128, "answer": {"summary": "流式生成中..."}}

            cancelled = await call("task.cancel", run_id=run_id)
            assert cancelled["cancelled"] is True
            assert model.closed is True
            st_after = await call("task.status", run_id=run_id)
            assert st_after["status"] == "cancelled"
            assert st_after["stream_progress"] is None

            # 在旧线程尚未释放 release 时，后台槽位应已立即释放，可直接发起下一个后台任务
            assert not release.is_set()
            followup = await call(
                "task.start", project_id=project["project_id"], installation_id="test",
                assignment_id="P04", mode="collaborate", intent="generate", source_run_id=plan_id,
            )
            await service.drain()
            next_st = await call("task.status", run_id=followup["run_id"])
            assert next_st["status"] == "waiting_apply"
            assert next_st["stream_progress"] is None
            assert (await call("task.status", run_id=run_id))["status"] == "cancelled"
        finally:
            release.set()
            await service.drain()

    asyncio.run(verify())
