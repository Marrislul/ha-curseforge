"""Setup in the user interface."""

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import TextSelector, TextSelectorConfig

from .api import (
    Author,
    CurseForgeClient,
    CurseForgeError,
    InvalidTargetError,
    Kind,
    NotFoundError,
    Project,
    parse_target,
)
from .const import CONF_EXTRA_PROJECTS, CONF_ID, CONF_KIND, CONF_TARGET, DOMAIN


class CurseForgeConfigFlow(ConfigFlow, domain=DOMAIN):
    """Asks for a link, a project ID or a user name."""

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show the form and look up the input."""
        errors: dict[str, str] = {}
        if user_input is not None:
            client = CurseForgeClient(async_get_clientsession(self.hass))
            try:
                target = parse_target(user_input[CONF_TARGET])
                found: Author | Project
                if target.kind is Kind.AUTHOR:
                    found = await client.async_get_author(target.value)
                else:
                    found = await client.async_get_project(target.value)
            except InvalidTargetError:
                errors[CONF_TARGET] = "invalid_target"
            except NotFoundError:
                errors[CONF_TARGET] = f"{target.kind}_not_found"
            except CurseForgeError:
                errors["base"] = "cannot_connect"
            else:
                await self.async_set_unique_id(f"{target.kind}_{found.id}")
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=found.name,
                    data={CONF_KIND: target.kind.value, CONF_ID: found.id},
                )

        schema = vol.Schema({vol.Required(CONF_TARGET): TextSelector()})
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(schema, user_input),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> "CurseForgeOptionsFlow":
        """Return the options of author entries."""
        return CurseForgeOptionsFlow()

    @classmethod
    @callback
    def async_supports_options_flow(cls, config_entry: ConfigEntry) -> bool:
        """Single projects have no options."""
        return config_entry.data[CONF_KIND] == Kind.AUTHOR


class CurseForgeOptionsFlow(OptionsFlowWithReload):
    """Adds projects that cfwidget does not list for the author."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show the list of additional projects and look up new ones."""
        errors: dict[str, str] = {}
        placeholders = {"project": ""}
        current: list[int] = self.config_entry.options.get(CONF_EXTRA_PROJECTS, [])
        if user_input is not None:
            client = CurseForgeClient(async_get_clientsession(self.hass))
            project_ids: list[int] = []
            try:
                for text in user_input.get(CONF_EXTRA_PROJECTS, []):
                    placeholders["project"] = text
                    target = parse_target(text)
                    if target.kind is not Kind.PROJECT:
                        raise InvalidTargetError(text)
                    # Known ones are not looked up again: one that was deleted on
                    # CurseForge must not block the form.
                    if target.value in map(str, current):
                        project_ids.append(int(target.value))
                    else:
                        project = await client.async_get_project(target.value)
                        project_ids.append(project.id)
            except InvalidTargetError:
                errors[CONF_EXTRA_PROJECTS] = "invalid_project"
            except NotFoundError:
                errors[CONF_EXTRA_PROJECTS] = "project_not_found"
            except CurseForgeError:
                errors["base"] = "cannot_connect"
            else:
                return self.async_create_entry(
                    data={CONF_EXTRA_PROJECTS: list(dict.fromkeys(project_ids))}
                )

        schema = vol.Schema(
            {
                vol.Optional(CONF_EXTRA_PROJECTS): TextSelector(
                    TextSelectorConfig(multiple=True)
                )
            }
        )
        suggested = user_input or {CONF_EXTRA_PROJECTS: [str(i) for i in current]}
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(schema, suggested),
            errors=errors,
            description_placeholders=placeholders,
        )
