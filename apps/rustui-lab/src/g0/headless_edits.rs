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

pub(super) fn run(repetitions: usize) {
    assert!(repetitions > 0);
    assert!(gpui::fast_g5_profile_enabled() && gpui::fast_draw_first_enabled());
    assert!(!native_input::enabled());
    let text = rustui::headless_text_system();
    let documents = std::env::var_os("RUSTUI_P4_MATRIX_DOCUMENTS").map(std::path::PathBuf::from);
    if let Some(path) = &documents {
        std::fs::create_dir_all(path).unwrap();
    }
    for edit in cases() {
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
            let sample = measure_key(&mut fixture, index, edit.key);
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
