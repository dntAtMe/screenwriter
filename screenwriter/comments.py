"""Comments in the margin: a note on a stretch of text, with replies, that can be resolved.

Nothing is added to the documents themselves. A comment remembers the words it is on
(`quote`), a little of the text either side, and roughly where they were; that's enough
to find them again after edits, merges and live typing, and while a document is open the
editor follows the words as they move. If the words are gone, the comment stays, marked
as no longer found.

Comments are kept as a log of what happened to them, one small file per event under
comments/events/ in the project: commented, edited, replied, reply edited or deleted,
resolved, reopened, deleted. A file is written once and never changed or removed, so the
whole story of every thread can be walked back, and two people's copies merge by simply
keeping everyone's files. The comments as they are now are the events replayed in order;
a deleted comment is only marked as deleted. Where each comment's words were last seen is
kept apart, in comments/anchors.json, as it changes all the time while people write.

Projects from before the log kept everything in comments.json; it is turned into events
when the project is opened (and when an older copy brings one in by sync). Qt-free.
"""

from __future__ import annotations

import json
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

COMMENTS_FILE = "comments.json"  # before the event log
COMMENTS_DIR = "comments"
EVENTS_DIR = "comments/events"
ANCHORS_FILE = "comments/anchors.json"
CONTEXT = 32  # characters of surrounding text remembered on each side

# What can happen to a comment, and how the timeline says it.
COMMENTED, EDITED, REPLIED, REPLY_EDITED, REPLY_DELETED, RESOLVED, REOPENED, DELETED = (
    "commented", "edited", "replied", "reply_edited", "reply_deleted", "resolved", "reopened", "deleted")
VERBS = {COMMENTED: "commented on", EDITED: "edited their comment on", REPLIED: "replied on",
         REPLY_EDITED: "edited a reply on", REPLY_DELETED: "deleted a reply on", RESOLVED: "resolved",
         REOPENED: "reopened", DELETED: "deleted the comment on"}
ANCHOR_FIELDS = ("quote", "prefix", "suffix", "pos")


def now() -> str:
    # Microseconds keep one person's quick succession of events in order.
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def new_id() -> str:
    return uuid.uuid4().hex[:12]


@dataclass
class Reply:
    id: str
    author: str
    text: str
    time: str = ""
    edited: str = ""  # when it was last edited, if it was


@dataclass
class Comment:
    id: str
    doc: str  # binder node id
    quote: str  # the commented words
    author: str
    text: str
    time: str = ""
    prefix: str = ""  # text just before and after them, to tell identical quotes apart
    suffix: str = ""
    pos: int = 0  # where they were last seen
    resolved: bool = False
    resolved_by: str = ""
    replies: list[Reply] = field(default_factory=list)
    edited: str = ""
    deleted: bool = False
    deleted_by: str = ""

    @classmethod
    def new(cls, doc: str, text: str, start: int, end: int, author: str, body: str) -> Comment:
        c = cls(new_id(), doc, text[start:end], author, body, now())
        c.anchor(text, start, end)
        return c

    def anchor(self, text: str, start: int, end: int) -> bool:
        """Remember where the comment is now; whether anything changed."""
        before = (self.quote, self.prefix, self.suffix, self.pos)
        self.quote = text[start:end]
        self.prefix = text[max(0, start - CONTEXT):start]
        self.suffix = text[end:end + CONTEXT]
        self.pos = start
        return before != (self.quote, self.prefix, self.suffix, self.pos)

    def find(self, text: str) -> tuple[int, int] | None:
        """Where its words are in `text` now, or None if they're gone."""
        if not self.quote:
            return None
        best, best_score = None, None
        at = text.find(self.quote)
        while at >= 0:
            end = at + len(self.quote)
            score = (_common_suffix(text[max(0, at - CONTEXT):at], self.prefix)
                     + _common_prefix(text[end:end + CONTEXT], self.suffix)) * 1000 - abs(at - self.pos)
            if best_score is None or score > best_score:
                best, best_score = (at, end), score
            at = text.find(self.quote, at + 1)
        return best

    def reply(self, reply_id: str) -> Reply | None:
        return next((r for r in self.replies if r.id == reply_id), None)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> Comment:
        known = set(cls.__dataclass_fields__)
        replies = [Reply(**{k: v for k, v in r.items() if k in Reply.__dataclass_fields__}) for r in d.get("replies", [])]
        return cls(**{k: v for k, v in d.items() if k in known and k != "replies"}, replies=replies)


def _common_prefix(a: str, b: str) -> int:
    n = 0
    while n < min(len(a), len(b)) and a[n] == b[n]:
        n += 1
    return n


def _common_suffix(a: str, b: str) -> int:
    n = 0
    while n < min(len(a), len(b)) and a[-1 - n] == b[-1 - n]:
        n += 1
    return n


# --- the event log ---------------------------------------------------------------------------------


@dataclass
class Event:
    id: str
    time: str  # ISO, UTC
    actor: str  # who did it
    type: str  # COMMENTED, REPLIED, …
    comment: str  # the comment's id
    data: dict = field(default_factory=dict)  # what the type needs: the text, the reply's id, …

    @property
    def moment(self) -> datetime:
        try:
            t = datetime.fromisoformat(self.time)
        except ValueError:
            return datetime.fromtimestamp(0, timezone.utc)
        return t if t.tzinfo else t.replace(tzinfo=timezone.utc)

    @property
    def filename(self) -> str:
        """Sorts by time, then id; a name is only ever written by the event it names."""
        return f"{self.moment.astimezone(timezone.utc):%Y%m%dT%H%M%S%f}Z-{self.id}.json"

    @property
    def path(self) -> str:
        return f"{EVENTS_DIR}/{self.filename}"

    def to_bytes(self) -> bytes:
        return (json.dumps(asdict(self), indent=1, ensure_ascii=False) + "\n").encode("utf-8")

    @classmethod
    def from_bytes(cls, data: bytes) -> Event | None:
        try:
            d = json.loads(data)
            return cls(str(d["id"]), str(d["time"]), str(d.get("actor", "")), str(d["type"]), str(d["comment"]),
                       dict(d.get("data") or {}))
        except (ValueError, KeyError, TypeError):
            return None


def ordered(events) -> list[Event]:
    return sorted(events, key=lambda e: (e.moment, e.id))


def events_in(files: dict[str, bytes]) -> list[Event]:
    """The events among a project's files (as a save point holds them), in order."""
    prefix = EVENTS_DIR + "/"
    return ordered(e for path, data in files.items()
                   if path.startswith(prefix) and path.endswith(".json") and (e := Event.from_bytes(data)))


def read_events(project_path: Path) -> list[Event]:
    folder = Path(project_path) / EVENTS_DIR
    if not folder.is_dir():
        return []
    return ordered(e for p in folder.glob("*.json") if (e := Event.from_bytes(p.read_bytes())))


def write_event(project_path: Path, event: Event) -> Event:
    path = Path(project_path) / event.path
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(event.to_bytes())
    tmp.replace(path)
    return event


def record(project_path: Path, type: str, comment: str, actor: str, **data) -> Event:
    return write_event(project_path, Event(new_id(), now(), actor, type, comment, data))


def record_new(project_path: Path, c: Comment) -> Event:
    """The event that starts a thread: everything needed to show it, as it was then."""
    return write_event(project_path, Event(new_id(), c.time or now(), c.author, COMMENTED, c.id, {
        "doc": c.doc, "text": c.text, **{k: getattr(c, k) for k in ANCHOR_FIELDS}}))


def apply(state: dict[str, Comment], e: Event) -> None:
    """One event's effect on the comments (by id), deleted ones included."""
    d = e.data
    if e.type == COMMENTED:
        if e.comment not in state:
            state[e.comment] = Comment(e.comment, d.get("doc", ""), d.get("quote", ""), e.actor, d.get("text", ""),
                                       e.time, d.get("prefix", ""), d.get("suffix", ""), int(d.get("pos", 0) or 0))
        return
    c = state.get(e.comment)
    if c is None:
        return  # its start hasn't arrived (or never will): nothing to change
    if e.type == EDITED:
        c.text, c.edited = d.get("text", c.text), e.time
    elif e.type == REPLIED:
        if c.reply(d.get("reply", "")) is None:
            c.replies.append(Reply(d.get("reply", e.id), e.actor, d.get("text", ""), e.time))
    elif e.type == REPLY_EDITED:
        if (r := c.reply(d.get("reply", ""))) is not None:
            r.text, r.edited = d.get("text", r.text), e.time
    elif e.type == REPLY_DELETED:
        c.replies = [r for r in c.replies if r.id != d.get("reply")]
    elif e.type == RESOLVED:
        c.resolved, c.resolved_by = True, e.actor
    elif e.type == REOPENED:
        c.resolved, c.resolved_by = False, ""
    elif e.type == DELETED:
        c.deleted, c.deleted_by = True, e.actor


def replay(events: list[Event], anchors: dict | None = None, deleted: bool = False) -> list[Comment]:
    """The comments as the events leave them, oldest first; with `anchors`, where their words are now."""
    state: dict[str, Comment] = {}
    for e in ordered(events):
        apply(state, e)
    for cid, where in (anchors or {}).items():
        if (c := state.get(cid)) is not None and isinstance(where, dict):
            for key in ANCHOR_FIELDS:
                if key in where:
                    setattr(c, key, where[key])
    return sorted((c for c in state.values() if deleted or not c.deleted), key=lambda c: c.time)


def thread_text(c: Comment | None) -> str:
    """A thread as plain text, for comparing it at two moments."""
    if c is None:
        return ""
    lines = [f"On “{c.quote}”", "", f"{c.author}: {c.text}"]
    lines += [f"    {r.author}: {r.text}" for r in c.replies]
    if c.resolved:
        lines += ["", f"Resolved by {c.resolved_by}" if c.resolved_by else "Resolved"]
    if c.deleted:
        lines += ["", f"Deleted by {c.deleted_by}" if c.deleted_by else "Deleted"]
    return "\n".join(lines) + "\n"


def describe(e: Event, quote: str) -> str:
    """"Anna replied on “Skerry Rock”"."""
    short = quote if len(quote) <= 40 else quote[:37] + "…"
    return f"{e.actor or 'Someone'} {VERBS.get(e.type, e.type)} “{short}”"


# --- where the words are ---------------------------------------------------------------------------


def parse_anchors(data: bytes | None) -> dict[str, dict]:
    if not data:
        return {}
    try:
        raw = json.loads(data)
    except ValueError:
        return {}
    return {k: v for k, v in raw.items() if isinstance(v, dict)} if isinstance(raw, dict) else {}


def dump_anchors(anchors: dict[str, dict]) -> bytes:
    return (json.dumps(dict(sorted(anchors.items())), indent=1, ensure_ascii=False) + "\n").encode("utf-8")


def save_anchors(project_path: Path, comments: list[Comment]) -> None:
    path = Path(project_path) / ANCHORS_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(dump_anchors({c.id: {k: getattr(c, k) for k in ANCHOR_FIELDS} for c in comments}))
    tmp.replace(path)


def merge_anchors(base: bytes | None, ours: bytes | None, theirs: bytes | None) -> bytes:
    """Per comment: a side that moved it wins over one that didn't; both moved, ours."""
    b, o, t = parse_anchors(base), parse_anchors(ours), parse_anchors(theirs)
    merged = {}
    for cid in set(o) | set(t):
        ov, tv = o.get(cid), t.get(cid)
        merged[cid] = tv if ov is None or (ov == b.get(cid) and tv is not None) else ov
    return dump_anchors(merged)


# --- reading and writing the project's comments -----------------------------------------------------


def load(project_path: Path) -> list[Comment]:
    """The comments as they are now (not the deleted ones)."""
    project_path = Path(project_path)
    migrate(project_path)
    anchors_path = project_path / ANCHORS_FILE
    anchors = parse_anchors(anchors_path.read_bytes()) if anchors_path.is_file() else {}
    return replay(read_events(project_path), anchors)


def legacy_events(comments: list[Comment]) -> list[Event]:
    """comments.json as events. Their ids are made from the comments', so turning the same
    file into events again (an older copy synced it back) adds nothing."""
    out = []
    for c in comments:
        out.append(Event(f"{c.id}-c", c.time, c.author, COMMENTED, c.id,
                         {"doc": c.doc, "text": c.text, **{k: getattr(c, k) for k in ANCHOR_FIELDS}}))
        for r in c.replies:
            out.append(Event(f"{r.id}-r", r.time or c.time, r.author, REPLIED, c.id, {"reply": r.id, "text": r.text}))
        if c.resolved:  # when isn't known: just after the last word in the thread
            said = [e for e in out if e.comment == c.id]
            last = max(e.moment for e in said) + timedelta(microseconds=1)
            out.append(Event(f"{c.id}-x", last.isoformat(timespec="microseconds"), c.resolved_by, RESOLVED, c.id))
    return out


def migrate(project_path: Path) -> bool:
    """Turn a comments.json (from before the log, or brought in by an older copy) into events."""
    path = Path(project_path) / COMMENTS_FILE
    if not path.is_file():
        return False
    old = parse(path.read_bytes())
    existing = {e.id for e in read_events(project_path)}
    for e in legacy_events(old):
        if e.id not in existing:
            write_event(project_path, e)
    anchors_path = Path(project_path) / ANCHORS_FILE
    anchors = parse_anchors(anchors_path.read_bytes()) if anchors_path.is_file() else {}
    for c in old:
        anchors.setdefault(c.id, {k: getattr(c, k) for k in ANCHOR_FIELDS})
    anchors_path.parent.mkdir(parents=True, exist_ok=True)
    anchors_path.write_bytes(dump_anchors(anchors))
    path.unlink()
    return True


# --- comments.json, from before the log (still merged when an older copy syncs) ----------------------


def parse(data: bytes | str | None) -> list[Comment]:
    if not data:
        return []
    try:
        raw = json.loads(data)
    except ValueError:
        return []
    return [Comment.from_dict(c) for c in raw.get("comments", []) if isinstance(c, dict) and "id" in c]


def dump(comments: list[Comment]) -> bytes:
    return (json.dumps({"comments": [c.to_dict() for c in comments]}, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


FIELDS = ("quote", "prefix", "suffix", "pos", "text", "resolved", "resolved_by", "doc")


def _merge_ids(base: dict, ours: dict, theirs: dict) -> list[str]:
    """Ids either side has, minus those one side deleted (and the other didn't change), in order."""
    ids = list(ours) + [i for i in theirs if i not in ours]
    out = []
    for i in ids:
        b, o, t = base.get(i), ours.get(i), theirs.get(i)
        if b is not None and (o is None or t is None):  # deleted on one side
            survivor = o if o is not None else t
            if survivor == b:
                continue
        out.append(i)
    return out


def merge(base: bytes | None, ours: bytes | None, theirs: bytes | None) -> bytes:
    b = {c.id: c for c in parse(base)}
    o = {c.id: c for c in parse(ours)}
    t = {c.id: c for c in parse(theirs)}
    merged = []
    for i in _merge_ids({k: v.to_dict() for k, v in b.items()}, {k: v.to_dict() for k, v in o.items()},
                        {k: v.to_dict() for k, v in t.items()}):
        bc, oc, tc = b.get(i), o.get(i), t.get(i)
        if oc is None or tc is None:
            merged.append(oc or tc)
            continue
        c = Comment.from_dict(oc.to_dict())
        for key in FIELDS:  # a field changed on one side only takes that side's value
            bv, ov, tv = getattr(bc, key) if bc else None, getattr(oc, key), getattr(tc, key)
            if ov == bv and tv != bv:
                setattr(c, key, tv)
        br = {r.id: asdict(r) for r in (bc.replies if bc else [])}
        orr = {r.id: asdict(r) for r in oc.replies}
        tr = {r.id: asdict(r) for r in tc.replies}
        replies = {**tr, **orr}
        c.replies = sorted((Reply(**replies[r]) for r in _merge_ids(br, orr, tr)), key=lambda r: r.time)
        merged.append(c)
    return dump(sorted(merged, key=lambda c: c.time))
