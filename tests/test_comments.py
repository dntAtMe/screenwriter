from PySide6.QtCore import QSettings
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import QInputDialog, QMessageBox

from conftest import dispose
from screenwriter import comments as notes
from screenwriter.comments import Comment, Reply

TEXT = "The boat came. The boat left. Mara watched the boat."


def test_finding_the_words_again():
    start = TEXT.index("The boat left")
    c = Comment.new("ch1", TEXT, start, start + len("The boat"), "Anna", "Which boat?")
    assert c.quote == "The boat" and c.find(TEXT) == (start, start + 8)  # the second of two identical quotes
    edited = "Rain.\n\n" + TEXT.replace("came", "arrived")
    shift = edited.index("The boat left")
    assert c.find(edited) == (shift, shift + 8)
    assert c.find(TEXT.replace("The boat left", "It left")) != (start, start + 8)  # falls back to another "The boat"
    assert c.find("Nothing like it.") is None


def _dump(*comments):
    return notes.dump(list(comments))


def test_merging_two_peoples_comments():
    base_c = Comment("c1", "ch1", "boat", "Anna", "Which boat?", "2026-01-01T10:00:00+00:00")
    ours = Comment.from_dict(base_c.to_dict())
    ours.replies.append(Reply("r1", "Ben", "The supply boat.", "2026-01-01T10:05:00+00:00"))
    theirs = Comment.from_dict(base_c.to_dict())
    theirs.replies.append(Reply("r2", "Anna", "Ah.", "2026-01-01T10:06:00+00:00"))
    theirs.resolved, theirs.resolved_by = True, "Anna"
    new_theirs = Comment("c2", "ch1", "Mara", "Anna", "Older?", "2026-01-01T11:00:00+00:00")
    gone = Comment("c3", "ch1", "left", "Ben", "Cut?", "2026-01-01T09:00:00+00:00")

    merged = {c.id: c for c in notes.parse(notes.merge(_dump(base_c, gone), _dump(ours, gone), _dump(theirs, new_theirs)))}
    assert set(merged) == {"c1", "c2"}  # they deleted c3 (untouched here): gone for both
    assert [r.id for r in merged["c1"].replies] == ["r1", "r2"]  # both replies kept, in order
    assert merged["c1"].resolved and merged["c1"].resolved_by == "Anna"  # resolved on one side


def test_comments_in_the_window(qapp, sample_project, monkeypatch):
    from screenwriter.mainwindow import MainWindow

    QSettings().clear()
    w = MainWindow()
    w.person_name = lambda: "Anna"
    w.open_project(sample_project)
    w.open_document("ch01")
    ed = w.editors["ch01"]
    start = ed.text().index("Skerry Rock")
    cursor = ed.textCursor()
    cursor.setPosition(start)
    cursor.setPosition(start + len("Skerry Rock"), QTextCursor.MoveMode.KeepAnchor)
    ed.setTextCursor(cursor)
    monkeypatch.setattr(QInputDialog, "getMultiLineText", staticmethod(lambda *a, **k: ("Real place?", True)))
    w.add_comment()

    [c] = notes.load(sample_project)
    assert (c.quote, c.text, c.author, c.doc) == ("Skerry Rock", "Real place?", "Anna", "ch01")
    assert ed.comment_spans() == [(start, start + 11, c.id)]
    styles = [r.format.background().color().alpha() for r in ed.document().findBlock(start).layout().formats()
              if r.start <= start - ed.document().findBlock(start).position() < r.start + r.length]
    assert any(a > 0 for a in styles)  # tinted
    assert w.side.currentWidget() is w.comments_panel and w.comments_panel.cards.count() == 2  # card + stretch

    # the comment follows its words as the text around them changes
    c0 = ed.textCursor()
    c0.setPosition(0)
    c0.insertText("Prologue.\n\n")
    w.save_all()
    [c] = notes.load(sample_project)
    assert c.pos == start + len("Prologue.\n\n") and c.quote == "Skerry Rock"

    w.reply_to_comment(c.id, "Yes, off Shetland.")
    assert notes.load(sample_project)[0].replies[0].text == "Yes, off Shetland."
    w.resolve_comment(c.id, True)
    assert notes.load(sample_project)[0].resolved and ed.comment_spans() == []  # resolved: no tint, hidden
    assert w.comments_panel.cards.count() == 1  # (just the stretch)
    w.comments_panel.show_resolved.setChecked(True)
    assert w.comments_panel.cards.count() == 2
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes))
    w.delete_comment(c.id)
    assert notes.load(sample_project) == [] and not (sample_project / notes.COMMENTS_FILE).exists()
    dispose(w)


def test_comments_arrive_by_sync(qapp, tmp_path, monkeypatch):
    import shutil

    from conftest import SAMPLE
    from test_mainwindow import MainWindow, _two_live_windows

    QSettings().clear()
    shutil.copytree(SAMPLE, tmp_path / "anna", ignore=shutil.ignore_patterns("snapshots", "*.tmp"))
    anna = MainWindow()
    anna.open_project(tmp_path / "anna")
    anna, ben = _two_live_windows(anna, tmp_path, monkeypatch)
    for w in (anna, ben):
        w.live.enabled = False  # comments come by sync, not live editing
    b = ben.editors["ch01"]
    start = b.text().index("Thursday")
    cursor = b.textCursor()
    cursor.setPosition(start)
    cursor.setPosition(start + 8, QTextCursor.MoveMode.KeepAnchor)
    b.setTextCursor(cursor)
    monkeypatch.setattr(QInputDialog, "getMultiLineText", staticmethod(lambda *a, **k: ("Why Thursday?", True)))
    ben.add_comment()
    ben.sync_now(quiet=True)
    anna.sync_now(quiet=True)
    [c] = anna.comments
    assert c.author == "Ben" and "New comment from Ben" in anna.statusBar().currentMessage()
    assert [i for _, _, i in anna.editors["ch01"].comment_spans()] == [c.id]
    anna.reply_to_comment(c.id, "It's the plot.")
    anna.sync_now(quiet=True)
    ben.sync_now(quiet=True)
    assert [r.text for r in ben.comments[0].replies] == ["It's the plot."]
    dispose(ben)
    dispose(anna)


# --- the event log ---------------------------------------------------------------------------------


def _event(n, type, comment, actor="Anna", **data):
    return notes.Event(f"e{n}", f"2026-01-01T10:{n:02d}:00+00:00", actor, type, comment, data)


def test_events_replay_into_threads_and_keep_their_story():
    events = [
        _event(1, notes.COMMENTED, "c1", doc="ch1", quote="boat", text="Which boat?", pos=4),
        _event(2, notes.REPLIED, "c1", "Ben", reply="r1", text="The supply boat."),
        _event(3, notes.EDITED, "c1", text="Which boat, exactly?"),
        _event(4, notes.REPLY_EDITED, "c1", "Ben", reply="r1", text="The supply boat, Tuesday's."),
        _event(5, notes.REPLIED, "c1", reply="r2", text="Thanks."),
        _event(6, notes.REPLY_DELETED, "c1", reply="r2"),
        _event(7, notes.RESOLVED, "c1", "Ben"),
        _event(8, notes.REOPENED, "c1"),
        _event(9, notes.COMMENTED, "c2", doc="ch1", quote="Mara", text="Older?"),
        _event(10, notes.DELETED, "c2", "Ben"),
    ]
    [c] = notes.replay(list(reversed(events)))  # order on disk doesn't matter: time does
    assert (c.text, c.edited, c.resolved) == ("Which boat, exactly?", events[2].time, False)
    assert [(r.id, r.text) for r in c.replies] == [("r1", "The supply boat, Tuesday's.")]
    gone = notes.replay(events, deleted=True)[1]
    assert gone.deleted and gone.deleted_by == "Ben" and gone.text == "Older?"
    # any moment can be seen again
    then = notes.replay(events[:7])[0]
    assert then.resolved and then.resolved_by == "Ben" and [r.id for r in then.replies] == ["r1"]
    assert "Anna replied on “boat”" == notes.describe(events[4], "boat")


def test_events_are_files_written_once(tmp_path):
    c = Comment.new("ch1", TEXT, 4, 8, "Anna", "Which boat?")
    first = notes.record_new(tmp_path, c)
    notes.record(tmp_path, notes.REPLIED, c.id, "Ben", reply="r1", text="That one.")
    files = sorted((tmp_path / notes.EVENTS_DIR).iterdir())
    assert len(files) == 2 and files[0].name == first.filename
    [loaded] = notes.load(tmp_path)
    assert (loaded.quote, loaded.author, loaded.replies[0].author) == ("boat", "Anna", "Ben")
    loaded.anchor("Rain. " + TEXT, 10, 14)
    notes.save_anchors(tmp_path, [loaded])
    assert notes.load(tmp_path)[0].pos == 10  # where the words moved to, kept apart from the log
    assert sorted((tmp_path / notes.EVENTS_DIR).iterdir()) == files


def test_old_comments_file_becomes_events(tmp_path):
    old = Comment("c1", "ch1", "boat", "Anna", "Which boat?", "2026-01-01T10:00:00+00:00", pos=4)
    old.replies.append(Reply("r1", "Ben", "That one.", "2026-01-01T10:05:00+00:00"))
    old.resolved, old.resolved_by = True, "Ben"
    (tmp_path / notes.COMMENTS_FILE).write_bytes(notes.dump([old]))
    [c] = notes.load(tmp_path)
    assert not (tmp_path / notes.COMMENTS_FILE).exists()
    assert (c.text, c.pos, c.resolved_by, [r.text for r in c.replies]) == ("Which boat?", 4, "Ben", ["That one."])
    types = [e.type for e in notes.read_events(tmp_path)]
    assert types == [notes.COMMENTED, notes.REPLIED, notes.RESOLVED]
    (tmp_path / notes.COMMENTS_FILE).write_bytes(notes.dump([old]))  # an older copy syncs it back
    assert len(notes.load(tmp_path)) == 1 and len(notes.read_events(tmp_path)) == 3


def test_merging_anchors():
    a = lambda pos: {"quote": "boat", "prefix": "", "suffix": "", "pos": pos}
    base = notes.dump_anchors({"c1": a(1), "c2": a(2)})
    ours = notes.dump_anchors({"c1": a(10), "c2": a(2)})
    theirs = notes.dump_anchors({"c1": a(1), "c2": a(20), "c3": a(3)})
    merged = notes.parse_anchors(notes.merge_anchors(base, ours, theirs))
    assert {k: v["pos"] for k, v in merged.items()} == {"c1": 10, "c2": 20, "c3": 3}


def test_comment_log_merges_by_keeping_everyones_events(tmp_path):
    from screenwriter.sync import merge_files

    c = Comment("c1", "ch1", "boat", "Anna", "Which boat?", "2026-01-01T10:00:00+00:00")
    start = notes.Event("e0", c.time, "Anna", notes.COMMENTED, "c1", {"doc": "ch1", "quote": "boat", "text": c.text})
    mine = _event(5, notes.REPLIED, "c1", "Anna", reply="r1", text="Mine.")
    theirs_ = _event(6, notes.DELETED, "c1", "Ben")
    binder = b'{"binder": []}'
    base = {"project.json": binder, start.path: start.to_bytes()}
    merged, conflicts = merge_files(base, {**base, mine.path: mine.to_bytes()},
                                    {**base, theirs_.path: theirs_.to_bytes()}, "Laptop")
    assert not conflicts
    events = notes.events_in(merged)
    assert [e.id for e in events] == ["e0", "e5", "e6"]
    assert notes.replay(events) == [] and notes.replay(events, deleted=True)[0].replies[0].text == "Mine."


def test_comment_history_in_the_window(qapp, sample_project, monkeypatch):
    from screenwriter.historydialog import HistoryDialog
    from screenwriter.mainwindow import MainWindow

    QSettings().clear()
    w = MainWindow()
    w.person_name = lambda: "Anna"
    w.open_project(sample_project)
    w.open_document("ch01")
    ed = w.editors["ch01"]
    start = ed.text().index("Skerry Rock")
    cursor = ed.textCursor()
    cursor.setPosition(start)
    cursor.setPosition(start + len("Skerry Rock"), QTextCursor.MoveMode.KeepAnchor)
    ed.setTextCursor(cursor)
    monkeypatch.setattr(QInputDialog, "getMultiLineText", staticmethod(lambda *a, **k: ("Real place?", True)))
    w.add_comment()
    [c] = w.comments
    w.edit_comment(c.id, text="Is it a real place?")
    w.reply_to_comment(c.id, "Yes.")
    reply = c.replies[0]
    w.edit_comment(c.id, reply.id, "Yes, off Shetland.")
    w.delete_reply(c.id, reply.id, ask=False)
    w.resolve_comment(c.id, True)
    [now] = notes.load(sample_project)
    assert (now.text, now.replies, now.resolved, now.edited != "") == ("Is it a real place?", [], True, True)
    types = [e.type for e in notes.read_events(sample_project)]
    assert types == [notes.COMMENTED, notes.EDITED, notes.REPLIED, notes.REPLY_EDITED, notes.REPLY_DELETED,
                     notes.RESOLVED]

    dialog = HistoryDialog(
        w.history, w._current_text_for, w._readable, w.restore_document_version, w.restore_project_version,
        w.save_version, comment_events=lambda: notes.read_events(sample_project),
        doc_title=lambda i: "Chapter 1", focus_comment=c.id,
    )
    assert dialog.timeline.count() == 6  # only the thread, newest first
    assert "Anna resolved “Skerry Rock”" in dialog.timeline.item(0).text()
    dialog.timeline.setCurrentRow(2)  # the reply being edited
    assert dialog.selected_event().type == notes.REPLY_EDITED
    assert "Yes, off Shetland." in dialog.preview.toPlainText()  # the thread as it was then
    assert "off Shetland" in dialog.changed_here.toPlainText()
    assert not dialog.restore_doc_btn.isEnabled() and not dialog.restore_project_btn.isEnabled()
    dialog.scope.setCurrentIndex(0)  # the whole project: save points and comments together
    kinds = {type(dialog.timeline.item(i).data(0x0100)).__name__ for i in range(dialog.timeline.count())}
    assert kinds == {"Event", "SavePoint"}
    dialog.show_comments.setChecked(False)
    assert all(type(dialog.timeline.item(i).data(0x0100)).__name__ == "SavePoint"
               for i in range(dialog.timeline.count()))
    dialog.deleteLater()

    # deleting keeps the thread's story, and so does going back in time
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes))
    first = w.history.log()[-1]
    w.delete_comment(c.id)
    assert notes.load(sample_project) == [] and len(notes.read_events(sample_project)) == 7
    w.restore_project_version(first.id)
    assert len(notes.read_events(sample_project)) == 7
    dispose(w)
