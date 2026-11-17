//! No Tauri command returns a credential. Only the host reads it for a provider call.
#[cfg(windows)]
mod platform {
 use windows_sys::Win32::{Foundation::GetLastError,Security::Credentials::*};
 fn wide(value:&str)->Vec<u16>{value.encode_utf16().chain(Some(0)).collect()}
 pub fn read(target:&str)->Result<Option<String>,String>{unsafe{
  let name=wide(target);let mut credential=std::ptr::null_mut();
  if CredReadW(name.as_ptr(),CRED_TYPE_GENERIC,0,&mut credential)==0 {return if GetLastError()==1168{Ok(None)}else{Err("CREDENTIAL_STORE_UNAVAILABLE".into())}}
  let value=&*credential;let bytes=if value.CredentialBlobSize==0{Vec::new()}else{std::slice::from_raw_parts(value.CredentialBlob,value.CredentialBlobSize as usize).to_vec()};CredFree(credential as _);
  String::from_utf8(bytes).map(Some).map_err(|_|"CREDENTIAL_ENCODING_INVALID".into())
 }}
 pub fn write(target:&str,secret:&str)->Result<(),String>{
  if secret.is_empty()||secret.len()>CRED_MAX_CREDENTIAL_BLOB_SIZE as usize||secret.chars().any(char::is_control){return Err("INVALID_SECRET".into())}
  unsafe{let mut name=wide(target);let mut user=wide("FrontendLearningAgent");let mut bytes=secret.as_bytes().to_vec();let mut value:CREDENTIALW=std::mem::zeroed();value.Type=CRED_TYPE_GENERIC;value.TargetName=name.as_mut_ptr();value.UserName=user.as_mut_ptr();value.CredentialBlobSize=bytes.len() as u32;value.CredentialBlob=bytes.as_mut_ptr();value.Persist=CRED_PERSIST_LOCAL_MACHINE;let ok=CredWriteW(&value,0);bytes.fill(0);if ok==0{Err("CREDENTIAL_STORE_UNAVAILABLE".into())}else{Ok(())}}
 }
 pub fn delete(target:&str)->Result<(),String>{unsafe{let name=wide(target);if CredDeleteW(name.as_ptr(),CRED_TYPE_GENERIC,0)!=0||GetLastError()==1168{Ok(())}else{Err("CREDENTIAL_STORE_UNAVAILABLE".into())}}}
}
#[cfg(windows)] pub use platform::*;
#[cfg(not(windows))] pub fn read(_: &str)->Result<Option<String>,String>{Err("PLATFORM_UNSUPPORTED".into())}
#[cfg(not(windows))] pub fn write(_: &str,_: &str)->Result<(),String>{Err("PLATFORM_UNSUPPORTED".into())}
#[cfg(not(windows))] pub fn delete(_: &str)->Result<(),String>{Err("PLATFORM_UNSUPPORTED".into())}
#[cfg(all(test,windows))]
mod tests {
 #[test] fn windows_credential_roundtrip(){let target=format!("dev.frontend-learning-agent.desktop/test/{}",uuid::Uuid::new_v4());assert!(super::read(&target).unwrap().is_none());super::write(&target,"only-a-test-value").unwrap();let value=super::read(&target).unwrap();super::delete(&target).unwrap();assert_eq!(value.as_deref(),Some("only-a-test-value"));assert!(super::read(&target).unwrap().is_none());}
}
