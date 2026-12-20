"""Client for cfwidget.com, which passes on public CurseForge project data.

The official CurseForge API is not used on purpose: every user would have to
apply for a key, and its terms forbid saving the data, which is what Home
Assistant's history does.
"""

import asyncio
from dataclasses import dataclass
from enum import StrEnum
import json
from typing import Any
from urllib.parse import quote, unquote, urlsplit

import aiohttp

API_URL = "https://api.cfwidget.com"
# For a project it has not seen lately, cfwidget loads the whole file list from
# CurseForge before it answers.
TIMEOUT_SECONDS = 60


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
        data = await self._async_get(quote(str(project)))
        try:
            return Project(
                id=int(data["id"]),
                name=str(data["title"]),
                downloads=int(data["downloads"]["total"]),
                url=(data.get("urls") or {}).get("curseforge") or None,
                image=data.get("thumbnail") or None,
            )
        except (KeyError, TypeError, ValueError) as err:
            raise CurseForgeError(f"Unexpected data for project {project}") from err

    async def async_get_author(self, author: int | str) -> Author:
        """Load an author by ID or name."""
        path = str(author) if isinstance(author, int) else f"search/{quote(author, '')}"
        data = await self._async_get(f"author/{path}")
        try:
            return Author(
                id=int(data["id"]),
                name=str(data["username"]),
                project_ids=tuple(int(p["id"]) for p in data["projects"] or ()),
            )
        except (KeyError, TypeError, ValueError) as err:
            raise CurseForgeError(f"Unexpected data for author {author}") from err

    async def _async_get(self, path: str) -> Any:
        try:
            async with (
                asyncio.timeout(TIMEOUT_SECONDS),
                self._session.get(f"{API_URL}/{path}") as response,
            ):
                status = response.status
                body = await response.read()
        except (aiohttp.ClientError, TimeoutError) as err:
            raise CurseForgeError(f"cfwidget.com cannot be reached: {err!r}") from err

        # Unknown authors are answered with status 500 and this text.
        if status == 404 or (status == 500 and b"record not found" in body):
            raise NotFoundError(path)
        if status != 200:
            raise CurseForgeError(f"cfwidget.com answered with status {status}")
        try:
            return json.loads(body)
        except ValueError as err:
            raise CurseForgeError("cfwidget.com did not answer with JSON") from err
