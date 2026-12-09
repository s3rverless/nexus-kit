#!/usr/bin/env python3
"""Nexus dashboard — local web UI over the ~/nexus markdown workspace.

Python 3 standard library only (targets the macOS system python, 3.9).

    /nexus:dashboard   (or: python3 <plugin>/dashboard/serve.py)  ->  http://127.0.0.1:4680

Every write goes through the same file formats and git commit conventions as the
nexus plugin's skills (skills/*/SKILL.md), so Claude Code sessions and this
dashboard stay interoperable.

Environment:
    NEXUS_ROOT   workspace root (default ~/nexus)
    NEXUS_PORT   port (default 4680)
"""

import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = Path(os.environ.get("NEXUS_ROOT") or (Path.home() / "nexus")).expanduser()
PORT = int(os.environ.get("NEXUS_PORT") or 4680)
HOST = "127.0.0.1"
CLAUDE_DIR = Path.home() / ".claude"

WRITE_LOCK = threading.Lock()

NEXUS_CAP = 50
CURRENT_CAP = 15
TRAJECTORY_CAP = 150
USER_CAP = 60

STATIC = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/index.html": ("index.html", "text/html; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
    # Fonts and icons are bundled so the page never contacts an outside server.
    "/vendor/inter.css": ("vendor/inter.css", "text/css; charset=utf-8"),
    "/vendor/phosphor.css": ("vendor/phosphor.css", "text/css; charset=utf-8"),
    "/vendor/Phosphor.woff2": ("vendor/Phosphor.woff2", "font/woff2"),
    "/vendor/inter-latin-400-normal.woff2": ("vendor/inter-latin-400-normal.woff2", "font/woff2"),
    "/vendor/inter-latin-500-normal.woff2": ("vendor/inter-latin-500-normal.woff2", "font/woff2"),
    "/vendor/inter-latin-600-normal.woff2": ("vendor/inter-latin-600-normal.woff2", "font/woff2"),
}

HEAD_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*$")
CHECK_RE = re.compile(r"^(\s*)[-*]\s*\[([ xX])\]\s*(.*?)\s*$")
BULLET_RE = re.compile(r"^\s*[-*]\s+(.*?)\s*$")
META_RE = re.compile(r"^\s*[-*]\s*\*\*(.+?)\*\*:?\s*(.*?)\s*$")
BOLD_BLOCK_RE = re.compile(r"^\s*(?:[-*]\s*)?\*\*(.+?)\*\*:?\s*(.*?)\s*$")
ENTRY_RE = re.compile(
    r"^###\s+(\d{4}-\d{2}-\d{2})(?:[ T]+(\d{1,2}:\d{2}))?\s*(?:[—–-]\s*)?(.*?)\s*$"
)
DATE_FILE_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})\.md$")
MD_LINK_RE = re.compile(r"\[([^\]]+)\]\((https?://[^)\s]+)\)")
URL_RE = re.compile(r"https?://[^\s)\]>`\"']+")
APP_HEAD_RE = re.compile(r"^###\s+(.+?)\s+[—–-]\s+(.+?)\s*$")
APP_FIELD_RE = re.compile(r"\*\*([^*]+?)\*\*:?\s*(.*?)(?=\s*·\s*\*\*|$)")
JOURNAL_ENTRY_RE = re.compile(r"^##\s+(\d{1,2}:\d{2})\s*(?:[—–-]\s*)?(.*?)\s*$")
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9._-]*$")
MILESTONE_RE = re.compile(r"^\*{0,2}([A-Za-z]?\d+)\*{0,2}\s*[—–:-]\s*(.*)$")

MONTHS = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]


# ---------------------------------------------------------------- utilities

def today_str():
    return datetime.date.today().isoformat()


def now_hm():
    return datetime.datetime.now().strftime("%H:%M")


def read(path):
    try:
        return Path(path).read_text(encoding="utf-8")
    except Exception:
        return ""


def write(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if text and not text.endswith("\n"):
        text += "\n"
    path.write_text(text, encoding="utf-8")


def nlines(text):
    return len(text.splitlines())


def slugify(name):
    s = (name or "").strip().lower()
    s = re.sub(r"[^a-z0-9]+", "-", s)
    s = re.sub(r"^-+|-+$", "", s)
    return s


def safe_slug(slug):
    slug = (slug or "").strip()
    if not SLUG_RE.match(slug) or ".." in slug or "/" in slug:
        raise ApiError("bad slug: %r" % slug)
    return slug


def clean_inline(text):
    """Strip light markdown decoration from a cell / heading."""
    t = (text or "").strip()
    t = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", t)
    t = t.replace("`", "")
    t = re.sub(r"\*\*(.*?)\*\*", r"\1", t)
    t = re.sub(r"(?<!\w)_(.+?)_(?!\w)", r"\1", t)
    return t.strip()


def is_placeholder(value):
    v = (value or "").strip()
    if not v:
        return True
    if v.startswith("<") and v.endswith(">"):
        return True
    if v.lower() in ("_none_", "_none yet_", "_empty_", "(none)", "tbd"):
        return True
    if v.lower().startswith("one-paragraph brief"):
        return True
    if v.lower().startswith("things any session"):
        return True
    if v.lower().startswith("important files"):
        return True
    return False


def is_row_placeholder(name):
    """Table-row variant: clean_inline() turns "_none yet_" into "none yet"."""
    return is_placeholder(name) or (name or "").strip().lower() in ("none", "none yet", "empty")


def depl(value):
    """De-placeholder a scalar value."""
    return "" if is_placeholder(value) else value.strip()


def long_date(iso):
    try:
        d = datetime.date.fromisoformat(iso)
    except Exception:
        return iso
    return "%s, %d %s %d" % (d.strftime("%A"), d.day, MONTHS[d.month - 1], d.year)


class ApiError(Exception):
    pass


# ---------------------------------------------------------------- md helpers

def heading_index(lines, title_pattern, level=None, start=0):
    rx = re.compile(title_pattern, re.I)
    for i in range(start, len(lines)):
        m = HEAD_RE.match(lines[i])
        if not m:
            continue
        if level is not None and len(m.group(1)) != level:
            continue
        if rx.search(m.group(2).strip()):
            return i
    return -1


def section_end(lines, idx):
    m = HEAD_RE.match(lines[idx]) if 0 <= idx < len(lines) else None
    level = len(m.group(1)) if m else 2
    for i in range(idx + 1, len(lines)):
        h = HEAD_RE.match(lines[i])
        if h and len(h.group(1)) <= level:
            return i
        if lines[i].strip() in ("---", "***", "___"):
            return i
    return len(lines)


def section_body(lines, title_pattern, level=None):
    idx = heading_index(lines, title_pattern, level)
    if idx < 0:
        return []
    return lines[idx + 1:section_end(lines, idx)]


def strip_italic_note(body):
    """Drop a leading _italic explanatory note_ (possibly multi-line)."""
    out = list(body)
    while out and not out[0].strip():
        out.pop(0)
    if out and out[0].lstrip().startswith("_"):
        i = 0
        while i < len(out):
            if out[i].rstrip().endswith("_"):
                i += 1
                break
            i += 1
        out = out[i:]
    return out


def section_bullets(lines, title_pattern):
    """Non-empty content lines of a section, bullets unwrapped."""
    out = []
    for ln in strip_italic_note(section_body(lines, title_pattern)):
        if not ln.strip():
            continue
        m = BULLET_RE.match(ln)
        val = m.group(1) if m else ln.strip()
        if is_placeholder(val):
            continue
        out.append(val)
    return out


def table_rows(lines, start, end):
    """[(line_index, [cells])] for the markdown table inside a line range."""
    rows = []
    for i in range(start, min(end, len(lines))):
        ln = lines[i].strip()
        if not ln.startswith("|"):
            continue
        cells = [c.strip() for c in ln.strip("|").split("|")]
        if not cells:
            continue
        if all(re.fullmatch(r":?-{2,}:?", c or "-") for c in cells if c):
            continue
        head = clean_inline(cells[0]).lower()
        if head in ("project", "track", "name", "topic"):
            continue
        rows.append((i, cells))
    return rows


# ---------------------------------------------------------------- NEXUS.md

def parse_nexus(text):
    lines = text.split("\n")
    out = {"projects": [], "tracks": [], "archived": []}

    def grab(title_pattern, key, date_key):
        idx = heading_index(lines, title_pattern)
        if idx < 0:
            return
        for _, cells in table_rows(lines, idx + 1, section_end(lines, idx)):
            name = clean_inline(cells[0])
            if is_row_placeholder(name):
                continue
            rec = {
                "name": name,
                "slug": name if SLUG_RE.match(name) else slugify(name),
                "status": clean_inline(cells[1]) if len(cells) > 1 else "",
                date_key: clean_inline(cells[2]) if len(cells) > 2 else "",
            }
            out[key].append(rec)

    grab(r"^Active projects", "projects", "last")
    grab(r"^Learning tracks", "tracks", "last")
    grab(r"^Recently archived", "archived", "date")
    return out


def nexus_lookup(nx, key, slug):
    for rec in nx.get(key, []):
        if rec["slug"] == slug:
            return rec
    return {}


# ---------------------------------------------------------------- parsers

def parse_brief(text, slug):
    lines = text.split("\n")
    title = slug
    for ln in lines:
        m = re.match(r"^#\s+(.*)$", ln)
        if m:
            t = clean_inline(m.group(1))
            if not is_placeholder(t):
                title = t
            break

    quote = []
    for i, ln in enumerate(lines):
        if ln.lstrip().startswith(">"):
            j = i
            while j < len(lines) and (lines[j].lstrip().startswith(">") or
                                      (quote and not lines[j].strip() and False)):
                quote.append(re.sub(r"^\s*>\s?", "", lines[j]).rstrip())
                j += 1
            break
    what = "\n".join(quote).strip()
    if is_placeholder(what):
        what = ""

    meta = {}
    for ln in lines:
        m = META_RE.match(ln)
        if m:
            meta[clean_inline(m.group(1)).rstrip(":").lower()] = m.group(2).strip()

    paths = section_bullets(lines, r"^Key paths")
    constraints = section_bullets(lines, r"^Constraints")

    return {
        "title": title,
        "what": what,
        "code": depl(meta.get("code", "")),
        "stack": depl(meta.get("stack", "")),
        "started": depl(meta.get("started", "")),
        "paths": "\n".join(paths),
        "constraints": "\n".join(constraints),
    }


def extract_links(text):
    """Clickable tool links from a brief (CLAUDE.md): [label](url) links first,
    then bare URLs, labeled by the bullet text in front of them."""
    out, seen = [], set()
    for ln in text.split("\n"):
        for m in MD_LINK_RE.finditer(ln):
            url = m.group(2).rstrip(".,;")
            if url in seen:
                continue
            seen.add(url)
            label = clean_inline(m.group(1)).strip()
            if not label or re.match(r"^https?://", label):
                prefix = clean_inline(ln[:m.start()])
                prefix = re.sub(r"^[-*>\s]+", "", prefix).strip().rstrip(":—·-").strip()
                label = prefix or re.sub(r"^https?://", "", url)
            out.append({"label": label[:48], "url": url})
        stripped = MD_LINK_RE.sub("", ln)
        for m in URL_RE.finditer(stripped):
            url = m.group(0).rstrip(".,;")
            if url in seen:
                continue
            seen.add(url)
            prefix = clean_inline(stripped[:m.start()])
            prefix = re.sub(r"^[-*>\s]+", "", prefix).strip().rstrip(":—·-").strip()
            label = prefix[:48] if prefix else re.sub(r"^https?://", "", url)
            out.append({"label": label, "url": url})
    return out


def parse_plan(text):
    lines = text.split("\n")
    idx = heading_index(lines, r"^Milestones")
    if idx >= 0:
        lo, hi = idx + 1, section_end(lines, idx)
    else:
        lo, hi = 0, len(lines)
    items = []
    for i in range(lo, hi):
        m = CHECK_RE.match(lines[i])
        if not m:
            continue
        raw = m.group(3).strip()
        phase, title = "", raw
        mm = MILESTONE_RE.match(raw)
        if mm:
            phase, title = mm.group(1), mm.group(2).strip()
        note_parts = []
        j = i + 1
        while j < hi:
            nxt = lines[j]
            if not nxt.strip():
                break
            if CHECK_RE.match(nxt) or HEAD_RE.match(nxt):
                break
            if nxt.startswith("  ") or nxt.startswith("\t"):
                note_parts.append(nxt.strip().lstrip("-* ").strip())
                j += 1
                continue
            break
        if not title and not note_parts:
            continue  # untouched template placeholder
        items.append({
            "title": title,
            "note": " ".join(note_parts),
            "phase": phase,
            "done": m.group(2).lower() == "x",
            "line": i,
        })
    return {
        "items": items,
        "goal": "\n".join(x for x in strip_italic_note(section_body(lines, r"^Goal")) if x.strip()),
        "approach": "\n".join(x for x in strip_italic_note(section_body(lines, r"^Approach")) if x.strip()),
    }


TODO_GROUPS = ["now", "next", "later", "done"]


def parse_todo(text):
    lines = text.split("\n")
    out = {g: [] for g in TODO_GROUPS}
    for g in TODO_GROUPS:
        idx = heading_index(lines, r"^%s\b" % g)
        if idx < 0:
            continue
        for i in range(idx + 1, section_end(lines, idx)):
            m = CHECK_RE.match(lines[i])
            if not m:
                continue
            txt = m.group(3).strip()
            if is_placeholder(txt):
                continue
            out[g].append({"text": txt, "done": m.group(2).lower() == "x", "line": i})
    return out


def parse_trajectory(text):
    lines = text.split("\n")
    current = []
    for ln in strip_italic_note(section_body(lines, r"^Current state")):
        if not ln.strip():
            continue
        m = BULLET_RE.match(ln)
        current.append(m.group(1) if m else ln.strip())

    log_idx = heading_index(lines, r"^Log", level=2)
    scan_from = log_idx + 1 if log_idx >= 0 else 0

    entries = []
    heads = [i for i in range(scan_from, len(lines))
             if HEAD_RE.match(lines[i]) and len(HEAD_RE.match(lines[i]).group(1)) == 3]
    for n, i in enumerate(heads):
        end = heads[n + 1] if n + 1 < len(heads) else len(lines)
        for k in range(i + 1, end):
            h = HEAD_RE.match(lines[k])
            if h and len(h.group(1)) <= 2:
                end = k
                break
        head = lines[i]
        m = ENTRY_RE.match(head)
        if m:
            date, time, goal = m.group(1), m.group(2) or "", m.group(3).strip()
        else:
            raw = HEAD_RE.match(head).group(2).strip()
            dm = re.search(r"\d{4}-\d{2}(?:-\d{2})?", raw)
            if not dm:
                continue
            date, time, goal = dm.group(0), "", raw
        blocks = []
        loose = []
        for k in range(i + 1, end):
            ln = lines[k]
            if not ln.strip():
                continue
            bm = BOLD_BLOCK_RE.match(ln)
            if bm:
                label = clean_inline(bm.group(1)).rstrip(":").strip()
                rest = bm.group(2).strip()
                blocks.append({"label": label, "lines": [rest] if rest else []})
                continue
            bl = BULLET_RE.match(ln)
            val = bl.group(1).strip() if bl else ln.strip()
            if not val:
                continue
            if blocks:
                blocks[-1]["lines"].append(val)
            else:
                loose.append(val)
        if loose:
            blocks.insert(0, {"label": "Notes", "lines": loose})
        entries.append({"date": date, "time": time, "goal": goal, "blocks": blocks})
    return {"current": current, "entries": entries, "lines": nlines(text)}


def parse_journal_day(path, date):
    text = read(path)
    lines = text.split("\n")
    notes = []
    for i, ln in enumerate(lines):
        m = JOURNAL_ENTRY_RE.match(ln)
        if not m:
            continue
        body = [m.group(2).strip()]
        for j in range(i + 1, len(lines)):
            if HEAD_RE.match(lines[j]):
                break
            body.append(lines[j].rstrip())
        text_val = "\n".join(body).strip()
        if not text_val:
            continue
        notes.append({"time": m.group(1), "text": text_val})
    return {"date": date, "long": long_date(date), "notes": notes, "raw": text}


# ------------------------------------------------------------ applications

DEFAULT_STATUSES = ["draft", "applied", "screen", "interviewing", "offer",
                    "rejected", "ghosted", "abandoned"]
ACTIVE_STATUSES = ("draft", "applied", "screen", "interviewing", "offer")


def _comment_lines(lines):
    """Indices of lines inside <!-- --> HTML comment blocks."""
    out = set()
    depth = 0
    for i, ln in enumerate(lines):
        opens, closes = ln.count("<!--"), ln.count("-->")
        if depth > 0 or opens > closes:
            out.add(i)
        depth = max(0, depth + opens - closes)
    return out


def find_applications():
    for kind, base in (("project", ROOT / "projects"), ("learning", ROOT / "learning")):
        for folder in list_dirs(base):
            path = folder / "APPLICATIONS.md"
            if path.exists():
                return kind, folder.name, path
    return None


def parse_applications(text):
    lines = text.split("\n")
    commented = _comment_lines(lines)

    head_blob = []
    for ln in lines:
        if ln.startswith("## "):
            break
        head_blob.append(ln)
    vocab = []
    for v in re.findall(r"`([a-z][a-z-]*)`", " ".join(head_blob)):
        if v not in vocab:
            vocab.append(v)
    if not vocab:
        vocab = list(DEFAULT_STATUSES)

    board = []
    bidx = heading_index(lines, r"^Status board")
    if bidx >= 0:
        for i, cells in table_rows(lines, bidx + 1, section_end(lines, bidx)):
            company = clean_inline(cells[0])
            if not company or company.lower() == "company" or is_placeholder(company):
                continue
            board.append({
                "line": i,
                "company": company,
                "role": clean_inline(cells[1]) if len(cells) > 1 else "",
                "applied": clean_inline(cells[2]) if len(cells) > 2 else "",
                "status": (clean_inline(cells[3]) if len(cells) > 3 else "").lower(),
                "next": clean_inline(cells[4]) if len(cells) > 4 else "",
            })

    heads = [i for i, ln in enumerate(lines)
             if i not in commented and re.match(r"^###\s+", ln)]
    details = []
    for n, i in enumerate(heads):
        end = heads[n + 1] if n + 1 < len(heads) else len(lines)
        for k in range(i + 1, end):
            h = HEAD_RE.match(lines[k])
            if k not in commented and h and len(h.group(1)) <= 2:
                end = k
                break
        m = APP_HEAD_RE.match(lines[i])
        if m:
            company, role = clean_inline(m.group(1)), clean_inline(m.group(2))
        else:
            company, role = clean_inline(HEAD_RE.match(lines[i]).group(2)), ""
        det = {"company": company, "role": role, "headLine": i,
               "fields": {}, "timeline": [], "tlLine": -1, "statusLine": -1}
        label = ""
        for k in range(i + 1, end):
            if k in commented:
                continue
            ln = lines[k]
            if not ln.strip():
                label = ""
                continue
            sub = re.match(r"^\s{2,}[-*]\s+(.*)$", ln)
            if sub and label == "timeline":
                det["timeline"].append(clean_inline(sub.group(1)))
                det["tlLine"] = k
                continue
            if re.match(r"^[-*]\s*\*\*", ln):
                pairs = [(pm.group(1).rstrip(":").strip().lower(),
                          pm.group(2).strip().rstrip("·").strip())
                         for pm in APP_FIELD_RE.finditer(ln)]
                for lab, val in pairs:
                    det["fields"][lab] = val
                if pairs:
                    label = pairs[-1][0]
                    if any(l == "status" for l, _ in pairs):
                        det["statusLine"] = k
                    if label == "timeline":
                        det["tlLine"] = k
                continue
            if label and label != "timeline":
                det["fields"][label] = (det["fields"].get(label, "") + " " + ln.strip()).strip()
        details.append(det)

    def key(c, r):
        return (c.strip().lower(), r.strip().lower())

    def as_app(company, role, applied, status, next_action, f, timeline, has_detail):
        link = ""
        lm = URL_RE.search(f.get("link", ""))
        if lm:
            link = lm.group(0).rstrip(".,;")
        return {
            "company": company, "role": role,
            "applied": depl(applied) if applied not in ("—", "-") else "",
            "status": (status or "draft").lower(),
            "next": next_action,
            "link": link,
            "location": clean_inline(f.get("location", "")),
            "comp": clean_inline(f.get("comp", "")),
            "resume": clean_inline(f.get("resume", "")),
            "jd": clean_inline(f.get("jd coverage", "")),
            "contacts": clean_inline(f.get("contacts", "")),
            "notes": clean_inline(f.get("notes", "")),
            "timeline": timeline,
            "detail": has_detail,
        }

    dmap = {key(d["company"], d["role"]): d for d in details}
    apps, seen = [], set()
    for row in board:
        d = dmap.get(key(row["company"], row["role"]))
        f = d["fields"] if d else {}
        apps.append(as_app(row["company"], row["role"],
                           row["applied"] or f.get("applied", ""),
                           row["status"] or f.get("status", ""),
                           row["next"], f, d["timeline"] if d else [], bool(d)))
        seen.add(key(row["company"], row["role"]))
    for d in details:
        if key(d["company"], d["role"]) in seen:
            continue
        f = d["fields"]
        apps.append(as_app(d["company"], d["role"], f.get("applied", ""),
                           f.get("status", ""), "", f, d["timeline"], True))

    counts = {}
    for a in apps:
        counts[a["status"]] = counts.get(a["status"], 0) + 1
    active = sum(1 for a in apps if a["status"] in ACTIVE_STATUSES)
    return {"statuses": vocab, "board": board, "details": details,
            "apps": apps, "counts": counts, "active": active}


def load_applications():
    hit = find_applications()
    if not hit:
        return {"present": False, "kind": "project", "slug": "", "file": "", "raw": "",
                "statuses": DEFAULT_STATUSES, "apps": [], "counts": {}, "active": 0}
    kind, slug, path = hit
    text = read(path)
    p = parse_applications(text)
    return {"present": True, "kind": kind, "slug": slug,
            "file": str(path.relative_to(ROOT)), "raw": text,
            "statuses": p["statuses"], "apps": p["apps"],
            "counts": p["counts"], "active": p["active"]}


# ---------------------------------------------------------------- git

def git(*args):
    try:
        r = subprocess.run(
            ["git", "-C", str(ROOT)] + list(args),
            capture_output=True, text=True, timeout=25,
        )
        return r.returncode, (r.stdout or "").strip(), (r.stderr or "").strip()
    except Exception as exc:  # git missing, timeout, ...
        return 1, "", str(exc)


def git_commit(message):
    """Stage everything and commit. Returns a warning string or ''."""
    if not (ROOT / ".git").exists():
        return "not a git repo — changes written but not committed"
    code, _, err = git("add", "-A")
    if code != 0:
        return "git add failed: %s" % err
    code, out, err = git("commit", "-m", message)
    if code != 0:
        blob = (out + " " + err).lower()
        if "nothing to commit" in blob or "no changes added" in blob:
            return "nothing to commit"
        return "git commit failed: %s" % (err or out)
    return ""


def git_info():
    info = {"commits": 0, "last": "", "clean": True, "log": [], "branch": "", "remote": None}
    if not (ROOT / ".git").exists():
        info["last"] = "no git repo at %s" % ROOT
        return info
    code, out, _ = git("rev-list", "--count", "HEAD")
    if code == 0 and out.isdigit():
        info["commits"] = int(out)
    code, out, _ = git("log", "--oneline", "-n", "60")
    if code == 0 and out:
        for ln in out.split("\n"):
            parts = ln.split(" ", 1)
            info["log"].append({"hash": parts[0], "subject": parts[1] if len(parts) > 1 else ""})
        info["last"] = info["log"][0]["subject"]
    code, out, _ = git("status", "--porcelain")
    info["clean"] = (code == 0 and out == "")
    code, out, _ = git("rev-parse", "--abbrev-ref", "HEAD")
    if code == 0:
        info["branch"] = out
    code, out, _ = git("remote")
    if code == 0 and out:
        info["remote"] = out.split("\n")[0]
    return info


# ---------------------------------------------------------------- entities

def entity_dir(kind, slug):
    base = ROOT / ("learning" if kind == "learning" else "projects")
    return base / safe_slug(slug)


def list_dirs(path):
    try:
        return sorted([p for p in Path(path).iterdir() if p.is_dir() and not p.name.startswith(".")],
                      key=lambda p: p.name)
    except Exception:
        return []


def load_entity(kind, folder, nx):
    slug = folder.name
    raw = {
        "brief": read(folder / "CLAUDE.md"),
        "plan": read(folder / "PLAN.md"),
        "todo": read(folder / "TODO.md"),
        "trajectory": read(folder / "TRAJECTORY.md"),
    }
    brief = parse_brief(raw["brief"], slug)
    plan = parse_plan(raw["plan"])
    todo = parse_todo(raw["todo"])
    traj = parse_trajectory(raw["trajectory"])
    row = nexus_lookup(nx, "tracks" if kind == "learning" else "projects", slug)

    status = row.get("status") or (traj["current"][0] if traj["current"] else "")
    if not status:
        status = brief["what"].split("\n")[0][:120] if brief["what"] else "No status recorded yet."
    last = row.get("last") or (traj["entries"][0]["date"] if traj["entries"] else brief.get("started", ""))
    if not last:
        try:
            last = datetime.date.fromtimestamp(folder.stat().st_mtime).isoformat()
        except Exception:
            last = ""

    low = status.lower()
    stage = "paused" if ("paused" in low or "parked" in low or "on hold" in low) else "active"

    files = sorted([p.name for p in folder.iterdir() if p.is_file() and not p.name.startswith(".")]) \
        if folder.exists() else []

    done_ms = len([m for m in plan["items"] if m["done"]])
    open_tasks = len(todo["now"]) + len(todo["next"]) + len(todo["later"])

    return {
        "kind": kind,
        "slug": slug,
        "title": brief["title"] or slug,
        "status": status,
        "stage": stage,
        "last": last,
        "codePath": brief["code"] or "no code path recorded",
        "brief": {
            "what": brief["what"], "stack": brief["stack"], "paths": brief["paths"],
            "constraints": brief["constraints"], "code": brief["code"], "started": brief["started"],
        },
        "links": extract_links(raw["brief"])[:6],
        "plan": plan,
        "todo": todo,
        "trajectory": traj,
        "raw": raw,
        "files": files,
        "counts": {
            "open": open_tasks,
            "done": len(todo["done"]),
            "milestones": len(plan["items"]),
            "milestonesDone": done_ms,
            "entries": len(traj["entries"]),
            "trajectoryLines": traj["lines"],
            "currentLines": len(traj["current"]),
        },
        "hasPlan": bool(raw["plan"].strip()),
    }


def order_by_index(entities, index_rows):
    """NEXUS.md row order first, then anything else alphabetically."""
    by_slug = {e["slug"]: e for e in entities}
    out = []
    for row in index_rows:
        e = by_slug.pop(row["slug"], None)
        if e:
            out.append(e)
    out.extend(by_slug[s] for s in sorted(by_slug))
    return out


def load_archived(nx):
    rows = {r["slug"]: r for r in nx.get("archived", [])}
    out = []
    for folder in list_dirs(ROOT / "archive"):
        slug = folder.name
        row = rows.pop(slug, {})
        traj = parse_trajectory(read(folder / "TRAJECTORY.md"))
        brief = parse_brief(read(folder / "CLAUDE.md"), slug)
        status = row.get("status") or (traj["current"][0] if traj["current"] else "") or \
            (brief["what"].split("\n")[0][:120] if brief["what"] else "Archived.")
        date = row.get("date") or ""
        if not date:
            try:
                date = datetime.date.fromtimestamp(folder.stat().st_mtime).isoformat()
            except Exception:
                date = ""
        out.append({"slug": slug, "status": status, "date": date, "present": True,
                    "title": brief["title"] or slug})
    for slug, row in rows.items():
        out.append({"slug": slug, "status": row.get("status", ""), "date": row.get("date", ""),
                    "present": False, "title": slug})
    out.sort(key=lambda a: (a["date"] or "", a["slug"]), reverse=True)
    return out


def load_journal():
    days = []
    folder = ROOT / "journal"
    if folder.exists():
        for p in sorted(folder.iterdir(), reverse=True):
            m = DATE_FILE_RE.match(p.name)
            if not m or not p.is_file():
                continue
            days.append(parse_journal_day(p, m.group(1)))
    return days


def wiring_state():
    """How Nexus is wired into Claude Code: the nexus plugin, its hooks and skills.
    The dashboard ships inside the plugin, so HERE.parent is the plugin root."""
    rows = []

    def add(path, note, ok, partial=False):
        rows.append({
            "path": path, "note": note,
            "state": "live" if ok else ("syntax only" if partial else "missing"),
            "ok": bool(ok), "partial": bool(partial),
        })

    plugin_root = HERE.parent
    manifest = {}
    try:
        manifest = json.loads(read(plugin_root / ".claude-plugin" / "plugin.json") or "{}")
    except Exception:
        manifest = {}
    # The plugin may be installed in any Claude Code profile (~/.claude, or a local-model
    # profile such as ~/.claude-local). Report every profile that has it.
    profiles = []
    env_dir = os.environ.get("CLAUDE_CONFIG_DIR")
    if env_dir:
        profiles.append(Path(env_dir).expanduser())
    profiles += sorted(p for p in Path.home().glob(".claude*") if p.is_dir() and p not in profiles)
    found = []
    for prof in profiles:
        try:
            reg = json.loads(read(prof / "plugins" / "installed_plugins.json") or "{}")
        except Exception:
            continue
        for key, entries in (reg.get("plugins") or {}).items():
            if key.split("@")[0] == "nexus" and entries:
                found.append("~/" + prof.name + " (" + entries[0].get("version", "?") + ")")
                break
    if found:
        add("plugin · nexus " + (manifest.get("version") or ""),
            "Installed in " + ", ".join(found) + ".", True)
    else:
        add("plugin · nexus",
            "Not found in any Claude Code profile's installed plugins. Running from a local copy?",
            False, partial=bool(manifest))

    hooks = {}
    try:
        hooks = (json.loads(read(plugin_root / "hooks" / "hooks.json") or "{}").get("hooks") or {})
    except Exception:
        hooks = {}
    for event, note in (
            ("SessionStart", "Loads the Nexus protocol and NEXUS.md into every session."),
            ("PreCompact", "Reminds Claude to checkpoint before context compacts."),
            ("PostToolUse", "Logs which session touched which project (.sessions.log).")):
        add("hook · " + event, note if hooks.get(event) else "Missing from hooks/hooks.json.",
            bool(hooks.get(event)))

    skills = sorted(p.parent.name for p in (plugin_root / "skills").glob("*/SKILL.md"))
    add("skills",
        ("/nexus:" + ", /nexus:".join(skills)) if skills else "No skills found in the plugin.",
        bool(skills))

    add("~/nexus · git",
        "Workspace is a git repo: every change is a commit you can undo." if (ROOT / ".git").exists()
        else "Workspace isn't a git repo — run /nexus:onboard or git init it.",
        (ROOT / ".git").exists())
    return rows


def load_sessions_log():
    """Parse .sessions.log (written by the PostToolUse hook) into
    {(kind, slug): {"ids": [newest-first distinct], "lastId", "lastSeen", "count"}}.
    Log lines: '<iso-ts> <session_id> <projects|learning> <slug>'. Lenient."""
    out = {}
    try:
        for line in read(ROOT / ".sessions.log").splitlines():
            parts = line.split()
            if len(parts) != 4:
                continue
            ts, sid, log_kind, slug = parts
            kind = "learning" if log_kind == "learning" else "project"
            rec = out.setdefault((kind, slug), {"ids": [], "lastId": "", "lastSeen": "", "count": 0})
            if sid in rec["ids"]:
                rec["ids"].remove(sid)
            rec["ids"].insert(0, sid)
            if ts >= rec["lastSeen"]:
                rec["lastSeen"] = ts
                rec["lastId"] = sid
    except Exception:
        pass
    for rec in out.values():
        rec["count"] = len(rec["ids"])
        rec["ids"] = rec["ids"][:8]
        rec["lastSeen"] = rec["lastSeen"][:10]
    return out


def build_state():
    warnings = []
    nexus_raw = read(ROOT / "NEXUS.md")
    nx = parse_nexus(nexus_raw)
    smap = load_sessions_log()

    projects, tracks = [], []
    for kind, holder in (("project", projects), ("learning", tracks)):
        base = ROOT / ("learning" if kind == "learning" else "projects")
        for folder in list_dirs(base):
            try:
                ent = load_entity(kind, folder, nx)
                ent["sessions"] = smap.get((kind, ent["slug"]),
                                           {"ids": [], "lastId": "", "lastSeen": "", "count": 0})
                holder.append(ent)
            except Exception as exc:
                warnings.append("failed to read %s: %s" % (folder, exc))

    projects = order_by_index(projects, nx["projects"])
    tracks = order_by_index(tracks, nx["tracks"])

    user_raw = read(ROOT / "USER.md")
    rules_raw = read(ROOT / "RULES.md")
    router_raw = read(HERE.parent / "scripts" / "session-start.sh")

    return {
        "root": str(ROOT),
        "today": today_str(),
        "now": now_hm(),
        "nexus": {"raw": nexus_raw, "lines": nlines(nexus_raw), "cap": NEXUS_CAP},
        "user": {"raw": user_raw, "lines": nlines(user_raw), "cap": USER_CAP},
        "rules": {"raw": rules_raw, "lines": nlines(rules_raw)},
        "projects": projects,
        "tracks": tracks,
        "archived": load_archived(nx),
        "applications": load_applications(),
        "journal": load_journal(),
        "git": git_info(),
        "wiring": wiring_state(),
        "caps": {"nexus": NEXUS_CAP, "current": CURRENT_CAP,
                 "trajectory": TRAJECTORY_CAP, "user": USER_CAP},
        "context": {
            "routerLines": nlines(router_raw),
            "routerPath": "scripts/session-start.sh",
            "nexusLines": nlines(nexus_raw),
        },
        "warnings": warnings,
    }


# ---------------------------------------------------------------- NEXUS.md writes

ACTIVE_HEADER = ["| Project | Status (one line) | Last touched |",
                 "|---------|-------------------|--------------|"]
TRACK_HEADER = ["| Track | Status (one line) | Last touched |",
                "|-------|-------------------|--------------|"]
ARCHIVE_HEADER = ["| Project | Status (one line) | Archived |",
                  "|---------|-------------------|----------|"]


def _table_section(lines, title_pattern, title, header):
    """Return (heading_idx, end_idx), creating the section/header if missing."""
    idx = heading_index(lines, title_pattern)
    if idx < 0:
        anchor = heading_index(lines, r"^Recently archived")
        if anchor < 0:
            anchor = len(lines)
        block = ["## " + title, ""] + header + [""]
        lines[anchor:anchor] = block
        idx = anchor
    end = section_end(lines, idx)
    has_header = any(lines[i].strip().startswith("|") for i in range(idx + 1, end))
    if not has_header:
        pos = idx + 1
        while pos < end and not lines[pos].strip():
            pos += 1
        lines[pos:pos] = header
        end += len(header)
    return idx, section_end(lines, idx)


def _cell(v):
    return (v or "").replace("|", "\\|").replace("\n", " ").strip()


def nexus_upsert_row(lines, kind, slug, status=None, last=None):
    if kind == "learning":
        idx, end = _table_section(lines, r"^Learning tracks", "Learning tracks", TRACK_HEADER)
    else:
        idx, end = _table_section(lines, r"^Active projects", "Active projects", ACTIVE_HEADER)
    rows = table_rows(lines, idx + 1, end)
    placeholder = None
    for i, cells in rows:
        name = clean_inline(cells[0])
        if is_row_placeholder(name):
            placeholder = i
            continue
        if (name if SLUG_RE.match(name) else slugify(name)) == slug:
            new = [cells[0]]
            new.append(_cell(status) if status is not None else (cells[1] if len(cells) > 1 else ""))
            new.append(_cell(last) if last is not None else (cells[2] if len(cells) > 2 else ""))
            lines[i] = "| " + " | ".join(new) + " |"
            return
    row = "| %s | %s | %s |" % (slug, _cell(status or ""), _cell(last or today_str()))
    if placeholder is not None:
        lines[placeholder] = row
        return
    insert_at = rows[-1][0] + 1 if rows else None
    if insert_at is None:
        insert_at = idx + 1
        while insert_at < len(lines) and not lines[insert_at].strip().startswith("|"):
            insert_at += 1
        while insert_at < len(lines) and lines[insert_at].strip().startswith("|"):
            insert_at += 1
    lines.insert(insert_at, row)


def nexus_remove_row(lines, kind, slug):
    """Remove a row; returns its (status, last) if found."""
    title = r"^Learning tracks" if kind == "learning" else r"^Active projects"
    idx = heading_index(lines, title)
    if idx < 0:
        return None
    end = section_end(lines, idx)
    rows = table_rows(lines, idx + 1, end)
    found = None
    for i, cells in rows:
        name = clean_inline(cells[0])
        if is_row_placeholder(name):
            continue
        if (name if SLUG_RE.match(name) else slugify(name)) == slug:
            found = (clean_inline(cells[1]) if len(cells) > 1 else "",
                     clean_inline(cells[2]) if len(cells) > 2 else "")
            del lines[i]
            break
    if found is not None:
        end = section_end(lines, idx)
        if not [r for r in table_rows(lines, idx + 1, end)
                if not is_row_placeholder(clean_inline(r[1][0]))]:
            # restore the "_none yet_" placeholder so the file keeps its shape
            insert_at = idx + 1
            last_pipe = None
            for i in range(idx + 1, section_end(lines, idx)):
                if lines[i].strip().startswith("|"):
                    last_pipe = i
            if last_pipe is not None:
                lines.insert(last_pipe + 1, "| _none yet_ | | |")
            else:
                lines.insert(insert_at, "| _none yet_ | | |")
    return found


def nexus_archive_row(lines, slug, status, date, remove=False):
    idx = heading_index(lines, r"^Recently archived")
    if idx < 0:
        lines.extend(["", "## Recently archived", ""] + ARCHIVE_HEADER)
        idx = heading_index(lines, r"^Recently archived")
    end = section_end(lines, idx)
    body_has_table = any(lines[i].strip().startswith("|") for i in range(idx + 1, end))
    if not body_has_table:
        # replace a "_none_" placeholder body with a table
        del lines[idx + 1:end]
        lines[idx + 1:idx + 1] = [""] + ARCHIVE_HEADER
        end = section_end(lines, idx)

    rows = table_rows(lines, idx + 1, end)
    for i, cells in list(rows):
        name = clean_inline(cells[0])
        if is_row_placeholder(name) or (name if SLUG_RE.match(name) else slugify(name)) == slug:
            del lines[i]
            rows = table_rows(lines, idx + 1, section_end(lines, idx))
    if remove:
        end = section_end(lines, idx)
        if not table_rows(lines, idx + 1, end):
            del lines[idx + 1:end]
            lines[idx + 1:idx + 1] = ["", "_none_"]
        return

    end = section_end(lines, idx)
    header_end = idx + 1
    for i in range(idx + 1, end):
        if lines[i].strip().startswith("|"):
            header_end = i + 1
    rows = table_rows(lines, idx + 1, end)
    insert_at = rows[0][0] if rows else header_end
    lines.insert(insert_at, "| %s | %s | %s |" % (slug, _cell(status), _cell(date)))

    # keep at most 5 archived rows
    rows = table_rows(lines, idx + 1, section_end(lines, idx))
    for i, _cells in reversed(rows[5:]):
        del lines[i]


def edit_nexus(fn):
    path = ROOT / "NEXUS.md"
    lines = read(path).split("\n")
    if not lines or not any(l.strip() for l in lines):
        lines = ["# Nexus — Dashboard", "", "## Active projects", ""] + ACTIVE_HEADER + \
                ["| _none yet_ | | |", "", "## Learning tracks", ""] + TRACK_HEADER + \
                ["| _none yet_ | | |", "", "## Recently archived", "", "_none_", ""]
    fn(lines)
    while lines and not lines[-1].strip():
        lines.pop()
    write(path, "\n".join(lines))


# ---------------------------------------------------------------- file writes

def locate_line(lines, line_no, text):
    if isinstance(line_no, int) and 0 <= line_no < len(lines):
        m = CHECK_RE.match(lines[line_no])
        if m and m.group(3).strip() == (text or "").strip():
            return line_no
    for i, ln in enumerate(lines):
        m = CHECK_RE.match(ln)
        if m and m.group(3).strip() == (text or "").strip():
            return i
    return -1


def ensure_section(lines, title, pattern=None):
    idx = heading_index(lines, pattern or (r"^%s\b" % re.escape(title)))
    if idx >= 0:
        return idx
    while lines and not lines[-1].strip():
        lines.pop()
    lines.extend(["", "## " + title])
    return len(lines) - 1


def append_to_section(lines, title, item_line, pattern=None):
    idx = ensure_section(lines, title, pattern)
    end = section_end(lines, idx)
    # replace an empty checkbox placeholder if present
    for i in range(idx + 1, end):
        m = CHECK_RE.match(lines[i])
        if m and not m.group(3).strip():
            lines[i] = item_line
            return
    insert_at = idx + 1
    for i in range(idx + 1, end):
        if lines[i].strip():
            insert_at = i + 1
    lines.insert(insert_at, item_line)


def section_title_at(lines, index):
    for i in range(index, -1, -1):
        m = HEAD_RE.match(lines[i])
        if m:
            return m.group(2).strip()
    return ""


def todo_toggle(kind, slug, line_no, text):
    path = entity_dir(kind, slug) / "TODO.md"
    lines = read(path).split("\n")
    i = locate_line(lines, line_no, text)
    if i < 0:
        raise ApiError("task not found: %s" % text)
    m = CHECK_RE.match(lines[i])
    item_text = m.group(3).strip()
    group = section_title_at(lines, i).lower()
    del lines[i]
    if group.startswith("done"):
        append_to_section(lines, "Now", "- [ ] " + item_text)
        verb = "reopened"
    else:
        append_to_section(lines, "Done", "- [x] " + item_text)
        verb = "done"
    write(path, "\n".join(lines))
    return item_text, verb


def todo_add(kind, slug, group, text):
    path = entity_dir(kind, slug) / "TODO.md"
    lines = read(path).split("\n")
    if not any(l.strip() for l in lines):
        lines = ["# TODO — " + slug, "", "## Now", "", "## Next", "", "## Later", "", "## Done"]
    label = (group or "now").strip().lower()
    title = {"now": "Now", "next": "Next", "later": "Later", "done": "Done"}.get(label, "Now")
    mark = "- [x] " if title == "Done" else "- [ ] "
    append_to_section(lines, title, mark + text.strip())
    write(path, "\n".join(lines))
    return title


def plan_toggle(kind, slug, line_no, title):
    path = entity_dir(kind, slug) / "PLAN.md"
    lines = read(path).split("\n")
    i = -1
    if isinstance(line_no, int) and 0 <= line_no < len(lines) and CHECK_RE.match(lines[line_no]):
        i = line_no
    if i < 0:
        for k, ln in enumerate(lines):
            m = CHECK_RE.match(ln)
            if m and (title or "") and title in m.group(3):
                i = k
                break
    if i < 0:
        raise ApiError("milestone not found: %s" % title)
    m = CHECK_RE.match(lines[i])
    done = m.group(2).lower() == "x"
    lines[i] = "%s- [%s] %s" % (m.group(1), " " if done else "x", m.group(3))
    write(path, "\n".join(lines))
    return (not done), m.group(3).strip()


def brief_write(kind, slug, fields):
    path = entity_dir(kind, slug) / "CLAUDE.md"
    text = read(path)
    lines = text.split("\n") if text.strip() else ["# " + slug, ""]

    if "what" in fields:
        value = (fields["what"] or "").rstrip()
        new_block = ["> " + l if l.strip() else ">" for l in value.split("\n")] if value.strip() else []
        start = end = -1
        for i, ln in enumerate(lines):
            if ln.lstrip().startswith(">"):
                start = i
                j = i
                while j < len(lines) and lines[j].lstrip().startswith(">"):
                    j += 1
                end = j
                break
        if start >= 0:
            lines[start:end] = new_block
        elif new_block:
            anchor = 0
            for i, ln in enumerate(lines):
                if re.match(r"^#\s+", ln):
                    anchor = i + 1
                    break
            lines[anchor:anchor] = [""] + new_block

    for key, label in (("code", "Code"), ("stack", "Stack"), ("started", "Started")):
        if key not in fields:
            continue
        value = (fields[key] or "").strip()
        row = "- **%s:** %s" % (label, value) if value else "- **%s:** " % label
        placed = False
        for i, ln in enumerate(lines):
            m = META_RE.match(ln)
            if m and clean_inline(m.group(1)).rstrip(":").lower() == label.lower():
                lines[i] = row
                placed = True
                break
        if not placed and value:
            anchor = len(lines)
            for i, ln in enumerate(lines):
                if HEAD_RE.match(ln) and i > 0:
                    anchor = i
                    break
            lines[anchor:anchor] = [row, ""]

    for key, title, pattern in (
        ("paths", "Key paths / links", r"^Key paths"),
        ("constraints", "Constraints & conventions", r"^Constraints"),
    ):
        if key not in fields:
            continue
        values = [l.strip() for l in (fields[key] or "").split("\n") if l.strip()]
        body = ["- " + v for v in values]
        idx = heading_index(lines, pattern)
        if idx < 0:
            while lines and not lines[-1].strip():
                lines.pop()
            lines.extend(["", "## " + title] + body)
        else:
            end = section_end(lines, idx)
            lines[idx + 1:end] = body + [""]

    write(path, "\n".join(lines))


def trajectory_checkpoint(kind, slug, payload):
    path = entity_dir(kind, slug) / "TRAJECTORY.md"
    text = read(path)
    lines = text.split("\n") if text.strip() else \
        ["# Trajectory — " + slug, "", "## Current state", "", "(not started)", "",
         "---", "", "## Log (newest first)", ""]

    date = (payload.get("date") or today_str()).strip()
    goal = (payload.get("goal") or "Checkpoint from the Nexus dashboard").strip()

    def block(label, key):
        vals = [v.strip() for v in (payload.get(key) or []) if str(v).strip()]
        out = ["- **%s:**" % label]
        out.extend("  - " + v for v in vals)
        return out

    entry = ["### %s — %s" % (date, goal)]
    entry += block("Done", "done")
    entry += block("Decisions (and why)", "decisions")
    entry += block("Open questions", "open")
    entry += block("Next steps", "next")

    log_idx = heading_index(lines, r"^Log", level=2)
    if log_idx < 0:
        while lines and not lines[-1].strip():
            lines.pop()
        lines.extend(["", "---", "", "## Log (newest first)", ""])
        log_idx = heading_index(lines, r"^Log", level=2)
    insert_at = log_idx + 1
    while insert_at < len(lines) and not lines[insert_at].strip():
        insert_at += 1
    lines[insert_at:insert_at] = entry + [""]

    current = [c.strip() for c in (payload.get("current") or []) if str(c).strip()]
    if current:
        cur_idx = heading_index(lines, r"^Current state")
        if cur_idx < 0:
            head_end = 1
            for i, ln in enumerate(lines):
                if re.match(r"^#\s+", ln):
                    head_end = i + 1
                    break
            lines[head_end:head_end] = ["", "## Current state", ""] + current + [""]
        else:
            end = section_end(lines, cur_idx)
            lines[cur_idx + 1:end] = [""] + current[:CURRENT_CAP] + [""]

    write(path, "\n".join(lines))
    return date, goal


def journal_append(date, text, time=None):
    date = (date or today_str()).strip()
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", date):
        raise ApiError("bad journal date: %s" % date)
    text = (text or "").strip()
    if not text:
        raise ApiError("nothing to append")
    path = ROOT / "journal" / ("%s.md" % date)
    if not path.exists():
        tmpl = read(ROOT / "templates" / "journal.md")
        header = "# Journal — %s" % date
        if tmpl.strip():
            first = tmpl.split("\n")[0]
            header = re.sub(r"YYYY-MM-DD", date, first) if first.strip().startswith("#") else header
        body = header + "\n"
    else:
        body = read(path)
        if body and not body.endswith("\n"):
            body += "\n"
    stamp = (time or now_hm()).strip()
    body = body.rstrip("\n") + "\n\n## %s — %s\n" % (stamp, text)
    write(path, body)
    return date, stamp


def scaffold(kind, name):
    slug = slugify(name)
    if not slug:
        raise ApiError("give the project a name")
    slug = safe_slug(slug)
    folder = entity_dir(kind, slug)
    if folder.exists():
        raise ApiError("%s/%s/ already exists" % ("learning" if kind == "learning" else "projects", slug))
    folder.mkdir(parents=True)
    title = (name or slug).strip()
    files = ["CLAUDE.md", "TODO.md", "TRAJECTORY.md"]
    if kind != "learning":
        files.insert(1, "PLAN.md")
    for fname in files:
        tmpl = read(ROOT / "templates" / fname)
        if not tmpl.strip():
            tmpl = {
                "CLAUDE.md": "# <Project name>\n\n> One-paragraph brief.\n\n- **Code:** <path>\n"
                             "- **Stack:** <stack>\n- **Started:** YYYY-MM-DD\n",
                "PLAN.md": "# Plan — <Project name>\n\n## Goal\n\n## Approach\n\n## Milestones\n- [ ] M1 —\n",
                "TODO.md": "# TODO — <Project name>\n\n## Now\n- [ ]\n\n## Next\n- [ ]\n\n## Later\n- [ ]\n\n## Done\n",
                "TRAJECTORY.md": "# Trajectory — <Project name>\n\n## Current state\n\n(not started)\n\n"
                                 "---\n\n## Log (newest first)\n",
            }[fname]
        body = tmpl.replace("<Project name>", title).replace("<Topic>", title)
        if fname == "CLAUDE.md":
            body = body.replace("- **Started:** YYYY-MM-DD", "- **Started:** " + today_str())
        write(folder / fname, body)
    return slug, title


# ---------------------------------------------------------------- actions

def status_for(kind, slug, fallback=""):
    folder = entity_dir(kind, slug)
    traj = parse_trajectory(read(folder / "TRAJECTORY.md"))
    if traj["current"]:
        return traj["current"][0]
    return fallback


def act_checkpoint(body):
    kind = body.get("kind") or "project"
    slug = safe_slug(body.get("slug"))
    folder = entity_dir(kind, slug)
    if not folder.exists():
        raise ApiError("no such %s: %s" % (kind, slug))
    date, goal = trajectory_checkpoint(kind, slug, body)
    status = (body.get("status") or "").strip() or status_for(kind, slug, "Checkpointed " + date + ".")
    edit_nexus(lambda lines: nexus_upsert_row(lines, kind, slug, status=status, last=date))
    warn = git_commit("checkpoint: %s — %s" % (slug, goal.lower()))
    return {
        "toast": "checkpoint: %s — trajectory + Current state + NEXUS.md row committed" % slug,
        "warning": warn,
        "focus": {"route": "project", "kind": kind, "slug": slug, "tab": "trajectory"},
    }


def act_todo_toggle(body):
    kind = body.get("kind") or "project"
    slug = safe_slug(body.get("slug"))
    text, verb = todo_toggle(kind, slug, body.get("line"), body.get("text"))
    warn = git_commit("edit: %s — todo %s: %s" % (slug, verb, text[:60]))
    return {"toast": "%s · %s" % (verb, text[:60]), "warning": warn}


def act_todo_add(body):
    kind = body.get("kind") or "project"
    slug = safe_slug(body.get("slug"))
    text = (body.get("text") or "").strip()
    if not text:
        raise ApiError("nothing to add")
    group = todo_add(kind, slug, body.get("group") or "now", text)
    warn = git_commit("edit: %s — todo added: %s" % (slug, text[:60]))
    return {"toast": "added to %s · TODO.md" % group, "warning": warn}


def act_plan_toggle(body):
    kind = body.get("kind") or "project"
    slug = safe_slug(body.get("slug"))
    done, title = plan_toggle(kind, slug, body.get("line"), body.get("title"))
    warn = git_commit("edit: %s — milestone %s: %s" % (slug, "done" if done else "reopened", title[:60]))
    return {"toast": "milestone %s · PLAN.md" % ("checked" if done else "unchecked"), "warning": warn}


def act_brief(body):
    kind = body.get("kind") or "project"
    slug = safe_slug(body.get("slug"))
    fields = body.get("fields") or {}
    allowed = {k: v for k, v in fields.items()
               if k in ("what", "stack", "paths", "constraints", "code", "started")}
    if not allowed:
        raise ApiError("no brief fields given")
    brief_write(kind, slug, allowed)
    warn = git_commit("edit: %s — CLAUDE.md brief updated" % slug)
    return {"toast": "saved %s/%s/CLAUDE.md" % ("learning" if kind == "learning" else "projects", slug),
            "warning": warn}


def act_journal(body):
    date, stamp = journal_append(body.get("date"), body.get("text"), body.get("time"))
    text = (body.get("text") or "").strip().replace("\n", " ")
    warn = git_commit("journal: %s — %s" % (date, text[:60]))
    return {"toast": "appended to journal/%s.md at %s" % (date, stamp), "warning": warn}


def act_new(body):
    name = body.get("name") or body.get("topic") or ""
    slug, title = scaffold("project", name)
    edit_nexus(lambda lines: nexus_upsert_row(
        lines, "project", slug,
        status="Scaffolded from templates/. Brief not filled in yet.", last=today_str()))
    warn = git_commit("new: %s — scaffolded" % slug)
    return {"toast": "created projects/%s/ from templates/ · row added to NEXUS.md" % slug,
            "warning": warn,
            "focus": {"route": "project", "kind": "project", "slug": slug, "tab": "brief"}}


def act_learn(body):
    name = body.get("topic") or body.get("name") or ""
    slug, title = scaffold("learning", name)
    edit_nexus(lambda lines: nexus_upsert_row(
        lines, "learning", slug,
        status="Track scaffolded. First session not started.", last=today_str()))
    warn = git_commit("learn: %s — scaffolded" % slug)
    return {"toast": "scaffolded learning/%s/ · row added to NEXUS.md" % slug,
            "warning": warn,
            "focus": {"route": "project", "kind": "learning", "slug": slug, "tab": "brief"}}


def act_archive(body):
    slug = safe_slug(body.get("slug"))
    kind = body.get("kind") or "project"
    src = entity_dir(kind, slug)
    if not src.exists():
        raise ApiError("no such project: %s" % slug)
    dst = ROOT / "archive" / slug
    if dst.exists():
        raise ApiError("archive/%s/ already exists" % slug)
    status = status_for(kind, slug, "Archived.")
    dst.parent.mkdir(parents=True, exist_ok=True)
    code, _, err = git("mv", str(src.relative_to(ROOT)), str(dst.relative_to(ROOT)))
    if code != 0:
        shutil.move(str(src), str(dst))

    def edit(lines):
        row = nexus_remove_row(lines, kind, slug)
        st = (row[0] if row and row[0] else status) or "Archived."
        nexus_archive_row(lines, slug, st, today_str())

    edit_nexus(edit)
    warn = git_commit("archive: %s — moved to archive/" % slug)
    return {"toast": "moved projects/%s/ → archive/, NEXUS.md row moved" % slug,
            "warning": warn,
            "focus": {"route": "archive"}}


def act_restore(body):
    slug = safe_slug(body.get("slug"))
    src = ROOT / "archive" / slug
    dst = ROOT / "projects" / slug
    if not src.exists():
        raise ApiError("archive/%s/ not found" % slug)
    if dst.exists():
        raise ApiError("projects/%s/ already exists" % slug)
    dst.parent.mkdir(parents=True, exist_ok=True)
    code, _, err = git("mv", str(src.relative_to(ROOT)), str(dst.relative_to(ROOT)))
    if code != 0:
        shutil.move(str(src), str(dst))
    status = status_for("project", slug, "Restored from archive.")

    def edit(lines):
        nexus_archive_row(lines, slug, "", "", remove=True)
        nexus_upsert_row(lines, "project", slug, status=status, last=today_str())

    edit_nexus(edit)
    warn = git_commit("edit: %s — restored from archive/" % slug)
    return {"toast": "restored archive/%s/ → projects/%s/" % (slug, slug),
            "warning": warn,
            "focus": {"route": "project", "kind": "project", "slug": slug, "tab": "brief"}}


def act_docs(body):
    saved = []
    if "user" in body and body["user"] is not None:
        write(ROOT / "USER.md", body["user"])
        saved.append("USER.md")
    if "rules" in body and body["rules"] is not None:
        write(ROOT / "RULES.md", body["rules"])
        saved.append("RULES.md")
    if "nexus" in body and body["nexus"] is not None:
        write(ROOT / "NEXUS.md", body["nexus"])
        saved.append("NEXUS.md")
    if not saved:
        raise ApiError("nothing to save")
    warn = git_commit("edit: %s — updated from the dashboard" % " · ".join(saved))
    return {"toast": "saved " + " · ".join(saved), "warning": warn}


def act_app_status(body):
    hit = find_applications()
    if not hit:
        raise ApiError("no APPLICATIONS.md found in the workspace")
    kind, slug, path = hit
    company = (body.get("company") or "").strip()
    role = (body.get("role") or "").strip()
    new = (body.get("status") or "").strip().lower()
    if not company:
        raise ApiError("which application?")
    text = read(path)
    parsed = parse_applications(text)
    if new not in parsed["statuses"]:
        raise ApiError("unknown status: %s (use: %s)" % (new, " · ".join(parsed["statuses"])))
    lines = text.split("\n")

    def match(c, r):
        return c.strip().lower() == company.lower() and \
            (not role or r.strip().lower() == role.lower())

    old = ""
    hit_any = False
    for row in parsed["board"]:
        if not match(row["company"], row["role"]):
            continue
        i = row["line"]
        cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
        while len(cells) < 5:
            cells.append("")
        old = old or cells[3]
        cells[3] = new
        if new == "applied" and cells[2] in ("", "—", "-"):
            cells[2] = today_str()
        lines[i] = "| " + " | ".join(cells) + " |"
        hit_any = True
        break

    for d in parsed["details"]:
        if not match(d["company"], d["role"]):
            continue
        if d["statusLine"] >= 0:
            ln = lines[d["statusLine"]]
            sm = re.search(r"(\*\*Status:\*\*\s*)([A-Za-z-]+)", ln)
            if sm:
                old = old or sm.group(2)
                ln = ln[:sm.start(2)] + new + ln[sm.end(2):]
            if new == "applied":
                ln = re.sub(r"(\*\*Applied:\*\*\s*)(—|-)(?=\s|$)",
                            lambda m: m.group(1) + today_str(), ln)
            lines[d["statusLine"]] = ln
            hit_any = True
        if d["tlLine"] >= 0:
            lines.insert(d["tlLine"] + 1, "  - %s — status → %s" % (today_str(), new))
        break

    if not hit_any:
        raise ApiError("application not found: %s" % company)
    if old == new:
        return {"toast": "%s already %s" % (company, new), "warning": ""}
    write(path, "\n".join(lines))
    warn = git_commit("edit: %s — application %s: %s → %s" % (slug, company, old or "?", new))
    return {"toast": "%s: %s → %s · APPLICATIONS.md" % (company, old or "?", new),
            "warning": warn}


ACTIONS = {
    "checkpoint": act_checkpoint,
    "application/status": act_app_status,
    "todo/toggle": act_todo_toggle,
    "todo/add": act_todo_add,
    "plan/toggle": act_plan_toggle,
    "brief": act_brief,
    "journal": act_journal,
    "new": act_new,
    "learn": act_learn,
    "archive": act_archive,
    "restore": act_restore,
    "docs": act_docs,
}


# ---------------------------------------------------------------- http

class Handler(BaseHTTPRequestHandler):
    server_version = "Nexus/1.0"
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        sys.stderr.write("  %s\n" % (fmt % args))

    def _send(self, code, body, ctype="application/json; charset=utf-8"):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            self.wfile.write(body)
        except Exception:
            pass

    def _json(self, code, payload):
        self._send(code, json.dumps(payload))

    # Only this machine's own UI may talk to the API. Without these checks any web
    # page open in the browser could POST here (writing USER.md/RULES.md, which
    # Claude reads as instructions) or, via DNS rebinding, read the whole workspace.
    def _allowed_hosts(self):
        return {"127.0.0.1:%d" % PORT, "localhost:%d" % PORT}

    def _host_ok(self):
        return (self.headers.get("Host") or "").lower() in self._allowed_hosts()

    def _post_ok(self):
        ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if ctype != "application/json":  # forces a CORS preflight, which we never answer
            return False
        origin = self.headers.get("Origin")
        if origin is None:  # non-browser clients (curl, scripts) don't send one
            return True
        return origin.lower() in {"http://" + h for h in self._allowed_hosts()}

    def do_GET(self):
        if not self._host_ok():
            return self._send(403, "forbidden host", "text/plain; charset=utf-8")
        path = self.path.split("?")[0]
        if path in STATIC:
            fname, ctype = STATIC[path]
            fpath = HERE / fname
            if not fpath.exists():
                return self._send(404, "missing %s" % fname, "text/plain; charset=utf-8")
            return self._send(200, fpath.read_bytes(), ctype)
        if path == "/api/state":
            try:
                return self._json(200, {"ok": True, "state": build_state()})
            except Exception as exc:
                traceback.print_exc()
                return self._json(500, {"ok": False, "error": str(exc)})
        if path == "/api/health":
            return self._json(200, {"ok": True, "root": str(ROOT)})
        if path == "/favicon.ico":
            return self._send(204, b"", "image/x-icon")
        return self._send(404, "not found", "text/plain; charset=utf-8")

    def do_POST(self):
        if not (self._host_ok() and self._post_ok()):
            return self._json(403, {"ok": False, "error": "cross-origin request refused"})
        path = self.path.split("?")[0]
        if not path.startswith("/api/"):
            return self._send(404, "not found", "text/plain; charset=utf-8")
        action = path[len("/api/"):].strip("/")
        fn = ACTIONS.get(action)
        if fn is None:
            return self._json(404, {"ok": False, "error": "unknown action: %s" % action})
        try:
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length) if length else b"{}"
            body = json.loads(raw.decode("utf-8") or "{}")
            if not isinstance(body, dict):
                raise ApiError("expected a JSON object")
        except ApiError as exc:
            return self._json(400, {"ok": False, "error": str(exc)})
        except Exception as exc:
            return self._json(400, {"ok": False, "error": "bad JSON body: %s" % exc})

        try:
            with WRITE_LOCK:
                result = fn(body)
                result["ok"] = True
                result["state"] = build_state()
            return self._json(200, result)
        except ApiError as exc:
            return self._json(400, {"ok": False, "error": str(exc)})
        except Exception as exc:
            traceback.print_exc()
            return self._json(500, {"ok": False, "error": "%s: %s" % (type(exc).__name__, exc)})


def main():
    if not ROOT.exists():
        sys.stderr.write("NEXUS_ROOT does not exist: %s\n" % ROOT)
        sys.exit(1)
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print("Nexus dashboard")
    print("  workspace : %s" % ROOT)
    print("  url       : http://%s:%d" % (HOST, PORT))
    print("  stop      : ctrl-c")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nbye")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
