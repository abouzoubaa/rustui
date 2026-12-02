//! Type an actual Rust source file into the focused editor and inspect accepted text.
use super::*;
use std::collections::HashSet;

const SOURCE: &str = include_str!("../../measurements/typing_2000.rs");
const LEFT: u32 = 0xf702;
const RIGHT: u32 = 0xf703;
const BACKSPACE: u32 = 0x7f;

pub(super) fn keys() -> Vec<u32> {
    let chars = SOURCE.as_bytes();
    let mut result = Vec::new();
    let mut index = 0;
    let mut next_correction = 37;
    while index < chars.len() {
        let ch = chars[index];
        if result.len() >= next_correction
            && ch.is_ascii_alphabetic()
            && let Some(&following) = chars.get(index + 1)
            && following.is_ascii_alphabetic()
            && following != ch
        {
            // Notice the wrong letter after typing the next letter. Deleting in
            // the middle preserves a new suffix instead of restoring the old text.
            let keyboard = b"qwertyuiopasdfghjklzxcvbnm";
            let position = keyboard
                .iter()
                .position(|&k| k == ch.to_ascii_lowercase())
                .unwrap();
            let wrong = (1..=2)
                .map(|i| keyboard[(position + i) % keyboard.len()])
                .find(|&k| k != following.to_ascii_lowercase())
                .unwrap();
            let wrong = if ch.is_ascii_uppercase() {
                wrong.to_ascii_uppercase()
            } else {
                wrong
            };
            result.extend([
                u32::from(wrong),
                following.into(),
                LEFT,
                BACKSPACE,
                ch.into(),
                RIGHT,
            ]);
            next_correction = result.len() + 33;
            index += 2;
        } else {
            result.push(ch.into());
            index += 1;
        }
    }
    result
}

pub(super) fn send(code: u32, index: usize, window: &mut Window, app: &mut App) -> bool {
    if native_input::enabled() {
        return native_input::post(10, index as u64 + 1, f64::from(code), 0.);
    }
    let key = match code {
        LEFT => "left".to_owned(),
        RIGHT => "right".to_owned(),
        BACKSPACE => "backspace".to_owned(),
        10 => "enter".to_owned(),
        32 => "space".to_owned(),
        _ => char::from_u32(code).unwrap().to_string(),
    };
    let mut event = gpui::Keystroke {
        key,
        key_char: None,
        modifiers: Default::default(),
    };
    if code < 127 && code != 10 {
        event.key_char = Some(char::from_u32(code).unwrap().to_string());
    }
    window.dispatch_keystroke(event, app)
}

pub(super) fn run(owner: Owner, complete: Rc<Cell<bool>>, app: &mut App) {
    app.spawn(async move |cx| {
        cx.background_executor().timer(Duration::from_millis(500)).await;
        let handle = cx.update(|app| app.windows()[0]);
        handle.update(cx, |_, w, a| w.focus_next(a)).unwrap();
        cx.background_executor().timer(Duration::from_millis(200)).await;
        let mut previous = owner.read_with(cx, |host, _| host.component().source.clone());
        assert!(previous.is_empty());
        let mut states = HashSet::from([previous.clone()]);
        let (mut edits, mut restores) = (0, 0);
        let input = keys();
        let start = Instant::now();
        for (i, &code) in input.iter().enumerate() {
            assert!(handle.update(cx, |_, w, a| send(code, i, w, a)).unwrap(), "input {i}");
            let until = Duration::from_millis((i as u64 + 1) * 100);
            cx.background_executor().timer(until.saturating_sub(start.elapsed())).await;
            let current = owner.read_with(cx, |host, _| host.component().source.clone());
            if previous != current {
                edits += 1;
                restores += usize::from(!states.insert(current.clone()));
            } else if code != LEFT && code != RIGHT {
                eprintln!("P2_TYPING missed edit at key {i}, code {code}");
                break;
            }
            previous = current;
        }
        let exact = previous == SOURCE;
        let expected_edits = input.iter().filter(|&&c| c != LEFT && c != RIGHT).count();
        eprintln!("P2_TYPING chars={} keys={} corrections={} accepted={} restored={} final_exact={} seconds={:.3}",
            SOURCE.chars().count(), input.len(), input.iter().filter(|&&c| c == BACKSPACE).count(),
            edits, restores, exact, start.elapsed().as_secs_f64());
        complete.set(exact && restores == 0 && edits == expected_edits);
        cx.update(|a| a.quit());
    }).detach();
}

#[test]
fn snippet_and_corrections_never_repeat_an_accepted_text() {
    let mut text = String::new();
    let mut seen = HashSet::from([text.clone()]);
    let mut cursor = 0;
    assert_eq!(SOURCE.chars().count(), 2000);
    for k in keys() {
        match k {
            LEFT => {
                cursor -= 1;
                continue;
            }
            RIGHT => {
                cursor += 1;
                continue;
            }
            BACKSPACE => {
                cursor -= 1;
                text.remove(cursor);
            }
            _ => {
                text.insert(cursor, char::from_u32(k).unwrap());
                cursor += 1;
            }
        }
        assert!(seen.insert(text.clone()));
    }
    assert_eq!(text, SOURCE);
}

#[cfg(any(
    feature = "headless-bench",
    feature = "p2-motion-diagnostics",
    all(test, feature = "p2-counters")
))]
pub(super) fn expected_prefix(input: &[u32]) -> String {
    let mut text = String::new();
    let mut cursor = 0;
    for &key in input {
        match key {
            LEFT => cursor -= 1,
            RIGHT => cursor += 1,
            BACKSPACE => {
                cursor -= 1;
                text.remove(cursor);
            }
            _ => {
                text.insert(cursor, char::from_u32(key).unwrap());
                cursor += 1;
            }
        }
    }
    text
}
