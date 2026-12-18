"""Translation for code that runs outside a web request.

The run loop and the download workers announce things ("Skip: ...", "Error resolving
file: ...") from their own threads, where flask_babel has no request to read a language
from and falls back to English. Those texts are translated into the host's language
instead: the preferred language when one is set, Brazilian Portuguese otherwise.
"""

import flask
import flask_babel
from flask import Flask

from pikaraoke.constants import LANGUAGES

DEFAULT_LOCALE = "pt_BR"

_app: Flask | None = None


def N_(message: str) -> str:
    """Mark a text for extraction now and translate it later, when it is shown."""
    return message


def bind(app: Flask) -> None:
    """Give the module the app whose translations background threads should use."""
    global _app
    _app = app


def _host_locale(app: Flask) -> str:
    karaoke = app.config.get("KARAOKE_INSTANCE")
    preferred = karaoke.preferences.get("preferred_language") if karaoke else None
    return preferred if preferred in LANGUAGES else DEFAULT_LOCALE


def _(message: str, **variables) -> str:
    """Translate in the requester's language, or the host's when there is no request."""
    if flask.has_request_context() or _app is None:
        return flask_babel.gettext(message, **variables)
    with _app.app_context(), flask_babel.force_locale(_host_locale(_app)):
        return flask_babel.gettext(message, **variables)
