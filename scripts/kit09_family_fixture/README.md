# Isolated Kit family proof fixture

The family verifier creates a Cargo workspace outside the repository from the
checked archive manifest, the applied family patches, and this proof manifest.
Its workspace members stay the same for every proof selection. Exact GPUI Kit
and GPUI Fast requirements here keep Cargo's resolver on the approved versions.
The optional pins are in a separate workspace member so the proof macro sees
only the dependencies used by the proof binaries.

The fixture uses its own lockfile. Refresh it intentionally with the pinned
compiler when the fixture manifest or its source requirements change.

```sh
python3 scripts/check_kit09_family_stack.py --write-fixture-lock
```

Review the generated lockfile before committing it. Normal verification copies
the committed lock into the fixture, checks all resolved package identities,
and runs the compile gate and selected proofs with `--locked`.
