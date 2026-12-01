use super::*;
use gpui::{
    MouseButton, MouseDownEvent, MouseMoveEvent, PlatformInput, ScrollDelta, ScrollEvent,
    TouchPhase,
};

pub(super) const PERIOD: Duration = Duration::from_nanos(8_333_334);
const WARMUP_FRAMES: usize = 3;

fn point(x: f32, y: f32) -> gpui::Point<gpui::Pixels> {
    gpui::point(gpui::px(x), gpui::px(y))
}

pub(super) fn drain(cx: &gpui::VisualTestContext) {
    let executor = cx.executor();
    drain_observing(&executor, || {});
}

fn drain_observing(executor: &gpui::BackgroundExecutor, mut observe: impl FnMut()) {
    for _ in 0..10_000 {
        if !executor.tick() {
            return;
        }
        observe();
    }
    panic!("work budget test never became quiescent");
}

fn tick(cx: &mut gpui::VisualTestContext, handle: gpui::AnyWindowHandle) {
    cx.p3_budget_tick(handle);
    drain(cx);
}

pub(super) struct ScriptedFixture {
    pub(super) owner: Owner,
    pub(super) handle: gpui::AnyWindowHandle,
    pub(super) window: gpui::VisualTestContext,
    pub(super) native: Entity<NativeSurface>,
    #[cfg(feature = "headless-bench")]
    pub(super) editor: Option<Entity<rustui::gpui_component::input::EditorState>>,
}

impl ScriptedFixture {
    pub(super) fn prepare(scene: Scene, cx: &mut gpui::TestAppContext) -> Self {
        Self::prepare_observing(scene, cx, || {})
    }

    pub(super) fn prepare_observing(
        scene: Scene,
        cx: &mut gpui::TestAppContext,
        setup_finished: impl FnOnce(),
    ) -> Self {
        Self::prepare_document(scene, cx, setup_finished, None, (0, 0))
    }

    #[cfg(feature = "headless-bench")]
    pub(super) fn prepare_typing_document(
        cx: &mut gpui::TestAppContext,
        document: String,
        position: rustui::gpui_component::input::Position,
    ) -> Self {
        Self::prepare_document(
            Scene::Typing,
            cx,
            || {},
            Some(document),
            (position.line, position.character),
        )
    }

    fn prepare_document(
        scene: Scene,
        cx: &mut gpui::TestAppContext,
        setup_finished: impl FnOnce(),
        document: Option<String>,
        cursor: (u32, u32),
    ) -> Self {
        let edit_matrix = document.is_some();
        let editor_state = Rc::new(RefCell::new(None));
        let editor_slot = editor_state.clone();
        let (owner, native) = cx.update(|app| {
            rustui::gpui_component::init(app);
            let theme = parse_theme(include_str!("../../../../themes/macos27.json")).unwrap();
            activate_theme(&theme, Some(AppearanceMode::Dark), app).unwrap();
            if scene == Scene::Idle {
                idle_fixture::watch_idle_field(app);
            }
            if scene == Scene::Typing {
                app.observe_new::<rustui::gpui_component::input::EditorState>(move |_, _, cx| {
                    editor_slot.replace(Some(cx.entity()));
                })
                .detach();
            }
            assert!(gpui::fast_g5_profile_enabled());
            let (owner, native) = mount(scene, false, document, app);
            native.update(app, |s, _| {
                if scene == Scene::Scroll {
                    s.motion_rows = true;
                    if s.lines.len() != PROFILE_SCROLL_LINES {
                        s.lines = NativeSurface::initial_lines(PROFILE_SCROLL_LINES);
                    }
                }
            });
            (owner, native)
        });
        let root = owner.clone();
        let h = cx.open_window(gpui::size(gpui::px(WIDTH), gpui::px(HEIGHT)), |w, cx| {
            rustui::gpui_component::Root::new(root, w, cx)
        });
        let handle = h.into();
        cx.simulate_window_scale_factor_change(handle, 2.);
        let mut window = gpui::VisualTestContext::from_window(handle, cx);
        window.p3_budget_start(handle, PERIOD);
        setup_finished();
        window.update(|w, a| {
            w.draw(a).clear(a);
            match scene {
                Scene::Typing => editor_state
                    .borrow()
                    .as_ref()
                    .expect("CodeEditor created input state")
                    .update(a, |state, cx| {
                        // Delimiter diagnostics measure the key itself without an inserted partner.
                        if edit_matrix {
                            state.set_auto_close(false, w, cx);
                        }
                        state.set_cursor_position(
                            rustui::gpui_component::input::Position::new(cursor.0, cursor.1),
                            w,
                            cx,
                        );
                    }),
                Scene::Idle => assert!(idle_fixture::focus_idle_field(w, a)),
                Scene::Drag => {
                    w.dispatch_event(
                        PlatformInput::MouseDown(MouseDownEvent {
                            position: drag_position(0),
                            button: MouseButton::Left,
                            click_count: 1,
                            ..Default::default()
                        }),
                        a,
                    );
                }
                Scene::Hover => {
                    w.dispatch_event(
                        PlatformInput::MouseMove(MouseMoveEvent {
                            position: point(400., PAD + 15.),
                            ..Default::default()
                        }),
                        a,
                    );
                }
                _ => {}
            }
        });
        drain(&window);
        for _ in 0..WARMUP_FRAMES {
            tick(&mut window, handle);
        }
        Self {
            owner,
            handle,
            window,
            native,
            #[cfg(feature = "headless-bench")]
            editor: editor_state.borrow().clone(),
        }
    }

    pub(super) fn dispatch(&mut self, scene: Scene, index: usize, key: Option<u32>) {
        self.window.update(|w, a| match scene {
            Scene::Typing => assert!(
                real_typing::send(key.expect("typing input"), index, w, a),
                "key {index}"
            ),
            Scene::Idle => {}
            Scene::Scroll => {
                w.dispatch_event(
                    PlatformInput::Scroll(ScrollEvent {
                        position: point(300., 200.),
                        delta: ScrollDelta::Pixels(point(0., -2.)),
                        touch_phase: TouchPhase::Moved,
                        ..Default::default()
                    }),
                    a,
                );
            }
            Scene::Drag => {
                w.dispatch_event(
                    PlatformInput::MouseMove(MouseMoveEvent {
                        position: drag_position(0)
                            + point(2. * (index + 1) as f32, (index + 1) as f32),
                        pressed_button: Some(MouseButton::Left),
                        ..Default::default()
                    }),
                    a,
                );
            }
            _ => {
                assert!(step(scene, index + 1, &self.native, w, a));
            }
        });
    }

    pub(super) fn finish_frame(&mut self, scene: Scene) {
        drain(&self.window);
        tick(&mut self.window, self.handle);
        if scene == Scene::Typing {
            tick(&mut self.window, self.handle);
        }
    }

    #[cfg(feature = "headless-bench")]
    pub(super) fn finish_typing_observing(
        &mut self,
        mut observe: impl FnMut(&mut gpui::VisualTestContext),
    ) {
        let executor = self.window.executor();
        drain_observing(&executor, || observe(&mut self.window));
        for _ in 0..2 {
            self.window.p3_budget_tick(self.handle);
            observe(&mut self.window);
            drain_observing(&executor, || observe(&mut self.window));
        }
    }
}

pub(super) fn scroll_position(w: &Window) -> f32 {
    w.painted_scene()
        .quads
        .iter()
        .find_map(|q| {
            let y = q.bounds.origin.y.0 / w.scale_factor();
            if !(PAD..HEIGHT - PAD - 24.).contains(&y) {
                return None;
            }
            let rgb = q.background.as_solid()?;
            let row = (0..64).find(|&row| rgb == gpui::rgb(motion::row_color(row)).into())?;
            Some(PAD + 24. * row as f32 - y)
        })
        .expect("scroll row in built scene")
}
