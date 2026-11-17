#![cfg_attr(not(debug_assertions),windows_subsystem="windows")]
mod credentials;
use serde::Deserialize;
use serde_json::{json,Value};
use std::{collections::HashMap,io::{BufRead,BufReader,Read,Write},path::PathBuf,process::{Child,ChildStdin,Command,Stdio},sync::{Arc,Mutex,atomic::{AtomicBool,Ordering}},time::{Duration,Instant}};
use tauri::{Emitter,Manager,State};
use tokio::sync::oneshot;
const MAX_LINE:usize=2*1024*1024;
const CREDENTIAL_TARGET:&str="dev.frontend-learning-agent.desktop/provider/primary";
const METHODS:&[&str]=&["task.start","task.status","task.cancel","task.decide","task.proposal","task.apply","task.runs","task.run","git.detect","git.status","project.derive","preview.responsive","preview.storage_verify","logic.run_cases","memory.list","memory.toggle","memory.record","memory.confirm","memory.reject","memory.edit","memory.state.set","memory.delete","memory.reset","release.check","release.adapters","release.export","knowledge.extract","knowledge.source","knowledge.chunks","knowledge.index","knowledge.query","knowledge.progress.get","knowledge.progress.save","course.import","course.list","course.get","system.health","probe.echo","probe.delay","probe.cancel","probe.preview","probe.validate","probe.search","probe.provider","project.create","project.open","project.list","project.files","file.read","file.save","snapshot.list","snapshot.create","snapshot.diff","snapshot.restore","asset.import","export.site","workspace.get","workspace.events","provider.get","provider.probe","preview.capture"];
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

impl Agent {
 fn start(path:&PathBuf,data_dir:&PathBuf,app:tauri::AppHandle)->Result<Self,String>{
  let nonce=uuid::Uuid::new_v4().to_string();let mut cmd=Command::new(path);cmd.env("FLA_DATA_DIR",data_dir).env("FLA_HOST_NONCE",&nonce).stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::null());
  #[cfg(windows)]{use std::os::windows::process::CommandExt;cmd.creation_flags(0x08000000);}
  let mut child=cmd.spawn().map_err(|_|"SIDECAR_UNAVAILABLE: 打包后台无法启动".to_string())?;let job=match Job::new(&child){Ok(j)=>j,Err(e)=>{let _=child.kill();let _=child.wait();return Err(e)}};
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
  let limit=if matches!(method,"task.start"|"task.decide"|"provider.probe"){Duration::from_secs(180)}else{Duration::from_secs(35)};
  match tokio::time::timeout(limit,rx).await{Ok(Ok(result))=>{if method=="system.health"{match &result{Ok(v)if v.get("protocol_version").and_then(Value::as_u64)==Some(1)&&v.get("backend_version").and_then(Value::as_str)==Some("0.3.0")=>self.ready.store(true,Ordering::Release),_=>{self.ready.store(false,Ordering::Release);return Err("PROTOCOL_MISMATCH".into())}}}result},_=>{self.pending.lock().unwrap().remove(&id);Err("REQUEST_TIMEOUT".into())}}
 }
 fn stop(&self){self.ready.store(false,Ordering::Release);if let Ok(mut input)=self.stdin.lock(){let _=writeln!(input,"{}",json!({"v":1,"id":"host-shutdown","method":"system.shutdown","params":{}}));let _=input.flush();}if let Ok(mut child)=self.child.lock(){for _ in 0..15{if let Ok(Some(_))=child.try_wait(){return}std::thread::sleep(Duration::from_millis(50));}let _=child.kill();let _=child.wait();}}
}
impl Drop for Agent{fn drop(&mut self){self.stop();}}
struct Grant{path:PathBuf,method:&'static str,created:Instant}
struct Host{agent:Mutex<Option<Arc<Agent>>>,grants:Mutex<HashMap<String,Grant>>,executable:PathBuf,data_dir:PathBuf}
impl Host{fn get(&self)->Result<Arc<Agent>,String>{self.agent.lock().map_err(|_|"Host unavailable")?.clone().ok_or("SIDECAR_UNAVAILABLE".into())}fn stop(&self){if let Ok(agent)=self.get(){agent.stop();}}}
#[tauri::command]
async fn select_path(kind:String,host:State<'_,Host>)->Result<Option<Value>,String>{
 let method=match kind.as_str(){"course_package"=>"course.import","project_parent"=>"project.create","project_derive"=>"project.derive","project_open"=>"project.open","asset"=>"asset.import","export"=>"export.site","release_export"=>"release.export",_=>return Err("PATH_KIND_DENIED".into())};
 let file=if kind=="asset"{rfd::AsyncFileDialog::new().set_title("选择导入素材").pick_file().await}else{rfd::AsyncFileDialog::new().set_title("选择本机目录").pick_folder().await};
 if let Some(file)=file{let path=file.path().to_path_buf();let token=uuid::Uuid::new_v4().to_string();let display=path.to_string_lossy().to_string();let mut grants=host.grants.lock().map_err(|_|"Grant unavailable")?;grants.retain(|_,g|g.created.elapsed()<Duration::from_secs(300));if grants.len()>=32{return Err("GRANT_LIMIT".into())}grants.insert(token.clone(),Grant{path,method,created:Instant::now()});Ok(Some(json!({"token":token,"display_path":display})))}else{Ok(None)}
}
#[tauri::command]
async fn agent_request(request:Request,host:State<'_,Host>)->Result<Value,String>{
 if request.v!=1||request.id.is_empty()||request.id.len()>128||!request.id.bytes().all(|b|b.is_ascii_alphanumeric()||b==b'-'||b==b'_')||!METHODS.contains(&request.method.as_str())||!request.params.is_object(){return Err("METHOD_DENIED".into())}
 let agent=host.get()?;let mut params=request.params;let fields=params.as_object_mut().unwrap();if fields.keys().any(|key|key.starts_with('_')){return Err("RESERVED_PARAMS".into())}
 if ["project.create","project.derive","project.open","asset.import","export.site","release.export","course.import"].contains(&request.method.as_str()){
  let token=fields.remove("location_token").and_then(|v|v.as_str().map(str::to_string)).ok_or("PATH_AUTHORIZATION_REQUIRED")?;let grant=host.grants.lock().map_err(|_|"Grant unavailable")?.remove(&token).ok_or("PATH_AUTHORIZATION_EXPIRED")?;
  if grant.method!=request.method||grant.created.elapsed()>Duration::from_secs(300){return Err("PATH_AUTHORIZATION_EXPIRED".into())}fields.insert("_authorized_path".into(),json!(grant.path.to_str().ok_or("PATH_ENCODING")?));fields.insert("_host_nonce".into(),json!(&agent.nonce));
 }
 if request.method=="provider.probe"{if !fields.is_empty(){return Err("INVALID_PARAMS".into())}fields.insert("_host_nonce".into(),json!(&agent.nonce));fields.insert("_api_key".into(),json!(credentials::read(CREDENTIAL_TARGET)?.unwrap_or_default()));}
 let mut result=agent.call(&request.method,params,request.id).await?;if request.method=="provider.get"{result["secret_configured"]=json!(credentials::read(CREDENTIAL_TARGET)?.is_some());}Ok(result)
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct ProviderConfig{base_url:String,model:String,native_schema:bool}
#[tauri::command]
async fn provider_save_config(config:ProviderConfig,secret:Option<String>,clear_secret:bool,host:State<'_,Host>)->Result<Value,String>{
 let url=url::Url::parse(&config.base_url).map_err(|_|"PROVIDER_CONFIG")?;if url.scheme()!="https"||url.host_str().is_none()||!url.username().is_empty()||url.password().is_some()||url.query().is_some()||url.fragment().is_some()||config.base_url.len()>2000||config.model.is_empty()||config.model.len()>256{return Err("PROVIDER_CONFIG".into())}
 let agent=host.get()?;if !agent.ready.load(Ordering::Acquire){return Err("HANDSHAKE_REQUIRED".into())}let before=credentials::read(CREDENTIAL_TARGET)?;let new_secret=secret.filter(|value|!value.is_empty());
 if clear_secret{credentials::delete(CREDENTIAL_TARGET)?;}else if let Some(value)=new_secret.as_ref(){credentials::write(CREDENTIAL_TARGET,value)?;}
 let present=credentials::read(CREDENTIAL_TARGET)?.is_some();let params=json!({"base_url":config.base_url,"model":config.model,"native_schema":config.native_schema,"secret_reference":if present{"windows-credential:primary"}else{"not_configured"},"_host_nonce":&agent.nonce});
 match agent.call("provider.config.save",params,uuid::Uuid::new_v4().to_string()).await{Ok(mut result)=>{result["secret_configured"]=json!(present);Ok(result)},Err(error)=>{if let Some(value)=before{let _=credentials::write(CREDENTIAL_TARGET,&value);}else{let _=credentials::delete(CREDENTIAL_TARGET);}Err(error)}}
}
#[tauri::command]
async fn agent_restart(app:tauri::AppHandle,host:State<'_,Host>)->Result<Value,String>{let old=host.agent.lock().map_err(|_|"Host unavailable")?.take();if let Some(old)=old{old.stop();}host.grants.lock().unwrap().clear();let agent=Arc::new(Agent::start(&host.executable,&host.data_dir,app)?);*host.agent.lock().unwrap()=Some(agent);Ok(json!({"restarted":true}))}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct TaskStart{project_id:String,installation_id:String,assignment_id:String,mode:String,intent:String,decisions:Option<Value>}
// agent_request 拒绝一切下划线参数，所以模型密钥只能在这里由主进程从系统凭据注入；
// 密钥不落日志、不进 SQLite，仅存在于本次 sidecar 请求与内存中的客户端实例。
#[tauri::command]
async fn task_start(config:TaskStart,host:State<'_,Host>)->Result<Value,String>{
 if config.project_id.is_empty()||config.project_id.len()>128||config.mode.is_empty()||config.intent.is_empty(){return Err("INVALID_PARAMS".into())}
 let agent=host.get()?;
 let secret=credentials::read(CREDENTIAL_TARGET)?.unwrap_or_default();
 if secret.is_empty(){return Err("PROVIDER_NOT_CONFIGURED".into())}
 let params=json!({"project_id":config.project_id,"installation_id":config.installation_id,"assignment_id":config.assignment_id,"mode":config.mode,"intent":config.intent,"decisions":config.decisions.unwrap_or_else(||json!({})),"_host_nonce":&agent.nonce,"_api_key":secret});
 agent.call("task.start",params,uuid::Uuid::new_v4().to_string()).await
}
fn main(){tauri::Builder::default().setup(|app|{let executable=app.path().resource_dir()?.join("agent/fla-agent.exe");let data_dir=app.path().app_data_dir()?.join("agent");let agent=Agent::start(&executable,&data_dir,app.handle().clone()).map_err(std::io::Error::other)?;app.manage(Host{agent:Mutex::new(Some(Arc::new(agent))),grants:Mutex::new(HashMap::new()),executable,data_dir});Ok(())}).invoke_handler(tauri::generate_handler![agent_request,select_path,provider_save_config,agent_restart,task_start]).build(tauri::generate_context!()).expect("Desktop startup failed").run(|app,event|{if matches!(event,tauri::RunEvent::Exit){if let Some(host)=app.try_state::<Host>(){host.stop();}}});}
