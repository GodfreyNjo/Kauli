"""Route modules that must be registered last, in this order, so that app.py does not need a line for each.

Order matters because FastAPI uses the first route that matches:
  1. diagnostics_routes  the error handler and the staff pages for it
  2. legacy_paths        the catch-alls that send old /client addresses to /account. They are last so the
                         specific routes (such as the OAuth callbacks, which keep their old address because the
                         providers have it on file) are matched before them.
  3. account_security    the sign-in list and the "confirm it is you" pages
  4. blog_links          template helpers that drop links to unpublished articles
  5. video_links         the template helper: is a link one of the video sites we fetch
  6. plan_rates          the template helper for the "from $0.008 a minute" figure
  7. order_memory        the template helpers for the cookie that remembers the last order's choices
  8. pricing_engine      hooks the price engine to the order routing; gives the templates language_rates()
"""
from __future__ import annotations

from . import (account_security, blog_links, diagnostics_routes, legacy_paths, order_memory, plan_rates,
               pricing_engine, video_links)

IN_ORDER = (diagnostics_routes, legacy_paths, account_security, blog_links, video_links, plan_rates, order_memory,
            pricing_engine)


def register(app_module) -> None:
    for module in IN_ORDER:
        module.register(app_module)
