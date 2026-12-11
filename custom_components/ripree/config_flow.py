"""Config flow for ripree."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    ConfigSubentryFlow,
    OptionsFlow,
    SubentryFlowResult,
)
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    BooleanSelector,
    EntitySelector,
    EntitySelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
)

from .const import (
    CONF_CONNECTORS,
    CONF_MAX_PRICE,
    CONF_MAX_RESULTS,
    CONF_MIN_POINTS,
    CONF_MIN_POWER,
    CONF_OCM_API_KEY,
    CONF_ONLY_24H,
    CONF_ONLY_DIRECT_PAYMENT,
    CONF_ONLY_OPEN,
    CONF_ONLY_OPERATIONAL,
    CONF_ONLY_PUBLIC,
    CONF_ONLY_WITH_PRICE,
    CONF_OPERATOR_PRICES,
    CONF_ORIGIN,
    CONF_PREFERENCE,
    CONF_RADIUS,
    DEFAULT_MAX_RESULTS,
    DEFAULT_RADIUS_KM,
    DOMAIN,
    MAX_RESULTS_LIMIT,
    SUBENTRY_SEARCH,
)
from .models import CONNECTOR_TYPES
from .ocm import OcmAuthError, OcmError, OpenChargeMapClient
from .search import PREF_BALANCED, PREFERENCES

CONF_NAME = "name"


def _number(minimum: float, maximum: float, step: float, unit: str | None = None):
    config = {
        "min": minimum,
        "max": maximum,
        "step": step,
        "mode": NumberSelectorMode.BOX,
    }
    if unit:
        config["unit_of_measurement"] = unit
    return NumberSelector(NumberSelectorConfig(**config))


async def _validate_key(hass, api_key: str) -> str | None:
    """Return an error code for an Open Charge Map key, or None when valid."""
    client = OpenChargeMapClient(async_get_clientsession(hass), api_key)
    try:
        await client.async_get_around(40.4168, -3.7038, 1)
    except OcmAuthError:
        return "invalid_auth"
    except OcmError:
        return "cannot_connect"
    return None


def _settings_schema(defaults: dict[str, Any]) -> vol.Schema:
    return vol.Schema(
        {
            vol.Optional(
                CONF_OCM_API_KEY, default=defaults.get(CONF_OCM_API_KEY, "")
            ): TextSelector(TextSelectorConfig(type="password")),
            vol.Optional(
                CONF_OPERATOR_PRICES, default=defaults.get(CONF_OPERATOR_PRICES, "")
            ): TextSelector(TextSelectorConfig(multiline=True)),
        }
    )


class RipreeConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle the config flow."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Create the single RIPREE entry."""
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_configured()
        errors: dict[str, str] = {}
        if user_input is not None:
            key = (user_input.get(CONF_OCM_API_KEY) or "").strip()
            if key and (error := await _validate_key(self.hass, key)):
                errors["base"] = error
            else:
                return self.async_create_entry(
                    title="RIPREE",
                    data={CONF_OCM_API_KEY: key},
                    options={CONF_OPERATOR_PRICES: user_input.get(CONF_OPERATOR_PRICES, "")},
                )
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(_settings_schema({}), user_input),
            errors=errors,
        )

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        """Start reauthentication when Open Charge Map rejects the API key."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for a new Open Charge Map API key."""
        errors: dict[str, str] = {}
        entry = self._get_reauth_entry()
        if user_input is not None:
            key = user_input[CONF_OCM_API_KEY].strip()
            if error := await _validate_key(self.hass, key):
                errors["base"] = error
            else:
                # The options flow stores the key in options, which take precedence over data
                options = (
                    {**entry.options, CONF_OCM_API_KEY: key}
                    if CONF_OCM_API_KEY in entry.options
                    else entry.options
                )
                return self.async_update_and_abort(
                    entry, data={**entry.data, CONF_OCM_API_KEY: key}, options=options
                )
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema(
                {vol.Required(CONF_OCM_API_KEY): TextSelector(TextSelectorConfig(type="password"))}
            ),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Return the options flow."""
        return RipreeOptionsFlow()

    @classmethod
    @callback
    def async_get_supported_subentry_types(
        cls, config_entry: ConfigEntry
    ) -> dict[str, type[ConfigSubentryFlow]]:
        """Return the subentry types (one per configured search)."""
        return {SUBENTRY_SEARCH: SearchSubentryFlow}


class RipreeOptionsFlow(OptionsFlow):
    """Edit the API key and operator price overrides."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Manage the options."""
        errors: dict[str, str] = {}
        current = {
            CONF_OCM_API_KEY: self.config_entry.options.get(
                CONF_OCM_API_KEY, self.config_entry.data.get(CONF_OCM_API_KEY, "")
            ),
            CONF_OPERATOR_PRICES: self.config_entry.options.get(CONF_OPERATOR_PRICES, ""),
        }
        if user_input is not None:
            key = (user_input.get(CONF_OCM_API_KEY) or "").strip()
            if (
                key
                and key != current[CONF_OCM_API_KEY]
                and (error := await _validate_key(self.hass, key))
            ):
                errors["base"] = error
            if not errors:
                return self.async_create_entry(
                    data={
                        CONF_OCM_API_KEY: key,
                        CONF_OPERATOR_PRICES: user_input.get(CONF_OPERATOR_PRICES, ""),
                    }
                )
            current = user_input
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(_settings_schema({}), current),
            errors=errors,
        )


class SearchSubentryFlow(ConfigSubentryFlow):
    """Create or edit a search around a tracked entity."""

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        """Add a search."""
        return await self._async_step_form("user", user_input, {})

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """Edit a search."""
        subentry = self._get_reconfigure_subentry()
        return await self._async_step_form("reconfigure", user_input, dict(subentry.data))

    async def _async_step_form(
        self, step_id: str, user_input: dict[str, Any] | None, current: dict[str, Any]
    ) -> SubentryFlowResult:
        if user_input is not None:
            data = {k: v for k, v in user_input.items() if v not in (None, "")}
            data[CONF_MIN_POINTS] = int(data.get(CONF_MIN_POINTS, 1))
            data[CONF_MAX_RESULTS] = int(data.get(CONF_MAX_RESULTS, DEFAULT_MAX_RESULTS))
            title = data[CONF_NAME]
            if step_id == "reconfigure":
                return self.async_update_and_abort(
                    self._get_entry(),
                    self._get_reconfigure_subentry(),
                    title=title,
                    data=data,
                )
            return self.async_create_entry(title=title, data=data)

        schema = vol.Schema(
            {
                vol.Required(CONF_NAME): str,
                vol.Required(CONF_ORIGIN): EntitySelector(
                    EntitySelectorConfig(domain=["zone", "person", "device_tracker", "sensor"])
                ),
                vol.Required(CONF_RADIUS, default=DEFAULT_RADIUS_KM): _number(1, 200, 1, "km"),
                vol.Required(CONF_MIN_POWER, default=0): _number(0, 350, 1, "kW"),
                vol.Optional(CONF_CONNECTORS, default=[]): SelectSelector(
                    SelectSelectorConfig(
                        options=CONNECTOR_TYPES,
                        multiple=True,
                        mode=SelectSelectorMode.DROPDOWN,
                        translation_key="connectors",
                    )
                ),
                vol.Required(CONF_MIN_POINTS, default=1): _number(1, 20, 1),
                vol.Required(CONF_ONLY_24H, default=False): BooleanSelector(),
                vol.Required(CONF_ONLY_OPEN, default=False): BooleanSelector(),
                vol.Required(CONF_ONLY_OPERATIONAL, default=False): BooleanSelector(),
                vol.Required(CONF_ONLY_PUBLIC, default=False): BooleanSelector(),
                vol.Required(CONF_ONLY_WITH_PRICE, default=False): BooleanSelector(),
                vol.Required(CONF_ONLY_DIRECT_PAYMENT, default=False): BooleanSelector(),
                vol.Optional(CONF_MAX_PRICE): _number(0, 2, 0.01, "€/kWh"),
                vol.Required(CONF_PREFERENCE, default=PREF_BALANCED): SelectSelector(
                    SelectSelectorConfig(
                        options=PREFERENCES,
                        mode=SelectSelectorMode.DROPDOWN,
                        translation_key="preference",
                    )
                ),
                vol.Required(CONF_MAX_RESULTS, default=DEFAULT_MAX_RESULTS): _number(
                    1, MAX_RESULTS_LIMIT, 1
                ),
            }
        )
        return self.async_show_form(
            step_id=step_id,
            data_schema=self.add_suggested_values_to_schema(
                schema, user_input or {**current, CONF_NAME: self._title(current)}
            ),
        )

    def _title(self, current: dict[str, Any]) -> str:
        return current.get(CONF_NAME, "")
