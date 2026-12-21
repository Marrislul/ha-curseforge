"""Download sensors."""

from typing import Any

from homeassistant.components.sensor import SensorEntity, SensorStateClass
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api import Kind
from .const import CONF_ID
from .coordinator import CurseForgeConfigEntry, CurseForgeCoordinator
from .entity import CurseForgeEntity, author_url

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: CurseForgeConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Create the sensors, also for projects that show up later."""
    coordinator = entry.runtime_data
    known: set[int] = set()

    @callback
    def add_new_projects() -> None:
        new = [project for project in coordinator.data.projects if project not in known]
        known.update(new)
        async_add_entities(ProjectSensor(coordinator, project) for project in new)

    if coordinator.kind is Kind.AUTHOR:
        async_add_entities([TotalSensor(coordinator)])
    add_new_projects()
    entry.async_on_unload(coordinator.async_add_listener(add_new_projects))


class DownloadSensor(CurseForgeEntity, SensorEntity):
    """Base of both sensors."""

    _attr_native_unit_of_measurement = "downloads"
    # Not TOTAL_INCREASING: numbers can also go down, e.g. when a project is
    # deleted, and that must not count as a restart from zero.
    _attr_state_class = SensorStateClass.TOTAL


class TotalSensor(DownloadSensor):
    """Downloads of all projects of an author."""

    _attr_translation_key = "total_downloads"

    def __init__(self, coordinator: CurseForgeCoordinator) -> None:
        """Link the device to the author's page."""
        super().__init__(coordinator, "total", author_url(coordinator))

    @property
    def native_value(self) -> int | None:
        """Return the sum."""
        return self.coordinator.data.total


class ProjectSensor(DownloadSensor):
    """Downloads of one project."""

    def __init__(self, coordinator: CurseForgeCoordinator, project_id: int) -> None:
        """Name the sensor after the project, unless the device already is."""
        project = coordinator.data.projects[project_id]
        is_author = coordinator.kind is Kind.AUTHOR
        url = author_url(coordinator) if is_author else project.url
        super().__init__(coordinator, str(project_id), url)
        self._project_id = project_id
        if is_author:
            self._attr_translation_key = "project_downloads"
            self._attr_translation_placeholders = {"project": project.name}
        else:
            self._attr_translation_key = "downloads"

    @property
    def available(self) -> bool:
        """Return False if the project is gone."""
        return super().available and self._project_id in self.coordinator.data.projects

    @property
    def native_value(self) -> int:
        """Return the number of downloads."""
        return self.coordinator.data.projects[self._project_id].downloads

    @property
    def entity_picture(self) -> str | None:
        """Return the project's logo."""
        if project := self.coordinator.data.projects.get(self._project_id):
            return project.image
        return None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return where to find the project."""
        if project := self.coordinator.data.projects.get(self._project_id):
            return {CONF_ID: project.id, "url": project.url}
        return None
