"""Escenario "Página base sin recursos externos" de `configuracion-entorno`."""

from html.parser import HTMLParser

from django.contrib.staticfiles import finders
from django.template.loader import render_to_string


class _Recursos(HTMLParser):
    def __init__(self):
        super().__init__()
        self.urls: list[str] = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "script" and attrs.get("src"):
            self.urls.append(attrs["src"])
        if tag == "link" and attrs.get("href"):
            self.urls.append(attrs["href"])


def test_plantilla_base_sin_recursos_externos(settings):
    html = render_to_string("base.html")
    parser = _Recursos()
    parser.feed(html)

    assert parser.urls, "la plantilla base debe cargar recursos"
    for url in parser.urls:
        assert not url.startswith(("http://", "https://", "//")), url
        assert url.startswith(settings.STATIC_URL) or url.startswith("/" + settings.STATIC_URL)

    assert "/static/vendor/htmx/htmx.min.js" in parser.urls
    assert "/static/css/app.css" in parser.urls


def test_htmx_vendorizado_existe():
    assert finders.find("vendor/htmx/htmx.min.js")
