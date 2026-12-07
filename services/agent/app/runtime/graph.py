"""LangGraph 主流程。

十七个节点全部注册，顺序与 ``docs/ARCHITECTURE_AND_CONTRACTS.md``（归档原稿见 ``docs/archive/P3_CONTRACTS.md`` 第 4 节）一致。路由只读取
由节点写入的结构化字段（status/repair_pending/intent），不解析模型自由文本，
因此模型无法决定跳过检查或应用节点。

入口使用条件入口点：
- 新运行 → ``load_context``；
- 学生作答后 → ``specialist``；
- 用户确认应用 → ``transactional_apply``。
"""
from __future__ import annotations

from langgraph.graph import END, StateGraph

from .state import NODES, RunState, TERMINAL


def _end_if_terminal(state: RunState, default: str) -> str:
    if state.get("status") in TERMINAL:
        return "end"
    return default


def _entry(state: RunState) -> str:
    entry = state.get("entry") or "load_context"
    return (
        entry
        if entry in {"load_context", "optional_student_choice", "specialist", "transactional_apply"}
        else "load_context"
    )


def _after_choice(state: RunState) -> str:
    if state.get("status") == "waiting_student":
        return "end"
    return _end_if_terminal(state, "specialist")


def _after_schema(state: RunState) -> str:
    if state.get("status") in TERMINAL:
        return "end"
    if state.get("repair_pending"):
        return "specialist"
    return "validate_policy"


def _after_policy(state: RunState) -> str:
    if state.get("status") in TERMINAL:
        return "end"
    if state.get("repair_pending"):
        return "specialist"
    if state.get("intent") in {"diagnose", "design", "explain"} or (state.get("validated") or {}).get("changes") == []:
        return "record_evidence"
    return "stage"


def _after_preview(state: RunState) -> str:
    return _end_if_terminal(state, "present_proposal")


def _after_apply(state: RunState) -> str:
    if state.get("status") in TERMINAL:
        return "end"
    return "verify" if state.get("applied") else "end"


def _after_verify(state: RunState) -> str:
    return _end_if_terminal(state, "record_evidence")


def _on_event_loop(node):
    async def run(state: RunState) -> RunState:
        return node(state)
    return run


def build_graph(nodes, *, asynchronous: bool = False) -> object:
    """``nodes`` 需提供与 NODES 同名的方法（TaskService 实现）。"""
    graph = StateGraph(RunState)
    for name in NODES:
        node = getattr(nodes, name)
        if asynchronous:
            node = nodes.specialist_async if name == "specialist" else _on_event_loop(node)
        graph.add_node(name, node)

    graph.set_conditional_entry_point(
        _entry,
        {
            "load_context": "load_context",
            "optional_student_choice": "optional_student_choice",
            "specialist": "specialist",
            "transactional_apply": "transactional_apply",
        },
    )

    graph.add_edge("load_context", "classify_intent")
    graph.add_edge("classify_intent", "enforce_scope")
    graph.add_edge("enforce_scope", "retrieve")
    graph.add_edge("retrieve", "plan")
    graph.add_edge("plan", "optional_student_choice")
    graph.add_conditional_edges(
        "optional_student_choice",
        _after_choice,
        {"end": END, "specialist": "specialist"},
    )
    graph.add_edge("specialist", "validate_schema")
    graph.add_conditional_edges(
        "validate_schema",
        _after_schema,
        {"end": END, "specialist": "specialist", "validate_policy": "validate_policy"},
    )
    graph.add_conditional_edges(
        "validate_policy",
        _after_policy,
        {"end": END, "specialist": "specialist", "record_evidence": "record_evidence", "stage": "stage"},
    )
    graph.add_edge("stage", "preview_test")
    graph.add_conditional_edges(
        "preview_test",
        _after_preview,
        {"end": END, "present_proposal": "present_proposal"},
    )
    graph.add_edge("present_proposal", "await_apply")
    graph.add_edge("await_apply", END)
    graph.add_conditional_edges(
        "transactional_apply",
        _after_apply,
        {"end": END, "verify": "verify"},
    )
    graph.add_conditional_edges(
        "verify",
        _after_verify,
        {"end": END, "record_evidence": "record_evidence"},
    )
    graph.add_edge("record_evidence", "finish")
    graph.add_edge("finish", END)
    return graph.compile()
