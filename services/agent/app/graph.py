from typing import TypedDict
from langgraph.graph import StateGraph, START, END
class ProbeState(TypedDict):
    message: str
    result: str

def build_probe_graph():
    graph=StateGraph(ProbeState)
    graph.add_node("validate_probe",lambda state:{"result":"LangGraph: "+state["message"]})
    graph.add_edge(START,"validate_probe");graph.add_edge("validate_probe",END)
    return graph.compile()
