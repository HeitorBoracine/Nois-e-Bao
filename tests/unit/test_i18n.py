"""Texts announced from background threads are translated into the host's language."""

import threading
from types import SimpleNamespace

import pytest
from babel.messages import Catalog
from babel.messages.mofile import write_mo
from flask import Flask
from flask_babel import Babel

from pikaraoke.lib import i18n


@pytest.fixture
def app(tmp_path):
    for locale, text in (("pt_BR", "Pulando: %s"), ("de_DE", "Uberspringen: %s")):
        mo_dir = tmp_path / locale / "LC_MESSAGES"
        mo_dir.mkdir(parents=True)
        catalog = Catalog(locale=locale)
        catalog.add("Skip: %s", text)
        with open(mo_dir / "messages.mo", "wb") as f:
            write_mo(f, catalog)
    flask_app = Flask(__name__)
    flask_app.config["BABEL_TRANSLATION_DIRECTORIES"] = str(tmp_path)
    Babel(flask_app, locale_selector=lambda: "de_DE")
    preferred = {"value": None}
    flask_app.config["KARAOKE_INSTANCE"] = SimpleNamespace(
        preferences=SimpleNamespace(get=lambda key: preferred["value"])
    )
    flask_app.preferred = preferred
    i18n.bind(flask_app)
    yield flask_app
    i18n._app = None


def test_a_background_thread_gets_portuguese_by_default(app):
    result = []
    thread = threading.Thread(target=lambda: result.append(i18n._("Skip: %s") % "x"))
    thread.start()
    thread.join()

    assert result == ["Pulando: x"]


def test_the_hosts_preferred_language_wins_over_the_default(app):
    app.preferred["value"] = "de_DE"

    assert i18n._("Skip: %s") % "x" == "Uberspringen: x"


def test_a_request_is_answered_in_its_own_language(app):
    with app.test_request_context("/"):
        assert i18n._("Skip: %s") % "x" == "Uberspringen: x"


def test_without_a_bound_app_the_text_stays_as_written():
    i18n._app = None

    assert i18n._("Skip: %s") % "x" == "Skip: x"
