"""CurseForge Downloads: download numbers of CurseForge projects as sensors."""

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .coordinator import CurseForgeConfigEntry, CurseForgeCoordinator

PLATFORMS = [Platform.BUTTON, Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: CurseForgeConfigEntry) -> bool:
    """Load the first numbers, then create the entities."""
    coordinator = CurseForgeCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: CurseForgeConfigEntry) -> bool:
    """Remove the entities."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
