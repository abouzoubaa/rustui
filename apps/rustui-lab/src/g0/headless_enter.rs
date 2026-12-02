//! Warm successive Enter samples and behavioural checks for the two lookup orders.
use super::*;
use rustui::gpui_component::input::Position;
#[cfg(feature = "p2-counters")]
use rustui::gpui_component::input::{start_syntax_context_probe, take_syntax_context_probe};

fn position(text: &str, offset: usize) -> Position {
    let prefix = &text[..offset];
    Position::new(
        prefix.matches('\n').count().try_into().unwrap(),
        prefix
            .rsplit('\n')
            .next()
            .unwrap()
            .len()
            .try_into()
            .unwrap(),
    )
}

fn positions(text: &str) -> [(&'static str, usize); 3] {
    [
        ("start", text.find('\n').unwrap() + 1),
        ("middle", text.find("fn block_250() {").unwrap()),
        ("end", text.len()),
    ]
}

pub(in super::super) fn benchmark(iterations: usize) {
    assert!(iterations > 0 && iterations.is_multiple_of(KEYS_PER_BATCH));
    assert!(gpui::fast_g5_profile_enabled() && gpui::fast_draw_first_enabled());
    assert!(!native_input::enabled());
    let text = rustui::headless_text_system();
    let source = editor_source();

    for (label, offset) in positions(&source) {
        let mut expected = source.clone();
        expected.insert_str(offset, &"\n".repeat(KEYS_PER_BATCH));
        let mut samples = Vec::with_capacity(iterations);
        #[cfg(feature = "p2-counters")]
        let mut diagnostics = Vec::with_capacity(iterations);
        for batch in 1..=iterations / KEYS_PER_BATCH {
            let mut cx = context(&text);
            let mut fixture = ScriptedFixture::prepare_typing_document(
                &mut cx,
                source.clone(),
                position(&source, offset),
            );
            let scheduler = cx.dispatcher.scheduler();
            for index in 0..KEYS_PER_BATCH {
                cx.executor().advance_clock(KEY_INTERVAL);
                #[cfg(feature = "p2-counters")]
                let before = Work::snapshot(&mut fixture);
                #[cfg(feature = "p2-counters")]
                start_syntax_context_probe();
                let sample = measure_key(&mut fixture, index, 10);
                #[cfg(feature = "p2-counters")]
                {
                    let probe = take_syntax_context_probe();
                    let counts = Work::snapshot(&mut fixture).since(before);
                    diagnostics.push((batch, index + 1, counts.0, probe));
                }
                assert_eq!(
                    scheduler.pending_task_counts(),
                    (0, 0),
                    "{label} key {index}"
                );
                samples.push((batch, index + 1, sample));
            }
            final_scene(&mut fixture, &expected);
            close(cx, fixture);
        }
        for (batch, key, sample) in samples {
            println!(
                "HEADLESS_ENTER_SAMPLE {label} {batch} {key} {} {:.9} {} {:.9}",
                sample.immediate.wall_ns,
                sample.immediate.cpu_s,
                sample.total.wall_ns,
                sample.total.cpu_s,
            );
        }
        #[cfg(feature = "p2-counters")]
        for (batch, key, counts, probe) in diagnostics {
            println!("HEADLESS_ENTER_WORK {label} {batch} {key} {counts:?} {probe:?}");
        }
    }
}

#[cfg(feature = "p2-counters")]
pub(in super::super) fn oracle() {
    assert!(!native_input::enabled());
    let text = rustui::headless_text_system();
    let examples = [
        ("after-brace", "fn main() {|"),
        ("between-braces", "fn main() {|}"),
        ("inside-parens", "fn main() { f(|); }"),
        ("match-arm", "fn f() { match value { 1 => {|}, _ => {}, } }"),
        ("closure", "fn f() { let _f = |x| {|}; }"),
        ("before-close", "fn f() {\n    |}"),
        ("line-comment", "// {|}"),
        ("block-comment", "/* {|} */"),
        ("string", "let _s = \"{|}\";"),
        ("after-comment-open", "/*| text */"),
        ("after-comment-close", "/* text */|"),
        ("after-string-open", "let _s = \"|text\";"),
        ("after-string-close", "let _s = \"text\"|;"),
        ("pending-comment-edit", "/|{} */"),
        ("pending-string-edit", "let _s = |{}\";"),
    ];
    for (label, fixture) in examples {
        // In the closure fixture the marker is the last pipe, within the braces.
        let offset = fixture.rfind('|').unwrap();
        let mut before = fixture.to_string();
        before.remove(offset);
        let pending = match label {
            "pending-comment-edit" => Some('*'),
            "pending-string-edit" => Some('"'),
            _ => None,
        };
        oracle_case(&text, label, &before, offset, pending);
    }

    let source = editor_source();
    for (label, offset) in positions(&source) {
        oracle_case(&text, label, &source, offset, None);
    }
    let large_comment = format!("/* {{}} */\n{}", source.repeat(6));
    oracle_case(&text, "timeout-in-comment", &large_comment, 4, None);
}

#[cfg(feature = "p2-counters")]
fn oracle_case(
    text: &Arc<dyn gpui::PlatformTextSystem>,
    label: &str,
    before: &str,
    offset: usize,
    pending: Option<char>,
) {
    let mut cx = context(text);
    let mut fixture = ScriptedFixture::prepare_typing_document(
        &mut cx,
        before.to_owned(),
        position(before, offset),
    );
    if label == "before-close" {
        use rustui::gpui_component::input::{
            IndentationRules, language_config::LanguageConfig, set_language_config,
        };
        let editor = fixture.editor.as_ref().unwrap().clone();
        fixture.window.update(|_, cx| {
            let language = editor.read(cx).language_name();
            let rules = IndentationRules::new(r"\{\s*$".parse().unwrap(), r"^\}".parse().unwrap());
            set_language_config(
                language,
                LanguageConfig::default().indentation_rules(rules),
                cx,
            );
        });
    }
    let mut before_enter = before.to_owned();
    let mut cursor = offset;
    if let Some(ch) = pending {
        fixture.dispatch(Scene::Typing, 0, Some(ch.into()));
        before_enter.insert(cursor, ch);
        cursor += ch.len_utf8();
        assert_eq!(before_enter.as_bytes()[cursor], b'{');
        fixture.dispatch(Scene::Typing, 1, Some(0xf703)); // Right, between the braces.
        cursor += 1;
        // No executor tick may complete this edit's background work before Enter.
        assert_ne!(
            cx.dispatcher.scheduler().pending_task_counts(),
            (0, 0),
            "{label}"
        );
    } else {
        cx.executor().advance_clock(KEY_INTERVAL);
    }
    start_syntax_context_probe();
    fixture.dispatch(Scene::Typing, 2, Some(10));
    let probe = take_syntax_context_probe();
    fixture.finish_frame(Scene::Typing);
    let editor = fixture.editor.as_ref().unwrap();
    fixture.window.update(|_, cx| {
        let editor = editor.read(cx);
        let owner_text = &fixture.owner.read(cx).component().source;
        let inserted = owner_text
            .strip_prefix(&before_enter[..cursor])
            .and_then(|rest| rest.strip_suffix(&before_enter[cursor..]))
            .expect("Enter must leave the untouched prefix and suffix intact");
        assert!(inserted.contains('\n'));
        assert!(editor.text() == owner_text.as_str());
        assert!(editor.fast_current_text_was_painted());
        let Position { line, character } = editor.cursor_position();
        println!("HEADLESS_ENTER_ORACLE {label} {line} {character} {inserted:?}");
        println!("HEADLESS_ENTER_ORACLE_PROBE {label} {probe:?}");
        if pending.is_some() || label == "before-close" {
            assert!(
                probe[0] > 0,
                "{label} must exercise a required syntax lookup"
            );
        }
        if label == "timeout-in-comment" {
            assert!(
                probe[2] > 0,
                "fixture must exercise the real syntax parse budget"
            );
        }
    });
    close(cx, fixture);
}
