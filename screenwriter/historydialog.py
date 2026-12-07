"""History window: the project's save points and everything that happened to its comments,
one timeline — what changed, compare and restore."""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path
from typing import Callable

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QTabWidget,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from . import comments as notes
from .comments import Event
from .editors.common import word_count
from .projecthistory import Change, ProjectHistory, SavePoint, machine_name
from .diff import DIFF_CSS, diff_html

ROLE = Qt.ItemDataRole.UserRole
BINDER = "project.json"
CONFLICTS = "conflicts.json"
PROJECT_FILES = {BINDER: "Binder (order, titles, synopses)", CONFLICTS: "Conflicts to review",
                 "dictionary.txt": "Project dictionary (spelling)", "comments.json": "Comments",
                 "comments/": "Comments"}
COMMENT_COLOUR = QColor("#3b82a0")
SYMBOLS = {"added": "＋", "modified": "✎", "deleted": "－"}


def when_label(moment: datetime, now: datetime | None = None) -> str:
    now = now or datetime.now().astimezone()
    if moment.date() == now.date():
        day = "Today"
    elif moment.date() == (now - timedelta(days=1)).date():
        day = "Yesterday"
    else:
        day = moment.strftime("%d %b %Y")
    return f"{day}, {moment.strftime('%H:%M')}"


class HistoryDialog(QDialog):
    def __init__(
        self,
        history: ProjectHistory,
        current_text: Callable[[str], str | None],  # doc path → current text (None if it no longer exists)
        readable: Callable[[str, str], str],  # (doc path, raw text) → text to compare (boards: card text)
        restore_document: Callable[[str, str], None],  # (save point id, doc path)
        restore_project: Callable[[str], None],  # save point id
        save_version: Callable[[str], None],  # name
        focus_path: str | None = None,
        focus_title: str = "",
        comment_events: Callable[[], list[Event]] | None = None,  # the comment log, every event in it
        doc_title: Callable[[str], str] = lambda node_id: node_id,  # node id → title now
        focus_comment: str | None = None,  # start with this comment's thread
        parent=None,
    ):
        super().__init__(parent)
        self.setWindowTitle("History")
        self.resize(1100, 680)
        self.history = history
        self.current_text, self.readable = current_text, readable
        self.restore_document_cb, self.restore_project_cb, self.save_version_cb = restore_document, restore_project, save_version
        self.focus_path = focus_path
        self.comment_events = comment_events or (lambda: [])
        self.doc_title = doc_title
        self.events: list[Event] = []

        self.scope = QComboBox()
        self.scope.addItem("Whole project", None)
        if focus_path:
            self.scope.addItem(f"Only “{focus_title}”", focus_path)
            self.scope.setCurrentIndex(1)
        if focus_comment:
            self.scope.addItem("Only this comment thread", "comment:" + focus_comment)
            self.scope.setCurrentIndex(self.scope.count() - 1)
        self.scope.currentIndexChanged.connect(self.reload)
        self.show_auto = QCheckBox("Automatic save points")
        self.show_auto.setChecked(True)
        self.show_auto.toggled.connect(self.reload)
        self.show_comments = QCheckBox("Comments")
        self.show_comments.setChecked(True)
        self.show_comments.setToolTip("Every comment, reply, edit, resolve and delete, when and by whom")
        self.show_comments.toggled.connect(self.reload)
        self.person = QComboBox()
        self.person.addItem("Everyone", None)
        names = {p.person for p in history.log()} | {e.actor for e in self.comment_events() if e.actor}
        for name in sorted(names, key=str.lower):
            self.person.addItem(name, name)
        self.person.currentIndexChanged.connect(self.reload)
        save_btn = QPushButton("Save Version…")
        save_btn.clicked.connect(self._save_version)
        top = QHBoxLayout()
        top.addWidget(QLabel("Show:"))
        top.addWidget(self.scope)
        top.addWidget(self.show_auto)
        top.addWidget(self.show_comments)
        top.addWidget(QLabel("By:"))
        top.addWidget(self.person)
        top.addStretch()
        top.addWidget(save_btn)

        self.timeline = QListWidget()
        self.timeline.currentItemChanged.connect(self._show_entry)
        self.documents = QListWidget()
        self.documents.currentItemChanged.connect(self._show_document)
        self.changed_here = QTextBrowser()
        self.changed_here.document().setDefaultStyleSheet(DIFF_CSS)
        self.changes = QTextBrowser()
        self.changes.document().setDefaultStyleSheet(DIFF_CSS)
        self.preview = QPlainTextEdit(readOnly=True)
        self.tabs = QTabWidget()
        self.tabs.addTab(self.changed_here, "What changed here")
        self.tabs.addTab(self.changes, "Changes since, up to now")
        self.tabs.addTab(self.preview, "This version")

        middle = QWidget()
        middle_layout = QVBoxLayout(middle)
        middle_layout.setContentsMargins(0, 0, 0, 0)
        self.middle_label = QLabel("Changed in this save point")
        middle_layout.addWidget(self.middle_label)
        middle_layout.addWidget(self.documents)
        splitter = QSplitter()
        splitter.addWidget(self.timeline)
        splitter.addWidget(middle)
        splitter.addWidget(self.tabs)
        splitter.setSizes([280, 240, 580])

        self.summary = QLabel()
        self.summary.setStyleSheet("color: gray;")
        self.restore_doc_btn = QPushButton("Restore This Document")
        self.restore_doc_btn.clicked.connect(self._restore_document)
        self.restore_project_btn = QPushButton("Restore Whole Project…")
        self.restore_project_btn.clicked.connect(self._restore_project)
        close_btn = QPushButton("Close")
        close_btn.clicked.connect(self.accept)
        bottom = QHBoxLayout()
        bottom.addWidget(self.summary, 1)
        bottom.addWidget(self.restore_doc_btn)
        bottom.addWidget(self.restore_project_btn)
        bottom.addWidget(close_btn)

        layout = QVBoxLayout(self)
        layout.addLayout(top)
        layout.addWidget(splitter, 1)
        layout.addLayout(bottom)
        self.reload()

    # --- timeline -----------------------------------------------------------------------

    def scope_path(self) -> str | None:
        data = self.scope.currentData()
        return data if data and not data.startswith("comment:") else None

    def scope_comment(self) -> str | None:
        data = self.scope.currentData()
        return data.removeprefix("comment:") if data and data.startswith("comment:") else None

    def _wanted_events(self) -> list[Event]:
        comment = self.scope_comment()
        if not comment and not self.show_comments.isChecked():
            return []
        path, person = self.scope_path(), self.person.currentData()
        doc = Path(path).name.split(".")[0] if path else None
        docs = {e.comment: e.data.get("doc") for e in self.events if e.type == notes.COMMENTED}
        return [e for e in self.events
                if (comment is None or e.comment == comment)
                and (doc is None or docs.get(e.comment) == doc)
                and (person is None or e.actor == person)]

    def reload(self) -> None:
        path = self.scope_path()
        current = self.timeline.currentItem().data(ROLE) if self.timeline.currentItem() else None
        selected = getattr(current, "id", None)
        self.timeline.clear()
        self.events = notes.ordered(self.comment_events())
        here = machine_name()
        bold = QFont(self.timeline.font())
        bold.setBold(True)
        person = self.person.currentData()
        points = [] if self.scope_comment() else [
            p for p in self.history.log(path)
            if (self.show_auto.isChecked() or not p.auto) and (person is None or p.person == person)]
        entries = sorted([(p.time, p) for p in points] + [(e.moment, e) for e in self._wanted_events()],
                         key=lambda entry: entry[0], reverse=True)
        quotes = self._quotes()
        for _, point in entries:
            if isinstance(point, Event):
                item = self._event_item(point, quotes)
                self.timeline.addItem(item)
                if point.id == selected:
                    self.timeline.setCurrentItem(item)
                continue
            label = f"{when_label(point.time)} — {point.title}"
            if point.person != point.machine:  # a named writer
                label += f"   · {point.person}" + (f" on {point.machine}" if point.machine != here else "")
            elif point.machine != here:
                label += f"   · on {point.machine}"
            item = QListWidgetItem(label)
            item.setData(ROLE, point)
            item.setToolTip(f"{point.title}\n{point.time:%A %d %B %Y, %H:%M:%S}\n{point.person} on {point.machine}")
            if not point.auto:
                item.setFont(bold)
            else:
                item.setForeground(Qt.GlobalColor.gray)
            self.timeline.addItem(item)
            if point.id == selected:
                self.timeline.setCurrentItem(item)
        if self.timeline.currentItem() is None and self.timeline.count():
            self.timeline.setCurrentRow(0)
        if not self.timeline.count():
            self.documents.clear()
            self.changes.setHtml('<p class="same">Nothing here yet. Save points are made automatically while you write, '
                                 'or with “Save Version…”; every comment and reply is listed as it happens.</p>')
            self.preview.clear()
        self._update_buttons()

    def _quotes(self) -> dict[str, str]:
        return {e.comment: e.data.get("quote", "") for e in self.events if e.type == notes.COMMENTED}

    def _event_item(self, e: Event, quotes: dict[str, str]) -> QListWidgetItem:
        item = QListWidgetItem(f"{when_label(e.moment.astimezone())} — 💬 {notes.describe(e, quotes.get(e.comment, ''))}")
        item.setData(ROLE, e)
        item.setForeground(COMMENT_COLOUR)
        said = e.data.get("text", "")
        item.setToolTip(f"{e.moment.astimezone():%A %d %B %Y, %H:%M:%S}\n{e.actor}" + (f"\n\n{said}" if said else ""))
        return item

    def selected_point(self) -> SavePoint | None:
        item = self.timeline.currentItem()
        data = item.data(ROLE) if item else None
        return data if isinstance(data, SavePoint) else None

    def selected_event(self) -> Event | None:
        item = self.timeline.currentItem()
        data = item.data(ROLE) if item else None
        return data if isinstance(data, Event) else None

    def selected_path(self) -> str | None:
        item = self.documents.currentItem()
        data = item.data(ROLE) if item else None
        return data.path if data is not None else None

    def _show_entry(self) -> None:
        if self.selected_event() is not None:
            self._show_event()
        else:
            self._show_save_point()

    def _threads_at(self, events: list[Event], comment: str) -> str:
        return notes.thread_text(next((c for c in notes.replay(events, deleted=True) if c.id == comment), None))

    def _show_event(self) -> None:
        """A comment event: what it changed in its thread, the thread then, and since."""
        e = self.selected_event()
        self.middle_label.setText("Comment on")
        self.documents.clear()
        doc = next((x.data.get("doc", "") for x in self.events if x.comment == e.comment and x.type == notes.COMMENTED), "")
        item = QListWidgetItem(f"💬 {self.doc_title(doc)}" if doc else "💬 (its start never arrived)")
        item.setData(ROLE, None)
        self.documents.addItem(item)
        at = next(i for i, x in enumerate(self.events) if x.id == e.id)
        before = self._threads_at(self.events[:at], e.comment)
        then = self._threads_at(self.events[:at + 1], e.comment)
        now = self._threads_at(self.events, e.comment)
        self.changed_here.setHtml(diff_html(before, then))
        self.changes.setHtml(diff_html(then, now))
        self.preview.setPlainText(then)
        self.summary.setText(f"{e.actor or 'Someone'} · {e.moment.astimezone():%A %d %B %Y, %H:%M:%S}")
        self._update_buttons()

    def _show_save_point(self) -> None:
        point = self.selected_point()
        self.middle_label.setText("Changed in this save point")
        self.documents.clear()
        if point is None:
            return
        titles = self.history.titles_at(point.id)
        parent_titles = self.history.titles_at(point.parents[0]) if point.parents else {}
        changes = self.history.changes(point.id)
        if not point.parents:  # the first save point: list everything it holds
            changes = [Change(p, "added") for p in self.history.files_at(point.id)]
        if any(c.path.startswith("comments/") for c in changes):  # the comment log: one entry
            changes = [c for c in changes if not c.path.startswith("comments/")] + [Change("comments/", "modified")]
        focus = self.scope_path()
        for change in sorted(changes, key=lambda c: (c.path in PROJECT_FILES, titles.get(c.path, parent_titles.get(c.path, ("", "")))[0].lower())):
            if change.path in PROJECT_FILES:
                label = PROJECT_FILES[change.path]
            else:
                title = (titles.get(change.path) or parent_titles.get(change.path) or (change.path, ""))[0]
                label = f"{SYMBOLS[change.kind]} {title}" + ("  (deleted)" if change.kind == "deleted" else "")
            item = QListWidgetItem(label)
            item.setData(ROLE, change)
            self.documents.addItem(item)
            if change.path == focus:
                self.documents.setCurrentItem(item)
        if self.documents.currentItem() is None and self.documents.count():
            self.documents.setCurrentRow(0)
        self._update_buttons()

    def _comment_files(self, commit_id: str | None) -> dict[str, bytes]:
        if commit_id is None:
            return {}
        return {p: d for p, d in self.history.files_at(commit_id).items() if p.startswith("comments/")}

    def _comments_then(self, commit_id: str | None) -> str:
        files = self._comment_files(commit_id)
        threads = notes.replay(notes.events_in(files), notes.parse_anchors(files.get(notes.ANCHORS_FILE)))
        return "\n".join(f"{self.doc_title(c.doc)}\n{notes.thread_text(c)}" for c in threads)

    def _show_comment_changes(self, point: SavePoint) -> None:
        """The comment log in a save point: what was said and done since the one before."""
        parent = point.parents[0] if point.parents else None
        earlier = {e.id for e in notes.events_in(self._comment_files(parent))}
        events = notes.events_in(self._comment_files(point.id))
        quotes = {e.comment: e.data.get("quote", "") for e in events if e.type == notes.COMMENTED}
        new = [e for e in events if e.id not in earlier]
        lines = [f"<p>{when_label(e.moment.astimezone())} — {notes.describe(e, quotes.get(e.comment, ''))}</p>"
                 for e in new]
        self.changed_here.setHtml("".join(lines) or '<p class="same">Comments moved with their words.</p>')
        then = self._comments_then(point.id)
        now = "\n".join(f"{self.doc_title(c.doc)}\n{notes.thread_text(c)}"
                        for c in notes.replay(self.events))
        self.changes.setHtml(diff_html(then, now))
        self.preview.setPlainText(then)
        self.summary.setText(f"{len(new)} comment event{'s' if len(new) != 1 else ''} in this save point")
        self._update_buttons()

    def _show_document(self) -> None:
        point, path = self.selected_point(), self.selected_path()
        if point is not None and path == "comments/":
            self._show_comment_changes(point)
            return
        if point is None or path is None:
            self.changed_here.clear()
            self.changes.clear()
            self.preview.clear()
            return
        data = self.history.file_at(point.id, path)
        before = self.history.file_at(point.parents[0], path) if point.parents else None
        if data is None:  # deleted in this save point: show the last version before it
            data = before or b""
            self.changed_here.setHtml('<p class="same">Deleted in this save point.</p>')
        else:
            earlier = self.readable(path, before.decode("utf-8", "replace")) if before is not None else ""
            self.changed_here.setHtml(diff_html(earlier, self.readable(path, data.decode("utf-8", "replace"))))
        then = self.readable(path, data.decode("utf-8", "replace"))
        current = self.current_text(path)
        now = self.readable(path, current) if current is not None else ""
        self.changes.setHtml(diff_html(then, now) if current is not None else
                             '<p class="same">This document has been deleted since. Restore it to bring it back.</p>')
        self.preview.setPlainText(then)
        if current is None:
            self.summary.setText(f"{word_count(then)} words in this version · deleted now")
        else:
            delta = word_count(now) - word_count(then)
            self.summary.setText(f"{word_count(then)} words then · {word_count(now)} now ({delta:+d})")
        self._update_buttons()

    def _update_buttons(self) -> None:
        has_point = self.selected_point() is not None
        path = self.selected_path()
        self.restore_project_btn.setEnabled(has_point)
        self.restore_doc_btn.setEnabled(has_point and path is not None and path not in PROJECT_FILES)

    # --- actions ------------------------------------------------------------------------

    def _save_version(self) -> None:
        name, ok = QInputDialog.getText(self, "Save Version", "Name this version (e.g. “Before Act 2 rewrite”):")
        if ok and name.strip():
            self.save_version_cb(name.strip())
            self.reload()
            self.timeline.setCurrentRow(0)

    def _restore_document(self) -> None:
        point, path = self.selected_point(), self.selected_path()
        if point is None or path is None:
            return
        title = self.documents.currentItem().text().lstrip("＋✎－ ").removesuffix("  (deleted)")
        answer = QMessageBox.question(
            self, "Restore Document",
            f"Put “{title}” back the way it was on {when_label(point.time)}?\n\n"
            "The current project is saved as a version first, so you can always come back.",
        )
        if answer == QMessageBox.StandardButton.Yes:
            self.restore_document_cb(point.id, path)
            self.reload()

    def _restore_project(self) -> None:
        point = self.selected_point()
        if point is None:
            return
        answer = QMessageBox.question(
            self, "Restore Whole Project",
            f"Put the whole project back the way it was on {when_label(point.time)} ({point.title})?\n\n"
            "Every document goes back to that version. The current project is saved as a version "
            "first, so you can always come back.",
        )
        if answer == QMessageBox.StandardButton.Yes:
            self.restore_project_cb(point.id)
            self.reload()
