"""What the window says about its settings file, and when.

Speech goes to a list through the announcer's ``post`` hook; nothing makes a sound.
"""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("abax.gui._qtcompat")

from abax import settings as settings_module  # noqa: E402
from abax.gui import main_window  # noqa: E402
from abax.gui._qtcompat import QApplication, QEvent  # noqa: E402
from abax.gui.announce import Announcer  # noqa: E402
from abax.settings import (  # noqa: E402
    HEADER,
    SCHEMA_VERSION,
    Report,
    Settings,
    load_settings,
    load_settings_report,
    save_settings,
)

MOVED = "Settings are now in settings.toml."
NOT_SAVED = "Settings not saved: settings.toml is damaged."
NO_SPEECH = "Announcements need PySide6"
DAMAGED = b"[display]\nzoom = = 2\n"


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture()
def make(app, monkeypatch):
    monkeypatch.setattr(main_window, "ANNOUNCE_SUPPORTED", True)
    windows = []

    def _make(settings=None, report=None):
        win = main_window.MainWindow(settings or Settings(), report=report)
        win.posted = []
        clock = iter(range(0, 10_000, 100))
        win._announcer = Announcer(
            win, clock=lambda: next(clock),
            post=lambda _source, text, now: win.posted.append((text, now)) or True)
        windows.append(win)
        return win

    yield _make
    for win in windows:
        win.hide()
        win.deleteLater()
    app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    app.processEvents()
    app.setStyleSheet("")


@pytest.fixture()
def file(abax_user_dirs):
    return abax_user_dirs["CONFIG_DIR"] / "settings.toml"


def _shown(win):
    return win.statusBar().currentMessage()


# --- at the start ------------------------------------------------------------


def test_a_problem_is_shown_first_and_spoken_once_the_window_is_active(app, make):
    win = make(report=Report(errors=["Bad one.", "Bad two."], notes=[MOVED]))
    assert _shown(win) == f"Bad one. Bad two. {MOVED}"
    win.show()
    win.activateWindow()
    app.processEvents()
    assert win.posted == [(f"Bad one. Bad two. {MOVED}", True)]


def test_a_note_is_not_an_error(app, make):
    win = make(report=Report(notes=[MOVED]))
    assert _shown(win) == MOVED
    win._report_start_problem()
    assert win.posted == [(MOVED, False)]


def test_everything_at_once_keeps_its_order(make, monkeypatch):
    from abax import userconfig

    config = userconfig.load_user_config()
    config.errors.append("NameError: x")
    monkeypatch.setattr(userconfig, "load_user_config", lambda: config)
    monkeypatch.setattr(main_window, "ANNOUNCE_SUPPORTED", False)
    win = make(report=Report(errors=["Bad one."], notes=[MOVED]))
    assert _shown(win) == f"Bad one. Error: init.py: NameError: x. {MOVED} {NO_SPEECH}"


def test_with_nothing_to_say_the_hint_is_shown(make):
    assert _shown(make(report=Report())).startswith("F1 shortcuts")
    assert _shown(make()).startswith("F1 shortcuts")


def test_the_program_hands_the_window_what_the_load_said(app, make, file, monkeypatch):
    """Through ``run_gui`` itself, with only the event loop and the question taken out."""
    from abax.gui import _qtcompat, runner
    from abax.gui.dialogs import deps_dialog

    class App:
        instance = staticmethod(lambda: app)

        def __new__(cls, _argv):
            return cls.it

        class it:  # noqa: N801
            setApplicationName = staticmethod(lambda _name: None)  # noqa: N815
            exec = staticmethod(lambda: 7)

    opened, window = [], main_window.MainWindow

    def open_window(settings, _state, _registry, *said):
        with monkeypatch.context() as patch:       # ``make`` opens the real one
            patch.setattr(main_window, "MainWindow", window)
            opened.append(make(settings, *said))
        return opened[-1]

    monkeypatch.setattr(_qtcompat, "QApplication", App)
    monkeypatch.setattr(main_window, "MainWindow", open_window)
    monkeypatch.setattr(deps_dialog, "maybe_prompt", lambda _window: None)
    monkeypatch.setattr(runner, "_enable_crash_dump", lambda: None)
    monkeypatch.setattr(runner.sys, "excepthook", runner.sys.excepthook)
    file.write_bytes(DAMAGED)
    assert runner.run_gui() == 7
    assert _shown(opened[0]) == (
        "Settings damaged: line 2 of settings.toml. A copy is kept as settings.toml.bad. "
        "Defaults are in use and changes are not saved. "
        "To start over, use Start fresh settings.")
    assert file.read_bytes() == DAMAGED


def test_a_huge_interval_does_not_stop_the_start(make, file):
    from abax.gui.dialogs.preferences_dialog import PreferencesDialog

    text = ("[autosave]\ninterval_secs = 99999999999\n\n"
            "[features]\nwindowed_store_capacity = 99999999999\n")
    file.write_text(text, encoding="utf-8")
    settings, report = load_settings_report()
    win = make(settings, report)
    assert win._autosave.isActive() and win._autosave.interval() == 86_400_000
    win._autosave.timeout.emit()
    assert settings.autosave_interval == 99999999999
    assert file.read_text(encoding="utf-8") == text
    dialog = PreferencesDialog(win)                    # it opens, at its own limits
    assert dialog._autosave_interval.value() == dialog._autosave_interval.maximum()
    assert dialog._windowed_capacity.value() == dialog._windowed_capacity.maximum()


# --- saving ------------------------------------------------------------------


def _damaged(file):
    file.write_bytes(DAMAGED)
    return load_settings_report()


def test_a_damaged_file_outlives_the_window(app, make, file):
    """The timed save, the first-run question and closing all leave it alone."""
    from abax.gui.dialogs.deps_dialog import DependencyChooser

    settings, report = _damaged(file)
    win = make(settings, report)
    assert _shown(win).startswith("Settings damaged: line 2 of settings.toml. ")
    dialog = DependencyChooser(win)
    dialog.reject()
    assert settings.deps_prompted
    win._autosave.timeout.emit()
    win.close()
    assert file.read_bytes() == DAMAGED


def test_the_timed_save_says_a_problem_once(make, file, monkeypatch):
    settings, _report = _damaged(file)
    win = make(settings)
    settings.zoom = 2.0
    for _ in range(3):
        win._autosave.timeout.emit()
    assert win.posted == [(NOT_SAVED, True)]
    answers = [["Another."], [], ["Another."]]
    monkeypatch.setattr(settings_module, "save_settings", lambda *_a: answers.pop(0))
    for _ in range(3):
        win._autosave.timeout.emit()
    assert [text for text, _now in win.posted] == [NOT_SAVED, "Another.", "Another."]


def test_preferences_say_every_time_that_nothing_was_saved(make, file):
    from abax.gui.dialogs.preferences_dialog import PreferencesDialog

    settings, _report = _damaged(file)
    win = make(settings)
    settings.zoom = 2.0
    for _ in range(2):
        win.posted.clear()
        PreferencesDialog(win)._persist()
        assert win.posted == [(NOT_SAVED, True)]


def test_the_first_run_question_says_that_nothing_was_saved(make, file):
    from abax.gui.dialogs.deps_dialog import DependencyChooser

    settings, _report = _damaged(file)
    win = make(settings)
    DependencyChooser(win).reject()
    assert win.posted == [(NOT_SAVED, True)] and _shown(win) == NOT_SAVED


def test_the_faceplate_folder_says_that_nothing_was_saved(make, file, tmp_path, monkeypatch):
    from abax.gui import _qtcompat

    monkeypatch.setattr(_qtcompat.QFileDialog, "getExistingDirectory",
                        staticmethod(lambda *_a, **_k: str(tmp_path)))
    settings, _report = _damaged(file)
    win = make(settings)
    win.set_faceplate_folder()
    assert settings.faceplate_assets_dir == str(tmp_path)
    assert win.posted == [(NOT_SAVED, True)] and _shown(win) == NOT_SAVED


def test_the_file_manager_says_that_nothing_was_saved(make, file, tmp_path, monkeypatch):
    from abax.gui.dialogs import filemanager_dialog as fm

    answers = iter([("Zip", True), ("zip {file}", True)])
    monkeypatch.setattr(fm.QInputDialog, "getText", staticmethod(lambda *_a, **_k: next(answers)))
    monkeypatch.chdir(tmp_path)
    settings, _report = _damaged(file)
    win = make(settings)
    dialog = fm.FileManagerDialog(win)
    dialog._add_button()
    assert win.posted[-1] == (NOT_SAVED, True) and dialog._status.text() == NOT_SAVED


def test_a_button_added_in_the_file_manager_is_saved_at_once(make, file, tmp_path, monkeypatch):
    from abax.gui.dialogs import filemanager_dialog as fm

    answers = iter([("Zip", True), ("zip {file}", True)])
    monkeypatch.setattr(fm.QInputDialog, "getText", staticmethod(lambda *_a, **_k: next(answers)))
    monkeypatch.chdir(tmp_path)
    dialog = fm.FileManagerDialog(make())
    dialog._add_button()
    assert load_settings().fm_buttons == [{"label": "Zip", "command": "zip {file}"}]


# --- starting fresh ----------------------------------------------------------


def test_the_palette_can_start_fresh(make, file):
    settings, _report = _damaged(file)
    win = make(settings)
    settings.zoom = 2.0
    command = win._palette_actions()["Start fresh settings"]
    command()
    assert win.posted == [("Settings started fresh. "
                           "The damaged file is kept as settings.toml.bad.", False)]
    assert file.read_text(encoding="utf-8") == f"{HEADER}\nschema_version = {SCHEMA_VERSION}\n"
    assert save_settings(settings) == [] and load_settings().zoom == 2.0
    win.posted.clear()
    command()
    assert win.posted == [("Settings are fine. Nothing to do.", False)]


def test_start_fresh_that_cannot_is_an_error(make, file):
    settings_module._block(file, "unreadable", "")
    win = make()
    win._palette_actions()["Start fresh settings"]()
    assert win.posted == [("Settings file cannot be opened. Nothing was changed.", True)]
