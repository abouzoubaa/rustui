//! Run the original control assertions through RustUI’s shipped Fast and Kit dependencies.

mod aria_disabled_tree {
    include!("../../../scripts/kit08_family_proofs/tests/aria_disabled_tree.rs");
}

mod modal_scope {
    include!("../../../scripts/kit08_family_proofs/tests/modal_scope.rs");
}

mod sheet_accessibility {
    use gpui::{AppContext as _, Context, IntoElement, Render, TestAppContext, Window, div};
    use gpui_component::{Root, WindowExt as _};

    struct Host;
    impl Render for Host {
        fn render(&mut self, _: &mut Window, _: &mut Context<Self>) -> impl IntoElement {
            div()
        }
    }

    #[gpui::test]
    fn named_sheet_close_button(cx: &mut TestAppContext) {
        cx.update(gpui_component::init);
        let (_, window) = cx.add_window_view(|window, cx| {
            let host = cx.new(|_| Host);
            Root::new(host, window, cx)
        });
        window.update(|window, cx| {
            window.open_sheet(cx, |sheet, _, _| {
                sheet
                    .title("Details")
                    .close_accessibility_label("Dismiss details")
            });
        });
        window.update(|window, cx| window.draw(cx).clear(cx));
        let tree = window.update(|window, _| window.debug_a11y_tree_json().unwrap());
        let tree: serde_json::Value = serde_json::from_str(&tree).unwrap();
        assert!(
            tree["nodes"]
                .as_object()
                .unwrap()
                .values()
                .any(|node| node["aria"]["role"] == "Button"
                    && node["aria"]["label"] == "Dismiss details"),
            "expected the named close button: {tree}"
        );
    }
}

mod tracked_dialog {
    include!("../../../scripts/kit08_family_proofs/tests/tracked_dialog.rs");
}

mod slider_accessibility {
    include!("../../../scripts/kit08_family_proofs/tests/slider_accessibility.rs");
}

mod resize_panel {
    include!("../../../scripts/kit08_family_proofs/tests/resize_panel.rs");
}

mod calendar_date_picker {
    include!("../../../scripts/kit08_family_proofs/tests/calendar_date_picker.rs");
}

mod input_placeholder {
    include!("../../../scripts/kit08_family_proofs/tests/input_placeholder.rs");
}
