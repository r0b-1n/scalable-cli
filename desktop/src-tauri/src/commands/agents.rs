//! Agents: strategies, approval queue, journal, scheduled runs.
//!
//! The logic lives in the Python packages `sc_research` and `sc_executor` (extra/research); this
//! module only runs their JSON CLIs. The app never builds a trade for a proposal itself:
//! `agents_proposal_approve` hands the confirmation id of the disclosure the owner just read to
//! `sc-executor approve`, which checks the kill switch and the paper/live gate again before
//! phase 2. Limits are the owner's to override: the dialog shows which ones a proposal breaks.

use crate::validate;
use serde_json::Value;
use std::path::PathBuf;
use std::process::{Child, Command, Stdio};
use std::sync::Mutex;
use std::time::Duration;
use tauri::{AppHandle, Manager, State};
use tauri_plugin_notification::NotificationExt;

const RESEARCH: &str = "sc_research";
const EXECUTOR: &str = "sc_executor";

#[derive(Default)]
pub struct Agents {
    /// Strategy whose agent run is in progress. One run at a time: runs share the journal, the
    /// broker session and the single open trade confirmation.
    running: Mutex<Option<String>>,
    mock: Mutex<Option<Child>>,
}

/// The interpreter that has `sc_research` and, in dev builds, the PYTHONPATH of the checkout.
/// Release builds take it from SC_RESEARCH_PYTHON only, never from PATH or the working
/// directory: this process is handed the broker session (same rule as `find_sc_binary`).
fn python() -> Result<(PathBuf, Option<PathBuf>), String> {
    if let Some(configured) = std::env::var_os("SC_RESEARCH_PYTHON") {
        return Ok((PathBuf::from(configured), None));
    }
    #[cfg(debug_assertions)]
    for dir in ["../extra/research", "../../extra/research"] {
        let venv = if cfg!(windows) { ".venv/Scripts/python.exe" } else { ".venv/bin/python" };
        if let Ok(root) = std::path::absolute(dir) {
            if root.join(venv).is_file() {
                return Ok((root.join(venv), Some(root)));
            }
        }
    }
    Err("Agents need Python with sc-research installed. Set SC_RESEARCH_PYTHON to that interpreter.".into())
}

/// The Python CLIs report failures as `{"ok": false, "error": "…"}` on stderr.
fn py_error(stderr: &str, code: Option<i32>) -> String {
    let last = stderr.trim().lines().last().unwrap_or("");
    serde_json::from_str::<Value>(last)
        .ok()
        .and_then(|v| v.get("error").and_then(Value::as_str).map(str::to_string))
        .unwrap_or_else(|| {
            let tail: String = stderr.trim().chars().rev().take(500).collect::<Vec<_>>().into_iter().rev().collect();
            if tail.is_empty() { format!("Process exited with code {code:?}") } else { tail }
        })
}

fn run_py_blocking(module: &str, args: &[String]) -> Result<Value, String> {
    let (python, path) = python()?;
    let mut cmd = Command::new(&python);
    cmd.arg("-m").arg(module).args(args).stdin(Stdio::null()).env("PYTHONIOENCODING", "utf-8");
    if let Some(path) = path {
        cmd.env("PYTHONPATH", path);
    }
    // The agents must talk to the same `sc` as the rest of the app. A release build always
    // names it: without SC_BIN the Python side would search PATH, and whatever it found there
    // would be handed the broker session.
    if cfg!(not(debug_assertions)) {
        cmd.env("SC_BIN", crate::sc::find_sc_binary().map_err(|e| e.to_string())?);
    } else if std::env::var_os("SC_BIN").is_none() {
        if let Ok(sc) = crate::sc::find_sc_binary() {
            cmd.env("SC_BIN", sc);
        }
    }
    #[cfg(windows)]
    std::os::windows::process::CommandExt::creation_flags(&mut cmd, 0x0800_0000); // CREATE_NO_WINDOW
    let output = cmd.output().map_err(|e| format!("Failed to run {}: {e}", python.display()))?;
    if !output.status.success() {
        return Err(py_error(&String::from_utf8_lossy(&output.stderr), output.status.code()));
    }
    serde_json::from_slice(&output.stdout).map_err(|e| format!("Unexpected output from {module}: {e}"))
}

async fn run_py(module: &'static str, args: &[&str]) -> Result<Value, String> {
    let args: Vec<String> = args.iter().map(ToString::to_string).collect();
    tauri::async_runtime::spawn_blocking(move || run_py_blocking(module, &args))
        .await
        .map_err(|e| format!("Failed to run {module}: {e}"))?
}

fn notify(app: &AppHandle, title: &str, body: &str) {
    let _ = app.notification().builder().title(title).body(body).show();
}

// ------------------------------------------------------------------ runs

fn claim_run(app: &AppHandle, strategy_id: &str) -> Result<(), String> {
    let state = app.state::<Agents>();
    let mut running = state.running.lock().unwrap();
    if let Some(current) = running.as_deref() {
        return Err(format!("A run of {current} is already in progress"));
    }
    *running = Some(strategy_id.to_string());
    Ok(())
}

/// One agent run, then the executor's pass over the pending proposals. The caller holds the
/// claim from `claim_run`; it is released here.
async fn run_strategy(app: AppHandle, strategy_id: String) {
    match run_py(RESEARCH, &["run", "start", &strategy_id]).await {
        Ok(run) if run["status"] == "finished" => {}
        Ok(run) => notify(&app, &format!("Agent run failed: {strategy_id}"), run["summary"].as_str().unwrap_or("")),
        Err(e) => notify(&app, &format!("Agent run failed: {strategy_id}"), &e),
    }
    match run_py(EXECUTOR, &["run-once"]).await {
        Ok(Value::Array(results)) => {
            let count = |status: &str| results.iter().filter(|r| r["status"] == status).count();
            if count("executed") > 0 {
                notify(&app, "Order executed", &format!("{} order(s) placed by {strategy_id}.", count("executed")));
            }
            if count("unknown") > 0 {
                notify(&app, "Order outcome unknown", "Check the approvals page before anything else is traded.");
            }
            if count("pending") > 0 {
                notify(&app, "Approval needed", &format!("{} proposal(s) wait for your decision.", count("pending")));
            }
        }
        Ok(_) => {}
        Err(e) => notify(&app, "Order check failed", &e),
    }
    *app.state::<Agents>().running.lock().unwrap() = None;
}

/// Runs due strategies, one after the other. Nothing is started while the kill switch is on;
/// the missed slot is caught up the same day once it is off.
async fn tick(app: &AppHandle) {
    if app.state::<Agents>().running.lock().unwrap().is_some() {
        return;
    }
    let Ok(Value::Array(due)) = run_py(RESEARCH, &["strategy", "due"]).await else {
        return; // not set up or nothing to do; the Agents page shows the error
    };
    for id in due.iter().filter_map(Value::as_str) {
        // Read before every run: a run takes minutes, and the switch may have been thrown meanwhile.
        if !matches!(run_py(EXECUTOR, &["status"]).await, Ok(s) if s["kill_switch"] == false) {
            return;
        }
        if claim_run(app, id).is_ok() {
            run_strategy(app.clone(), id.to_string()).await;
        }
    }
}

// ------------------------------------------------------------------ mock

/// Paper trading: when the app runs against the local mock (SC_MOCK), start it with its state
/// and the real daily prices in the research data directory. A mock that already listens on
/// the port wins; the child then exits on its own.
fn start_mock(app: &AppHandle) {
    let on = std::env::var("SC_MOCK").is_ok_and(|v| matches!(v.trim().to_lowercase().as_str(), "1" | "true" | "yes" | "on"));
    #[cfg_attr(not(debug_assertions), allow(unused_mut))]
    let mut binary = std::env::var_os("SC_MOCK_BIN").map(PathBuf::from);
    #[cfg(debug_assertions)]
    if binary.is_none() {
        let name = if cfg!(windows) { "scalable-mock.exe" } else { "scalable-mock" };
        binary = ["../extra/mock/target/debug", "../../extra/mock/target/debug"]
            .iter()
            .filter_map(|dir| std::path::absolute(dir).ok())
            .map(|dir| dir.join(name))
            .find(|candidate| candidate.is_file());
    }
    let (true, Some(binary)) = (on, binary) else { return };
    let Ok(paths) = run_py_blocking(RESEARCH, &["paths".to_string()]) else { return };
    let (Some(data_dir), Some(prices)) = (paths["data_dir"].as_str(), paths["prices_file"].as_str()) else { return };
    let port = std::env::var("SC_MOCK_PORT").unwrap_or_else(|_| "4010".to_string());
    let mut cmd = Command::new(binary);
    cmd.args(["--port", &port, "--prices-file", prices, "--state-file"])
        .arg(PathBuf::from(data_dir).join("mock-state.json"))
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null());
    #[cfg(windows)]
    std::os::windows::process::CommandExt::creation_flags(&mut cmd, 0x0800_0000);
    if let Ok(child) = cmd.spawn() {
        *app.state::<Agents>().mock.lock().unwrap() = Some(child);
    }
}

pub fn start_background(app: &AppHandle) {
    let handle = app.clone();
    tauri::async_runtime::spawn(async move {
        let for_mock = handle.clone();
        let _ = tauri::async_runtime::spawn_blocking(move || start_mock(&for_mock)).await;
        loop {
            tokio::time::sleep(Duration::from_secs(60)).await;
            tick(&handle).await;
        }
    });
}

pub fn shutdown(app: &AppHandle) {
    if let Some(mut child) = app.state::<Agents>().mock.lock().unwrap().take() {
        let _ = child.kill();
    }
}

// -------------------------------------------------------------- commands

/// Target (paper/live), switches, proposal counts, strategies, which of them differ from the
/// shipped template (id -> fields) and the run in progress.
#[tauri::command]
pub async fn agents_overview(state: State<'_, Agents>) -> Result<Value, String> {
    let status = run_py(EXECUTOR, &["status"]).await?;
    let strategies = run_py(RESEARCH, &["strategy", "list"]).await?;
    let outdated = run_py(RESEARCH, &["strategy", "outdated"]).await?;
    let running = state.running.lock().unwrap().clone();
    Ok(serde_json::json!({ "status": status, "strategies": strategies, "outdated": outdated, "running": running }))
}

/// Take playbook, criteria and schedule of a strategy from its shipped template. Switches,
/// budget, limits and universe stay as the owner set them.
#[tauri::command]
pub async fn agents_strategy_adopt(id: String) -> Result<Value, String> {
    validate::code(&id, "strategy id")?;
    run_py(RESEARCH, &["strategy", "adopt", &id]).await
}

/// Change fields of a strategy. `sc-research` validates every field and writes atomically.
#[tauri::command]
pub async fn agents_strategy_set(id: String, patch: Value) -> Result<Value, String> {
    validate::code(&id, "strategy id")?;
    // Only what the strategy dialog edits. `live_enabled`, the universe and the criteria are
    // changed in the terminal, also when the webview asks for something else.
    const EDITABLE: [&str; 7] = ["enabled", "approval_mode", "budget_eur", "reinvest_profits", "limits", "schedule", "playbook"];
    match patch.as_object() {
        Some(fields) if fields.keys().all(|key| EDITABLE.contains(&key.as_str())) => {}
        _ => return Err("Invalid strategy patch".into()),
    }
    let patch = patch.to_string();
    if patch.len() > 20_000 {
        return Err("Invalid strategy patch: too large".into());
    }
    run_py(RESEARCH, &["strategy", "set", &id, &patch]).await
}

#[tauri::command]
pub async fn agents_journal(view: String, strategy: Option<String>) -> Result<Value, String> {
    validate::one_of(&view, &["runs", "ratings", "proposals", "orders"], "view")?;
    validate::opt(&strategy, |s| validate::code(s, "strategy id"))?;
    let mut args = vec!["journal", view.as_str()];
    if let Some(strategy) = &strategy {
        args.extend(["--strategy", strategy]);
    }
    run_py(RESEARCH, &args).await
}

/// Open proposals: waiting for a decision, or submitted with an unknown outcome.
/// How the strategies have done: gains against the reference ETF and ratings by score. Read-only.
#[tauri::command]
pub async fn agents_scorecard() -> Result<Value, String> {
    run_py(RESEARCH, &["journal", "scorecard"]).await
}

#[tauri::command]
pub async fn agents_proposals() -> Result<Value, String> {
    run_py(EXECUTOR, &["list"]).await
}

/// The proposal with a fresh phase-1 preview (full cost disclosure) and its limit check.
#[tauri::command]
pub async fn agents_proposal_show(id: u32) -> Result<Value, String> {
    run_py(EXECUTOR, &["show", &id.to_string()]).await
}

/// Phase 2 for a proposal. Only ever called from the confirm button under the disclosure that
/// `agents_proposal_show` returned `confirmation_id` for.
#[tauri::command]
pub async fn agents_proposal_approve(id: u32, confirmation_id: String) -> Result<Value, String> {
    validate::ident(&confirmation_id, "confirmation id")?;
    run_py(EXECUTOR, &["approve", &id.to_string(), "--confirm", &confirmation_id]).await
}

#[tauri::command]
pub async fn agents_proposal_reject(id: u32, reason: Option<String>) -> Result<Value, String> {
    validate::opt(&reason, |r| validate::text(r, "reason", 500))?;
    let id = id.to_string();
    let mut args = vec!["reject", id.as_str()];
    if let Some(reason) = &reason {
        args.extend(["--reason", reason]);
    }
    run_py(EXECUTOR, &args).await
}

/// Settle a submission with an unknown outcome: the order id found at the broker, or none.
#[tauri::command]
pub async fn agents_proposal_resolve(id: u32, order_id: Option<String>) -> Result<Value, String> {
    validate::opt(&order_id, |o| validate::ident(o, "order id"))?;
    let id = id.to_string();
    match &order_id {
        Some(order_id) => run_py(EXECUTOR, &["resolve", &id, "--order-id", order_id]).await,
        None => run_py(EXECUTOR, &["resolve", &id, "--not-placed"]).await,
    }
}

#[tauri::command]
pub async fn agents_kill(on: bool) -> Result<Value, String> {
    run_py(EXECUTOR, &["kill", if on { "on" } else { "off" }]).await
}

/// Start an agent run now; returns at once. Progress: `agents_overview().running`, the journal
/// and `agents_run_log`.
#[tauri::command]
pub async fn agents_run(app: AppHandle, strategy_id: String) -> Result<(), String> {
    validate::code(&strategy_id, "strategy id")?;
    claim_run(&app, &strategy_id)?;
    tauri::async_runtime::spawn(run_strategy(app, strategy_id));
    Ok(())
}

#[tauri::command]
pub async fn agents_run_log(run_id: u32) -> Result<Value, String> {
    run_py(RESEARCH, &["run", "log", &run_id.to_string()]).await
}

fn find_chart_file(value: &Value) -> Option<&str> {
    match value {
        Value::Object(map) => map
            .get("chart_file")
            .and_then(Value::as_str)
            .or_else(|| map.values().find_map(find_chart_file)),
        _ => None,
    }
}

/// Price chart with 50/200-week averages, Fibonacci levels and swings, as SVG text.
#[tauri::command]
pub async fn agents_chart(isin: String) -> Result<String, String> {
    validate::isin(&isin)?;
    let analysis = run_py(RESEARCH, &["technicals", &isin]).await?;
    let file = find_chart_file(&analysis).ok_or("No chart available for this security")?;
    std::fs::read_to_string(file).map_err(|e| format!("Could not read the chart: {e}"))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn python_cli_errors_are_unwrapped() {
        assert_eq!(py_error("warning\n{\"ok\": false, \"error\": \"kill switch is on\"}\n", Some(1)), "kill switch is on");
        assert_eq!(py_error("Traceback: boom", Some(1)), "Traceback: boom");
        assert_eq!(py_error("", Some(3)), "Process exited with code Some(3)");
    }

    #[test]
    fn chart_file_is_found_in_the_section() {
        let v = serde_json::json!({"sections": {"technicals": {"data": {"chart_file": "c.svg"}}}});
        assert_eq!(find_chart_file(&v), Some("c.svg"));
        assert_eq!(find_chart_file(&serde_json::json!({"sections": {}})), None);
    }
}
