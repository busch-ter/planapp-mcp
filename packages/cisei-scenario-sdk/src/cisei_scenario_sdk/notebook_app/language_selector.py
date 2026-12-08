from collections.abc import Callable

import ipywidgets as widgets

from ..i18n import (
    SUPPORTED_LANGUAGES,
    Translator,
)


class LanguageSelector:

    def __init__(
        self,
        translator: Translator,
        on_change: Callable[[str], None],
    ):
        self.translator = translator
        self.on_change = on_change
        self._updating = False

        self.dropdown = widgets.Dropdown(
            options=[
                (label, code)
                for code, label in SUPPORTED_LANGUAGES.items()
            ],
            value=translator.language,
            description=translator("common.language") + ":",
            style={"description_width": "initial"},
            layout=widgets.Layout(width="220px"),
        )

        self.widget = widgets.HBox(
            [self.dropdown],
            layout=widgets.Layout(
                width="100%",
                justify_content="flex-end",
                align_items="center",
            ),
        )

        self.dropdown.observe(
            self._language_changed,
            names="value",
        )

    def _language_changed(self, change):
        if self._updating:
            return

        previous = self.translator.language
        language = change["new"]

        try:
            self.translator.set_language(language)

            self.dropdown.description = (
                self.translator("common.language") + ":"
            )

            self.on_change(language)

        except Exception:
            self._updating = True

            try:
                self.translator.set_language(previous)
                self.dropdown.value = previous
                self.dropdown.description = (
                    self.translator("common.language") + ":"
                )
            finally:
                self._updating = False

            raise

    def close(self):
        self.dropdown.unobserve(
            self._language_changed,
            names="value",
        )

        self.dropdown.close()
        self.widget.close()
