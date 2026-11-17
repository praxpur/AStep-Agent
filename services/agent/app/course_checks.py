"""The package references these app-owned checkers; it cannot register code."""
from .validators import validate
from .browser import capture
REGISTRY={"syntax.html_p0":lambda source:validate("html",source),"syntax.css_p0":lambda source:validate("css",source),"syntax.js_p0":lambda source:validate("javascript",source),"browser.screenshot":capture}
