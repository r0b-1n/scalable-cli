//! Real daily closes from `--prices-file` (written by `sc-research prices sync`).
//!
//! When a file is loaded, `pricing::current_price` and `pricing::series` answer from it for the
//! securities it contains, and those securities join the catalog. Without a file nothing here
//! is used and prices stay the deterministic random walk.
//!
//! File: `{"items": {"<ISIN>": {"name", "symbol", "currency", "history": [["YYYY-MM-DD", close], ...]}}}`
//! with `history` ascending by date.

use chrono::NaiveDate;
use serde::Deserialize;
use std::collections::HashMap;
use std::path::Path;
use std::sync::{Mutex, RwLock};
use std::time::SystemTime;

#[derive(Deserialize)]
pub struct Security {
    pub name: String,
    pub symbol: String,
    pub currency: String,
    pub history: Vec<(NaiveDate, f64)>,
}

#[derive(Deserialize)]
struct PricesFile {
    items: HashMap<String, Security>,
}

static PRICES: RwLock<Option<HashMap<String, Security>>> = RwLock::new(None);

/// Replace the loaded prices with the file's content. Returns the number of securities.
fn load(path: &Path) -> anyhow::Result<usize> {
    let mut file: PricesFile = serde_json::from_str(&std::fs::read_to_string(path)?)?;
    // The mock only converts EUR and USD; a non-positive close would break order sizing.
    file.items.retain(|isin, s| {
        isin.len() == 12
            && isin.is_ascii()
            && matches!(s.currency.as_str(), "EUR" | "USD")
            && !s.history.is_empty()
            && s.history.iter().all(|(_, close)| close.is_finite() && *close > 0.0)
    });
    let count = file.items.len();
    *PRICES.write().unwrap() = Some(file.items);
    Ok(count)
}

static LOADED_MTIME: Mutex<Option<SystemTime>> = Mutex::new(None);

/// Load `path` if it changed since the last call; true when new prices are in effect. A missing
/// file is not an error (nothing synced yet); an unreadable one keeps the previous prices.
pub fn refresh(path: &Path) -> bool {
    let Ok(mtime) = std::fs::metadata(path).and_then(|m| m.modified()) else {
        return false;
    };
    let mut seen = LOADED_MTIME.lock().unwrap();
    if *seen == Some(mtime) {
        return false;
    }
    *seen = Some(mtime);
    match load(path) {
        Ok(count) => {
            println!("[mock] prices: {count} securities from {}", path.display());
            true
        }
        Err(err) => {
            eprintln!("[mock] prices file {} ignored: {err}", path.display());
            false
        }
    }
}

/// The close on `day`, or the most recent one before it (the first one for earlier days).
pub fn at(isin: &str, day: NaiveDate) -> Option<f64> {
    let guard = PRICES.read().unwrap();
    close_at(&guard.as_ref()?.get(&isin.to_ascii_uppercase())?.history, day)
}

fn close_at(history: &[(NaiveDate, f64)], day: NaiveDate) -> Option<f64> {
    let after = history.partition_point(|(d, _)| *d <= day);
    history.get(after.saturating_sub(1)).map(|(_, close)| *close)
}

/// `(isin, name, symbol, currency, last close)` of every loaded security, for the catalog.
pub fn securities() -> Vec<(String, String, String, String, f64)> {
    let guard = PRICES.read().unwrap();
    let Some(items) = guard.as_ref() else {
        return Vec::new();
    };
    let mut out: Vec<_> = items
        .iter()
        .map(|(isin, s)| (isin.to_ascii_uppercase(), s.name.clone(), s.symbol.clone(), s.currency.clone(), s.history.last().map_or(0.0, |(_, c)| *c)))
        .collect();
    out.sort_by(|a, b| a.0.cmp(&b.0));
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn close_at_uses_the_latest_close_up_to_the_day() {
        let d = |day| NaiveDate::from_ymd_opt(2026, 11, day).unwrap();
        let history = [(d(3), 10.0), (d(4), 11.0), (d(6), 12.0)];
        assert_eq!(close_at(&history, d(4)), Some(11.0));
        assert_eq!(close_at(&history, d(5)), Some(11.0)); // no trading that day
        assert_eq!(close_at(&history, d(9)), Some(12.0));
        assert_eq!(close_at(&history, d(1)), Some(10.0)); // before the history starts
        assert_eq!(close_at(&[], d(1)), None);
    }
}
