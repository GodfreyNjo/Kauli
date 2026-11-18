"""How the integration cards are dressed and laid out on the Integrations tab.

Each card gets its filter pill (group), the small label under its name, its logo file and the little picture on
the card; the cards are put in the order the page shows them, and Discord and Make are set aside to sit side by side
under the grid.
"""
from __future__ import annotations

GROUP = {"Communication": "Communication", "Meetings": "Communication", "Developer": "Developer", "CRM": "CRM",
         "Project Management": "Project management", "Notes & Documentation": "Docs"}
LABEL = {"Notes & Documentation": "Docs", "Project Management": "Project management"}
LOGO = {"slack": "slack", "teams": "microsoftteams", "notion": "notion", "zoom": "zoom", "meet": "googlemeet",
        "youtube": "youtube", "api": "api", "webhooks": "webhooks", "zapier": "zapier", "make": "make",
        "hubspot": "hubspot", "salesforce": "salesforce", "trello": "trello", "asana": "asana", "gdocs": "googledocs",
        "gdrive": "googledrive", "onedrive": "microsoftonedrive", "dropbox": "dropbox", "discord": "discord",
        "gcal": "googlecalendar", "outlook": "microsoftoutlook"}
ART = {"gcal": "cal", "outlook": "cal", "slack": "chat", "teams": "chat", "discord": "chat", "zoom": "video",
       "meet": "video", "youtube": "video", "notion": "doc", "gdocs": "doc", "gsheets": "doc", "gdrive": "doc",
       "onedrive": "doc", "dropbox": "doc", "hubspot": "crm", "salesforce": "crm", "pipedrive": "crm",
       "monday": "board", "trello": "board", "asana": "board", "zapier": "flow", "make": "flow", "api": "code",
       "webhooks": "code"}
FIRST = ["gcal", "outlook", "slack", "teams", "zoom", "meet", "notion", "gdocs", "hubspot", "monday", "zapier",
         "webhooks"]
PAIR = ("discord", "make")                  # shown side by side under the grid: Discord's paste box and Make


def finish(items: list[dict], brand: dict) -> tuple[list[dict], list[dict]]:
    """(the grid cards, the two side-by-side cards) with logo, art, label, group and colour filled in, in page order."""
    for i in items:
        i.update(logo=LOGO.get(i["id"]), art=ART.get(i["id"], "doc"), label=LABEL.get(i["cat"], i["cat"]),
                 group=GROUP.get(i["cat"], i["cat"]), color=brand.get(i["id"], "#2563eb"))
    rank = {key: n for n, key in enumerate(FIRST)}
    items.sort(key=lambda i: rank.get(i["id"], len(FIRST)))
    grid = [i for i in items if i["id"] not in PAIR]
    pair = [next(i for i in items if i["id"] == key) for key in PAIR]
    return grid, pair
