//! Single-key diagnostics with independently specified starting and ending text.
use super::*;

struct Edit {
    name: &'static str,
    before: String,
    offset: usize,
    removed: usize,
    inserted: &'static str,
    key: u32,
}

fn cases() -> Vec<Edit> {
    let source = editor_source();
    let middle = source.find("    let value_5002 = 5002;").unwrap();
    let identifier = middle + "    let val".len();
    let make = |name, offset, removed, inserted, key| Edit {
        name,
        before: source.clone(),
        offset,
        removed,
        inserted,
        key,
    };
    let delimiter = |name, line: &str, cursor, ch: u8, inserted| {
        let mut before = source.clone();
        let end = middle + before[middle..].find('\n').unwrap();
        before.replace_range(middle..end, line);
        Edit {
            name,
            before,
            offset: middle + cursor,
            removed: 0,
            inserted,
            key: u32::from(ch),
        }
    };
    let newline = source.find('\n').unwrap() + 1;
    vec![
        make("ordinary", identifier, 0, "x", u32::from(b'x')),
        make("newline", newline, 0, "\n", 10),
        make("delete", identifier - 1, 1, "", 0x7f),
        make("start", 0, 0, " ", u32::from(b' ')),
        make("middle", middle, 0, " ", u32::from(b' ')),
        make("end", source.len(), 0, " ", u32::from(b' ')),
        delimiter("block-open", "    /", 5, b'*', "*"),
        delimiter("block-close", "    /* context *", 16, b'/', "/"),
        delimiter("string-open", "    let value = ;", 16, b'"', "\""),
        delimiter(
            "string-close",
            "    let value = \"unfinished;",
            27,
            b'"',
            "\"",
        ),
    ]
}

fn newline_cases() -> Vec<Edit> {
    let before = editor_source();
    let start = before.find('\n').unwrap() + 1;
    let midpoint = before.find("fn block_250() {").unwrap();
    [
        ("newline-start", start),
        ("newline-middle", midpoint),
        ("newline-end", before.len()),
    ]
    .into_iter()
    .map(|(name, offset)| Edit {
        name,
        before: before.clone(),
        offset,
        removed: 0,
        inserted: "\n",
        key: 10,
    })
    .collect()
}

#[cfg(feature = "p2-counters")]
fn row_counts(fixture: &mut ScriptedFixture, row: usize, lines: usize) -> [usize; 5] {
    let editor = fixture.editor.as_ref().unwrap().clone();
    fixture.window.update(|_, cx| {
        let map = editor.read(cx).display_map();
        [
            map.buffer_line_count(),
            map.wrap_row_count(),
            map.display_row_count(),
            map.folded_ranges().len(),
            (row..row + lines)
                .map(|line| map.visible_wrap_row_count_for_buffer_line(line))
                .sum(),
        ]
    })
}

pub(super) fn run(repetitions: usize, newline_only: bool) {
    assert!(repetitions > 0);
    assert!(gpui::fast_g5_profile_enabled() && gpui::fast_draw_first_enabled());
    assert!(!native_input::enabled());
    let text = rustui::headless_text_system();
    let documents = std::env::var_os("RUSTUI_P4_MATRIX_DOCUMENTS").map(std::path::PathBuf::from);
    if let Some(path) = &documents {
        std::fs::create_dir_all(path).unwrap();
    }
    let clock = (Instant::now(), std::time::SystemTime::now());
    let epoch = clock.1.duration_since(std::time::UNIX_EPOCH).unwrap();
    if newline_only {
        println!(
            "HEADLESS_NEWLINE_CLOCK {} {}",
            std::process::id(),
            epoch.as_nanos()
        );
    }
    for edit in if newline_only {
        newline_cases()
    } else {
        cases()
    } {
        let mut expected = edit.before.clone();
        expected.replace_range(edit.offset..edit.offset + edit.removed, edit.inserted);
        let cursor = edit.offset + edit.removed;
        let prefix = &edit.before[..cursor];
        let row = u32::try_from(prefix.matches('\n').count()).unwrap();
        let column = u32::try_from(prefix.rsplit('\n').next().unwrap().len()).unwrap();
        if let Some(path) = &documents {
            std::fs::write(path.join(format!("{}.before", edit.name)), &edit.before).unwrap();
            std::fs::write(path.join(format!("{}.after", edit.name)), &expected).unwrap();
        }
        println!(
            "HEADLESS_EDIT {} {} {} {}",
            edit.name,
            edit.offset,
            edit.removed,
            edit.inserted.len()
        );
        for index in 0..repetitions {
            let mut cx = context(&text);
            let mut fixture = ScriptedFixture::prepare_typing_document(
                &mut cx,
                edit.before.clone(),
                rustui::gpui_component::input::Position::new(row, column),
            );
            cx.executor().advance_clock(KEY_INTERVAL);
            #[cfg(feature = "p2-counters")]
            let before = newline_only.then(|| {
                let rows = row_counts(&mut fixture, row as usize, 1);
                (Work::snapshot(&mut fixture), rows)
            });
            let sample = measure_key(&mut fixture, index, edit.key);
            if newline_only {
                let (start, end) = sample.immediate_bounds;
                println!(
                    "HEADLESS_NEWLINE_INTERVAL {} {} {} {}",
                    edit.name,
                    index + 1,
                    (start - clock.0).as_nanos(),
                    (end - clock.0).as_nanos(),
                );
            }
            #[cfg(feature = "p2-counters")]
            if let Some((before, rows)) = before {
                let work = Work::snapshot(&mut fixture).since(before);
                let after = row_counts(&mut fixture, row as usize, 2);
                println!(
                    "HEADLESS_NEWLINE_WORK {} {} {:?} {rows:?} {after:?}",
                    edit.name,
                    index + 1,
                    work.0
                );
            }
            assert_eq!(cx.dispatcher.scheduler().pending_task_counts(), (0, 0));
            final_scene(&mut fixture, &expected);
            close(cx, fixture);
            let (requests, bytes) = sample.allocations.map_or_else(
                || ("-".into(), "-".into()),
                |(requests, bytes)| (requests.to_string(), bytes.to_string()),
            );
            println!(
                "HEADLESS_EDIT_SAMPLE {} {} {} {:.9} {} {:.9} {requests} {bytes}",
                edit.name,
                index + 1,
                sample.immediate.wall_ns,
                sample.immediate.cpu_s,
                sample.total.wall_ns,
                sample.total.cpu_s,
            );
        }
    }
}
