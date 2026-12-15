# Mishnat Eretz Yisrael: the tractate introductions

Hebrew and English, paragraph by paragraph: the introductions of Shmuel Safrai and Ze'ev Safrai (with Chana
Safrai), *Mishnat Eretz Yisrael*, a commentary on the Mishnah. Read it at
<https://openseforim.org/mishnat-eretz-yisrael/>.

<!-- top block: made by openseforim-kit/scripts/readme_top_block.py; edit work.json, not these lines -->
**[Read it at openseforim.org/mishnat-eretz-yisrael](https://openseforim.org/mishnat-eretz-yisrael/)**

- **Status:** Complete · 24 tractate introductions and the general Preface
- **Cite:** Shmuel Safrai and Ze'ev Safrai, *Mishnat Eretz Yisrael*: the tractate introductions, Hebrew text with English translation, ed. Ezra Brand. Open Seforim, <https://openseforim.org/mishnat-eretz-yisrael/>.
- **Found a mistake?** [Open an issue](https://github.com/openseforim/mishnat-eretz-yisrael/issues) on this repository.
<!-- end of top block -->

- **Hebrew.** The Sefaria text, only the versions that Sefaria publishes under CC BY (Seder Zeraim, most of Moed and
  Nashim, Niddah, Tamid-Middot, the general Preface of 2023). The versionTitle and licence of each unit are in
  `data/json/*.json`. The volumes without an open licence are not used.
- **English.** Gemini 4 Argon (Google), from a brief written by Claude (Anthropic), directed by Ezra Brand. The
  prompt is `pipeline/intros_prompt.txt`; the runner is `pipeline/intros.py`; every call, its tokens and its cost are
  in `data/RUN_LOG.md` and `data/ledger.jsonl` (343 calls, $26.95, 04-Dec-2026).
- **Notes.** ⚠ marks a doubtful rendering or a reference in the Hebrew that looks wrong. The Hebrew is never corrected
  silently.
- **Forewords.** The authors' forewords to the volumes are left out: they are mostly thanks and the history of the
  project. (Section 1 of the general Preface is part of that essay and is given.)
- **State.** Complete: all 24 tractate introductions of the CC BY volumes and the 13 sections of the general
  Preface (2023). The commentary on the mishnayot themselves is not translated.

## Build

```
py -3.13 -I scripts\build_site.py
```

It reads `data/json/` and writes `docs/` (one page per tractate, `index.html`, `work.json`), then runs the shared
`..\openseforim-site\tools\postbuild.py`, so the `openseforim-site` clone must be a sibling folder. The translation
run itself was made in a separate working folder (`..\mishnat-eretz-yisrael-mt`); copy its `intros\source`,
`intros\json`, `RUN_LOG.md` and `ledger.jsonl` into `data/` after a new run.

## Licence

The English translation and the code: CC BY-SA 4.0 (`LICENSE`). The Hebrew text: CC BY, by Shmuel Safrai, Ze'ev
Safrai and Chana Safrai, via Sefaria.

## For developers

The pages are built by GitHub Actions on every push and once a day (`.github/workflows/build.yml`, with the shared
build kit [openseforim/kit](https://github.com/openseforim/kit)); `docs/*.html` and `docs/work.json` are not
committed. To preview locally: `py -3.13 scripts/build_site.py` (needs the kit:
`py -3.13 -m pip install -e ../openseforim-kit`).
