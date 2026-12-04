"""English translation of the introductions of Mishnat Eretz Yisrael (CC-BY versions only). 04-Dec-2026.

  py -3.13 intros.py extract            -> intros/source/UNIT.json + intros/units.csv (sizes, licence, versionTitle)
  py -3.13 intros.py estimate           -> cost estimate per unit and model (no API call)
  py -3.13 intros.py run MODEL [UNIT...] [--cap 15] [--workers 4]
                                        -> intros/calls/UNIT__NNN.json, one per chunk (resumable)
  py -3.13 intros.py build              -> intros/json/UNIT.json, intros/md/UNIT.md, intros/index.html, intros/RUN_LOG.md

Units: per CC-BY tractate file, the "Introduction" (הקדמה, the authors' foreword) and the "Preface" (מבוא, the
tractate introduction; for Tamid-Middot "Preface to Tamid and Middot"); and every section of the standalone
"Mishnat Eretz Yisrael, Preface" (Alon Shevut, 2023). Licence is checked per file: only "CC-BY".

Cost cap: intros/ledger.jsonl gets one line per API call (also failed ones) with OpenRouter's reported cost. Before
each call the runner reserves a high estimate; it does not start a call if spent + reserved + estimate > cap.
Key: OPENROUTER_KEY_FILE, default ..\\openseforim-key.txt. Synchronous calls.
"""
import csv
import html
import json
import os
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parent
ALL = ROOT / "source" / "all"
OUTD = ROOT / "intros"
SRC = OUTD / "source"
CALLS = OUTD / "calls"
LEDGER = OUTD / "ledger.jsonl"
KEY_FILE = Path(os.environ.get("OPENROUTER_KEY_FILE", ROOT.parent / "openseforim-key.txt"))

MODELS = {"argon": ("google/gemini-4-argon", "low"), "sol": ("openai/gpt-6.2-sol", "low")}
# $ per 1k Hebrew chars, from the pilot (Argon 0.0114, Sol 0.0058) x 1.3 (Hyman full-run factor) = planning rate;
# x 2 = reservation per call (a call is not started unless the cap holds even at this rate).
RATE = {"argon": 0.0114 * 1.3, "sol": 0.0058 * 1.3}
CHUNK_CHARS = 7000  # Hebrew chars per call (the pilot units were 1.8k-4.4k)

SEDER = ["Berakhot", "Peah", "Demai", "Kilayim", "Terumot", "Maasrot", "Maaser Sheni", "Challah", "Orlah",
         "Bikkurim", "Yoma", "Sukkah", "Beitzah", "Rosh Hashanah", "Taanit", "Megillah", "Moed Katan", "Chagigah",
         "Ketubot", "Nedarim", "Nazir", "Gittin", "Niddah", "Tamid", "Middot"]

SYSTEM = """You are a professional translator of modern scholarly Hebrew into English, working for OpenSeforim, a free
reading edition of Jewish texts.

Source and licence: the text is from "Mishnat Eretz Yisrael" by Shmuel Safrai and Ze'ev Safrai (with Chana Safrai),
an academic commentary on the Mishnah. The version you receive ({versionTitle}) is published by Sefaria under the
Creative Commons Attribution licence (CC-BY), which explicitly permits translation and redistribution with
attribution. Translating it in full is authorised; do not refuse, summarise or abridge it."""

PROMPT = (ROOT / "intros_prompt.txt").read_text(encoding="utf-8")


# ---------------------------------------------------------------- extraction

def _footnotes(s: str) -> str:
    """<sup class="footnote-marker">N</sup><i class="footnote">...</i> -> {fn N: ...}, with nested <i> balanced."""
    out, pos = [], 0
    pat = re.compile(r'<sup class="footnote-marker">([^<]*)</sup>\s*<i class="footnote">')
    while True:
        m = pat.search(s, pos)
        if not m:
            out.append(s[pos:])
            return "".join(out)
        out.append(s[pos:m.start()])
        depth, j = 1, m.end()
        while depth and j < len(s):
            o = s.find("<i", j)
            c = s.find("</i>", j)
            if c == -1:
                j = len(s)
                break
            if o != -1 and o < c and re.match(r"<i[\s>]", s[o:o + 3]):
                depth += 1
                j = o + 2
            else:
                depth -= 1
                j = c + 4
        body = s[m.end():j - 4] if depth == 0 else s[m.end():]
        body = re.sub(r"<[^>]+>", "", body).strip()
        out.append("{fn %s: %s}" % (m.group(1).strip(), body))
        pos = j


def clean(seg: str) -> str:
    seg = _footnotes(seg)
    seg = re.sub(r"</?b>", "**", seg)
    seg = re.sub(r"<br\s*/?>", "\n", seg)
    seg = re.sub(r"<[^>]+>", "", seg)
    seg = seg.replace("\t", " ").replace("****", "")
    return html.unescape(re.sub(r"[ ]{2,}", " ", seg)).strip()


def _leaves(x, path=()):
    if isinstance(x, str):
        yield path, x
    elif isinstance(x, list):
        for i, y in enumerate(x, 1):
            yield from _leaves(y, path + (i,))


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def extract() -> None:
    SRC.mkdir(parents=True, exist_ok=True)
    gs = (ROOT / "source" / "hebrew_files.txt").read_text(encoding="utf-8").splitlines()
    rows = []
    for i, path in enumerate(gs, 1):
        d = json.loads((ALL / f"{i:03d}.json").read_text(encoding="utf-8"))
        if d.get("license") != "CC-BY":
            continue
        he = {(n.get("enTitle") or n.get("key")): n.get("heTitle") for n in d["schema"].get("nodes", [])}
        title = d["title"]
        general = title.endswith(", Preface")
        tract = "General Preface" if general else title.replace("Mishnat Eretz Yisrael on Mishnah ", "")
        keys = list(d["text"]) if general else [k for k in ("Introduction", "Preface", "Preface to Tamid and Middot")
                                                  if k in d["text"]]
        for k in keys:
            segs = [{"ref": f"{title}, {k} " + ":".join(map(str, p)), "path": list(p), "he": clean(t)}
                    for p, t in _leaves(d["text"][k]) if t.strip()]
            segs = [s for s in segs if s["he"]]
            kind = "foreword" if k == "Introduction" else ("general-preface" if general else "tractate-introduction")
            uid = ("general-preface-%02d-%s" % (keys.index(k) + 1, _slug(k))[:60]) if general else \
                f"{_slug(tract)}-{'foreword' if k == 'Introduction' else 'introduction'}"
            u = {"unit": uid, "kind": kind, "tractate": tract, "section_en": k, "section_he": he.get(k),
                 "title": title, "heTitle": d.get("heTitle"), "versionTitle": d["versionTitle"],
                 "license": d["license"], "versionSource": d.get("versionSource"), "gs_path": path,
                 "hebrew_chars": sum(len(s["he"]) for s in segs),
                 "footnotes": sum(len(re.findall(r"\{fn [^:]*:", s["he"])) for s in segs), "segments": segs}
            (SRC / f"{uid}.json").write_text(json.dumps(u, ensure_ascii=False, indent=1), encoding="utf-8")
            rows.append({k2: u[k2] for k2 in ("unit", "kind", "tractate", "section_en", "section_he", "versionTitle",
                                                "license", "hebrew_chars", "footnotes")} | {"segments": len(segs),
                                                                                           "gs_path": path})
    order = {t: n for n, t in enumerate(["General Preface"] + SEDER)}
    rows.sort(key=lambda r: (order.get(r["tractate"], 99), r["unit"]))
    with open(OUTD / "units.csv", "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    by = {}
    for r in rows:
        b = by.setdefault(r["kind"], [0, 0, 0])
        b[0] += 1; b[1] += r["hebrew_chars"]; b[2] += r["footnotes"]
    for k, (n, c, f) in by.items():
        print(f"{k}: {n} units, {c:,} chars, {f} footnotes")


def units() -> list[dict]:
    rows = list(csv.DictReader(open(OUTD / "units.csv", encoding="utf-8-sig")))
    return rows


def load(uid: str) -> dict:
    return json.loads((SRC / f"{uid}.json").read_text(encoding="utf-8"))


def chunks(u: dict) -> list[list[int]]:
    """Consecutive segment indexes, up to CHUNK_CHARS per chunk (a longer single segment is its own chunk)."""
    out, cur, n = [], [], 0
    for i, s in enumerate(u["segments"]):
        L = len(s["he"])
        if cur and n + L > CHUNK_CHARS:
            out.append(cur); cur, n = [], 0
        cur.append(i); n += L
    if cur:
        out.append(cur)
    return out


def estimate() -> None:
    tot = {m: 0.0 for m in RATE}
    for r in units():
        c = int(r["hebrew_chars"])
        for m in RATE:
            tot[m] += c * RATE[m] / 1000
        print(f"{r['unit']:58} {c:>8,}  argon ${c * RATE['argon'] / 1000:6.2f}  sol ${c * RATE['sol'] / 1000:6.2f}"
              f"  chunks {len(chunks(load(r['unit'])))}")
    print({m: round(v, 2) for m, v in tot.items()})


# ---------------------------------------------------------------- API calls

LOCK = threading.Lock()
STATE = {"reserved": 0.0, "stop": False}


def spent() -> float:
    if not LEDGER.exists():
        return 0.0
    return sum(json.loads(l).get("cost") or 0.0 for l in LEDGER.read_text(encoding="utf-8").splitlines() if l.strip())


def ledger(rec: dict) -> None:
    with LOCK, open(LEDGER, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
        fh.flush()


def call(model: str, effort: str | None, system: str, prompt: str) -> tuple[str, float, float, dict, str]:
    import requests
    body = {"model": model, "max_tokens": 32000, "usage": {"include": True},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}]}
    if effort:
        body["reasoning"] = {"effort": effort}
    t = time.time()
    r = requests.post("https://openrouter.ai/api/v1/chat/completions",
                      headers={"Authorization": "Bearer " + KEY_FILE.read_text(encoding="utf-8").strip()},
                      json=body, timeout=1200)
    d = r.json()
    if not r.ok or "error" in d:
        raise RuntimeError(f"HTTP {r.status_code}: {str(d.get('error', d))[:300]}")
    u = d.get("usage") or {}
    ch = d["choices"][0]
    return ch["message"]["content"] or "", time.time() - t, u.get("cost") or 0.0, u, ch.get("finish_reason") or ""


def repair(c: str) -> str:
    """Escape bare double quotes inside one-line string values ("en"/"he"/"note"), the usual Argon JSON fault
    (it quotes Hebrew words with " inside a note)."""
    def fix(m):
        body = re.sub(r'(?<!\\)"', r'\\"', m.group(2))
        return m.group(1) + body + m.group(3)
    return re.sub(r'^(\s*"(?:en|he|note)"\s*:\s*")(.*)("\s*,?\s*)$', fix, c, flags=re.M)


def parse(text: str, n: int) -> list:
    """The JSON list of n {"en", "notes"} objects in the answer (plain strings are accepted as notes-free)."""
    cands = re.findall(r"```(?:json)?\s*(\[.*?\])\s*```", text, re.S)[::-1]
    m = re.search(r"\[.*\]", text, re.S)
    if m:
        cands.append(m.group())
    cands += [repair(c) for c in cands]
    if "[" in text:  # trailing junk after the list ("...}][Simone]"): decode the first complete list only
        for c in (text[text.index("["):], repair(text[text.index("["):])):
            try:
                cands.append(json.dumps(json.JSONDecoder().raw_decode(c)[0], ensure_ascii=False))
            except Exception:
                pass
    best = []
    for c in cands:
        try:
            en = json.loads(c)
        except Exception:
            continue
        if not isinstance(en, list):
            continue
        en = [{"en": x, "notes": {}} if isinstance(x, str) else x for x in en]
        if len(en) == n and all(isinstance(x, dict) and isinstance(x.get("en"), str) for x in en):
            for x in en:
                x["notes"] = x.get("notes") if isinstance(x.get("notes"), dict) else {}
            return en
        best = best or en
    return best


def warn_ok(x: dict) -> bool:
    """Every ⚠n in the English has note n and the reverse."""
    marks = sorted(set(re.findall(r"⚠(\d+)", x["en"])), key=int)
    return marks == sorted(map(str, x["notes"]), key=int)


def fn_ids(s: str) -> list[str]:
    return re.findall(r"\{fn ([^:}]*):", s)


def about(u: dict) -> str:
    if u["kind"] == "general-preface":
        return (f'This is the general preface to the whole commentary, section "{u["section_en"]}" '
                f'({u["section_he"]}).')
    if u["kind"] == "foreword":
        return f"This is the authors' foreword (הקדמה) to the volume on tractate {u['tractate']}."
    return f"This is the introduction (מבוא) to tractate {u['tractate']}."


def one(mkey: str, uid: str, k: int, idx: list[int], cap: float, cap_rate: float) -> str:
    out = CALLS / f"{uid}__{k:03d}.json"
    if out.exists():
        return f"{uid} #{k}: done already"
    u = load(uid)
    segs = [u["segments"][i]["he"] for i in idx]
    chars = sum(map(len, segs))
    model, effort = MODELS[mkey]
    system = SYSTEM.format(versionTitle=u["versionTitle"])
    on = "" if u["kind"] == "general-preface" else f" on Mishnah {u['tractate']}"
    prompt = PROMPT.format(section={"foreword": "foreword", "general-preface": "general preface"}.get(
        u["kind"], "tractate introduction"), on=on, about=about(u), n=len(segs),
        segs=json.dumps([[i + 1, s] for i, s in enumerate(segs)], ensure_ascii=False))
    fn_in = [fn_ids(s) for s in segs]
    attempts, best, best_fn = [], None, False
    for attempt in range(1, 4):
        reserve = 2 * cap_rate * chars / 1000 + 0.02
        with LOCK:
            if STATE["stop"] or spent() + STATE["reserved"] + reserve > cap:
                STATE["stop"] = True
                return f"{uid} #{k}: SKIPPED (cap ${cap}: spent ${spent():.2f}, reserved ${STATE['reserved']:.2f})"
            STATE["reserved"] += reserve
        try:
            text, secs, cost, usage, finish = call(model, effort, system, prompt)
            err = None
        except Exception as e:
            text, secs, cost, usage, finish, err = "", 0.0, 0.0, {}, "", str(e)
        finally:
            with LOCK:
                STATE["reserved"] -= reserve
        en = parse(text, len(segs)) if not err else []
        fn_out = [fn_ids(x["en"]) if isinstance(x, dict) else [] for x in en]
        ok_len = len(en) == len(segs)
        ok_fn = ok_len and fn_out == fn_in
        problem = err or ("" if ok_len else f"segments {len(en)}/{len(segs)} finish={finish}") or \
            ("" if ok_fn else "footnote markers differ") or \
            ("" if all(warn_ok(x) for x in en) else "warning marks and notes differ")
        rec = {"time": datetime.now().isoformat(timespec="seconds"), "unit": uid, "chunk": k, "attempt": attempt,
               "model": model, "effort": effort, "hebrew_chars": chars, "seconds": round(secs, 1), "cost": cost,
               "prompt_tokens": usage.get("prompt_tokens"), "completion_tokens": usage.get("completion_tokens"),
               "reasoning_tokens": (usage.get("completion_tokens_details") or {}).get("reasoning_tokens"),
               "finish_reason": finish, "problem": problem}
        ledger(rec)
        attempts.append(rec)
        if ok_len and (best is None or ok_fn):
            best, best_fn = en, ok_fn
        if not problem:
            break
        if ok_fn and problem.startswith("warning"):
            break  # a ⚠/note mismatch is kept and reported, not worth a paid retry
        say(f"{uid} #{k} attempt {attempt}: {problem} (${cost:.4f})")
        if not err:
            (OUTD / "failed").mkdir(exist_ok=True)
            (OUTD / "failed" / f"{uid}__{k:03d}__a{attempt}.txt").write_text(text, encoding="utf-8")
    if best is None:
        return f"{uid} #{k}: FAILED after {len(attempts)} attempts"
    out.write_text(json.dumps({"unit": uid, "chunk": k, "segment_index": idx, "model": model, "effort": effort,
                               "attempts": attempts, "footnotes_ok": best_fn,
                               "english": best}, ensure_ascii=False, indent=1), encoding="utf-8")
    c = sum(a["cost"] for a in attempts)
    return f"{uid} #{k}: {len(best)}/{len(segs)} segs, {chars} chars, ${c:.4f}, total ${spent():.2f}"


LOG = {"fh": None}


def say(line: str) -> None:
    print(line, flush=True)
    if LOG["fh"]:
        LOG["fh"].write(line + "\n")
        LOG["fh"].flush()


def plan(name: str) -> list[str]:
    """seder: the authors' forewords, then the tractate introductions in Seder order, then the general Preface."""
    rows = units()
    order = {t: n for n, t in enumerate(SEDER)}
    fw = [r["unit"] for r in rows if r["kind"] == "foreword"]
    ti = sorted((r for r in rows if r["kind"] == "tractate-introduction"), key=lambda r: order.get(r["tractate"], 99))
    gp = [r["unit"] for r in rows if r["kind"] == "general-preface"]
    assert name == "seder", name
    return fw + [r["unit"] for r in ti] + gp


def run(mkey: str, uids: list[str], cap: float, workers: int) -> None:
    CALLS.mkdir(parents=True, exist_ok=True)
    (ROOT / "logs").mkdir(exist_ok=True)
    LOG["fh"] = open(ROOT / "logs" / f"intros_{mkey}_{datetime.now():%Y-%m-%d_%H%M}.log", "a", encoding="utf-8")
    all_ids = [r["unit"] for r in units()]
    sel = uids or all_ids
    bad = [x for x in sel if x not in all_ids]
    assert not bad, bad
    jobs = [(mkey, uid, k, idx, cap, RATE[mkey]) for uid in sel for k, idx in enumerate(chunks(load(uid)), 1)]
    say(f"{datetime.now():%d-%b-%Y %H:%M} model {MODELS[mkey]}, {len(sel)} units, {len(jobs)} chunks, "
        f"cap ${cap}, spent so far ${spent():.2f}")
    with ThreadPoolExecutor(workers) as ex:
        for i, line in enumerate(ex.map(lambda a: one(*a), jobs), 1):
            say(f"[{i}/{len(jobs)}] {line}")
    say(f"{datetime.now():%d-%b-%Y %H:%M} END spent ${spent():.4f}")


# ---------------------------------------------------------------- build

def build() -> None:
    import html as H
    for d in ("json", "md"):
        (OUTD / d).mkdir(exist_ok=True)
    cov, idx_rows = [], []
    for r in units():
        u = load(r["unit"])
        en = [None] * len(u["segments"])
        models = set()
        for k, ids in enumerate(chunks(u), 1):
            f = CALLS / f"{r['unit']}__{k:03d}.json"
            if f.exists():
                c = json.loads(f.read_text(encoding="utf-8"))
                models.add(c["model"])
                for i, e in zip(c["segment_index"], c["english"]):
                    en[i] = e
        done = sum(e is not None for e in en)
        cov.append((r, done, len(en), sorted(models)))
        if not done:
            continue
        segs = [{"ref": s["ref"], "he": s["he"], "en": e["en"] if e else None, "notes": e["notes"] if e else {}}
                for s, e in zip(u["segments"], en)]
        meta = {k: u[k] for k in ("unit", "kind", "tractate", "section_en", "section_he", "title", "heTitle",
                                  "versionTitle", "license", "versionSource", "gs_path")}
        meta |= {"translation_models": sorted(models), "segments_translated": done, "segments_total": len(en),
                 "translation_note": "Machine translation (OpenRouter), not reviewed. Source CC-BY (Sefaria)."}
        (OUTD / "json" / f"{r['unit']}.json").write_text(json.dumps(meta | {"segments": segs}, ensure_ascii=False,
                                                                     indent=1), encoding="utf-8")
        md = [f"# {u['title']}: {u['section_en']} ({u['section_he']})", "",
              f"Source: Sefaria, version *{u['versionTitle']}*, licence {u['license']} ({u['versionSource']}). "
              f"Translation: {', '.join(sorted(models))}, machine translation, not reviewed. "
              f"{done}/{len(en)} segments.", ""]
        for s in segs:
            md += [f"<!-- {s['ref']} -->", s["en"] if s["en"] is not None else "*[not translated]*"]
            md += [f"> ⚠{k} {v.get('he', '')}: {v.get('note', '')}" for k, v in s["notes"].items()] + [""]
        (OUTD / "md" / f"{r['unit']}.md").write_text("\n".join(md), encoding="utf-8")
        idx_rows.append((u, segs, done, models))

    def fmt(t: str) -> str:
        t = H.escape(t or "")
        t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t, flags=re.S)
        t = re.sub(r"\{fn ([^:}]*): (.*?)\}(?=[^{}]*(?:\{|$))", r'<sup>\1</sup><span class="fn">[\1] \2</span>', t,
                   flags=re.S)
        return t.replace("\n", "<br>")

    parts = ['<!DOCTYPE html><html><head><meta charset="utf-8"><title>Mishnat Eretz Yisrael: introductions '
             '(English MT)</title><style>body{font-family:Georgia,serif;max-width:1300px;margin:auto;padding:1em}'
             'table{border-collapse:collapse;width:100%}td{vertical-align:top;padding:.4em .6em;border-top:1px solid '
             '#ddd;width:50%}td.he{direction:rtl;font-family:"SBL Hebrew","Times New Roman",serif;font-size:1.1em}'
             '.fn{display:block;font-size:.85em;color:#555;margin-top:.3em}.tn{display:block;font-size:.85em;background:#fff3c4;margin-top:.3em}'
             'h2{margin-top:2em}.meta{color:#666;font-size:.9em}</style></head><body>',
             '<h1>Mishnat Eretz Yisrael: introductions, English machine translation</h1>',
             '<p class="meta">Source: Sefaria export, CC-BY versions only. Machine translation, not reviewed. '
             '⚠ notes (uncertain renderings, suspected source errors) are highlighted.</p><ul>']
    for u, segs, done, models in idx_rows:
        parts.append(f'<li><a href="#{u["unit"]}">{H.escape(u["tractate"])}: {H.escape(u["section_en"])}</a> '
                     f'({done}/{len(segs)})</li>')
    parts.append("</ul>")
    for u, segs, done, models in idx_rows:
        parts.append(f'<h2 id="{u["unit"]}">{H.escape(u["title"])}: {H.escape(u["section_en"])} '
                     f'({H.escape(u["section_he"] or "")})</h2><p class="meta">Version: {H.escape(u["versionTitle"])}'
                     f', licence {u["license"]}; model: {", ".join(sorted(models))}</p><table>')
        for s in segs:
            nt = "".join(f'<span class="tn">⚠{k} <span dir="rtl">{H.escape(v.get("he", ""))}</span>: '
                         f'{H.escape(v.get("note", ""))}</span>' for k, v in s["notes"].items())
            en_html = fmt(s["en"]) if s["en"] is not None else "<i>[not translated]</i>"
            parts.append(f'<tr><td class="he">{fmt(s["he"])}</td><td>{en_html}{nt}</td></tr>')
        parts.append("</table>")
    parts.append("</body></html>")
    (OUTD / "index.html").write_text("\n".join(parts), encoding="utf-8")

    led = [json.loads(l) for l in LEDGER.read_text(encoding="utf-8").splitlines()] if LEDGER.exists() else []
    tot = sum(x["cost"] or 0 for x in led)
    lines = ["# Run log: Mishnat Eretz Yisrael introductions", "",
             f"Built {datetime.now():%d-%b-%Y %H:%M}. Script: `intros.py` (prompt = `SYSTEM` + `PROMPT` constants).",
             "", f"- API calls: {len(led)}; total cost reported by OpenRouter: ${tot:.4f}",
             f"- Prompt tokens {sum(x['prompt_tokens'] or 0 for x in led):,}; completion tokens "
             f"{sum(x['completion_tokens'] or 0 for x in led):,} (reasoning "
             f"{sum(x['reasoning_tokens'] or 0 for x in led):,})",
             f"- Models: {sorted({x['model'] for x in led})}", "",
             "## Coverage per unit", "", "| Unit | Version | Licence | Chars | Segments done | Model |",
             "|---|---|---|---|---|---|"]
    for r, done, n, models in cov:
        lines.append(f"| {r['unit']} | {r['versionTitle']} | {r['license']} | {int(r['hebrew_chars']):,} | "
                     f"{done}/{n} | {', '.join(models)} |")
    fails = [x for x in led if x["problem"]]
    lines += ["", "## Failures and retries", ""]
    lines += [f"- {x['time']} {x['unit']} chunk {x['chunk']} attempt {x['attempt']}: {x['problem']} "
              f"(${x['cost']:.4f})" for x in fails] or ["- none"]
    lines += ["", "## Per call", "", "| Time | Unit | Chunk | Try | Model | Chars | Sec | In tok | Out tok | Cost | "
              "Problem |", "|---|---|---|---|---|---|---|---|---|---|---|"]
    for x in led:
        lines.append(f"| {x['time']} | {x['unit']} | {x['chunk']} | {x['attempt']} | {x['model']} | "
                     f"{x['hebrew_chars']} | {x['seconds']} | {x['prompt_tokens']} | {x['completion_tokens']} | "
                     f"{x['cost']:.4f} | {x['problem']} |")
    lines += ["", "## Prompt", "", "System message:", "", "```", SYSTEM, "```", "", "User message (`intros_prompt.txt`):",
              "", "```", PROMPT, "```"]
    (OUTD / "RUN_LOG.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"built; ledger total ${tot:.4f}; units with text {len(idx_rows)}/{len(cov)}")


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[0] == "extract":
        extract()
    elif a[0] == "estimate":
        estimate()
    elif a[0] == "build":
        build()
    elif a[0] == "run":
        cap = float(a[a.index("--cap") + 1]) if "--cap" in a else 15.0
        wk = int(a[a.index("--workers") + 1]) if "--workers" in a else 4
        rest = [x for i, x in enumerate(a[2:], 2)
                if not x.startswith("--") and a[i - 1] not in ("--cap", "--workers", "--plan")]
        if "--plan" in a:
            rest = plan(a[a.index("--plan") + 1])
        run(a[1], rest, cap, wk)
