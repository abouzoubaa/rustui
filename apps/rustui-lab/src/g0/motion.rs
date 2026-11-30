//! A colour identifies each scrolling row in both the GPUI scene and screen image.
#[cfg(any(test, feature = "p2-motion-diagnostics"))]
use super::*;

pub(super) fn row_color(index: usize) -> u32 {
    let level = |shift: u32| 16u32 + 32u32 * ((index as u32 >> shift) & 7);
    (level(0) << 16) | (level(3) << 8) | level(6)
}

#[cfg(feature = "p2-motion-diagnostics")]
pub(super) fn run(
    scene: Scene,
    owner: Owner,
    native: Entity<NativeSurface>,
    complete: Rc<Cell<bool>>,
    app: &mut App,
) {
    assert!(matches!(
        scene,
        Scene::Drag | Scene::Scroll | Scene::Idle | Scene::Typing | Scene::Log
    ));
    app.spawn(async move |cx| {
        cx.background_executor().timer(Duration::from_secs(2)).await;
        let h = cx.update(|a| a.windows()[0]);
        if scene == Scene::Idle {
            assert!(
                h.update(cx, |_, w, app| idle_fixture::focus_idle_field(w, app))
                    .unwrap()
            );
        }
        if scene == Scene::Typing {
            h.update(cx, |_, window, app| window.focus_next(app))
                .unwrap();
        }
        let (size, scale) = h
            .update(cx, |_, w, _| (w.viewport_size(), w.scale_factor()))
            .unwrap();
        assert_eq!(
            (f32::from(size.width), f32::from(size.height), scale),
            (WIDTH, HEIGHT, 2.)
        );
        eprintln!(
            "P2_CONFIG profile={} coalesce={} viewport={}x{}@{}",
            gpui::fast_g5_profile_enabled(),
            gpui::fast_coalesce_enabled(),
            WIDTH,
            HEIGHT,
            scale
        );
        assert!(
            native_input::post(11, 0, 0., 0.),
            "motion helper failed to start"
        );
        // The G0 posted policy samples once per GPUI wake and sleeps for one
        // full interval after posting. The absolute-clock arm runs independently.
        let period = Duration::from_nanos(1_000_000_000 / 120);
        let regular = std::env::var("RUSTUI_P2_DRIVER").as_deref() == Ok("regular");
        let mut appends = 0;
        while native_input::post(12, 0, 0., 0.) {
            if scene == Scene::Log {
                let due = native_input::post_value(13, 0, 0., 0.) as usize;
                while appends < due {
                    appends += 1;
                    assert!(
                        h.update(cx, |_, w, a| step(Scene::Log, appends, &native, w, a))
                            .unwrap()
                    );
                }
                let delay = native_input::post_value(14, 0, 0., 0.).max(1) as u64;
                cx.background_executor()
                    .timer(Duration::from_millis(delay))
                    .await;
                continue;
            }
            cx.background_executor()
                .timer(if regular {
                    Duration::from_millis(250)
                } else {
                    period
                })
                .await;
        }
        if scene == Scene::Typing {
            let count = std::env::var("RUSTUI_P2_SECONDS")
                .unwrap()
                .parse::<usize>()
                .unwrap()
                * 10;
            let expected = real_typing::expected_prefix(&real_typing::keys()[..count]);
            let correct = owner.read_with(cx, |host, _| host.component().source == expected);
            println!("P4_TYPING_FINAL {count} {correct}");
            assert!(correct, "realistic typing did not reach the expected text");
        }
        if scene == Scene::Log {
            println!("P4_LOG_APPENDS {appends}");
        }
        complete.set(true);
        cx.update(|a| a.quit());
    })
    .detach();
}

#[cfg(test)]
mod tests {
    use super::*;

    fn with_window(
        scene: Scene,
        cx: &mut gpui::TestAppContext,
        check: impl FnOnce(&mut Window, &mut App),
    ) {
        cx.update(|app| {
            rustui::gpui_component::init(app);
            let theme = parse_theme(include_str!("../../../../themes/macos27.json")).unwrap();
            activate_theme(&theme, Some(AppearanceMode::Dark), app).unwrap();
        });
        let (owner, native) = cx.update(|app| mount(scene, false, None, app));
        cx.update(|app| native.update(app, |s, _| s.motion_rows = true));
        let h = cx.open_window(gpui::size(gpui::px(WIDTH), gpui::px(HEIGHT)), |w, cx| {
            rustui::gpui_component::Root::new(owner, w, cx)
        });
        let mut ctx = gpui::VisualTestContext::from_window(h.into(), cx);
        ctx.update(|w, a| {
            w.draw(a).clear(a);
            check(w, a);
        });
    }
    #[gpui::test]
    fn drag_over_stationary_rectangle_keeps_latest_position_in_all_300_scenes(
        cx: &mut gpui::TestAppContext,
    ) {
        with_window(Scene::Drag, cx, |w, a| {
            let start = drag_position(0);
            w.dispatch_event(
                gpui::PlatformInput::MouseDown(gpui::MouseDownEvent {
                    position: start,
                    button: gpui::MouseButton::Left,
                    click_count: 1,
                    ..Default::default()
                }),
                a,
            );
            let mut last = f32::NEG_INFINITY;
            let mut overlapped = 0;
            for frame in 1..=300 {
                let dx = 2. * frame as f32;
                let dy = frame as f32;
                let p = start + gpui::point(gpui::px(dx), gpui::px(dy));
                w.dispatch_event(
                    gpui::PlatformInput::MouseMove(gpui::MouseMoveEvent {
                        position: p,
                        pressed_button: Some(gpui::MouseButton::Left),
                        ..Default::default()
                    }),
                    a,
                );
                w.draw(a).clear(a);
                let scene = w.painted_scene();
                let card = |rgb| {
                    scene
                        .quads
                        .iter()
                        .find(|q| q.background.as_solid() == Some(gpui::rgb(rgb).into()))
                };
                let moving = card(0x4284d6).unwrap_or_else(|| {
                    panic!("frame {frame}: moving rectangle missing, input {p:?}")
                });
                let fixed = card(0x789498)
                    .unwrap_or_else(|| panic!("frame {frame}: stationary rectangle missing"));
                let scale = w.scale_factor();
                let (x, y) = (
                    moving.bounds.origin.x.0 / scale,
                    moving.bounds.origin.y.0 / scale,
                );
                assert!(
                    x == PAD + 80. + dx && y == PAD + 80. + dy && x >= last,
                    "frame {frame}: painted ({x},{y}), input {p:?}, previous x {last}"
                );
                if moving.bounds.intersects(&fixed.bounds) {
                    overlapped += 1;
                    assert!(
                        moving.order > fixed.order,
                        "frame {frame}: moving card occluded at ({x},{y})"
                    );
                }
                last = x;
            }
            assert!(overlapped > 0);
        });
    }
    #[gpui::test]
    fn scroll_row_positions_follow_all_300_wheel_inputs(cx: &mut gpui::TestAppContext) {
        with_window(Scene::Scroll, cx, |w, a| {
            let mut previous = 0.;
            for frame in 1..=300 {
                w.dispatch_event(
                    gpui::PlatformInput::Scroll(gpui::ScrollEvent {
                        position: gpui::point(gpui::px(300.), gpui::px(200.)),
                        delta: gpui::ScrollDelta::Pixels(gpui::point(gpui::px(0.), gpui::px(-2.))),
                        touch_phase: gpui::TouchPhase::Moved,
                        ..Default::default()
                    }),
                    a,
                );
                w.draw(a).clear(a);
                let scale = w.scale_factor();
                let mut visible = 0;
                for q in &w.painted_scene().quads {
                    let y = q.bounds.origin.y.0 / scale;
                    if !(PAD..HEIGHT - PAD - 24.).contains(&y) {
                        continue;
                    }
                    let Some(color) = q.background.as_solid() else {
                        continue;
                    };
                    let Some(row) = (0..64).find(|&r| color == gpui::rgb(row_color(r)).into())
                    else {
                        continue;
                    };
                    let offset = PAD + 24. * row as f32 - y;
                    assert!(
                        offset == 2. * frame as f32 && offset >= previous,
                        "frame {frame}: row {row} top {y}, offset {offset}, input {}, previous {previous}",
                        2 * frame
                    );
                    visible += 1;
                }
                assert!(
                    visible > 0,
                    "frame {frame}: no visible row at input offset {}",
                    2 * frame
                );
                previous = 2. * frame as f32;
            }
        });
    }
}
