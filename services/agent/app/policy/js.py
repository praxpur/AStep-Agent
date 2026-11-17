"""P3/P5 JS AST 裁决。

分级门控与反绕过（POL-03）：
1. 空 ``node_types`` 返回 ``POLICY_EMPTY_RULE``（保持 P3 第 3 章兼容）。
2. 永久硬边界（任何章节/课程包均不得放开）：
   - 语法节点：``WithStatement``、``DebuggerStatement``、动态 ``import()``（``Import``/``ImportExpression``/``ImportDeclaration``）。
   - 全局/属性名：``eval``、``Function``、``importScripts``、``Worker``、``SharedWorker``、``WebSocket``、
     ``XMLHttpRequest``、``fetch``、``sessionStorage``、``indexedDB``、``window``、``self``、``parent``、
     ``top``、``frames``、``globalThis``、``Reflect``、``Proxy``、``WebAssembly``、``SharedArrayBuffer``、
     ``Atomics``、``__proto__``、``prototype``、``constructor``、``navigator``、``location``、``alert``。
3. 分级门控全局（仅当在 ``rules["globals"]`` 显式列出时放行）：
   - ``document``（Ch07/Ch08）、``localStorage``（Ch08），以及安全标准全局（``Math``/``JSON``/``Array`` 等）。
4. 反绕过：
   - ``member_access == "listed"`` 时，点访问 ``.prop`` 必须在 ``allowed_members`` 中；
   - 计算属性 ``obj[expr]`` 仅允许对非全局/非受控对象做安全索引（如 ``arr[0]``、``arr[i]``），
     严禁对 ``document``/``localStorage``/硬禁全局、字符串字面量、字符串拼接或受污染键做计算属性访问；
   - 阻断将 ``document``/``localStorage`` 或其方法进行别名转存、解构、传参或返回。
"""
from __future__ import annotations

import esprima

from . import FAIL, PASS, UNKNOWN, Issue, Verdict

MAX_SOURCE = 128_000
HARD_DENY_TYPES = frozenset(
    {
        "WithStatement",
        "DebuggerStatement",
        "Import",
        "ImportExpression",
        "ImportDeclaration",
    }
)
HARD_DENY_NAMES = frozenset(
    {
        "eval",
        "Function",
        "importScripts",
        "Worker",
        "SharedWorker",
        "WebSocket",
        "XMLHttpRequest",
        "fetch",
        "sessionStorage",
        "indexedDB",
        "window",
        "self",
        "parent",
        "top",
        "frames",
        "globalThis",
        "Reflect",
        "Proxy",
        "WebAssembly",
        "SharedArrayBuffer",
        "Atomics",
        "__proto__",
        "prototype",
        "constructor",
        "navigator",
        "location",
        "alert",
    }
)
CONTROLLED_GLOBALS = frozenset({"document", "localStorage"})
SAFE_CONTROLLED_PROPS = frozenset({"body", "head", "documentElement", "title", "length"})


def _collect_pattern_names(pattern, out: set[str]) -> None:
    if not isinstance(pattern, dict):
        return
    kind = pattern.get("type")
    if kind == "Identifier":
        name = pattern.get("name")
        if name:
            out.add(name)
    elif kind == "ObjectPattern":
        for prop in pattern.get("properties") or ():
            if isinstance(prop, dict):
                _collect_pattern_names(prop.get("value") or prop.get("argument"), out)
    elif kind == "ArrayPattern":
        for elem in pattern.get("elements") or ():
            _collect_pattern_names(elem, out)
    elif kind == "AssignmentPattern":
        _collect_pattern_names(pattern.get("left"), out)
    elif kind == "RestElement":
        _collect_pattern_names(pattern.get("argument"), out)


def _is_string_expr(expr, string_tainted: set[str]) -> bool:
    if not isinstance(expr, dict):
        return False
    kind = expr.get("type")
    if kind == "Literal":
        return isinstance(expr.get("value"), str)
    if kind == "TemplateLiteral":
        return True
    if kind == "Identifier":
        return expr.get("name") in string_tainted
    if kind == "BinaryExpression" and expr.get("operator") == "+":
        return _is_string_expr(expr.get("left"), string_tainted) or _is_string_expr(
            expr.get("right"), string_tainted
        )
    return False


def _is_safe_numeric_expr(expr, declared: set[str], string_tainted: set[str]) -> bool:
    if not isinstance(expr, dict):
        return False
    kind = expr.get("type")
    if kind == "Literal":
        val = expr.get("value")
        return isinstance(val, (int, float)) and not isinstance(val, bool)
    if kind == "Identifier":
        name = expr.get("name", "")
        return (
            name in declared
            and name not in HARD_DENY_NAMES
            and name not in CONTROLLED_GLOBALS
            and name not in string_tainted
        )
    if kind == "MemberExpression" and not expr.get("computed"):
        prop = expr.get("property") or {}
        if prop.get("type") == "Identifier" and prop.get("name") == "length":
            obj = expr.get("object") or {}
            return obj.get("type") == "Identifier" and obj.get("name") in declared
        return False
    if kind == "BinaryExpression" and expr.get("operator") in {"+", "-", "*", "/", "%"}:
        return _is_safe_numeric_expr(expr.get("left"), declared, string_tainted) and _is_safe_numeric_expr(
            expr.get("right"), declared, string_tainted
        )
    if kind == "UpdateExpression":
        return _is_safe_numeric_expr(expr.get("argument"), declared, string_tainted)
    return False


def _is_safe_computed_index(prop, declared: set[str], string_tainted: set[str]) -> bool:
    if not isinstance(prop, dict):
        return False
    kind = prop.get("type")
    if kind == "Literal":
        val = prop.get("value")
        return isinstance(val, (int, float)) and not isinstance(val, bool)
    if kind == "Identifier":
        name = prop.get("name", "")
        return (
            name not in HARD_DENY_NAMES
            and name not in CONTROLLED_GLOBALS
            and name not in string_tainted
            and (name in declared or True)  # 未声明标识由 Identifier 节点单独报 JS_GLOBAL_DENIED
        )
    if kind in {"BinaryExpression", "UpdateExpression"}:
        return _is_safe_numeric_expr(prop, declared, string_tainted)
    return False


def _root_global_name(node) -> str | None:
    """沿 MemberExpression.object 向下追溯，返回作为根的全局 Identifier 名称（不跨 CallExpression）。"""
    cur = node
    while isinstance(cur, dict) and cur.get("type") == "MemberExpression":
        cur = cur.get("object")
    if isinstance(cur, dict) and cur.get("type") == "Identifier":
        return cur.get("name")
    return None


def judge_js(source: str, path: str, rules: dict, policy_hash: str) -> Verdict:
    scope = "policy"
    node_types = frozenset(rules.get("node_types") or ())
    globals_allowed = frozenset(rules.get("globals") or ())
    if not node_types:
        return Verdict(
            FAIL,
            (Issue("POLICY_EMPTY_RULE", "当前章节未开放 JavaScript；JS 策略为空即全部阻断", path),),
            policy_hash,
            scope,
        )
    if not isinstance(source, str) or len(source.encode("utf-8")) > MAX_SOURCE:
        return Verdict(FAIL, (Issue("SIZE_LIMIT", "脚本超过 128KiB 限制", path),), policy_hash, scope)
    try:
        tree = esprima.parseScript(source, {"loc": True}).toDict()
    except Exception:
        return Verdict(
            UNKNOWN,
            (Issue("JS_UNKNOWN", "解析器不支持此语法，无法判定；请改写为更简单的写法", path),),
            policy_hash,
            scope,
        )

    issues: list[Issue] = []
    declared: set[str] = set()
    string_tainted: set[str] = set()
    member_access = rules.get("member_access", "deny")
    allowed_members = frozenset(rules.get("allowed_members") or ())

    def collect(node) -> None:
        if isinstance(node, list):
            for item in node:
                collect(item)
        elif isinstance(node, dict):
            kind = node.get("type")
            if kind == "VariableDeclarator":
                _collect_pattern_names(node.get("id"), declared)
            elif kind in {"FunctionDeclaration", "FunctionExpression", "ArrowFunctionExpression"}:
                if isinstance(node.get("id"), dict) and node["id"].get("name"):
                    declared.add(node["id"]["name"])
                for param in node.get("params") or ():
                    _collect_pattern_names(param, declared)
            elif kind == "CatchClause":
                _collect_pattern_names(node.get("param"), declared)
            for value in node.values():
                collect(value)

    collect(tree)

    # 多轮传播字符串污点变量（处理 const a = "con"; const b = a + "structor"; obj[b]）。
    def collect_tainted() -> None:
        changed = True
        while changed:
            changed = False

            def walk_taint(node) -> None:
                nonlocal changed
                if isinstance(node, list):
                    for item in node:
                        walk_taint(item)
                    return
                if not isinstance(node, dict):
                    return
                kind = node.get("type")
                if kind == "VariableDeclarator":
                    target = node.get("id") or {}
                    if target.get("type") == "Identifier" and _is_string_expr(node.get("init"), string_tainted):
                        name = target.get("name", "")
                        if name and name not in string_tainted:
                            string_tainted.add(name)
                            changed = True
                elif kind == "AssignmentExpression":
                    left = node.get("left") or {}
                    if left.get("type") == "Identifier" and _is_string_expr(node.get("right"), string_tainted):
                        name = left.get("name", "")
                        if name and name not in string_tainted:
                            string_tainted.add(name)
                            changed = True
                for val in node.values():
                    walk_taint(val)

            walk_taint(tree)

    collect_tainted()

    def _is_declaration_site(parent, parent_key: str | None) -> bool:
        if not isinstance(parent, dict):
            return False
        pk = parent.get("type")
        if pk == "VariableDeclarator" and parent_key == "id":
            return True
        if pk in {"FunctionDeclaration", "FunctionExpression", "ArrowFunctionExpression"} and (
            parent_key in {"id", "params"}
        ):
            return True
        if pk == "CatchClause" and parent_key == "param":
            return True
        if pk == "RestElement" and parent_key == "argument":
            return True
        if pk == "AssignmentPattern" and parent_key == "left":
            return True
        if pk in {"ArrayPattern", "ObjectPattern"}:
            return True
        if pk == "Property" and parent_key in {"key", "value"}:
            # ObjectPattern 中的解构绑定会在外层处理，这里只检查非计算赋值目标
            return False
        return False

    def visit(node, parent=None, parent_key: str | None = None, in_pattern: bool = False) -> None:
        if isinstance(node, list):
            for item in node:
                visit(item, parent=parent, parent_key=parent_key, in_pattern=in_pattern)
            return
        if not isinstance(node, dict):
            return

        kind = node.get("type")
        start = (node.get("loc") or {}).get("start") or {}
        line, column = int(start.get("line", 1)), int(start.get("column", 0)) + 1

        def bad(code: str, message: str) -> None:
            issues.append(Issue(code, message, path, line, column))

        if kind:
            if kind in HARD_DENY_TYPES:
                bad("JS_SYNTAX_DENIED", "该语法在本产品中永不开放")
            elif kind not in node_types:
                bad("JS_NODE_DENIED", f"当前章节未开放语法结构 {kind}")

        if kind == "Property":
            key_node = node.get("key") or {}
            computed = bool(node.get("computed"))
            if not computed:
                if key_node.get("type") == "Identifier" and key_node.get("name") in HARD_DENY_NAMES:
                    bad("JS_GLOBAL_DENIED", f"禁止使用受限属性名 {key_node['name']}")
                elif key_node.get("type") == "Literal" and key_node.get("value") in HARD_DENY_NAMES:
                    bad("JS_GLOBAL_DENIED", f"禁止使用受限属性名 {key_node['value']}")
            else:
                if key_node.get("type") == "Literal" and key_node.get("value") in HARD_DENY_NAMES:
                    bad("JS_GLOBAL_DENIED", f"禁止使用受限属性名 {key_node['value']}")
                visit(key_node, parent=node, parent_key="key", in_pattern=False)
            visit(node.get("value"), parent=node, parent_key="value", in_pattern=in_pattern)
            return

        if kind in {"LabeledStatement", "BreakStatement", "ContinueStatement"}:
            for k, v in node.items():
                if k not in {"loc", "range", "label"}:
                    visit(v, parent=node, parent_key=k, in_pattern=in_pattern)
            return

        if kind == "Identifier":
            name = node.get("name", "")
            is_decl = in_pattern or _is_declaration_site(parent, parent_key)
            if name in HARD_DENY_NAMES:
                bad("JS_GLOBAL_DENIED", f"全局对象或函数 {name} 永不开放")
            elif is_decl:
                if name in CONTROLLED_GLOBALS:
                    bad("JS_GLOBAL_DENIED", f"禁止声明或遮蔽受控全局 {name}")
            else:
                if name not in declared and name not in globals_allowed:
                    bad("JS_GLOBAL_DENIED", f"未声明或未开放的标识符 {name}")
                elif name in CONTROLLED_GLOBALS:
                    # 受控全局只允许作为非计算 MemberExpression 的直接 object 使用，
                    # 禁止别名转存、解构、传参或返回（如 const d = document; fn(localStorage)）。
                    is_direct_dot_object = (
                        isinstance(parent, dict)
                        and parent.get("type") == "MemberExpression"
                        and parent_key == "object"
                        and not parent.get("computed")
                    )
                    if not is_direct_dot_object:
                        bad("JS_GLOBAL_DENIED", f"禁止对受控全局 {name} 进行别名转存、传参或计算访问")
            return

        if kind == "MemberExpression":
            obj = node.get("object") or {}
            prop = node.get("property") or {}
            computed = bool(node.get("computed"))

            if not computed:
                prop_name = prop.get("name") if prop.get("type") == "Identifier" else None
                if prop_name in HARD_DENY_NAMES:
                    bad("JS_GLOBAL_DENIED", f"禁止访问受限属性 {prop_name}")
                elif member_access == "deny":
                    if prop_name is None or prop_name not in allowed_members:
                        bad("JS_MEMBER_DENIED", "当前章节未开放属性访问")
                else:  # member_access == "listed"
                    if prop_name is None or prop_name not in allowed_members:
                        bad("JS_MEMBER_DENIED", f"当前章节未开放属性或方法 .{prop_name or '?'}")

                # 阻止受控全局方法被提取别名（如 const q = document.querySelector; q("h1")）
                if obj.get("type") == "Identifier" and obj.get("name") in CONTROLLED_GLOBALS:
                    if prop_name not in SAFE_CONTROLLED_PROPS:
                        is_called = (
                            isinstance(parent, dict)
                            and parent.get("type") == "CallExpression"
                            and parent_key == "callee"
                        )
                        is_assigned = (
                            isinstance(parent, dict)
                            and parent.get("type") == "AssignmentExpression"
                            and parent_key == "left"
                        )
                        if not is_called and not is_assigned:
                            bad(
                                "JS_GLOBAL_DENIED",
                                f"禁止转存受控全局成员 {obj['name']}.{prop_name or '?'}",
                            )
            else:
                if member_access == "deny":
                    bad("JS_MEMBER_DENIED", "当前章节未开放计算属性访问")
                else:
                    root_global = _root_global_name(obj)
                    if root_global is not None and (
                        root_global in CONTROLLED_GLOBALS
                        or root_global in HARD_DENY_NAMES
                        or (root_global in globals_allowed and root_global not in declared)
                    ):
                        bad("JS_MEMBER_DENIED", f"禁止对全局或受控对象 {root_global} 做计算属性访问")
                    elif not _is_safe_computed_index(prop, declared, string_tainted):
                        bad("JS_MEMBER_DENIED", "计算属性仅允许安全局部索引，禁止字符串键或拼接绕过")

            visit(obj, parent=node, parent_key="object", in_pattern=False)
            if computed:
                visit(prop, parent=node, parent_key="property", in_pattern=False)
            return

        if kind == "CallExpression":
            callee = node.get("callee") or {}
            if callee.get("type") == "Identifier" and callee.get("name") in HARD_DENY_NAMES:
                bad("JS_GLOBAL_DENIED", "禁止调用动态执行或平台能力函数")
            if callee.get("type") == "Import":
                bad("JS_SYNTAX_DENIED", "禁止动态 import()")

        if kind in {"ObjectPattern", "ArrayPattern"}:
            for k, v in node.items():
                if k not in {"loc", "range"}:
                    visit(v, parent=node, parent_key=k, in_pattern=True)
            return

        if kind == "VariableDeclarator":
            visit(node.get("id"), parent=node, parent_key="id", in_pattern=True)
            visit(node.get("init"), parent=node, parent_key="init", in_pattern=False)
            return

        if kind in {"FunctionDeclaration", "FunctionExpression", "ArrowFunctionExpression"}:
            visit(node.get("id"), parent=node, parent_key="id", in_pattern=True)
            visit(node.get("params"), parent=node, parent_key="params", in_pattern=True)
            visit(node.get("body"), parent=node, parent_key="body", in_pattern=False)
            return

        if kind == "CatchClause":
            visit(node.get("param"), parent=node, parent_key="param", in_pattern=True)
            visit(node.get("body"), parent=node, parent_key="body", in_pattern=False)
            return

        if kind == "AssignmentPattern":
            visit(node.get("left"), parent=node, parent_key="left", in_pattern=True)
            visit(node.get("right"), parent=node, parent_key="right", in_pattern=False)
            return

        for key, value in node.items():
            if key not in {"loc", "range"}:
                visit(value, parent=node, parent_key=key, in_pattern=in_pattern)

    visit(tree)
    status = FAIL if issues else PASS
    return Verdict(status, tuple(issues), policy_hash, scope)
