"""AST-backed P0 teaching subset. This is a feasibility probe, not full course policy."""
import html5lib, tinycss2, esprima
from esprima.error_handler import Error as JsError
HTML_TAGS=set("html head title body main header footer nav section article aside h1 h2 h3 p span div a img ul ol li br strong em form label input button table thead tbody tr th td meta link style".split())
HTML_ATTRS=set("id class lang title alt src href name type value for role placeholder required disabled charset content rel scope colspan rowspan".split())
CSS_PROPERTIES=set("color background-color font-size font-family font-weight font-style text-align text-decoration line-height letter-spacing border border-color border-style border-width display".split())
CSS_IDS=set("red blue green black white gray grey transparent inherit initial unset currentcolor normal bold italic left right center justify none underline solid dotted dashed block inline inline-block hidden serif sans-serif monospace".split())
JS_FORBIDDEN=set("eval Function document window globalThis fetch XMLHttpRequest localStorage navigator self parent top frames location importScripts Worker SharedWorker WebSocket setTimeout setInterval indexedDB constructor __proto__ prototype WebAssembly Atomics SharedArrayBuffer Reflect Proxy alert".split())
JS_NODES=set("Program VariableDeclaration VariableDeclarator Identifier Literal ExpressionStatement AssignmentExpression BinaryExpression LogicalExpression UnaryExpression UpdateExpression IfStatement BlockStatement ReturnStatement FunctionDeclaration FunctionExpression ArrowFunctionExpression CallExpression ArrayExpression ObjectExpression Property ConditionalExpression ForStatement WhileStatement BreakStatement ContinueStatement EmptyStatement".split())
def issue(code,message,line=1,column=1):return dict(code=code,message=message,line=line,column=column)
def validate_css(source):
    issues=[]
    def err(node,code,msg):issues.append(issue(code,msg,getattr(node,"source_line",1),getattr(node,"source_column",1)))
    rules=tinycss2.parse_stylesheet(source,skip_comments=True,skip_whitespace=True)
    for rule in rules:
        if rule.type!="qualified-rule":err(rule,"CSS_UNKNOWN","P0只支持普通选择器规则；@规则与未知语法阻断");continue
        selector=tinycss2.serialize(rule.prelude).strip()
        # Token whitelist still parses syntax; no regex-based CSS policy.
        for token in rule.prelude:
            if token.type not in {"ident","literal","whitespace","hash"} or (token.type=="literal" and token.value not in ".#*,:>+~[]=-_"):
                err(token,"CSS_SELECTOR_UNKNOWN","无法判定的选择器")
        if not selector:err(rule,"CSS_SYNTAX","选择器为空")
        for decl in tinycss2.parse_declaration_list(rule.content,skip_comments=True,skip_whitespace=True):
            if decl.type!="declaration":err(decl,"CSS_SYNTAX","无效CSS声明");continue
            if decl.lower_name not in CSS_PROPERTIES:err(decl,"CSS_PROPERTY_DENIED",f"P0未开放属性 {decl.lower_name}");continue
            for token in decl.value:
                if token.type not in {"ident","hash","number","dimension","percentage","whitespace","literal","string"}:err(token,"CSS_VALUE_UNKNOWN","函数、url、变量及未知值阻断")
                if token.type=="literal" and token.value not in {",","/"}:err(token,"CSS_VALUE_UNKNOWN","未知值符号")
                if token.type=="ident" and decl.lower_name!="font-family" and token.value.lower() not in CSS_IDS:err(token,"CSS_VALUE_DENIED",f"未开放属性值 {token.value}")
                if token.type=="dimension" and token.lower_unit not in {"px","em","rem","pt"}:err(token,"CSS_UNIT_UNKNOWN","未开放单位")
            if decl.lower_name=="display" and tinycss2.serialize(decl.value).strip() not in {"none","block","inline","inline-block"}:err(decl,"CSS_DISPLAY_DENIED","P0视觉子集不允许Flex/Grid或变量")
    return issues

def validate_html(source):
    parser=html5lib.HTMLParser(namespaceHTMLElements=False)
    doc=parser.parse(source)
    issues=[issue("HTML_SYNTAX",str(error[1]),*error[0]) for error in parser.errors if error[1] not in {"expected-doctype-but-got-start-tag","expected-doctype-but-got-chars","expected-doctype-but-got-eof"}]
    for node in doc.iter():
        if not isinstance(node.tag,str):continue
        if node.tag not in HTML_TAGS:issues.append(issue("HTML_TAG_DENIED",f"未开放标签 {node.tag}"))
        for key,value in node.attrib.items():
            if key not in HTML_ATTRS:issues.append(issue("HTML_ATTRIBUTE_DENIED",f"未开放属性 {key}"))
            if key in {"href","src"}:
                # Conservative local-fragment/relative URL subset; all encoded schemes denied.
                value=value.strip()
                if ":" in value or value.startswith(("//","/","\\")) or "\\" in value or ".." in value:issues.append(issue("HTML_URL_DENIED","仅允许项目内相对资源和片段"))
        if node.tag=="style":issues.extend(validate_css(node.text or ""))
    return issues

def validate_js(source):
    try:tree=esprima.parseScript(source,{"loc":True}).toDict()
    except Exception as exc:return [issue("JS_UNKNOWN_SYNTAX","解析器不支持或语法无效；自动写入阻断")]
    issues=[]; declared=set()
    def collect(node):
        if isinstance(node,list):
            for n in node:collect(n)
        elif isinstance(node,dict):
            if node.get("type")=="VariableDeclarator" and node.get("id",{}).get("type")=="Identifier":declared.add(node["id"]["name"])
            if node.get("type") in {"FunctionDeclaration","FunctionExpression","ArrowFunctionExpression"}:
                if node.get("id"):declared.add(node["id"]["name"])
                for p in node.get("params",[]):
                    if p.get("type")=="Identifier":declared.add(p["name"])
            for value in node.values():collect(value)
    collect(tree)
    def visit(node):
        if isinstance(node,list):
            for n in node:visit(n)
        elif isinstance(node,dict):
            typ=node.get("type"); loc=node.get("loc",{}).get("start",{})
            def bad(code,msg):issues.append(issue(code,msg,loc.get("line",1),loc.get("column",0)+1))
            if typ and typ not in JS_NODES:bad("JS_NODE_DENIED",f"P0未开放 {typ}")
            if typ=="Identifier" and (node["name"] not in declared or node["name"] in JS_FORBIDDEN):bad("JS_GLOBAL_DENIED",f"未声明或禁止的标识符 {node['name']}")
            if typ=="CallExpression" and node.get("callee",{}).get("type")!="Identifier":bad("JS_CALL_DENIED","仅允许直接调用本地声明函数")
            for key,value in node.items():
                if key not in {"loc","range"}:visit(value)
    visit(tree)
    return issues

def validate(kind,source):
    if len(source)>128000:return {"status":"fail","issues":[issue("SIZE_LIMIT","代码超过P0限制")]}
    funcs={"html":validate_html,"css":validate_css,"javascript":validate_js}
    if kind not in funcs:return {"status":"unknown","issues":[issue("UNSUPPORTED","未知语言")]}
    problems=funcs[kind](source)
    return {"status":"fail" if problems else "pass","issues":problems,"scope":"p0_probe_subset"}
