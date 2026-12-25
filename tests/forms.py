"""Read the HTML the app renders and turn its forms back into POST payloads.

Used by the POST suite: instead of hard-coding field names for every screen
(they are dynamic: ``row1_MC``, ``group7_silo``, ``row_gross_2``...), the test
asks the page itself which fields it posts, fills them with the values already
on screen, and submits.  That keeps the suite honest across a code move and
covers fields nobody remembered.
"""

from __future__ import annotations

from html.parser import HTMLParser

SKIP_INPUT_TYPES = {"submit", "button", "reset", "image", "file"}


class _FormParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.forms = []
        self._current = None
        self._select = None
        self._textarea = None

    def handle_starttag(self, tag, attrs):
        attributes = {key: (value if value is not None else "") for key, value in attrs}
        if tag == "form":
            self._current = {
                "action": attributes.get("action", ""),
                "method": (attributes.get("method") or "get").lower(),
                "fields": [],
            }
            self.forms.append(self._current)
            return
        if self._current is None:
            return
        if tag == "input":
            name = attributes.get("name")
            if not name:
                return
            kind = (attributes.get("type") or "text").lower()
            if kind in SKIP_INPUT_TYPES:
                return
            if kind in ("checkbox", "radio"):
                if "checked" in attributes:
                    self._current["fields"].append((name, attributes.get("value") or "on"))
                return
            self._current["fields"].append((name, attributes.get("value", "")))
        elif tag == "select":
            self._select = {"name": attributes.get("name"), "options": [], "chosen": None}
        elif tag == "option" and self._select is not None:
            value = attributes.get("value")
            if value is None:
                value = ""
            self._select["options"].append(value)
            if "selected" in attributes:
                self._select["chosen"] = value
        elif tag == "textarea":
            self._textarea = {"name": attributes.get("name"), "text": ""}

    def handle_endtag(self, tag):
        if tag == "form":
            self._current = None
        elif tag == "select" and self._select is not None:
            select = self._select
            self._select = None
            if self._current is None or not select["name"]:
                return
            if select["chosen"] is not None:
                value = select["chosen"]
            else:
                value = next((option for option in select["options"] if option), "")
            self._current["fields"].append((select["name"], value))
        elif tag == "textarea" and self._textarea is not None:
            textarea = self._textarea
            self._textarea = None
            if self._current is None or not textarea["name"]:
                return
            self._current["fields"].append((textarea["name"], textarea["text"].strip()))

    def handle_data(self, data):
        if self._textarea is not None:
            self._textarea["text"] += data


def forms_in(html):
    parser = _FormParser()
    parser.feed(html)
    return parser.forms


def pick_form(html, path):
    """The form that posts back to this page, else the first POST form."""
    candidates = [form for form in forms_in(html) if form["method"] == "post"]
    if not candidates:
        return None
    for form in candidates:
        action = form["action"].split("?")[0]
        if action in ("", path):
            return form
    return candidates[0]


def payload(form):
    """Field list -> client payload (repeated names become lists)."""
    data = {}
    for name, value in form["fields"]:
        data.setdefault(name, []).append(value)
    return data
