//! Process CPU snapshots bound the measured window, after warmup.
#[derive(Clone, Copy, Debug)]
pub(super) struct Snapshot {
    pub(super) user_s: f64,
    pub(super) sys_s: f64,
}
impl Snapshot {
    pub(super) fn take() -> std::io::Result<Self> {
        let mut usage = std::mem::MaybeUninit::<libc::rusage>::uninit();
        // SAFETY: getrusage initializes this correctly aligned rusage on success.
        if unsafe { libc::getrusage(libc::RUSAGE_SELF, usage.as_mut_ptr()) } != 0 {
            return Err(std::io::Error::last_os_error());
        }
        // SAFETY: the successful getrusage call initialized every field.
        let usage = unsafe { usage.assume_init() };
        let seconds = |v: libc::timeval| v.tv_sec as f64 + v.tv_usec as f64 / 1_000_000.;
        Ok(Self {
            user_s: seconds(usage.ru_utime),
            sys_s: seconds(usage.ru_stime),
        })
    }
    pub(super) fn elapsed(self, end: Self) -> (f64, f64) {
        (end.user_s - self.user_s, end.sys_s - self.sys_s)
    }
}
/// The helper sleeps on a pipe between the two measurement boundaries.
#[cfg(target_os = "macos")]
pub(super) struct Background {
    child: std::process::Child,
    start: std::time::Instant,
}

#[cfg(target_os = "macos")]
impl Background {
    pub(super) fn start() -> std::io::Result<Option<Self>> {
        use std::io::{BufRead as _, BufReader};
        use std::process::{Command, Stdio};

        if std::env::var_os("RUSTUI_G_R2_LOAD").as_deref() != Some("1".as_ref()) {
            return Ok(None);
        }
        let mut child = Command::new("/usr/bin/python3")
            .args([
                "-c",
                include_str!("../../../../scripts/perf/relative_cpu.py"),
            ])
            .arg(std::process::id().to_string())
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .spawn()?;
        let mut reply = String::new();
        BufReader::new(child.stdout.as_mut().unwrap()).read_line(&mut reply)?;
        if reply.trim() != "READY" {
            let status = child.wait()?;
            return Err(std::io::Error::other(format!(
                "CPU sampler startup: {status}"
            )));
        }
        Ok(Some(Self {
            child,
            start: std::time::Instant::now(),
        }))
    }

    pub(super) fn finish(mut self, process_cpu_s: f64) -> std::io::Result<()> {
        use std::io::Write as _;
        let elapsed = self.start.elapsed().as_secs_f64();
        writeln!(
            self.child.stdin.take().unwrap(),
            "{process_cpu_s} {elapsed}"
        )?;
        let result = self.child.wait_with_output()?;
        if !result.status.success() {
            return Err(std::io::Error::other(format!(
                "invalid CPU interval: {}",
                result.status
            )));
        }
        let sample = String::from_utf8(result.stdout).map_err(std::io::Error::other)?;
        eprintln!("RUSTUI_G_R2_LOAD {}", sample.trim());
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::Snapshot;
    #[test]
    fn process_cpu_counts_both_user_and_system_without_sleep_wall_time() {
        let a = Snapshot::take().unwrap();
        let mut value = 1u64;
        for i in 1..100_000 {
            value = std::hint::black_box(value.wrapping_mul(31).wrapping_add(i));
        }
        std::hint::black_box(value);
        let b = Snapshot::take().unwrap();
        let (user, sys) = a.elapsed(b);
        assert!(user >= 0. && sys >= 0. && user + sys > 0.);
        let (user, sys) = Snapshot {
            user_s: 1.25,
            sys_s: 0.5,
        }
        .elapsed(Snapshot {
            user_s: 1.5,
            sys_s: 0.75,
        });
        assert_eq!((user, sys), (0.25, 0.25));
    }
}
