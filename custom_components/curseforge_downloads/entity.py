"""Base of all entities."""

from urllib.parse import quote

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import CurseForgeCoordinator


class CurseForgeEntity(CoordinatorEntity[CurseForgeCoordinator]):
    """Sets the unique ID and the device, one per config entry."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: CurseForgeCoordinator, key: str, url: str | None) -> None:
        """Link the device to a page on CurseForge."""
        super().__init__(coordinator)
        entry = coordinator.config_entry
        self._attr_unique_id = f"{entry.unique_id}_{key}"
        self._attr_device_info = DeviceInfo(
            entry_type=DeviceEntryType.SERVICE,
            identifiers={(DOMAIN, str(entry.unique_id))},
            name=entry.title,
            manufacturer="CurseForge",
            configuration_url=url,
        )


def author_url(coordinator: CurseForgeCoordinator) -> str:
    """Return the link to the author's page."""
    return f"https://www.curseforge.com/members/{quote(coordinator.config_entry.title, '')}/projects"
