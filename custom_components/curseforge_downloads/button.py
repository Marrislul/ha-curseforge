"""Button that searches for projects that are not tracked yet."""

from homeassistant.components import persistent_notification
from homeassistant.components.button import ButtonEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.translation import async_get_translations

from .api import CurseForgeError, Kind
from .const import DOMAIN
from .coordinator import CurseForgeConfigEntry, CurseForgeCoordinator
from .entity import CurseForgeEntity, author_url

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: CurseForgeConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Create the button, but not for single projects."""
    if entry.runtime_data.kind is Kind.AUTHOR:
        async_add_entities([SearchButton(entry.runtime_data)])


class SearchButton(CurseForgeEntity, ButtonEntity):
    """Adds the author's missing projects."""

    _attr_translation_key = "search_projects"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: CurseForgeCoordinator) -> None:
        """Link the device to the author's page."""
        super().__init__(coordinator, "search_projects", author_url(coordinator))

    async def async_press(self) -> None:
        """Search, then show the result as a notification."""
        try:
            found = await self.coordinator.async_search()
        except CurseForgeError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="search_failed",
                translation_placeholders={"error": str(err)},
            ) from err

        texts = await async_get_translations(
            self.hass, self.hass.config.language, "common", {DOMAIN}
        )
        key = "search_found" if found else "search_nothing_found"
        entry = self.coordinator.config_entry
        persistent_notification.async_create(
            self.hass,
            texts[f"component.{DOMAIN}.common.{key}"].format(
                projects="\n".join(f"- {project.name}" for project in found),
                count=len(self.coordinator.data.projects),
            ),
            title=f"CurseForge: {entry.title}",
            notification_id=f"{DOMAIN}_{entry.entry_id}",
        )
