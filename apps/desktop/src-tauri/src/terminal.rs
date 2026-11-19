use serde::Serialize;
use serde_json::json;
use std::collections::HashMap;
use std::sync::{Arc, Mutex};
use tauri::{AppHandle, Emitter, State};

#[derive(Serialize, Clone)]
pub struct TerminalSessionInfo {
    pub session_id: String,
    pub shell: String,
    pub cwd: String,
}

#[cfg(windows)]
mod win {
    use super::*;
    use std::ffi::OsStr;
    use std::fs::File;
    use std::io::{Read, Write};
    use std::os::windows::ffi::OsStrExt;
    use std::os::windows::io::{FromRawHandle, RawHandle};
    use std::ptr::{null, null_mut};
    use windows_sys::Win32::Foundation::{CloseHandle, GetLastError, HANDLE, INVALID_HANDLE_VALUE};
    use windows_sys::Win32::Security::SECURITY_ATTRIBUTES;
    use windows_sys::Win32::System::Console::{
        ClosePseudoConsole, CreatePseudoConsole, ResizePseudoConsole, COORD, HPCON,
    };
    use windows_sys::Win32::System::JobObjects::{
        AssignProcessToJobObject, CreateJobObjectW, JobObjectExtendedLimitInformation,
        SetInformationJobObject, JOBOBJECT_EXTENDED_LIMIT_INFORMATION,
        JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE,
    };
    use windows_sys::Win32::System::Pipes::CreatePipe;
    use windows_sys::Win32::System::Threading::{
        CreateProcessW, DeleteProcThreadAttributeList, GetExitCodeProcess,
        InitializeProcThreadAttributeList, TerminateProcess, UpdateProcThreadAttribute,
        WaitForSingleObject, EXTENDED_STARTUPINFO_PRESENT, INFINITE,
        LPPROC_THREAD_ATTRIBUTE_LIST, PROCESS_INFORMATION, PROC_THREAD_ATTRIBUTE_PSEUDOCONSOLE,
        STARTF_USESTDHANDLES, STARTUPINFOEXW,
    };

    fn to_wide(s: &str) -> Vec<u16> {
        OsStr::new(s)
            .encode_wide()
            .chain(std::iter::once(0))
            .collect()
    }

    pub struct Session {
        write_file: File,
        hpcon: HPCON,
        process_handle: HANDLE,
        _job_handle: HANDLE,
        attr_buf: Vec<u8>,
        _attr_list: LPPROC_THREAD_ATTRIBUTE_LIST,
    }

    unsafe impl Send for Session {}
    unsafe impl Sync for Session {}

    impl Session {
        pub fn write(&mut self, data: &[u8]) -> Result<(), String> {
            self.write_file
                .write_all(data)
                .and_then(|_| self.write_file.flush())
                .map_err(|e| format!("终端写入失败: {e}"))
        }

        pub fn resize(&self, cols: u16, rows: u16) -> Result<(), String> {
            let size = COORD {
                X: cols.max(20) as i16,
                Y: rows.max(5) as i16,
            };
            let hr = unsafe { ResizePseudoConsole(self.hpcon, size) };
            if hr != 0 {
                return Err(format!("终端调整尺寸失败 (0x{hr:08x})"));
            }
            Ok(())
        }
    }

    impl Drop for Session {
        fn drop(&mut self) {
            unsafe {
                if self.hpcon != 0 {
                    ClosePseudoConsole(self.hpcon);
                    self.hpcon = 0;
                }
                if !self.process_handle.is_null() && self.process_handle != INVALID_HANDLE_VALUE {
                    let _ = TerminateProcess(self.process_handle, 0);
                    CloseHandle(self.process_handle);
                    self.process_handle = null_mut();
                }
                if !self._job_handle.is_null() && self._job_handle != INVALID_HANDLE_VALUE {
                    CloseHandle(self._job_handle);
                    self._job_handle = null_mut();
                }
                if !self._attr_list.is_null() {
                    DeleteProcThreadAttributeList(self._attr_list);
                    self._attr_list = null_mut();
                }
                let _ = &self.attr_buf;
            }
        }
    }

    pub fn spawn_session(
        app: AppHandle,
        sessions: Arc<Mutex<HashMap<String, Arc<Mutex<Session>>>>>,
        session_id: String,
        shell: &str,
        cwd: &str,
        cols: u16,
        rows: u16,
    ) -> Result<Arc<Mutex<Session>>, String> {
        let mut sa = SECURITY_ATTRIBUTES {
            nLength: std::mem::size_of::<SECURITY_ATTRIBUTES>() as u32,
            lpSecurityDescriptor: null_mut(),
            bInheritHandle: 0,
        };

        let mut pty_in: HANDLE = null_mut();
        let mut host_out: HANDLE = null_mut();
        let mut host_in: HANDLE = null_mut();
        let mut pty_out: HANDLE = null_mut();

        unsafe {
            if CreatePipe(&mut pty_in, &mut host_out, &mut sa, 0) == 0 {
                return Err("创建终端输入管道失败".into());
            }
            if CreatePipe(&mut host_in, &mut pty_out, &mut sa, 0) == 0 {
                CloseHandle(pty_in);
                CloseHandle(host_out);
                return Err("创建终端输出管道失败".into());
            }
        }

        let size = COORD {
            X: cols.max(20) as i16,
            Y: rows.max(5) as i16,
        };
        let mut hpcon: HPCON = 0;
        let hr = unsafe { CreatePseudoConsole(size, pty_in, pty_out, 0, &mut hpcon) };
        unsafe {
            CloseHandle(pty_in);
            CloseHandle(pty_out);
        }
        if hr != 0 || hpcon == 0 {
            unsafe {
                CloseHandle(host_out);
                CloseHandle(host_in);
            }
            return Err(format!("初始化 ConPTY 失败 (0x{hr:08x})"));
        }

        let mut attr_size: usize = 0;
        unsafe {
            InitializeProcThreadAttributeList(null_mut(), 1, 0, &mut attr_size);
        }
        let mut attr_buf = vec![0u8; attr_size.max(64)];
        let attr_list = attr_buf.as_mut_ptr() as LPPROC_THREAD_ATTRIBUTE_LIST;
        if unsafe { InitializeProcThreadAttributeList(attr_list, 1, 0, &mut attr_size) } == 0 {
            unsafe {
                ClosePseudoConsole(hpcon);
                CloseHandle(host_out);
                CloseHandle(host_in);
            }
            return Err("初始化进程属性列表失败".into());
        }

        if unsafe {
            UpdateProcThreadAttribute(
                attr_list,
                0,
                PROC_THREAD_ATTRIBUTE_PSEUDOCONSOLE as usize,
                hpcon as *const _,
                std::mem::size_of::<HPCON>(),
                null_mut(),
                null_mut(),
            )
        } == 0
        {
            unsafe {
                DeleteProcThreadAttributeList(attr_list);
                ClosePseudoConsole(hpcon);
                CloseHandle(host_out);
                CloseHandle(host_in);
            }
            return Err("绑定 ConPTY 属性失败".into());
        }

        let cmd_str = match shell {
            "cmd" => "cmd.exe /K chcp 65001>nul",
            _ => "powershell.exe -NoLogo -NoExit -Command \"[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; [Console]::InputEncoding = [System.Text.Encoding]::UTF8\"",
        };
        let mut cmd_wide = to_wide(cmd_str);
        let cwd_wide = to_wide(cwd);

        let mut si: STARTUPINFOEXW = unsafe { std::mem::zeroed() };
        si.StartupInfo.cb = std::mem::size_of::<STARTUPINFOEXW>() as u32;
        si.StartupInfo.dwFlags = STARTF_USESTDHANDLES;
        si.lpAttributeList = attr_list;

        let mut pi: PROCESS_INFORMATION = unsafe { std::mem::zeroed() };
        let created = unsafe {
            CreateProcessW(
                null(),
                cmd_wide.as_mut_ptr(),
                null(),
                null(),
                0,
                EXTENDED_STARTUPINFO_PRESENT,
                null(),
                cwd_wide.as_ptr(),
                &si.StartupInfo,
                &mut pi,
            )
        };

        if created == 0 {
            let err = unsafe { GetLastError() };
            unsafe {
                DeleteProcThreadAttributeList(attr_list);
                ClosePseudoConsole(hpcon);
                CloseHandle(host_out);
                CloseHandle(host_in);
            }
            return Err(format!("启动终端进程失败 ({err})"));
        }

        unsafe {
            CloseHandle(pi.hThread);
        }

        let job = unsafe { CreateJobObjectW(null(), null()) };
        if !job.is_null() {
            unsafe {
                let mut info: JOBOBJECT_EXTENDED_LIMIT_INFORMATION = std::mem::zeroed();
                info.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
                SetInformationJobObject(
                    job,
                    JobObjectExtendedLimitInformation,
                    &info as *const _ as *const _,
                    std::mem::size_of_val(&info) as u32,
                );
                AssignProcessToJobObject(job, pi.hProcess);
            }
        }

        let write_file = unsafe { File::from_raw_handle(host_out as RawHandle) };
        let mut read_file = unsafe { File::from_raw_handle(host_in as RawHandle) };
        let session = Arc::new(Mutex::new(Session {
            write_file,
            hpcon,
            process_handle: pi.hProcess,
            _job_handle: job,
            attr_buf,
            _attr_list: attr_list,
        }));

        let sid_clone = session_id.clone();
        let app_clone = app.clone();
        let sessions_clone = sessions.clone();
        let session_weak = Arc::downgrade(&session);

        std::thread::spawn(move || {
            let mut buf = [0u8; 4096];
            let mut pending_utf8: Vec<u8> = Vec::new();
            loop {
                let bytes_read = match read_file.read(&mut buf) {
                    Ok(0) | Err(_) => break,
                    Ok(n) => n,
                };
                pending_utf8.extend_from_slice(&buf[..bytes_read]);
                let text = match std::str::from_utf8(&pending_utf8) {
                    Ok(valid) => {
                        let out = valid.to_string();
                        pending_utf8.clear();
                        out
                    }
                    Err(err) => {
                        let valid_up_to = err.valid_up_to();
                        if err.error_len().is_none() {
                            let out = String::from_utf8_lossy(&pending_utf8[..valid_up_to]).to_string();
                            pending_utf8.drain(..valid_up_to);
                            out
                        } else {
                            let out = String::from_utf8_lossy(&pending_utf8).to_string();
                            pending_utf8.clear();
                            out
                        }
                    }
                };
                if !text.is_empty() {
                    let _ = app_clone.emit(
                        "terminal-data",
                        json!({ "session_id": sid_clone, "data": text }),
                    );
                }
            }
            if !pending_utf8.is_empty() {
                let text = String::from_utf8_lossy(&pending_utf8).to_string();
                let _ = app_clone.emit(
                    "terminal-data",
                    json!({ "session_id": sid_clone, "data": text }),
                );
            }

            let mut exit_code: u32 = 0;
            if let Some(sess_arc) = session_weak.upgrade() {
                if let Ok(sess) = sess_arc.lock() {
                    if !sess.process_handle.is_null() {
                        unsafe {
                            WaitForSingleObject(sess.process_handle, 500);
                            GetExitCodeProcess(sess.process_handle, &mut exit_code);
                        }
                    }
                }
            }
            let _ = INFINITE;
            if let Ok(mut map) = sessions_clone.lock() {
                map.remove(&sid_clone);
            }
            let _ = app_clone.emit(
                "terminal-exit",
                json!({ "session_id": sid_clone, "exit_code": exit_code }),
            );
        });

        Ok(session)
    }
}

#[derive(Default)]
pub struct TerminalManager {
    #[cfg(windows)]
    sessions: Arc<Mutex<HashMap<String, Arc<Mutex<win::Session>>>>>,
}

#[tauri::command]
pub fn terminal_create(
    app: AppHandle,
    state: State<'_, TerminalManager>,
    shell: String,
    cwd: Option<String>,
    cols: Option<u16>,
    rows: Option<u16>,
) -> Result<TerminalSessionInfo, String> {
    #[cfg(windows)]
    {
        let normalized_shell = if shell.eq_ignore_ascii_case("cmd") {
            "cmd".to_string()
        } else {
            "powershell".to_string()
        };
        let resolved_cwd = cwd
            .filter(|c| !c.trim().is_empty() && std::path::Path::new(c).is_dir())
            .or_else(|| {
                std::env::current_dir()
                    .ok()
                    .map(|p| p.to_string_lossy().to_string())
            })
            .unwrap_or_else(|| "C:\\".to_string());
        let session_id = uuid::Uuid::new_v4().to_string();
        let session = win::spawn_session(
            app,
            state.sessions.clone(),
            session_id.clone(),
            &normalized_shell,
            &resolved_cwd,
            cols.unwrap_or(100),
            rows.unwrap_or(24),
        )?;
        let mut map = state.sessions.lock().map_err(|_| "终端状态锁定失败")?;
        map.insert(session_id.clone(), session);
        Ok(TerminalSessionInfo {
            session_id,
            shell: normalized_shell,
            cwd: resolved_cwd,
        })
    }
    #[cfg(not(windows))]
    {
        let _ = (app, state, shell, cwd, cols, rows);
        Err("当前平台暂不支持内置 ConPTY 终端".into())
    }
}

#[tauri::command]
pub fn terminal_write(
    state: State<'_, TerminalManager>,
    session_id: String,
    data: String,
) -> Result<(), String> {
    #[cfg(windows)]
    {
        let session = {
            let map = state.sessions.lock().map_err(|_| "终端状态锁定失败")?;
            map.get(&session_id).cloned()
        }
        .ok_or_else(|| "终端会话不存在或已关闭".to_string())?;
        let mut guard = session.lock().map_err(|_| "终端会话忙")?;
        guard.write(data.as_bytes())
    }
    #[cfg(not(windows))]
    {
        let _ = (state, session_id, data);
        Err("当前平台暂不支持内置 ConPTY 终端".into())
    }
}

#[tauri::command]
pub fn terminal_resize(
    state: State<'_, TerminalManager>,
    session_id: String,
    cols: u16,
    rows: u16,
) -> Result<(), String> {
    #[cfg(windows)]
    {
        let session = {
            let map = state.sessions.lock().map_err(|_| "终端状态锁定失败")?;
            map.get(&session_id).cloned()
        };
        if let Some(session) = session {
            let guard = session.lock().map_err(|_| "终端会话忙")?;
            guard.resize(cols, rows)?;
        }
        Ok(())
    }
    #[cfg(not(windows))]
    {
        let _ = (state, session_id, cols, rows);
        Ok(())
    }
}

#[tauri::command]
pub fn terminal_close(
    state: State<'_, TerminalManager>,
    session_id: String,
) -> Result<(), String> {
    #[cfg(windows)]
    {
        let removed = {
            let mut map = state.sessions.lock().map_err(|_| "终端状态锁定失败")?;
            map.remove(&session_id)
        };
        drop(removed);
        Ok(())
    }
    #[cfg(not(windows))]
    {
        let _ = (state, session_id);
        Ok(())
    }
}
