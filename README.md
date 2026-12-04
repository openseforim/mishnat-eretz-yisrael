# Mishnat Eretz Yisrael: the tractate introductions

Hebrew and English, paragraph by paragraph: the introductions of Shmuel Safrai and Ze'ev Safrai (with Chana
Safrai), *Mishnat Eretz Yisrael*, a commentary on the Mishnah. Read it at
<https://openseforim.org/mishnat-eretz-yisrael/>.

- **Hebrew.** The Sefaria text, only the versions that Sefaria publishes under CC BY (Seder Zeraim, most of Moed and
  Nashim, Niddah, Tamid-Middot, the general Preface of 2023). The versionTitle and licence of each unit are in
  `data/json/*.json`. The volumes without an open licence are not used.
- **English.** Gemini 4 Argon (Google), from a brief written by Claude (Anthropic), directed by Ezra Brand. The
  prompt is `pipeline/intros_prompt.txt`; the runner is `pipeline/intros.py`; every call, its tokens and its cost are
  in `data/RUN_LOG.md` and `data/ledger.jsonl` (186 calls, $14.40, 04-Dec-2026).
- **Notes.** ⚠ marks a doubtful rendering or a reference in the Hebrew that looks wrong. The Hebrew is never corrected
  silently.
- **Forewords.** Only the forewords of Demai, Ma'aserot, Ketubot and Niddah are given; the others hold only thanks
  and the history of the project.
- **State.** 20 tractates: the introductions to Zeraim and Moed, Ketubot paragraphs 1–84 of 349, the Niddah foreword.
  Not yet translated: the rest of Ketubot, Nedarim, Nazir, Gittin, Niddah, Tamid-Middot, the general Preface.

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
