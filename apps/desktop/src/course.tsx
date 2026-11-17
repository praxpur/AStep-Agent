import React,{useEffect,useMemo,useState} from 'react';
import {invoke} from '@tauri-apps/api/core';

type Locator={kind:string;heading_path?:string[];start?:number;end?:number;paragraph?:number;table?:number;row?:number;column?:number;page?:number};
type SourceRef={source_id:string;locator:Locator};
type CourseSource={id:string;title:string;format:string;path:string|null;material_state:string;origin?:string;license_note?:string};
type Chapter={id:string;order:number;title:string;material_state:string;knowledge_ids:string[];assignment_ids:string[];source_refs:SourceRef[]};
type Unit={id:string;chapter_id:string;title:string;kind:string;material_state:string;prerequisites:string[];source_refs:SourceRef[];summary?:string};
type Assignment={id:string;chapter_id:string;title:string;prerequisites?:string[];allowed_outputs?:string[]};
type Policy={id:string;chapter_id:string;role_id:string;knowledge_ids:string[];review_state:string};
type Manifest={course_id:string;course_version:string;title:string;content_kind:string;disclaimer?:string;license_note?:string;sources:CourseSource[]};
type CourseSummary={installation_id:string;course_id:string;course_version:string;title:string;schema_version:number;content_kind:string;installed_at:number;policy_approval:string};
type CourseDetail={manifest:Manifest;chapters:Chapter[];knowledge:Unit[];policies:Policy[];assignments:Assignment[];installation_id:string;policy_approval:string;knowledge_index_state:string};
type ExtractSummary={status:string;cached?:boolean;block_count?:number;extractor_version?:string;notes?:string[];material_state?:string;title?:string};
type Chunk={chunk_id:string;ordinal:number;kind:string;locator:Locator;text:string|null;delivery:string};
type ChunksResponse={total:number;chunks:Chunk[];next_offset:number|null;summary?:ExtractSummary};
type QueryHit={chunk_id:string;source_id:string;knowledge_id:string;title:string;snippet:string;locator:Locator;score:number};
type QueryResponse={results:QueryHit[];indexed:boolean;notice?:string};
type IndexResponse={indexed_chunks:number;indexed_units:number;pending_sources:number;index_version:string};
type Progress={profile_id:string;knowledge_ids:string[];mode:string};
type SourceState={summary?:ExtractSummary;chunks?:Chunk[];total?:number;next?:number|null;offset:number;busy:boolean;error?:string};

const MATERIAL:Record<string,{label:string;tone:string}>={available:{label:'正文可用',tone:'ok'},partial:{label:'部分正文',tone:'partial'},outline_only:{label:'仅目录',tone:'outline'},missing:{label:'缺失',tone:'missing'}};
const KIND:Record<string,string>={required:'必学',elective:'选学',template:'模板'};
const MODE:Record<string,string>={demonstrate:'演示',collaborate:'协作',review:'审阅'};
const CONTENT_KIND:Record<string,string>={maintainer_fixture:'人工测试夹具，非教材',textbook_draft:'教材草稿',textbook_curated:'教材定稿'};
const PAGE=20;

async function rpc<T>(method:string,params:Record<string,unknown>={}):Promise<T>{return invoke<T>('agent_request',{request:{v:1,id:crypto.randomUUID(),method,params}});}
function message(error:unknown){const text=String(error);try{const parsed=JSON.parse(text);return `${parsed.code}: ${parsed.message}`;}catch{return text;}}
function material(state:string){return MATERIAL[state]||{label:state||'未知',tone:'missing'};}
function locatorText(locator?:Locator|null){
 if(!locator)return '无定位信息';
 const path=locator.heading_path?.length?` · ${locator.heading_path.join(' / ')}`:'';
 if(locator.kind==='lines'&&locator.start!=null&&locator.end!=null)return `第 ${locator.start}–${locator.end} 行${path}`;
 if(locator.kind==='page'&&locator.page!=null)return `第 ${locator.page} 页${path}`;
 if(locator.kind==='paragraph'&&locator.paragraph!=null)return `第 ${locator.paragraph} 段${path}`;
 if(locator.kind==='table_cell'&&locator.table!=null&&locator.row!=null&&locator.column!=null)return `表 ${locator.table} · 第 ${locator.row} 行第 ${locator.column} 列${path}`;
 if(locator.kind==='heading')return `标题${path||'：未命名'}`;
 return locator.kind+path;
}

export default function CourseView(){
 const [courses,setCourses]=useState<CourseSummary[]>([]),[listError,setListError]=useState(''),[listBusy,setListBusy]=useState(true),[indexStates,setIndexStates]=useState<Record<string,string>>({});
 const [selected,setSelected]=useState<{course_id:string;course_version:string}|null>(null);
 const [detail,setDetail]=useState<CourseDetail|null>(null),[detailError,setDetailError]=useState(''),[detailBusy,setDetailBusy]=useState(false);
 const [openChapters,setOpenChapters]=useState<string[]>([]);
 const [sources,setSources]=useState<Record<string,SourceState>>({});
 const [query,setQuery]=useState(''),[queryResult,setQueryResult]=useState<QueryResponse|null>(null),[queryError,setQueryError]=useState(''),[queryBusy,setQueryBusy]=useState(false),[indexBusy,setIndexBusy]=useState(false);
 const [learned,setLearned]=useState<string[]>([]),[mode,setMode]=useState('collaborate'),[progressNotice,setProgressNotice]=useState(''),[progressError,setProgressError]=useState(''),[progressBusy,setProgressBusy]=useState(false);
 const [importBusy,setImportBusy]=useState(false),[importNotice,setImportNotice]=useState('');

 const courseKey=selected?`${selected.course_id}@${selected.course_version}`:'';

 async function importCourse(){
  setImportBusy(true);setImportNotice('');setListError('');
  try{
   const chosen=await invoke<{token:string;display_path:string}|null>('select_path',{kind:'course_package'});
   if(!chosen)return;
   const installed=await rpc<{status:string;course_id:string;course_version:string}>('course.import',{location_token:chosen.token});
   await loadList();
   setSelected({course_id:installed.course_id,course_version:installed.course_version});
   setImportNotice(`课程包已导入：${installed.course_id} v${installed.course_version}（策略状态为 not_approved）。`);
  }catch(error){setListError(message(error));}
  finally{setImportBusy(false);}
 }

 async function loadList(){
  setListBusy(true);setListError('');
  try{
   const result=await rpc<{courses:CourseSummary[]}>('course.list');
   setCourses(result.courses);
   if(result.courses.length&&!selected)setSelected({course_id:result.courses[0].course_id,course_version:result.courses[0].course_version});
   const states:Record<string,string>={};
   await Promise.all(result.courses.map(async course=>{
    try{const data=await rpc<CourseDetail>('course.get',{course_id:course.course_id,course_version:course.course_version});states[`${course.course_id}@${course.course_version}`]=data.knowledge_index_state;}catch{/* 列表徽标读取失败时保留未知状态，不猜测 */ }
   }));
   setIndexStates(states);
  }
  catch(error){setListError(message(error));}
  finally{setListBusy(false);}
 }
 useEffect(()=>{void loadList();},[]);

 useEffect(()=>{
  if(!selected)return;
  let alive=true;setDetailBusy(true);setDetailError('');setDetail(null);setSources({});setQueryResult(null);setQueryError('');setQuery('');
  (async()=>{
   try{
    const data=await rpc<CourseDetail>('course.get',{course_id:selected.course_id,course_version:selected.course_version});
    if(!alive)return;
    setDetail(data);setOpenChapters(data.chapters.length?[data.chapters[0].id]:[]);setIndexStates(old=>({...old,[courseKey]:data.knowledge_index_state}));
    try{const saved=await rpc<Progress>('knowledge.progress.get',{course_id:selected.course_id,course_version:selected.course_version});if(!alive)return;setLearned(saved.knowledge_ids||[]);setMode(saved.mode||'collaborate');setProgressError('');}
    catch(error){if(alive){setLearned([]);setMode('collaborate');setProgressError(`进度读取失败：${message(error)}`);}}
   }catch(error){if(alive)setDetailError(message(error));}
   finally{if(alive)setDetailBusy(false);}
  })();
  return()=>{alive=false;};
 },[courseKey]);

 const units=useMemo(()=>{
  if(!detail)return [];
  const order=new Map(detail.chapters.map(chapter=>[chapter.id,chapter.order]));
  return [...detail.knowledge].sort((a,b)=>(order.get(a.chapter_id)||0)-(order.get(b.chapter_id)||0)||a.id.localeCompare(b.id));
 },[detail]);
 const unitMap=useMemo(()=>new Map((detail?.knowledge||[]).map(unit=>[unit.id,unit])),[detail]);
 const sourceTitle=(id:string)=>detail?.manifest.sources.find(source=>source.id===id)?.title||id;

 function patchSource(id:string,patch:Partial<SourceState>){setSources(old=>{const previous=old[id]||{offset:0,busy:false};return {...old,[id]:{...previous,...patch}};});}

 async function extractSource(source:CourseSource){
  if(!selected)return;
  patchSource(source.id,{busy:true,error:''});
  try{const summary=await rpc<ExtractSummary>('knowledge.extract',{course_id:selected.course_id,course_version:selected.course_version,source_id:source.id});patchSource(source.id,{summary,busy:false});}
  catch(error){patchSource(source.id,{busy:false,error:message(error)});}
 }
 async function loadChunks(source:CourseSource,offset:number){
  if(!selected)return;
  patchSource(source.id,{busy:true,error:''});
  try{const result=await rpc<ChunksResponse>('knowledge.chunks',{course_id:selected.course_id,course_version:selected.course_version,source_id:source.id,offset,limit:PAGE});
   patchSource(source.id,{chunks:result.chunks,total:result.total,next:result.next_offset,offset,busy:false,summary:result.summary||sources[source.id]?.summary});}
  catch(error){patchSource(source.id,{busy:false,error:message(error)});}
 }

 async function runQuery(){
  if(!selected)return;
  setQueryBusy(true);setQueryError('');
  try{const result=await rpc<QueryResponse>('knowledge.query',{course_id:selected.course_id,course_version:selected.course_version,query,limit:5});setQueryResult(result);}
  catch(error){setQueryError(message(error));setQueryResult(null);}
  finally{setQueryBusy(false);}
 }
 async function buildIndex(){
  if(!selected)return;
  setIndexBusy(true);setQueryError('');
  try{const result=await rpc<IndexResponse>('knowledge.index',{course_id:selected.course_id,course_version:selected.course_version});
   setQueryResult(null);setQueryError(`索引已建立：${result.indexed_chunks} 个段落、${result.indexed_units} 个知识单元；待提取来源 ${result.pending_sources} 个（${result.index_version}）。`);
   if(detail)setDetail({...detail,knowledge_index_state:'built'});
   setIndexStates(old=>({...old,[courseKey]:'built'}));
  }catch(error){setQueryError(message(error));}
  finally{setIndexBusy(false);}
 }

 function toggleLearned(id:string){setProgressNotice('');setLearned(old=>old.includes(id)?old.filter(item=>item!==id):[...old,id]);}
 async function saveProgress(){
  if(!selected)return;
  setProgressBusy(true);setProgressError('');setProgressNotice('');
  const ordered=units.filter(unit=>learned.includes(unit.id)).map(unit=>unit.id);
  try{const saved=await rpc<Progress>('knowledge.progress.save',{course_id:selected.course_id,course_version:selected.course_version,knowledge_ids:ordered,mode});
   setLearned(saved.knowledge_ids||ordered);setMode(saved.mode||mode);setProgressNotice(`已保存：${ordered.length} 个已学知识点 · 模式 ${MODE[saved.mode||mode]||saved.mode}。`);}
  catch(error){setProgressError(message(error));}
  finally{setProgressBusy(false);}
 }

 const sourceList=detail?.manifest.sources||[];
 return <div className="course-view">
  <div className="course-bar"><div><h1>课程</h1><p className="muted">已安装课程、章节与知识单元；缺失内容只标注，不补写。</p></div><div className="row"><button className="primary" disabled={listBusy||importBusy} onClick={()=>void importCourse()}>导入课程包</button><button disabled={listBusy||importBusy} onClick={()=>void loadList()}>刷新课程列表</button></div></div>
  {importNotice&&<div className="banner ok">{importNotice}</div>}
  {listError&&<div className="banner warn" role="status">课程列表读取失败：{listError}</div>}
  <div className="course-layout">
   <aside className="course-list" aria-label="已安装课程">
    <h2>已安装课程</h2>
    {!listBusy&&!courses.length&&!listError&&<p className="muted">还没有安装课程。课程以目录包导入，首版不解压归档。</p>}
    {courses.map(course=><button key={course.installation_id} className={'course-card'+(courseKey===`${course.course_id}@${course.course_version}`?' selected':'')} onClick={()=>setSelected({course_id:course.course_id,course_version:course.course_version})}>
     <strong>{course.title}</strong>
     <small>{course.course_id} · v{course.course_version} · schema {course.schema_version}</small>
     <span className="badge-row">
      {course.content_kind==='maintainer_fixture'?<span className="badge fixture">人工测试夹具，非教材</span>:<span className="badge ok">{CONTENT_KIND[course.content_kind]||course.content_kind}</span>}
      {course.policy_approval!=='approved'&&<span className="badge warn">策略未审阅</span>}
      {indexStates[`${course.course_id}@${course.course_version}`]&&<span className={'badge '+(indexStates[`${course.course_id}@${course.course_version}`]==='built'?'ok':'warn')}>{indexStates[`${course.course_id}@${course.course_version}`]==='built'?'知识索引已建立':'知识索引未建立'}</span>}
     </span>
    </button>)}
   </aside>
   <section className="course-detail">
    {!selected&&<p className="muted">从左侧选择一门课程。</p>}
    {detailBusy&&<p className="muted">正在读取课程…</p>}
    {detailError&&<div className="banner warn" role="status">课程读取失败：{detailError}</div>}
    {detail&&<>
     <div className="course-title"><div><h2>{detail.manifest.title}</h2><p className="muted">{detail.manifest.course_id} · v{detail.manifest.course_version} · {detail.chapters.length} 章 · {detail.knowledge.length} 个知识单元 · {detail.assignments.length} 个项目</p></div>
      <span className="badge ok">{detail.knowledge_index_state==='built'?'知识索引已建立':'知识索引未建立'}</span></div>
     {detail.manifest.content_kind==='maintainer_fixture'&&<div className="banner fixture">人工测试夹具，非教材：本课程只用于验证导入与界面流程，不含教材正文。{detail.manifest.disclaimer||''}</div>}
     {detail.policy_approval!=='approved'&&<div className="banner warn">策略未审阅：课程策略尚未通过审阅，导入不会放开模型、工具或写入权限。</div>}
     <h3>章节与知识单元</h3>
     <div className="chapter-tree">
      {detail.chapters.map(chapter=>{
       const open=openChapters.includes(chapter.id);const chapterUnits=detail.knowledge.filter(unit=>unit.chapter_id===chapter.id);const chapterAssignments=detail.assignments.filter(item=>item.chapter_id===chapter.id);
       return <article key={chapter.id} className="chapter">
        <button className="chapter-toggle" aria-expanded={open} onClick={()=>setOpenChapters(old=>open?old.filter(id=>id!==chapter.id):[...old,chapter.id])}>
         <span className="caret">{open?'▾':'▸'}</span><strong>第 {chapter.order} 章 · {chapter.title}</strong>
         <span className={'badge '+material(chapter.material_state).tone}>{material(chapter.material_state).label}</span>
         <small>{chapterUnits.length} 个知识单元 · {chapterAssignments.length} 个项目</small>
        </button>
        {open&&<div className="chapter-body">
         <h4>知识单元</h4>
         <ul className="unit-list">{chapterUnits.map(unit=><li key={unit.id} className="unit">
          <div className="unit-head"><span className={'badge '+material(unit.material_state).tone}>{material(unit.material_state).label}</span><span className="badge kind">{KIND[unit.kind]||unit.kind}</span><strong>{unit.title}</strong><code>{unit.id}</code></div>
          {unit.summary&&<p className="muted">{unit.summary}</p>}
          {unit.material_state==='missing'&&<p className="missing-note">此单元没有正文来源；应用只标注缺失，不补写内容。</p>}
          {unit.source_refs.length>0&&<p className="muted">引用：{unit.source_refs.map(ref=>`${sourceTitle(ref.source_id)}（${locatorText(ref.locator)}）`).join('；')}</p>}
         </li>)}</ul>
         <h4>项目</h4>
         <ul className="assignment-list">{chapterAssignments.map(item=><li key={item.id}><strong>{item.id}</strong> {item.title}{item.allowed_outputs?.length?<span className="muted"> · 允许产出 {item.allowed_outputs.join('、')}</span>:null}</li>)}</ul>
         {!chapterAssignments.length&&<p className="muted">本章暂无项目记录。</p>}
        </div>}
       </article>;
      })}
     </div>
    </>}
   </section>
   <aside className="course-tools">
    <section className="tool-panel">
     <div className="panel-title"><h2>来源</h2><small>{sourceList.length} 个</small></div>
     {!sourceList.length&&<p className="muted">此课程未声明来源。</p>}
     {sourceList.map(source=>{const state=sources[source.id];const summary=state?.summary;
      return <article key={source.id} className="source">
       <div className="source-head"><strong>{source.title}</strong><span className="badge">{source.format}</span><span className={'badge '+material(source.material_state).tone}>{material(source.material_state).label}</span></div>
       <p className="muted">{source.path||'包内无正文文件'}{source.license_note?` · 许可 ${source.license_note}`:''}</p>
       <div className="row"><button disabled={!selected||state?.busy} aria-label={`提取来源 ${source.title}`} onClick={()=>void extractSource(source)}>提取正文</button><button disabled={!selected||state?.busy} aria-label={`浏览段落 ${source.title}`} onClick={()=>void loadChunks(source,0)}>浏览段落</button></div>
       {summary&&<p className="source-status" role="status">状态 {summary.status} · {summary.cached?'使用缓存':'新提取'} · {summary.block_count??0} 段{summary.extractor_version?` · ${summary.extractor_version}`:''}</p>}
       {state?.error&&<p className="error">提取失败：{state.error}</p>}
       {state?.chunks&&<div className="chunks">
        <p className="muted">共 {state.total??state.chunks.length} 段 · 当前第 {state.offset+1}–{state.offset+state.chunks.length} 段</p>
        <ol className="chunk-list">{state.chunks.map(chunk=><li key={chunk.chunk_id}><div className="chunk-head"><span className="badge">{chunk.kind}</span><span className="muted">{locatorText(chunk.locator)}</span></div>{chunk.delivery==='inline'&&chunk.text!=null?<p className="chunk-text">{chunk.text}</p>:<p className="muted">段落过大，未内联显示。</p>}</li>)}</ol>
        <div className="row"><button disabled={state.busy||state.offset<=0} onClick={()=>void loadChunks(source,Math.max(0,state.offset-PAGE))}>上一页</button><button disabled={state.busy||state.next==null} onClick={()=>void loadChunks(source,state.next??0)}>下一页</button></div>
       </div>}
      </article>;})}
    </section>
    <section className="tool-panel">
     <div className="panel-title"><h2>检索</h2><small>{detail?.knowledge_index_state==='built'?'索引已建立':'索引未建立'}</small></div>
     <div className="row"><input aria-label="检索课程内容" value={query} placeholder="例如：颜色 选择器" onChange={event=>setQuery(event.target.value)} onKeyDown={event=>{if(event.key==='Enter'&&query.trim())void runQuery();}}/><button className="primary" disabled={!detail||queryBusy||!query.trim()} onClick={()=>void runQuery()}>检索</button></div>
     {queryError&&<p className="error" role="status">{queryError}</p>}
     {queryResult&&!queryResult.indexed&&<div className="banner warn">知识索引尚未建立，检索范围为空。<button disabled={indexBusy||!detail} onClick={()=>void buildIndex()}>建立索引</button></div>}
     {queryResult&&queryResult.indexed&&!queryResult.results.length&&<p role="status">没有匹配的课程内容。</p>}
     {queryResult?.results.map(hit=><article key={hit.chunk_id} className="hit">
      <div className="chunk-head"><strong>{sourceTitle(hit.source_id)}</strong><span className="muted">{locatorText(hit.locator)}</span></div>
      <p className="hit-title">{hit.title}</p><p className="chunk-text">{hit.snippet}</p>
     </article>)}
     {queryResult?.notice&&<p className="muted">{queryResult.notice}</p>}
    </section>
    <section className="tool-panel">
     <div className="panel-title"><h2>学习进度</h2><small>{learned.length} 个已学</small></div>
     <p className="muted">进度只影响之后的新任务与检索范围，不回溯修改已有项目。</p>
     <div className="progress-list">{units.map(unit=><label key={unit.id}><input type="checkbox" aria-label={`已学 ${unit.title}`} checked={learned.includes(unit.id)} disabled={!detail||progressBusy} onChange={()=>toggleLearned(unit.id)}/><span>{unit.title}</span><small className="muted">{unitMap.get(unit.id)?.chapter_id}</small></label>)}</div>
     <fieldset className="modes"><legend>学习模式</legend>{(['demonstrate','collaborate','review'] as const).map(value=><label key={value}><input type="radio" name="course-mode" value={value} checked={mode===value} disabled={!detail||progressBusy} onChange={()=>{setMode(value);setProgressNotice('');}}/>{MODE[value]}</label>)}</fieldset>
     <button className="primary wide" disabled={!detail||progressBusy} onClick={()=>void saveProgress()}>保存进度</button>
     {progressNotice&&<p className="source-status" role="status">{progressNotice}</p>}
     {progressError&&<p className="error" role="status">{progressError}</p>}
    </section>
   </aside>
  </div>
 </div>;
}
