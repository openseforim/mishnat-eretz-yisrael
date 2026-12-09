"""Build the Open Seforim reader of the introductions of Mishnat Eretz Yisrael: docs/<tractate>.html (the authors'
foreword and the tractate introduction), docs/index.html and docs/work.json, then the shared post-build.

  py -3.13 -I scripts/build_site.py

Input: ..\\mishnat-eretz-yisrael-mt\\intros\\source\\UNIT.json (Hebrew segments, Sefaria refs, licence) and
..\\mishnat-eretz-yisrael-mt\\intros\\json\\UNIT.json (English per segment, ⚠ notes), made by intros.py there.
In the text: **x** -> heading row (a whole segment) or bold, *x* -> italics, {fn N: ...} -> footnote call + footnote
row at the end of the section, ⚠n -> link to the note (renumbered per page). Only CC-BY versions are used."""
import html
import json
import re
import subprocess
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
MT = ROOT / "data"  # copied from ..\mishnat-eretz-yisrael-mt\intros (source, json, RUN_LOG.md, ledger.jsonl)
SLUG = "mishnat-eretz-yisrael"
e = html.escape

# Seder -> tractates (Sefaria key, English display name, Hebrew name, page slug)
SEDARIM = [
    ("Seder Zeraim", "סדר זרעים", [("Berakhot", "Berakhot", "ברכות"), ("Peah", "Pe'ah", "פאה"), ("Demai", "Demai", "דמאי"),
                                    ("Kilayim", "Kilayim", "כלאים"), ("Terumot", "Terumot", "תרומות"),
                                    ("Maasrot", "Ma'aserot", "מעשרות"), ("Maaser Sheni", "Ma'aser Sheni", "מעשר שני"),
                                    ("Challah", "Ḥallah", "חלה"), ("Orlah", "Orlah", "ערלה"),
                                    ("Bikkurim", "Bikkurim", "ביכורים")]),
    ("Seder Moed", "סדר מועד", [("Yoma", "Yoma", "יומא"), ("Sukkah", "Sukkah", "סוכה"), ("Beitzah", "Beitzah", "ביצה"),
                                ("Rosh Hashanah", "Rosh Hashanah", "ראש השנה"), ("Taanit", "Ta'anit", "תענית"),
                                ("Megillah", "Megillah", "מגילה"), ("Moed Katan", "Mo'ed Katan", "מועד קטן"),
                                ("Chagigah", "Ḥagigah", "חגיגה")]),
    ("Seder Nashim", "סדר נשים", [("Ketubot", "Ketubot", "כתובות"), ("Nedarim", "Nedarim", "נדרים"),
                                  ("Nazir", "Nazir", "נזיר"), ("Gittin", "Gittin", "גיטין")]),
    ("Seder Kodashim", "סדר קדשים", [("Tamid", "Tamid and Middot", "תמיד ומידות")]),
    ("Seder Toharot", "סדר טהרות", [("Niddah", "Niddah", "נדה")]),
]
# The general Preface (Alon Shevut 2023): unit file stem -> English title
PREFACE = [
    ("general-preface-01-preface", "Foreword"),
    ("general-preface-02-when-and-for-what-purpose-was-the-mishnah-compiled",
     "When and for What Purpose Was the Mishnah Compiled?"),
    ("general-preface-03-the-form-of-study", "The Form of Study"),
    ("general-preface-04-how-did-rebbi-edit-the-mishnah", "How Did Rabbi Edit the Mishnah?"),
    ("general-preface-05-the-components-of-halakhic-formation", "The Components That Shaped the Halakhah"),
    ("general-preface-06-the-historical-reliability-of-rabbinic-literature",
     "The Historical Reliability of Rabbinic Literature"),
    ("general-preface-07-the-beit-midrash-culture-between-written-and-oral-tradition",
     "The Culture of the Beit Midrash: Between Writing and Oral Tradition"),
    ("general-preface-08-the-mishnah-and-parallel-tannaitic-sources", "The Mishnah and Parallel Tannaitic Sources"),
    ("general-preface-09-the-chronological-process-how-was-the-oral-torah-law-formed",
     "The Chronological Process: How Was the Halakhah of the Oral Torah Formed?"),
    ("general-preface-10-the-development-of-the-oral-torah-law", "The Development of the Halakhah of the Oral Torah"),
    ("general-preface-11-the-mishnah-as-a-halakhic-legal-document", "The Mishnah as a Halakhic and Legal Document"),
    ("general-preface-12-the-study-of-the-mishnah-in-the-jewish-tradition-and-mishnah-commentaries",
     "The Study of the Mishnah in Jewish Tradition, and the Commentaries on the Mishnah"),
    ("general-preface-13-the-method-of-mishnat-eretz-yisrael-commentary",
     "The Method of the Commentary of Mishnat Eretz Yisrael"),
]
HEAD = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Noto+Serif:ital,wght@0,400;0,600;1,400&family=Noto+Serif+Hebrew:wght@400;600&display=swap" rel="stylesheet">
<link rel="stylesheet" href="/assets/reader.css">
<link rel="stylesheet" href="style.css">
<link rel="stylesheet" href="/assets/os.css">
<script src="/assets/os.js" defer></script>
</head>
<body>
"""
CREDIT = ("Translation by Gemini 4 Argon (Google), from a brief written by Claude (Anthropic), with the checks by "
          "Claude; directed by Ezra Brand.")


def page_slug(key: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", key.lower()).strip("-")


def sefaria_url(ref: str) -> str:
    """'Mishnat Eretz Yisrael on Mishnah Berakhot, Preface 3:5' -> Sefaria URL of that segment."""
    book, _, loc = ref.rpartition(" ")
    from urllib.parse import quote
    return "https://www.sefaria.org/" + quote(book.replace(" ", "_"), safe="_'") + "." + loc.replace(":", ".")


def split_fn(text: str):
    """Text with {fn N: ...} -> (text with \\x00N\\x00 calls, [(N, footnote text)]); braces balanced."""
    out, fns, i = [], [], 0
    while True:
        j = text.find("{fn ", i)
        if j < 0:
            out.append(text[i:])
            return "".join(out), fns
        out.append(text[i:j])
        depth, k = 0, j
        while k < len(text):
            if text[k] == "{":
                depth += 1
            elif text[k] == "}":
                depth -= 1
                if depth == 0:
                    break
            k += 1
        body = text[j + 4:k]
        n, _, note = body.partition(":")
        fns.append((n.strip(), note.strip()))
        out.append(f"\x00{n.strip()}\x00")
        i = k + 1


USED: set = set()  # ⚠ anchors already placed on the current page
# The forewords are mostly thanks and the history of the project. Keep only those that also discuss the
# tractate (reviewed 04-Dec-2026); the others are left out of the reader.
KEEP_FOREWORD: set = set()  # owner, 04-Dec-2026: even the forewords of Demai, Ma'aserot, Ketubot and Niddah
# are mostly acknowledgments, so none is given


def strip_calls(t: str) -> str:
    """A note's Hebrew words without footnote bodies or calls."""
    return re.sub(r"\x00[^\x00]*\x00", "", split_fn(t)[0])


def inline(t: str, renum: dict, sect: str, fn_ok: set, he: bool = False) -> str:
    """Escape, then **bold**, *italic*, footnote calls, ⚠ links."""
    t = e(t, quote=False)
    t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t, flags=re.S)
    t = re.sub(r"(?<![*\w])\*([^*\n]+?)\*(?!\w)", r"<i>\1</i>", t)
    t = re.sub(r"\x00([^\x00]*)\x00", lambda m: (
        (f'<sup class="fc"><a href="#fn-{sect}-{e(m.group(1))}"' + (f' id="fr-{sect}-{e(m.group(1))}"' if not he else "") + f'>{e(m.group(1))}</a></sup>')
        if m.group(1) in fn_ok else f'<sup class="fc">{e(m.group(1))}</sup>'), t)
    def warn(m):
        if m.group(1) not in renum:
            return "⚠"
        k = renum[m.group(1)]
        rid = "" if k in USED else f' id="r{k}"'  # a mark used twice: the back-link goes to the first
        USED.add(k)
        return f'<a class="warn" href="#n{k}"{rid} title="see the note">⚠{k}</a>'
    t = re.sub(r"⚠(\d+)", warn, t)
    return t.replace("\n", "<br>")


def load(uid: str):
    src = MT / "source" / f"{uid}.json"
    if not src.exists():
        return None, None
    s = json.loads(src.read_text(encoding="utf-8"))
    tr = MT / "json" / f"{uid}.json"
    t = json.loads(tr.read_text(encoding="utf-8")) if tr.exists() else None
    return s, t


def section_html(s: dict, t: dict, sect: str, label: str, notes: list, rowno: list) -> tuple[str, int, int]:
    """One section (foreword or introduction): rows, then its footnotes. Returns html, rows done, rows total."""
    segs = t["segments"] if t else [{"ref": x["ref"], "he": x["he"], "en": None, "notes": {}} for x in s["segments"]]
    out = [f'<h2 class="sect" id="{sect}"><span>{e(label)}</span><span class="he" lang="he" dir="rtl">'
           f'{e(s["section_he"] or "")}</span></h2>']
    fn_rows, done, last_top = [], 0, None
    first_gap = None
    for i, x in enumerate(segs):
        if x["en"] is None:
            first_gap = i if first_gap is None else first_gap
            continue
        done += 1
        he, he_fns = split_fn(x["he"])
        en, en_fns = split_fn(x["en"])
        en_map = dict(en_fns)
        renum = {}
        for k, v in x["notes"].items():
            notes.append(v)
            renum[k] = len(notes)
        fn_ok = {n for n, _ in he_fns}
        for n, hnote in he_fns:
            fn_rows.append((n, hnote, en_map.get(n), renum))
        rowno[0] += 1
        ri = rowno[0]
        loc = x["ref"].rpartition(" ")[2]
        top = loc.split(":")[0]
        mark = ""
        if top != last_top:
            mark = (f'<a class="sefaria" href="{sefaria_url(x["ref"])}" title="This passage on Sefaria ({e(x["ref"])})"'
                    f' target="_blank" rel="noopener">Sefaria {e(loc)}</a>')
            last_top = top
        heading = bool(re.fullmatch(r"(\*\*[^*]+\*\*\s*)+(\x00[^\x00]*\x00)?", he.strip()))
        cls = "row hd" if heading else "row"
        en_h = inline(en, renum, sect, fn_ok)
        he_h = inline(he, {}, sect, fn_ok, he=True)
        if heading:
            en_h = en_h.replace("<b>", "").replace("</b>", "")
            he_h = he_h.replace("<b>", "").replace("</b>", "")
        out.append(f'<div class="{cls}" id="l{ri}" data-label="{e(label)} § {e(loc)}"><a class="ln" href="#l{ri}">{ri}</a>'
                   f'<p class="en">{mark}{en_h}</p><p class="he" lang="he" dir="rtl">{he_h}</p></div>')
    if first_gap is not None:
        out.append(f'<p class="gap-note">The translation of this section stops here: segments {first_gap + 1}–'
                   f'{len(segs)} of {len(segs)} follow in a later part of the work.</p>')
    if fn_rows:
        out.append(f'<h3 class="meta">Footnotes to the {e(label.lower())}</h3><div class="fns">')
        for n, hnote, enote, rn in fn_rows:
            hh, _ = split_fn(hnote)
            out.append(f'<div class="row" id="fn-{sect}-{e(n)}" data-label="{e(label)}, footnote {e(n)}">'
                       f'<a class="ln" href="#fr-{sect}-{e(n)}">{e(n)}</a>'
                       f'<p class="en">{inline(re.sub(r"\{fn [^:}]*\}", "", enote), rn, sect, set()) if enote else "<i>[not translated]</i>"}</p>'
                       f'<p class="he" lang="he" dir="rtl">{inline(hh, {}, sect, set())}</p></div>')
        out.append("</div>")
    return "\n".join(out), done, len(segs)


def tractate_page(key, name, he_name, seder, order_list, pos):
    slug = page_slug(key)
    parts, notes, rowno, stats = [], [], [0], {}
    USED.clear()
    meta = None
    for kind, label, sect in (("foreword", "Foreword", "fw"), ("introduction", "Introduction", "in")):
        if kind == "foreword" and slug not in KEEP_FOREWORD:
            continue
        s, t = load(f"{slug}-{kind}")
        if not s:
            continue
        meta = meta or s
        if not t:
            stats[kind] = (0, len(s["segments"]))
            parts.append(f'<h2 class="sect" id="{sect}"><span>{label}</span><span class="he" lang="he" dir="rtl">'
                         f'{e(s["section_he"] or "")}</span></h2><p class="gap-note">This section is not yet '
                         f'translated. The Hebrew is on <a href="{sefaria_url(s["segments"][0]["ref"])}">Sefaria</a>.</p>')
            continue
        h, done, total = section_html(s, t, sect, label, notes, rowno)
        stats[kind] = (done, total)
        parts.append(h)
    note_rows = "\n".join(
        f'<li id="n{n}"><a href="#r{n}">⚠{n}</a> <span lang="he" dir="rtl" class="he-inline">{e(strip_calls(v.get("he", "")))}</span>'
        f' — {inline(v.get("note", ""), {}, "x", set())}</li>' for n, v in enumerate(notes, 1))
    prev = f'<a href="{order_list[pos - 1][0]}.html" rel="prev">← {e(order_list[pos - 1][1])}</a>' if pos > 0 else ""
    nxt = (f'<a href="{order_list[pos + 1][0]}.html" rel="next">{e(order_list[pos + 1][1])} →</a>'
           if pos < len(order_list) - 1 else "")
    pn = f'<span class="pn">{prev}{nxt}</span>'
    title = f"Introduction to Tractate {name}"
    vt = meta["versionTitle"]
    page = HEAD.format(title=f"{e(title)}, Mishnat Eretz Yisrael") + f"""<header class="chapter">
<nav class="crumb" aria-label="Tractates"><span><a href="index.html">All tractates</a> · {e(seder)}</span>{pn}</nav>
<p class="title-he" lang="he" dir="rtl">משנת ארץ ישראל · מבוא למסכת {e(he_name)}</p>
<h1>{e(title)}</h1>
<p class="sub">Shmuel and Ze'ev Safrai, <i>Mishnat Eretz Yisrael</i>: {"the authors' foreword and " if slug in KEEP_FOREWORD else ""}the introduction to the tractate</p>
<p class="srclink"><a href="{sefaria_url(meta["segments"][0]["ref"])}">The Hebrew on Sefaria ↗</a></p>
<details class="about"><summary>About this text</summary>
<p class="meta">Hebrew: <i>{e(vt)}</i>, from Sefaria, licence {e(meta["license"])}. One row is one paragraph of the
Sefaria text; a <b>Sefaria</b> mark opens that passage on Sefaria. Footnote numbers are the authors'; the footnotes of
each section follow it. <a class="warn" href="#notes">⚠</a> marks an uncertain rendering or a probable error in the
Hebrew (a reference or a number that does not fit), explained at the end of the page; the Hebrew is never corrected
silently. {e(CREDIT)}</p>
</details>
</header>
<main>
{chr(10).join(parts)}
</main>
<footer id="notes">
{"<h2>Notes</h2>" + chr(10) + '<ul class="notes">' + chr(10) + note_rows + chr(10) + "</ul>" if notes else ""}
<nav class="crumb foot" aria-label="Tractates"><span><a href="index.html">All tractates</a></span>{pn}</nav>
</footer>
</body>
</html>
"""
    (DOCS / f"{slug}.html").write_text(page, encoding="utf-8")
    return stats, len(notes), rowno[0]


def preface_page(i: int, plist: list) -> tuple:
    """One section of the general Preface: docs/preface-NN.html. Returns (rows done, rows total), notes, rows."""
    uid, title = plist[i][1], plist[i][2]
    s, t = load(uid)
    notes, rowno = [], [0]
    USED.clear()
    h, done, total = section_html(s, t, "pf", "Section", notes, rowno)
    h = h.replace('<span>Section</span>', f'<span>{e(title)}</span>', 1)
    note_rows = "\n".join(
        f'<li id="n{n}"><a href="#r{n}">⚠{n}</a> <span lang="he" dir="rtl" class="he-inline">{e(strip_calls(v.get("he", "")))}</span>'
        f' — {inline(v.get("note", ""), {}, "x", set())}</li>' for n, v in enumerate(notes, 1))
    prev = f'<a href="{plist[i - 1][0]}.html" rel="prev">← {e(plist[i - 1][2])}</a>' if i > 0 else ""
    nxt = f'<a href="{plist[i + 1][0]}.html" rel="next">{e(plist[i + 1][2])} →</a>' if i < len(plist) - 1 else ""
    pn = f'<span class="pn">{prev}{nxt}</span>'
    num = int(uid.split("-")[2])
    page = HEAD.format(title=f"{e(title)}, General Preface, Mishnat Eretz Yisrael") + f"""<header class="chapter">
<nav class="crumb" aria-label="Sections"><span><a href="index.html">All sections</a> · General Preface</span>{pn}</nav>
<p class="title-he" lang="he" dir="rtl">משנת ארץ ישראל · מבוא כללי · {e(s["section_he"] or "")}</p>
<h1>{e(title)}</h1>
<p class="sub">Ze'ev Safrai, <i>Mishnat Eretz Yisrael</i>: the general Preface to the commentary (Alon Shevut, 2023), section {num} of 13</p>
<p class="srclink"><a href="{sefaria_url(s["segments"][0]["ref"])}">The Hebrew on Sefaria ↗</a></p>
<details class="about"><summary>About this text</summary>
<p class="meta">Hebrew: <i>{e(s["versionTitle"])}</i>, from Sefaria, licence {e(s["license"])}. One row is one paragraph of the
Sefaria text; a <b>Sefaria</b> mark opens that passage on Sefaria. Footnote numbers are the author's; the footnotes
follow the text. <a class="warn" href="#notes">⚠</a> marks an uncertain rendering or a probable error in the Hebrew (a
reference or a number that does not fit), explained at the end of the page; the Hebrew is never corrected silently.
{e(CREDIT)}</p>
</details>
</header>
<main>
{h}
</main>
<footer id="notes">
{"<h2>Notes</h2>" + chr(10) + '<ul class="notes">' + chr(10) + note_rows + chr(10) + "</ul>" if notes else ""}
<nav class="crumb foot" aria-label="Sections"><span><a href="index.html">All sections</a></span>{pn}</nav>
</footer>
</body>
</html>
"""
    (DOCS / f"{plist[i][0]}.html").write_text(page, encoding="utf-8")
    return (done, total), len(notes), rowno[0]


def main():
    DOCS.mkdir(exist_ok=True)
    pages = []  # (slug, name, he, seder) with any translated text
    for seder, seder_he, tracts in SEDARIM:
        for key, name, he_name in tracts:
            slug = page_slug(key)
            kinds = ("foreword", "introduction") if slug in KEEP_FOREWORD else ("introduction",)
            if any((MT / "json" / f"{slug}-{k}.json").exists() for k in kinds):
                pages.append((slug, name, he_name, seder))
    order_list = [(p[0], p[1]) for p in pages]
    stats, nnotes, nrows = {}, 0, 0
    for i, (slug, name, he_name, seder) in enumerate(pages):
        key = next(k for _, _, ts in SEDARIM for k, n, h in ts if page_slug(k) == slug)
        st, nn, nr = tractate_page(key, name, he_name, seder, order_list, i)
        stats[slug] = st
        nnotes += nn
        nrows += nr
    plist = [(f"preface-{uid.split('-')[2]}", uid, title) for uid, title in PREFACE
             if (MT / "json" / f"{uid}.json").exists()]
    pstats = {}
    for i in range(len(plist)):
        st, nn, nr = preface_page(i, plist)
        pstats[plist[i][0]] = st
        nnotes += nn
        nrows += nr
    index_page(pages, stats, nrows, nnotes, plist, pstats)
    work_json(pages, stats, plist, pstats)
    print(f"{len(pages)} tractate pages, {len(plist)} preface pages, {nrows} rows, {nnotes} notes")
    tool = ROOT.parent / "openseforim-site" / "tools" / "postbuild.py"
    subprocess.run([sys.executable, str(tool), SLUG, str(DOCS)], check=True)


def full(st, kind):
    d, t = st.get(kind, (0, 0))
    return t and d == t


def index_page(pages, stats, nrows, nnotes, plist, pstats):
    sys.path.insert(0, str(ROOT.parent / "openseforim-site" / "tools"))
    import toc
    have = {p[0] for p in pages}
    groups, missing = [], []
    if plist:
        items = []
        for slug, uid, title in plist:
            d, t = pstats[slug]
            extra = "" if d == t else f" (in part: {d} of {t} paragraphs)"
            items.append({"href": f"{slug}.html", "n": uid.split("-")[2].lstrip("0") + ".", "title": e(title) + e(extra),
                          "he": ""})
        groups.append({"title": "General Preface (2023)", "desc": "מבוא כללי", "open": True,
                       "sections": [{"label": "", "items": items}]})
    for seder, seder_he, tracts in SEDARIM:
        items = []
        for key, name, he_name in tracts:
            slug = page_slug(key)
            if slug not in have:
                missing.append(name)
                continue
            st = stats[slug]
            extra = ""
            if "introduction" in st and not full(st, "introduction"):
                d, t = st["introduction"]
                extra = " (foreword only)" if d == 0 else f" (introduction in part: {d} of {t} paragraphs)"
            items.append({"href": f"{slug}.html", "n": "", "title": e(name) + e(extra), "he": he_name})
        if items:
            groups.append({"title": seder, "desc": seder_he, "open": True, "sections": [{"label": "", "items": items}]})
    part = [p[1] for p in pages if "introduction" in stats[p[0]] and not full(stats[p[0]], "introduction")
            and stats[p[0]]["introduction"][0] > 0]
    todo = (["the introductions to " + ", ".join(missing)] if missing else []) + \
           [f"the rest of the {n} introduction" for n in part] + \
           (["the rest of the general Preface"] if len(plist) < len(PREFACE) or
            any(d < t for d, t in pstats.values()) else [])
    note = ("Not yet translated: " + "; ".join(todo) + ".") if todo else None
    contents = toc.render(groups, note=note) if note else toc.render(groups)
    vts = sorted({json.loads(f.read_text(encoding="utf-8"))["versionTitle"] for f in (MT / "json").glob("*.json")})
    page = HEAD.format(title="Mishnat Eretz Yisrael, the tractate introductions: Hebrew and English") + f"""<header class="home">
<p class="title-he" lang="he" dir="rtl">משנת ארץ ישראל · מבואות למסכתות</p>
<h1><i>Mishnat Eretz Yisrael</i>: The Tractate Introductions</h1>
<p class="sub">Shmuel Safrai and Ze'ev Safrai, with Chana Safrai: the introductions to their commentary on the Mishnah and its general Preface, with an English translation</p>
</header>
<article>
{contents}

<details class="os-edition"><summary>About this edition: the work, the method, the Hebrew text and its licence</summary>
<p class="meta"><i>Mishnat Eretz Yisrael</i> is a commentary on the Mishnah by Shmuel Safrai (1919–2003) and his son
Ze'ev Safrai, later joined by Chana Safrai, published volume by volume from 2008. It reads the Mishnah against the
history, society, economy and material culture of the Land of Israel in the Second Temple and Talmudic periods, and
against the textual witnesses of the Mishnah. Each volume opens with the authors' foreword and a long introduction to
the tractate: its subject, its place in the history of halakhah, the sages named in it, its order and its manuscripts.
This edition gives those introductions in Hebrew and English. The forewords, which are mostly thanks and the history
of the project, are left out. The general Preface (Alon Shevut, 2023), by Ze'ev Safrai, is a book-length essay on how the Mishnah
was formed, edited and studied, and on the method of the commentary; it is given in its 13 sections.</p>

<h2>Method</h2>
<ul>
<li><b>Rows.</b> One row is one paragraph of the Hebrew as Sefaria gives it; headings stand in rows of their own. The authors' footnotes keep their numbers and follow each section, Hebrew beside English. A script checks that every paragraph and every footnote of the Hebrew has its English.</li>
<li><b>English.</b> Close to the Hebrew and plain; references in the standard English form (Berakhot 1:1, Yerushalmi Pe'ah 1:1, 15b, Lev 19:23), names as in the other Open Seforim readers.</li>
<li><b>Notes.</b> ⚠ marks an uncertain rendering, or a reference or number in the Hebrew that looks wrong, with the probable reading. These notes are questions for the reader to check: in a sample checked against the Mishnah, most were right and some were not. The Hebrew is never corrected silently.</li>
<li><b>Translator.</b> {e(CREDIT)} {nrows} rows, {nnotes} notes.</li>
</ul>

<h2>The Hebrew text and its licence</h2>
<p>The Hebrew is the Sefaria text of <i>Mishnat Eretz Yisrael</i>, in the versions that Sefaria publishes under the
Creative Commons Attribution licence (CC BY): {", ".join("<i>" + e(v) + "</i>" for v in vts)}. The original text is by
Shmuel Safrai, Ze'ev Safrai and Chana Safrai; the volumes of Seder Nezikin, Kodashim (except Tamid-Middot) and Toharot
(except Niddah) carry no open licence on Sefaria and are not used here.
<a href="https://www.sefaria.org/texts/Mishnah/Modern%20Commentary%20on%20Mishnah/Mishnat%20Eretz%20Yisrael">Mishnat Eretz Yisrael on Sefaria</a>.</p>
</details>
<p class="powered"><a href="https://www.sefaria.org/" title="The Hebrew text comes from the Sefaria library"><img src="powered-by-sefaria.png" alt="Powered by Sefaria" width="92" height="48"></a></p>
</article>
</body>
</html>
"""
    (DOCS / "index.html").write_text(page, encoding="utf-8")


def work_json(pages, stats, plist, pstats):
    nfull = sum(1 for p in pages if full(stats[p[0]], "introduction"))
    w = {"schema": 1, "slug": SLUG, "order": 38, "kind": "translation",
         "title": "*Mishnat Eretz Yisrael*, the Tractate Introductions",
         "short_title": "*Mishnat Eretz Yisrael*",
         "title_he": "משנת ארץ ישראל",
         "author": "Shmuel Safrai and Ze'ev Safrai, with Chana Safrai",
         "status_label": (f"Complete · {nfull} tractate introductions and the general Preface"
                          if nfull == len(pages) and len(plist) == len(PREFACE) and
                          all(d == t for d, t in pstats.values()) else
                          f"In progress · {nfull} tractate introductions" +
                          (" and most of the general Preface" if plist else "")),
         "start": f"{pages[0][0]}.html", "start_label": f"the introduction to {pages[0][1]}",
         "summary": "The tractate introductions and the general Preface of a modern commentary that reads the Mishnah against the history and realia of the Land of Israel, with an English translation paragraph by paragraph.",
         "base_edition": {"label": "Mishnat Eretz Yisrael (2008–2020), CC BY versions, via Sefaria",
                          "scan_url": "https://www.sefaria.org/texts/Mishnah/Modern%20Commentary%20on%20Mishnah/Mishnat%20Eretz%20Yisrael"},
         "method": "Paragraph-aligned Hebrew and English; the authors' footnotes kept; doubtful references marked.",
         "cite": "Shmuel Safrai and Ze'ev Safrai, *Mishnat Eretz Yisrael*: the tractate introductions, Hebrew text with English translation, ed. Ezra Brand. Open Seforim",
         "url": f"https://openseforim.org/{SLUG}/", "repo": f"https://github.com/openseforim/{SLUG}",
         "source_lang": "he",
         "licence": {"name": "CC BY-SA 4.0", "url": "https://creativecommons.org/licenses/by-sa/4.0/"}}
    (DOCS / "work.json").write_text(json.dumps(w, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
