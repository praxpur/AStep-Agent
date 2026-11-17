"""Versioned data-only course contracts. Package review metadata never grants runtime authority."""
from typing import Annotated,Literal
from pathlib import PurePosixPath
from pydantic import BaseModel,ConfigDict,Field,AfterValidator,model_validator,field_validator

def package_path(value):
 if len(value)>240 or not value or value.startswith(("/","\\")) or "\\" in value or ":" in value or any(ord(c)<32 for c in value):raise ValueError("unsafe package path")
 for part in value.split("/"):
  if not part or part in {".",".."} or part.startswith(".") or part.rstrip(" .")!=part or any(c in '<>"|?*' for c in part) or part.split(".")[0].rstrip(" .").casefold() in {"con","prn","aux","nul",*(f"com{i}" for i in range(1,10)),*(f"lpt{i}" for i in range(1,10))}:raise ValueError("unsafe package path")
 return value
SafePath=Annotated[str,AfterValidator(package_path)]
Identifier=Annotated[str,Field(pattern=r"^[a-z][a-z0-9_.-]{1,95}$",max_length=96)]
ChapterId=Annotated[str,Field(pattern=r"^ch(?:0[1-9]|10)$")]
AssignmentId=Annotated[str,Field(pattern=r"^P(?:0[1-9]|1[0-3])$")]
Sha256=Annotated[str,Field(pattern=r"^[a-f0-9]{64}$")]
ShortText=Annotated[str,Field(min_length=1,max_length=200)]
class Contract(BaseModel):model_config=ConfigDict(extra="forbid",strict=True)
class Locator(Contract):
 kind:Literal["lines","paragraph","table_cell","page","heading"]
 heading_path:list[ShortText]=Field(default_factory=list,max_length=20)
 start:int|None=Field(default=None,ge=1,le=1000000)
 end:int|None=Field(default=None,ge=1,le=1000000)
 paragraph:int|None=Field(default=None,ge=1,le=1000000)
 table:int|None=Field(default=None,ge=1,le=100000)
 row:int|None=Field(default=None,ge=1,le=100000)
 column:int|None=Field(default=None,ge=1,le=10000)
 page:int|None=Field(default=None,ge=1,le=100000)
 @model_validator(mode="after")
 def valid_location(self):
  if self.kind=="lines" and (self.start is None or self.end is None or self.end<self.start):raise ValueError("line range required")
  if self.kind=="paragraph" and self.paragraph is None:raise ValueError("paragraph required")
  if self.kind=="table_cell" and any(x is None for x in (self.table,self.row,self.column)):raise ValueError("table coordinates required")
  if self.kind=="page" and self.page is None:raise ValueError("real PDF page required")
  if self.kind=="heading" and not self.heading_path:raise ValueError("heading path required")
  return self
class SourceRef(Contract):
 source_id:Identifier
 locator:Locator
class Source(Contract):
 id:Identifier
 title:ShortText
 format:Literal["markdown","txt","docx","pdf","html"]
 path:SafePath|None=None
 material_state:Literal["available","partial","outline_only","missing"]
 origin:str=Field(default="user_provided",max_length=2000)
 license_note:str=Field(default="unknown",max_length=1000)
 @model_validator(mode="after")
 def available_has_file(self):
  if self.material_state in {"available","partial"} and self.path is None:raise ValueError("provided material needs a file")
  if self.path is not None and not self.path.startswith("sources/"):raise ValueError("source file must be under sources")
  return self
class Chapter(Contract):
 schema_version:Literal[1]=1
 id:ChapterId
 order:int=Field(ge=1,le=10)
 title:ShortText
 material_state:Literal["available","partial","outline_only","missing"]
 knowledge_ids:list[Identifier]=Field(default_factory=list,max_length=1000)
 assignment_ids:list[AssignmentId]=Field(default_factory=list,max_length=13)
 source_refs:list[SourceRef]=Field(default_factory=list,max_length=30)
class KnowledgeUnit(Contract):
 schema_version:Literal[1]=1
 id:Identifier
 chapter_id:ChapterId
 title:ShortText
 kind:Literal["required","elective","template"]
 prerequisites:list[Identifier]=Field(default_factory=list,max_length=100)
 material_state:Literal["available","partial","outline_only","missing"]
 source_refs:list[SourceRef]=Field(default_factory=list,max_length=30)
 summary:str=Field(default="",max_length=2000)
 @model_validator(mode="after")
 def sourced(self):
  if self.material_state=="available" and not self.source_refs:raise ValueError("available body requires source locations")
  if self.id in self.prerequisites:raise ValueError("self prerequisite")
  return self
class HtmlRules(Contract):
 tags:list[ShortText]=Field(default_factory=list,max_length=200)
 attributes:list[ShortText]=Field(default_factory=list,max_length=200)
 url_kinds:list[Literal["relative","fragment"]]=Field(default_factory=list,max_length=2)
class CssRules(Contract):
 properties:dict[str,list[ShortText]]=Field(default_factory=dict,max_length=300)
 at_rules:list[ShortText]=Field(default_factory=list,max_length=20)
class JsRules(Contract):
 node_types:list[ShortText]=Field(default_factory=list,max_length=100)
 globals:list[ShortText]=Field(default_factory=list,max_length=100)
 member_access:Literal["deny","listed"]="deny"
 allowed_members:list[ShortText]=Field(default_factory=list,max_length=200)
ToolId=Literal["read_project","retrieve_course","propose_patch","validate_patch","capture_preview","browser_action","run_logic_cases","import_asset","snapshot","export_site"]
OutputType=Literal["content_outline","design_spec","patch_proposal","asset_manifest","test_report","diagnostic_report","release_bundle","learning_feedback"]
RoleId=Literal["environment","semantic","visual","layout","motion","logic","dom","interaction","responsive","release","asset","review","tutor"]
class Policy(Contract):
 schema_version:Literal[1]=1
 id:Identifier
 chapter_id:ChapterId
 role_id:RoleId
 knowledge_ids:list[Identifier]=Field(default_factory=list,max_length=1000)
 output_types:list[OutputType]=Field(max_length=8)
 tool_ids:list[ToolId]=Field(max_length=10)
 write_scopes:list[str]=Field(default_factory=list,max_length=30)
 html_rules:HtmlRules=Field(default_factory=HtmlRules)
 css_rules:CssRules=Field(default_factory=CssRules)
 js_rules:JsRules=Field(default_factory=JsRules)
 external_network:Literal[False]=False
 dependency_changes:Literal[False]=False
 review_state:Literal["needs_review","reviewed"]="needs_review"
 model_call_limit:int=Field(default=12,ge=0,le=12)
 tool_call_limit:int=Field(default=30,ge=0,le=30)
 @field_validator("write_scopes")
 @classmethod
 def safe_globs(cls,values):
  for value in values:
   package_path(value.replace("**","wildcard").replace("*","wildcard"))
  return values
class CheckSpec(Contract):
 check_id:Literal["syntax.html_p0","syntax.css_p0","syntax.js_p0","browser.screenshot"]
 path:SafePath="index.html"
class Decision(Contract):
 id:Identifier
 prompt:ShortText
 kind:Literal["choice","text"]="text"
 options:list[ShortText]=Field(default_factory=list,max_length=10)
 @model_validator(mode="after")
 def choices_present(self):
  if self.kind=="choice" and len(self.options)<2:raise ValueError("choice requires options")
  return self
class CaseData(Contract):
 kind:Literal["success","scope_denied","repair"]
 input:str=Field(min_length=1,max_length=8000)
 expected:str=Field(min_length=1,max_length=2000)
class Assignment(Contract):
 schema_version:Literal[1]=1
 id:AssignmentId
 chapter_id:ChapterId
 title:ShortText
 prerequisites:list[Identifier]=Field(default_factory=list,max_length=200)
 policy_ids:list[Identifier]=Field(min_length=1,max_length=20)
 allowed_outputs:list[OutputType]=Field(min_length=1,max_length=8)
 starter_files:dict[SafePath,SafePath]=Field(default_factory=dict,max_length=100)
 protected_files:list[SafePath]=Field(default_factory=list,max_length=50)
 required_decisions:list[Decision]=Field(min_length=1,max_length=20)
 checks:list[CheckSpec]=Field(min_length=1,max_length=30)
 test_cases:list[CaseData]=Field(min_length=3,max_length=100)
 source_refs:list[SourceRef]=Field(default_factory=list,max_length=30)
 @model_validator(mode="after")
 def assignment_boundaries(self):
  if not {"success","scope_denied","repair"}.issubset({case.kind for case in self.test_cases}):raise ValueError("three case kinds required")
  if not set(self.protected_files).issubset(self.starter_files):raise ValueError("protected files must exist in starter")
  for relative,path in self.starter_files.items():
   if not path.startswith(f"assignments/{self.id}/starter/"):raise ValueError("starter must belong to assignment")
  for check in self.checks:
   if check.path not in self.starter_files:raise ValueError("checker must point to a starter file")
  return self
class Manifest(Contract):
 schema_version:Literal[1]=1
 course_id:Identifier
 course_version:Annotated[str,Field(pattern=r"^[0-9]+\.[0-9]+\.[0-9]+(?:-[a-z0-9.-]+)?$",max_length=64)]
 title:ShortText
 content_kind:Literal["maintainer_fixture","textbook_draft","textbook_curated"]
 disclaimer:str=Field(default="",max_length=1000)
 license_note:str=Field(default="unknown",max_length=1000)
 chapters:list[SafePath]=Field(min_length=10,max_length=10)
 knowledge:list[SafePath]=Field(default_factory=list,max_length=2000)
 policies:list[SafePath]=Field(min_length=1,max_length=100)
 assignments:list[SafePath]=Field(min_length=13,max_length=13)
 sources:list[Source]=Field(default_factory=list,max_length=300)
 file_hashes:dict[SafePath,Sha256]=Field(min_length=1,max_length=2000)
 @model_validator(mode="after")
 def unique_references(self):
  paths=self.chapters+self.knowledge+self.policies+self.assignments
  if len(set(path.casefold() for path in paths))!=len(paths):raise ValueError("duplicate metadata paths")
  if self.content_kind=="maintainer_fixture" and not self.disclaimer:raise ValueError("fixtures must be labelled")
  if len(set(s.id for s in self.sources))!=len(self.sources):raise ValueError("duplicate sources")
  if any(path not in self.file_hashes for path in paths):raise ValueError("metadata file hash required")
  return self
class ProgressSnapshot(Contract):
 schema_version:Literal[1]=1
 course_id:Identifier
 course_version:str=Field(max_length=64)
 knowledge_ids:list[Identifier]=Field(default_factory=list,max_length=2000)
 mode:Literal["demonstrate","collaborate","review"]="collaborate"
