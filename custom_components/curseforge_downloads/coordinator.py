"""Loads the numbers of one config entry."""

import asyncio
from collections.abc import Iterable
from dataclasses import dataclass
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import CurseForgeClient, CurseForgeError, Kind, NotFoundError, Project
from .const import CONF_EXTRA_PROJECTS, CONF_ID, CONF_KIND, DOMAIN, UPDATE_INTERVAL

_LOGGER = logging.getLogger(__name__)

# cfwidget is a free service with limited resources.
MAX_PARALLEL_REQUESTS = 3

type CurseForgeConfigEntry = ConfigEntry[CurseForgeCoordinator]


@dataclass(frozen=True)
class CurseForgeData:
    """The projects of a config entry."""

    projects: dict[int, Project]
    # None while the number of at least one project is unknown. A sum without it
    # would look like a drop in the statistics.
    total: int | None


class CurseForgeCoordinator(DataUpdateCoordinator[CurseForgeData]):
    """Loads a single project, or all projects of an author."""

    config_entry: CurseForgeConfigEntry

    def __init__(self, hass: HomeAssistant, entry: CurseForgeConfigEntry) -> None:
        """Set up the hourly update."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} {entry.title}",
            update_interval=UPDATE_INTERVAL,
            always_update=False,
        )
        self.kind = Kind(entry.data[CONF_KIND])
        self._client = CurseForgeClient(async_get_clientsession(hass))
        self._limit = asyncio.Semaphore(MAX_PARALLEL_REQUESTS)
        # Without it, an update that is running during a search would drop the
        # projects that the search has just added.
        self._lock = asyncio.Lock()

    async def async_search(self) -> list[Project]:
        """Add the author's projects that are not tracked yet and return them."""
        async with self._lock:
            tracked = self.data.projects
            games = {project.game for project in tracked.values() if project.game}
            if not games:
                raise CurseForgeError("No game to search in")
            project_ids = await self._client.async_find_project_ids(
                self.config_entry.data[CONF_ID], games
            )
            results = await self._async_load(sorted(project_ids - tracked.keys()))
            found = {i: result for i, result in results.items() if isinstance(result, Project)}
            if found:
                # cfwidget lists them itself from now on, but only after a while.
                extra = self.config_entry.options.get(CONF_EXTRA_PROJECTS, [])
                self.hass.config_entries.async_update_entry(
                    self.config_entry,
                    options={CONF_EXTRA_PROJECTS: list(dict.fromkeys((*extra, *found)))},
                )
                total = self.data.total
                if total is not None:
                    total += sum(project.downloads for project in found.values())
                self.async_set_updated_data(CurseForgeData(tracked | found, total))
            if len(found) < len(results):
                failed = ", ".join(str(i) for i in results if i not in found)
                raise CurseForgeError(f"Projects that could not be loaded: {failed}")
            return list(found.values())

    async def _async_update_data(self) -> CurseForgeData:
        async with self._lock:
            return await self._async_load_data()

    async def _async_load_data(self) -> CurseForgeData:
        target_id: int = self.config_entry.data[CONF_ID]
        try:
            if self.kind is Kind.PROJECT:
                project = await self._client.async_get_project(target_id)
                return CurseForgeData({project.id: project}, project.downloads)
            author = await self._client.async_get_author(target_id)
        except CurseForgeError as err:
            raise UpdateFailed(f"Update of {self.config_entry.title} failed: {err}") from err

        extra: list[int] = self.config_entry.options.get(CONF_EXTRA_PROJECTS, [])
        results = await self._async_load((*author.project_ids, *extra))

        projects: dict[int, Project] = {}
        failed: list[int] = []
        for project_id, result in results.items():
            if isinstance(result, Project):
                projects[project_id] = result
            elif isinstance(result, NotFoundError):
                _LOGGER.debug("Project %s does not exist anymore", project_id)
            elif self.data and project_id in self.data.projects:
                _LOGGER.debug("Keeping the last number of project %s: %s", project_id, result)
                projects[project_id] = self.data.projects[project_id]
                failed.append(project_id)
            else:
                _LOGGER.warning("Project %s could not be loaded: %s", project_id, result)
                failed.append(project_id)

        if failed and len(failed) == len(results):
            raise UpdateFailed(f"No project of {author.name} could be loaded")
        complete = all(project_id in projects for project_id in failed)
        total = sum(project.downloads for project in projects.values())
        return CurseForgeData(projects, total if complete else None)

    async def _async_load(
        self, project_ids: Iterable[int]
    ) -> dict[int, Project | CurseForgeError]:
        # A dict instead of a set keeps the order.
        unique = list(dict.fromkeys(project_ids))
        results = await asyncio.gather(*map(self._async_get_project, unique))
        return dict(zip(unique, results, strict=True))

    async def _async_get_project(self, project_id: int) -> Project | CurseForgeError:
        async with self._limit:
            try:
                return await self._client.async_get_project(project_id)
            except CurseForgeError as err:
                return err
