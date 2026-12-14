#![cfg_attr(not(debug_assertions),windows_subsystem="windows")]
mod credentials;
mod terminal;
use serde::Deserialize;
use serde_json::{json,Value};
use std::{collections::HashMap,io::{BufRead,BufReader,Read,Write},path::PathBuf,process::{Child,ChildStdin,Command,Stdio},sync::{Arc,Mutex,atomic::{AtomicBool,Ordering}},time::{Duration,Instant}};
use tauri::{Emitter,Manager,State};
use tokio::sync::oneshot;
const MAX_LINE:usize=2*1024*1024;
fn credential_target(id:&str)->Result<String,String>{
 if id!="primary" && !matches!(uuid::Uuid::parse_str(id),Ok(u) if u.to_string()==id){return Err("INVALID_PARAMS".into())}
 let app=if tauri::is_dev(){"dev.frontend-learning-agent.desktop.dev"}else{"dev.frontend-learning-agent.desktop"};
 Ok(format!("{app}/provider/{id}"))
}
// Old rows keep their unversioned target (including primary). New secrets are
// staged in a unique slot before the SQLite pointer changes, so a crash cannot
// pair a newly written key with the previous endpoint.
fn credential_slot(profile:&Value)->Result<Option<String>,String>{
 let id=profile["id"].as_str().ok_or("PROVIDER_CONFIG")?;
 let base=credential_target(id)?;
 let reference=profile["secret_reference"].as_str().unwrap_or("not_configured");
 if reference=="not_configured"{return Ok(None)}
 let prefix=format!("windows-credential:{id}");
 if reference==prefix{return Ok(Some(base))}
 let revision=reference.strip_prefix(&prefix).and_then(|s|s.strip_prefix('/')).ok_or("PROVIDER_CONFIG")?;
 if !matches!(uuid::Uuid::parse_str(revision),Ok(u) if u.to_string()==revision){return Err("PROVIDER_CONFIG".into())}
 Ok(Some(format!("{base}/{revision}")))
}
fn profile_secret(profile:&Value)->Result<Option<String>,String>{
 match credential_slot(profile)?{Some(slot)=>credentials::read(&slot),None=>Ok(None)}
}
const METHODS:&[&str]=&["image.chunk","image.discard","image.import","curriculum.bootstrap","curriculum.init_starter","curriculum.open_sandbox","preview.live","workspace.tools.get","workspace.tools.save","workspace.open_external","task.start","task.status","task.cancel","task.decide","task.proposal","task.apply","task.runs","task.run","git.detect","git.status","git.setup","terminal.exec","project.derive","preview.responsive","preview.storage_verify","logic.run_cases","memory.list","memory.practice","memory.toggle","memory.record","memory.confirm","memory.reject","memory.edit","memory.state.set","memory.delete","memory.reset","release.check","release.adapters","release.export","knowledge.extract","knowledge.source","knowledge.chunks","knowledge.index","knowledge.query","knowledge.progress.get","knowledge.progress.save","course.import","course.list","course.get","system.health","probe.echo","probe.delay","probe.cancel","probe.preview","probe.validate","probe.search","probe.provider","project.create","project.open","project.close","project.list","project.files","file.read","file.save","snapshot.list","snapshot.create","snapshot.diff","snapshot.restore","asset.import","export.site","workspace.get","workspace.events","provider.get","provider.list","provider.select","provider.probe","preview.capture"];
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Request{v:u8,id:String,method:String,params:Value}
struct Agent{stdin:Mutex<ChildStdin>,child:Mutex<Child>,pending:Arc<Mutex<HashMap<String,oneshot::Sender<Result<Value,String>>>>>,_job:Job,ready:Arc<AtomicBool>,nonce:String}
#[cfg(windows)]
struct Job(windows_sys::Win32::Foundation::HANDLE);
#[cfg(windows)]
unsafe impl Send for Job {}
#[cfg(windows)]
unsafe impl Sync for Job {}
#[cfg(windows)]
impl Job {
 fn new(child: &Child) -> Result<Self,String> { use std::os::windows::io::AsRawHandle; use windows_sys::Win32::System::JobObjects::*; unsafe { let handle=CreateJobObjectW(std::ptr::null(),std::ptr::null()); if handle.is_null(){return Err("CreateJobObject failed".into())} let mut info: JOBOBJECT_EXTENDED_LIMIT_INFORMATION=std::mem::zeroed(); info.BasicLimitInformation.LimitFlags=JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE; if SetInformationJobObject(handle,JobObjectExtendedLimitInformation,&info as *const _ as *const _,std::mem::size_of_val(&info) as u32)==0 || AssignProcessToJobObject(handle,child.as_raw_handle() as _)==0 { windows_sys::Win32::Foundation::CloseHandle(handle); return Err("Sidecar process containment failed".into()) } Ok(Self(handle)) } }
}
#[cfg(windows)]
impl Drop for Job { fn drop(&mut self) { unsafe { windows_sys::Win32::Foundation::CloseHandle(self.0); } } }
#[cfg(not(windows))]
struct Job;
#[cfg(not(windows))]
impl Job { fn new(_: &Child)->Result<Self,String>{Ok(Self)} }

enum Sidecar {
 Packaged(PathBuf),
 Development(PathBuf),
}

impl Sidecar {
 fn command(&self) -> Command {
  match self {
   Self::Packaged(path) => {
    let mut command = Command::new(path);
    command.stderr(Stdio::null());
    command
   }
   Self::Development(root) => {
    let python = if cfg!(windows) { ".venv/Scripts/python.exe" } else { ".venv/bin/python" };
    let mut command = Command::new(root.join(python));
    command.args(["-B", "-u"]).arg(root.join("services/agent/main.py"))
      .current_dir(root).stderr(Stdio::inherit());
    command
   }
  }
 }
}

impl Agent {
 fn start(sidecar:&Sidecar,data_dir:&PathBuf,app:tauri::AppHandle)->Result<Self,String>{
  let nonce=uuid::Uuid::new_v4().to_string();let mut cmd=sidecar.command();cmd.env("FLA_DATA_DIR",data_dir).env("FLA_HOST_NONCE",&nonce).stdin(Stdio::piped()).stdout(Stdio::piped());
  #[cfg(windows)]{use std::os::windows::process::CommandExt;cmd.creation_flags(0x08000000);}
  let mut child=cmd.spawn().map_err(|err|format!("SIDECAR_UNAVAILABLE: 无法启动后台（{err}）"))?;let job=match Job::new(&child){Ok(j)=>j,Err(e)=>{let _=child.kill();let _=child.wait();return Err(e)}};
  let stdin=child.stdin.take().ok_or("Missing stdin")?;let stdout=child.stdout.take().ok_or("Missing stdout")?;let pending:Arc<Mutex<HashMap<String,oneshot::Sender<Result<Value,String>>>>>=Arc::new(Mutex::new(HashMap::new()));let queue=pending.clone();let ready=Arc::new(AtomicBool::new(false));let running=ready.clone();
  std::thread::spawn(move||{let mut reader=BufReader::new(stdout);loop{let mut line=Vec::new();match reader.by_ref().take((MAX_LINE+1) as u64).read_until(b'\n',&mut line){Ok(0)=>break,Ok(_)=>{},Err(_)=>break}if line.len()>MAX_LINE{break}let msg:Value=match serde_json::from_slice(&line){Ok(v)=>v,Err(_)=>break};if msg.get("v").and_then(Value::as_u64)!=Some(1){break}
   if msg.get("event").and_then(Value::as_str)==Some("workspace.event")&&msg.get("seq").and_then(Value::as_u64).is_some(){let _=app.emit("agent-event",&msg);continue}
   if let Some(id)=msg.get("id").and_then(Value::as_str){if let Ok(mut map)=queue.lock(){if let Some(tx)=map.remove(id){let result=if let Some(error)=msg.get("error"){Err(error.to_string())}else{msg.get("result").cloned().ok_or("Malformed response".into())};let _=tx.send(result);}}}
  }running.store(false,Ordering::Release);if let Ok(mut map)=queue.lock(){for (_,tx)in map.drain(){let _=tx.send(Err("SIDECAR_EXITED: 后台请求已中断，请重连并补读事件".into()));}}});
  Ok(Self{stdin:Mutex::new(stdin),child:Mutex::new(child),pending,_job:job,ready,nonce})
 }
 async fn call(&self,method:&str,params:Value,id:String)->Result<Value,String>{
  if method!="system.health"&&!self.ready.load(Ordering::Acquire){return Err("HANDSHAKE_REQUIRED".into())}
  let message=json!({"v":1,"id":id,"method":method,"params":params}).to_string();if message.len()>MAX_LINE-1{return Err("SIZE_LIMIT".into())}let (tx,rx)=oneshot::channel();{let mut map=self.pending.lock().map_err(|_|"State unavailable")?;if map.len()>=16||map.contains_key(&id){return Err("BUSY_OR_DUPLICATE_ID".into())}map.insert(id.clone(),tx);}
  let written=self.stdin.lock().map_err(|_|"Sidecar unavailable").and_then(|mut input|writeln!(input,"{message}").and_then(|_|input.flush()).map_err(|_|"SIDECAR_EXITED"));if let Err(e)=written{self.pending.lock().unwrap().remove(&id);return Err(e.into())}
  let limit=if matches!(method,"task.start"|"task.decide"|"provider.probe"|"image.generate"){Duration::from_secs(180)}else{Duration::from_secs(35)};
  match tokio::time::timeout(limit,rx).await{Ok(Ok(result))=>{if method=="system.health"{match &result{Ok(v)if v.get("protocol_version").and_then(Value::as_u64)==Some(1)&&v.get("backend_version").and_then(Value::as_str)==Some("0.3.0")=>self.ready.store(true,Ordering::Release),_=>{self.ready.store(false,Ordering::Release);return Err("PROTOCOL_MISMATCH".into())}}}result},_=>{self.pending.lock().unwrap().remove(&id);Err("REQUEST_TIMEOUT".into())}}
 }
 fn stop(&self){self.ready.store(false,Ordering::Release);if let Ok(mut input)=self.stdin.lock(){let _=writeln!(input,"{}",json!({"v":1,"id":"host-shutdown","method":"system.shutdown","params":{}}));let _=input.flush();}if let Ok(mut child)=self.child.lock(){for _ in 0..15{if let Ok(Some(_))=child.try_wait(){return}std::thread::sleep(Duration::from_millis(50));}let _=child.kill();let _=child.wait();}}
}
impl Drop for Agent{fn drop(&mut self){self.stop();}}
struct Grant{path:PathBuf,method:&'static str,created:Instant}
struct Host{provider_lock:tokio::sync::Mutex<()>,agent:Mutex<Option<Arc<Agent>>>,startup_error:Mutex<Option<String>>,grants:Mutex<HashMap<String,Grant>>,sidecar:Sidecar,data_dir:PathBuf}
impl Host{
 fn get(&self)->Result<Arc<Agent>,String>{
  if let Some(agent)=self.agent.lock().map_err(|_|"Host unavailable")?.clone(){return Ok(agent)}
  let reason=self.startup_error.lock().ok().and_then(|e|e.clone()).unwrap_or_else(||"SIDECAR_UNAVAILABLE: 打包后台未启动或组件缺失，请检查应用安装目录并点击“重连后台”或重新安装修复。".into());
  Err(reason)
 }
 fn stop(&self){if let Ok(agent)=self.get(){agent.stop();}}
}
#[tauri::command]
async fn select_path(kind:String,host:State<'_,Host>)->Result<Option<Value>,String>{
 if kind=="sandbox_root"{
  let folder=rfd::AsyncFileDialog::new().set_title("选择沙盒存放目录").pick_folder().await;
  return Ok(folder.map(|f|json!({"token":"","display_path":f.path().to_string_lossy().to_string()})));
 }
 if kind=="custom_editor"||kind=="custom_browser"{
  let title=if kind=="custom_editor"{"选择自定义编辑器程序"}else{"选择外置浏览器程序"};
  let file=rfd::AsyncFileDialog::new().set_title(title).add_filter("可执行程序",&["exe","cmd","bat"]).pick_file().await;
  return Ok(file.map(|f|json!({"token":"","display_path":f.path().to_string_lossy().to_string()})));
 }
 let method=match kind.as_str(){"course_package"=>"course.import","project_parent"=>"project.create","project_derive"=>"project.derive","project_open"=>"project.open","asset"=>"asset.import","export"=>"export.site","release_export"=>"release.export",_=>return Err("PATH_KIND_DENIED".into())};
 let file=if kind=="asset"{rfd::AsyncFileDialog::new().set_title("选择导入素材").pick_file().await}else{rfd::AsyncFileDialog::new().set_title("选择本机目录").pick_folder().await};
 if let Some(file)=file{let path=file.path().to_path_buf();let token=uuid::Uuid::new_v4().to_string();let display=path.to_string_lossy().to_string();let mut grants=host.grants.lock().map_err(|_|"Grant unavailable")?;grants.retain(|_,g|g.created.elapsed()<Duration::from_secs(300));if grants.len()>=32{return Err("GRANT_LIMIT".into())}grants.insert(token.clone(),Grant{path,method,created:Instant::now()});Ok(Some(json!({"token":token,"display_path":display})))}else{Ok(None)}
}
async fn inject_provider_credentials(fields:&mut serde_json::Map<String,Value>,agent:&Agent,host:&Host,require_key:bool)->Result<(),String>{
 let _guard=host.provider_lock.lock().await;
 let profile=agent.call("provider.get",json!({}),uuid::Uuid::new_v4().to_string()).await?;
 let id=profile["id"].as_str().ok_or("PROVIDER_CONFIG")?;
 let key=profile_secret(&profile)?.unwrap_or_default();
 if require_key && key.is_empty(){return Err("PROVIDER_NOT_CONFIGURED".into())}
 fields.insert("_host_nonce".into(),json!(&agent.nonce));
 fields.insert("_provider".into(),json!({"id":id,"base_url":profile["base_url"],"model":profile["model"],"native_schema":profile["native_schema"]}));
 fields.insert("_api_key".into(),json!(key));
 Ok(())
}
fn credential_status(profile:&mut Value)->Result<(),String>{
 let present=profile_secret(profile)?.is_some();
 profile["secret_configured"]=json!(present);Ok(())
}
#[tauri::command]
async fn agent_request(request:Request,host:State<'_,Host>)->Result<Value,String>{
 if request.v!=1||request.id.is_empty()||request.id.len()>128||!request.id.bytes().all(|b|b.is_ascii_alphanumeric()||b==b'-'||b==b'_')||!METHODS.contains(&request.method.as_str())||!request.params.is_object(){return Err("METHOD_DENIED".into())}
 let agent=host.get()?;let mut params=request.params;let fields=params.as_object_mut().unwrap();if fields.keys().any(|key|key.starts_with('_')){return Err("RESERVED_PARAMS".into())}
 if ["project.create","project.derive","project.open","asset.import","export.site","release.export","course.import"].contains(&request.method.as_str()){
  let token=fields.remove("location_token").and_then(|v|v.as_str().map(str::to_string)).ok_or("PATH_AUTHORIZATION_REQUIRED")?;let grant=host.grants.lock().map_err(|_|"Grant unavailable")?.remove(&token).ok_or("PATH_AUTHORIZATION_EXPIRED")?;
  if grant.method!=request.method||grant.created.elapsed()>Duration::from_secs(300){return Err("PATH_AUTHORIZATION_EXPIRED".into())}fields.insert("_authorized_path".into(),json!(grant.path.to_str().ok_or("PATH_ENCODING")?));fields.insert("_host_nonce".into(),json!(&agent.nonce));
 }
 if request.method=="provider.probe"{
  let expected=fields.remove("id");
  if !fields.is_empty(){return Err("INVALID_PARAMS".into())}
  inject_provider_credentials(fields,&agent,&host,false).await?;
  if let Some(id)=expected{if fields.get("_provider").and_then(|p|p.get("id"))!=Some(&id){return Err("PROVIDER_CHANGED".into())}}
 }
 if request.method=="task.decide"{inject_provider_credentials(fields,&agent,&host,true).await?;}
 let mut result=agent.call(&request.method,params,request.id).await?;match request.method.as_str(){"provider.get"=>credential_status(&mut result)?,"provider.list"|"provider.select"=>credential_status(&mut result["active"])?,_=>{}}Ok(result)
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct ProviderConfig{id:Option<String>,base_url:String,model:String,native_schema:bool}
#[tauri::command]
async fn provider_save_config(config:ProviderConfig,secret:Option<String>,clear_secret:bool,host:State<'_,Host>)->Result<Value,String>{
 let url=url::Url::parse(&config.base_url).map_err(|_|"PROVIDER_CONFIG")?;
 let is_loopback=matches!(url.host_str(),Some("127.0.0.1"|"localhost"|"[::1]"|"::1"));
 let scheme_ok=url.scheme()=="https"||(url.scheme()=="http"&&is_loopback);
 if !scheme_ok||url.host_str().is_none()||!url.username().is_empty()||url.password().is_some()||url.query().is_some()||url.fragment().is_some()||config.base_url.len()>2000||config.model.is_empty()||config.model.len()>256{return Err("PROVIDER_CONFIG".into())}
 let agent=host.get()?;if !agent.ready.load(Ordering::Acquire){return Err("HANDSHAKE_REQUIRED".into())}let _guard=host.provider_lock.lock().await;
 let id=config.id.as_deref().unwrap_or("primary");let target=credential_target(id)?;
 let previous=agent.call("provider.get",json!({"id":id}),uuid::Uuid::new_v4().to_string()).await?;
 let previous_slot=credential_slot(&previous)?;
 let keep=!clear_secret && secret.as_deref().unwrap_or("").is_empty();
 if keep && profile_secret(&previous)?.is_some() && previous["base_url"].as_str()!=Some(config.base_url.trim_end_matches('/')){
  return Err("PROVIDER_KEY_REENTRY_REQUIRED".into())
 }
 let (reference,staged)=if clear_secret{
  ("not_configured".to_string(),None)
 }else if let Some(value)=secret.filter(|v|!v.is_empty()){
  let revision=uuid::Uuid::new_v4();
  let slot=format!("{target}/{revision}");
  credentials::write(&slot,&value)?;
  (format!("windows-credential:{id}/{revision}"),Some(slot))
 }else{
  (previous["secret_reference"].as_str().unwrap_or("not_configured").to_owned(),None)
 };
 let params=json!({"id":id,"base_url":config.base_url,"model":config.model,"native_schema":config.native_schema,"secret_reference":reference,"_host_nonce":&agent.nonce});
 match agent.call("provider.config.save",params,uuid::Uuid::new_v4().to_string()).await{
  Ok(mut result)=>{
   if !keep{if let Some(slot)=previous_slot{credentials::delete(&slot)?;}}
   credential_status(&mut result)?;Ok(result)
  }
  Err(error)=>{
   // On timeout the sidecar might already have committed: never delete a slot
   // that may now be active. A confirmed rejected write leaves no staged key.
   if let Some(slot)=staged{
    if let Ok(current)=agent.call("provider.get",json!({"id":id}),uuid::Uuid::new_v4().to_string()).await{
     if credential_slot(&current)?.as_deref()!=Some(slot.as_str()){credentials::delete(&slot)?;}
    }
   }
   Err(error)
  }
 }
}
#[tauri::command]
async fn agent_restart(app:tauri::AppHandle,host:State<'_,Host>)->Result<Value,String>{
 let old=host.agent.lock().map_err(|_|"Host unavailable")?.take();
 if let Some(old)=old{old.stop();}
 host.grants.lock().unwrap().clear();
 match Agent::start(&host.sidecar,&host.data_dir,app){
  Ok(started)=>{
   let agent=Arc::new(started);
   *host.agent.lock().unwrap()=Some(agent);
   *host.startup_error.lock().unwrap()=None;
   Ok(json!({"restarted":true}))
  }
  Err(err)=>{
   *host.startup_error.lock().unwrap()=Some(err.clone());
   Err(err)
  }
 }
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct TaskStart{project_id:String,installation_id:String,assignment_id:String,mode:String,intent:String,decisions:Option<Value>,source_run_id:Option<String>}
// agent_request 拒绝一切下划线参数，所以模型密钥只能在这里由主进程从系统凭据注入；
// 密钥不落日志、不进 SQLite，仅存在于本次 sidecar 请求与内存中的客户端实例。
#[tauri::command]
async fn task_start(config:TaskStart,host:State<'_,Host>)->Result<Value,String>{
 if config.project_id.is_empty()||config.project_id.len()>128||config.mode.is_empty()||config.intent.is_empty(){return Err("INVALID_PARAMS".into())}
 let agent=host.get()?;
 let mut params=json!({"project_id":config.project_id,"installation_id":config.installation_id,"assignment_id":config.assignment_id,"mode":config.mode,"intent":config.intent,"decisions":config.decisions.unwrap_or_else(||json!({}))});
 if let Some(source_run_id)=config.source_run_id{params["source_run_id"]=json!(source_run_id);}
 inject_provider_credentials(params.as_object_mut().unwrap(),&agent,&host,true).await?;
 agent.call("task.start",params,uuid::Uuid::new_v4().to_string()).await
}
#[tauri::command]
async fn image_generate(project_id:String,source_run_id:String,host:State<'_,Host>)->Result<Value,String>{
 if project_id.is_empty()||project_id.len()>128||source_run_id.is_empty()||source_run_id.len()>128{return Err("INVALID_PARAMS".into())}
 let agent=host.get()?;
 let mut params=json!({"project_id":project_id,"source_run_id":source_run_id});
 inject_provider_credentials(params.as_object_mut().unwrap(),&agent,&host,true).await?;
 agent.call("image.generate",params,uuid::Uuid::new_v4().to_string()).await
}
#[tauri::command]
fn window_control(action:String,window:tauri::WebviewWindow)->Result<bool,String>{
 match action.as_str(){
  "drag"=>{window.start_dragging().map_err(|e|e.to_string())?;Ok(true)}
  "minimize"=>{window.minimize().map_err(|e|e.to_string())?;Ok(true)}
  "toggle_maximize"=>{if window.is_maximized().map_err(|e|e.to_string())?{window.unmaximize().map_err(|e|e.to_string())?;Ok(false)}else{window.maximize().map_err(|e|e.to_string())?;Ok(true)}}
  "is_maximized"=>window.is_maximized().map_err(|e|e.to_string()),
  "close"=>{window.close().map_err(|e|e.to_string())?;Ok(true)}
  "theme_light"=>{window.set_theme(Some(tauri::Theme::Light)).map_err(|e|e.to_string())?;Ok(true)}
  "theme_dark"=>{window.set_theme(Some(tauri::Theme::Dark)).map_err(|e|e.to_string())?;Ok(true)}
  "theme_system"=>{window.set_theme(None).map_err(|e|e.to_string())?;Ok(true)}
  _=>Err("INVALID_WINDOW_ACTION".into()),
 }
}
fn compute_work_area_bounds(work_x:i32,work_y:i32,work_w:u32,work_h:u32,scale:f64,req_w:u32,req_h:u32)->(u32,u32,i32,i32){
 let scale=scale.max(1.0);
 let margin_x=(24.0*scale).round() as u32;
 let margin_y=(20.0*scale).round() as u32;
 let max_w=work_w.saturating_sub(margin_x*2).max(work_w.min((640.0*scale).round() as u32));
 let max_h=work_h.saturating_sub(margin_y*2).max(work_h.min((520.0*scale).round() as u32));
 let w=req_w.min(max_w);
 let h=req_h.min(max_h);
 let x=work_x+((work_w as i32-w as i32)/2).max(0);
 let y=work_y+((work_h as i32-h as i32)/2).max(0);
 (w,h,x,y)
}
fn fit_main_window(app:&tauri::App){
 let Some(window)=app.webview_windows().values().next().cloned() else{return};
 let Some(monitor)=window.current_monitor().ok().flatten().or_else(||window.primary_monitor().ok().flatten()) else{return};
 let work=monitor.work_area();
 let scale=monitor.scale_factor().max(1.0);
 let logical_w=work.size.width as f64/scale;
 let logical_h=work.size.height as f64/scale;
 if logical_w<900.0||logical_h<600.0{
  let min_w=logical_w.min(900.0).max(320.0);
  let min_h=logical_h.min(600.0).max(320.0);
  let _=window.set_min_size(Some(tauri::LogicalSize::new(min_w,min_h)));
 }
 let Ok(cur)=window.outer_size() else{return};
 let (w,h,_,_)=compute_work_area_bounds(work.position.x,work.position.y,work.size.width,work.size.height,scale,cur.width,cur.height);
 if w<cur.width||h<cur.height{
  let _=window.set_size(tauri::PhysicalSize::new(w,h));
 }
 let actual=window.outer_size().unwrap_or(tauri::PhysicalSize::new(w,h));
 let x=work.position.x+((work.size.width as i32-actual.width as i32)/2).max(0);
 let y=work.position.y+((work.size.height as i32-actual.height as i32)/2).max(0);
 let _=window.set_position(tauri::PhysicalPosition::new(x,y));
}
fn main(){tauri::Builder::default().setup(|app|{
 let (sidecar, data_dir) = if tauri::is_dev() {
  let root = PathBuf::from(env!("CARGO_MANIFEST_DIR")).ancestors().nth(3)
    .expect("desktop crate must be in apps/desktop/src-tauri").to_path_buf();
  let data_dir = root.join(".tools/dev-workbench/agent");
  (Sidecar::Development(root), data_dir)
 } else {
  (Sidecar::Packaged(app.path().resource_dir()?.join("agent/fla-agent.exe")),
    app.path().app_data_dir()?.join("agent"))
 };
 let (agent,startup_error)=match Agent::start(&sidecar,&data_dir,app.handle().clone()){Ok(a)=>(Some(Arc::new(a)),None),Err(e)=>(None,Some(e))};
 app.manage(Host{provider_lock:tokio::sync::Mutex::new(()),agent:Mutex::new(agent),startup_error:Mutex::new(startup_error),grants:Mutex::new(HashMap::new()),sidecar,data_dir});app.manage(terminal::TerminalManager::default());fit_main_window(app);Ok(())
}).invoke_handler(tauri::generate_handler![agent_request,select_path,provider_save_config,agent_restart,task_start,image_generate,window_control,terminal::terminal_create,terminal::terminal_write,terminal::terminal_resize,terminal::terminal_close]).build(tauri::generate_context!()).expect("Desktop startup failed").run(|app,event|{if matches!(event,tauri::RunEvent::Exit){if let Some(host)=app.try_state::<Host>(){host.stop();}}});}
#[cfg(test)]
mod tests{
 use super::compute_work_area_bounds;
 #[test]
 fn credential_targets_are_isolated_and_primary_is_compatible(){
  let first=super::credential_target("primary").unwrap();
  let expected=if tauri::is_dev(){"dev.frontend-learning-agent.desktop.dev/provider/primary"}else{"dev.frontend-learning-agent.desktop/provider/primary"};
  assert_eq!(first,expected);
  assert_ne!(first,super::credential_target("12345678-1234-1234-1234-123456789012").unwrap());
  assert!(super::credential_target("../primary").is_err());
  let profile=|r:&str|serde_json::json!({"id":"primary","secret_reference":r});
  assert_eq!(super::credential_slot(&profile("windows-credential:primary")).unwrap().as_deref(),Some(expected));
  let rev="12345678-1234-1234-1234-123456789012";
  assert_eq!(super::credential_slot(&profile(&format!("windows-credential:primary/{rev}"))).unwrap(),Some(format!("{expected}/{rev}")));
  assert!(super::credential_slot(&profile("windows-credential:another")).is_err());
  assert!(super::credential_slot(&profile("windows-credential:primary/../other")).is_err());
  assert!(super::credential_slot(&profile("not_configured")).unwrap().is_none());
 }
 #[test]
 fn work_area_centers_and_fits_above_taskbar_on_1280x800_hidpi(){
  let (w,h,x,y)=compute_work_area_bounds(0,0,2560,1504,2.0,2400,1400);
  assert_eq!((w,h,x,y),(2400,1400,80,52));
  assert!(y>=0&&y+(h as i32)<=1504);
 }
 #[test]
 fn work_area_clamps_tall_window_on_1080p_150pct(){
  let (w,h,x,y)=compute_work_area_bounds(0,0,1920,1008,1.5,1800,1050);
  assert_eq!(w,1800);
  assert_eq!(h,948);
  assert_eq!(x,60);
  assert_eq!(y,30);
  assert!(y+(h as i32)<=1008);
 }
}
