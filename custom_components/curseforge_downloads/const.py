"""Constants for CurseForge Downloads."""

from datetime import timedelta

DOMAIN = "curseforge_downloads"

# Form field: a link, a project ID or a user name.
CONF_TARGET = "target"
# Stored in the config entry.
CONF_KIND = "kind"
CONF_ID = "id"
# Option of author entries: IDs of projects that cfwidget does not list, added by
# hand or by the search.
CONF_EXTRA_PROJECTS = "extra_projects"

# cfwidget asks CurseForge at most once per hour and caches the answer for that
# long. Asking a bit less often than that gets a new number every time.
UPDATE_INTERVAL = timedelta(minutes=65)
