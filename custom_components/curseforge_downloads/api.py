"""Client for cfwidget.com, which passes on public CurseForge project data.

The official CurseForge API is not used on purpose: every user would have to
apply for a key, and its terms forbid saving the data, which is what Home
Assistant's history does.

cfwidget only knows projects that somebody has asked it for before, and cannot
search. The IDs of an author's other projects come from curse.tools, a public
proxy for the official API. Asking cfwidget for such an ID makes it list the
project from then on.
"""

import asyncio
from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum
import json
from typing import Any
from urllib.parse import quote, unquote, urlencode, urlsplit

import aiohttp

API_URL = "https://api.cfwidget.com"
# For a project it has not seen lately, cfwidget loads the whole file list from
# CurseForge before it answers.
TIMEOUT_SECONDS = 60

SEARCH_URL = "https://api.curse.tools/v1"
# curse.tools wants to know which program is asking.
SEARCH_HEADERS = {"User-Agent": "ha-curseforge-downloads"}
# The most that the API allows.
SEARCH_PAGE_SIZE = 50


class CurseForgeError(Exception):
    """The data could not be loaded."""


class NotFoundError(CurseForgeError):
    """The project or author does not exist (or cfwidget does not know it)."""


class InvalidTargetError(ValueError):
    """The input is no link, project ID or user name."""


class Kind(StrEnum):
    """What an input points to."""

    PROJECT = "project"
    AUTHOR = "author"


@dataclass(frozen=True)
class Target:
    """A parsed input: an ID, a project path like wow/addons/masque or a name."""

    kind: Kind
    value: str


@dataclass(frozen=True)
class Project:
    """A CurseForge project."""

    id: int
    name: str
    downloads: int
    url: str | None
    image: str | None
    # Short name like "wow".
    game: str | None


@dataclass(frozen=True)
class Author:
    """A CurseForge user and the IDs of their projects."""

    id: int
    name: str
    project_ids: tuple[int, ...]


def parse_target(text: str) -> Target:
    """Tell apart project IDs, links to projects or users, and user names."""
    text = text.strip()
    if text.isascii() and text.isdecimal():
        return Target(Kind.PROJECT, text)
    if "/" not in text:
        if not text:
            raise InvalidTargetError(text)
        return Target(Kind.AUTHOR, text)

    try:
        url = urlsplit(text if "://" in text else f"https://{text}")
        host = url.hostname or ""
    except ValueError as err:
        raise InvalidTargetError(text) from err
    if host != "curseforge.com" and not host.endswith(".curseforge.com"):
        raise InvalidTargetError(text)

    match [unquote(part) for part in url.path.split("/") if part]:
        case ["members", name, *_]:
            return Target(Kind.AUTHOR, name)
        case ["projects", project_id, *_] if project_id.isdecimal():
            return Target(Kind.PROJECT, project_id)
        case [game, section, slug, *_]:
            return Target(Kind.PROJECT, f"{game}/{section}/{slug}")
    raise InvalidTargetError(text)


class CurseForgeClient:
    """Loads projects and authors."""

    def __init__(self, session: aiohttp.ClientSession) -> None:
        """Keep the shared session."""
        self._session = session

    async def async_get_project(self, project: int | str) -> Project:
        """Load a project by its ID or path."""
        data = await self._async_get(f"{API_URL}/{quote(str(project))}")
        try:
            return Project(
                id=int(data["id"]),
                name=str(data["title"]),
                downloads=int(data["downloads"]["total"]),
                url=(data.get("urls") or {}).get("curseforge") or None,
                image=data.get("thumbnail") or None,
                game=data.get("game") or None,
            )
        except (KeyError, TypeError, ValueError) as err:
            raise CurseForgeError(f"Unexpected data for project {project}") from err

    async def async_get_author(self, author: int | str) -> Author:
        """Load an author by ID or name."""
        path = str(author) if isinstance(author, int) else f"search/{quote(author, '')}"
        data = await self._async_get(f"{API_URL}/author/{path}")
        try:
            return Author(
                id=int(data["id"]),
                name=str(data["username"]),
                project_ids=tuple(int(p["id"]) for p in data["projects"] or ()),
            )
        except (KeyError, TypeError, ValueError) as err:
            raise CurseForgeError(f"Unexpected data for author {author}") from err

    async def async_find_project_ids(self, author_id: int, games: Iterable[str]) -> set[int]:
        """Search for all projects of an author, which only works per game."""
        try:
            game_ids = {game["slug"]: game["id"] for game in await self._async_search("games")}
            return {
                int(project["id"])
                for game in games
                if game in game_ids
                for project in await self._async_search(
                    "mods/search", gameId=game_ids[game], authorId=author_id
                )
            }
        except (KeyError, TypeError, ValueError) as err:
            raise CurseForgeError(f"Unexpected search result for author {author_id}") from err

    async def _async_search(self, path: str, **params: int) -> list[dict[str, Any]]:
        """Load all pages of a list."""
        found: list[dict[str, Any]] = []
        while True:
            query = urlencode({**params, "index": len(found), "pageSize": SEARCH_PAGE_SIZE})
            page = await self._async_get(f"{SEARCH_URL}/{path}?{query}", SEARCH_HEADERS)
            found += page["data"]
            if not page["data"] or len(found) >= page["pagination"]["totalCount"]:
                return found

    async def _async_get(self, url: str, headers: dict[str, str] | None = None) -> Any:
        host = urlsplit(url).hostname
        try:
            async with (
                asyncio.timeout(TIMEOUT_SECONDS),
                self._session.get(url, headers=headers) as response,
            ):
                status = response.status
                body = await response.read()
        except (aiohttp.ClientError, TimeoutError) as err:
            raise CurseForgeError(f"{host} cannot be reached: {err!r}") from err

        # Unknown authors are answered with status 500 and this text.
        if status == 404 or (status == 500 and b"record not found" in body):
            raise NotFoundError(url)
        if status != 200:
            raise CurseForgeError(f"{host} answered with status {status}")
        try:
            return json.loads(body)
        except ValueError as err:
            raise CurseForgeError(f"{host} did not answer with JSON") from err
