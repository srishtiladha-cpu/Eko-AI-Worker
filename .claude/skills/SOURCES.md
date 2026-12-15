# Third-party design skills

Copied as plain files and reviewed before adding. Nothing from these repos was run during the review.

| Folder | Source | Commit | Licence |
|---|---|---|---|
| `impeccable/` | https://github.com/pbakaus/impeccable (`.claude/skills/impeccable`) | `92667eff2ac9487cad87d9b677013477e56e00fd` | Apache 2.0 |
| `design-taste-frontend/` | https://github.com/leonxlnx/taste-skill (`skills/taste-skill`) | `952435f63acece7d2fcb4b4d3c1786c1c43603e0` | MIT |

Things to know:

- **impeccable** asks the agent to run `scripts/impeccable`. On first run that launcher downloads a
  prebuilt engine binary from the repo's GitHub Releases and checks it against the SHA-256 values in
  `scripts/engine-checksums.txt`. Its optional usage telemetry and account uploads are off until you
  agree; set `DO_NOT_TRACK=1` or `IMPECCABLE_NO_TELEMETRY=1` to keep them off for good. The upstream
  repo's `.claude/settings.json` hooks (which run the engine after every edit) were **not** copied.
  If the engine can't run, the skill falls back to its reference docs.
- **design-taste-frontend** declares a `Stop` hook in its `SKILL.md` frontmatter that runs
  `node scripts/gate.mjs` while the skill is active. It only checks a page once a build has been
  started (`.taste-skill/build.json`), and it opens a headless Chrome locally. It needs Node 22+ and
  Chrome. `scripts/photos.mjs` searches Wikimedia Commons for licensed stock photos when asked.
