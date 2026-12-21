"""Shared test setup: a fake cfwidget.com."""

import socket
import sys

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.curseforge_downloads.const import CONF_ID, CONF_KIND, DOMAIN

API = "https://api.cfwidget.com"
SEARCH = "https://api.curse.tools/v1"

if sys.platform == "win32":
    # The tests block all sockets, but on Windows the event loop itself needs a
    # local pair of them.
    _real_socket = socket.socket
    _real_socketpair = socket.socketpair

    def _socketpair(*args, **kwargs):
        blocked, socket.socket = socket.socket, _real_socket
        try:
            return _real_socketpair(*args, **kwargs)
        finally:
            socket.socket = blocked

    socket.socketpair = _socketpair


@pytest.fixture(autouse=True)
def _custom_integrations(enable_custom_integrations):
    """Let Home Assistant load the integration from this repo."""


def project_json(project_id, name, downloads):
    """Build an answer like cfwidget's, with the fields the integration reads."""
    return {
        "id": project_id,
        "title": name,
        "downloads": {"monthly": 0, "total": downloads},
        "urls": {"curseforge": f"https://www.curseforge.com/wow/addons/{name.lower()}"},
        "thumbnail": f"https://media.forgecdn.net/{project_id}.png",
        "game": "wow",
    }


def search_page(project_ids, total=None):
    """Build an answer like the search's."""
    data = [{"id": i} for i in project_ids]
    return {"data": data, "pagination": {"totalCount": len(data) if total is None else total}}


class FakeCfwidget:
    """Answers the requests, also for the search; a status stands for an error."""

    def __init__(self, aioclient_mock):
        self._mock = aioclient_mock
        self._answers = {}

    def set(self, path, answer, text=""):
        """Set the answer to a path."""
        self._answers[path if "://" in path else f"{API}/{path}"] = (answer, text)
        self._mock.clear_requests()
        for known, (value, body) in self._answers.items():
            if isinstance(value, int):
                self._mock.get(known, status=value, text=body)
            elif isinstance(value, Exception):
                self._mock.get(known, exc=value)
            else:
                self._mock.get(known, json=value)

    def set_author(self, *project_ids, path="author/7"):
        """Set the projects of the author."""
        projects = [{"id": i, "name": f"project-{i}"} for i in project_ids]
        self.set(path, {"id": 7, "username": "Somebody", "projects": projects})

    def set_search(self, *project_ids, index=0, total=None):
        """Set a page of the projects that the search finds for the author."""
        url = f"{SEARCH}/mods/search?gameId=1&authorId=7&index={index}"
        self.set(url, search_page(project_ids, total))

    def count(self, path):
        """Count the requests to a path since the last change of an answer."""
        return sum(str(url).startswith(path) for _, url, *_ in self._mock.mock_calls)


@pytest.fixture
def cfwidget(aioclient_mock):
    """Two projects and their author."""
    fake = FakeCfwidget(aioclient_mock)
    fake.set("1", project_json(1, "Alpha", 100))
    fake.set("2", project_json(2, "Beta", 20))
    fake.set_author(1, 2)
    games = [{"id": 432, "slug": "minecraft"}, {"id": 1, "slug": "wow"}]
    fake.set(f"{SEARCH}/games", {"data": games, "pagination": {"totalCount": 2}})
    fake.set_search(1, 2)
    return fake


@pytest.fixture
def author_entry(hass):
    """An entry that tracks the author."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Somebody",
        unique_id="author_7",
        data={CONF_KIND: "author", CONF_ID: 7},
    )
    entry.add_to_hass(hass)
    return entry
