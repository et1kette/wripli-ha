"""Tests for the entities: what each one shows, and what the controls send to the portal."""

from collections.abc import Callable
from typing import Any

import pytest
from pytest_homeassistant.common import MockConfigEntry, load_fixture
from pytest_homeassistant.test_util.aiohttp import AiohttpClientMocker

from custom_components.wripli.api.client import BASE_URL, MANUAL_REGEN_PATH, SET_VACATION_PATH, SILENCE_ALARMS_PATH
from custom_components.wripli.const import DOMAIN, MANUFACTURER
from custom_components.wripli.service_actions import SERVICE_REFRESH_DATA
from homeassistant.components.button import DOMAIN as BUTTON_DOMAIN, SERVICE_PRESS
from homeassistant.components.switch import DOMAIN as SWITCH_DOMAIN
from homeassistant.const import (
    ATTR_CONFIG_ENTRY_ID,
    ATTR_ENTITY_ID,
    SERVICE_TURN_ON,
    STATE_OFF,
    STATE_ON,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr, entity_registry as er

DEVICE = "test_house"
MAC = "AABBCCDDEEFF"


@pytest.mark.usefixtures("init_integration")
@pytest.mark.parametrize(
    ("entity_id", "state"),
    [
        (f"sensor.{DEVICE}_current_flow", STATE_UNKNOWN),
        (f"sensor.{DEVICE}_water_used_today", "44.0"),
        (f"sensor.{DEVICE}_peak_flow_last_7_days", "7.0"),
        (f"sensor.{DEVICE}_capacity_remaining", STATE_UNKNOWN),
        (f"sensor.{DEVICE}_days_until_regeneration", "11"),
        (f"sensor.{DEVICE}_errors", "0"),
        (f"binary_sensor.{DEVICE}_problem", STATE_OFF),
        (f"switch.{DEVICE}_vacation_mode", STATE_OFF),
    ],
)
async def test_entities_show_the_dashboard_values(hass: HomeAssistant, entity_id: str, state: str) -> None:
    """Every entity takes its state from the portal; flow and capacity stay unknown until the device reports live."""
    assert hass.states.get(entity_id).state == state


async def test_errors_turn_the_problem_sensor_on(
    hass: HomeAssistant,
    mock_portal: Callable[..., None],
    config_entry: MockConfigEntry,
) -> None:
    """A dashboard reporting errors turns the problem sensor on."""
    mock_portal(dashboard=load_fixture("dashboard.html").replace("0 Errors", "2 Errors"))
    config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    assert hass.states.get(f"binary_sensor.{DEVICE}_problem").state == STATE_ON
    assert hass.states.get(f"sensor.{DEVICE}_errors").state == "2"


async def test_device_is_identified_by_its_mac_address(
    init_integration: MockConfigEntry,
    device_registry: dr.DeviceRegistry,
) -> None:
    """The device carries the portal's name and model and is identified by its normalised MAC address."""
    device = device_registry.async_get_device_by_identifier(
        (DOMAIN, dr.format_mac(MAC)),
        init_integration.entry_id,
    )

    assert device is not None
    assert device.name == "Test House"
    assert device.manufacturer == MANUFACTURER
    assert device.model == "Evolve"
    assert (dr.CONNECTION_NETWORK_MAC, "aa:bb:cc:dd:ee:ff") in device.connections


@pytest.mark.usefixtures("init_integration")
async def test_wifi_network_is_disabled_by_default(entity_registry: er.EntityRegistry) -> None:
    """The WiFi network name is diagnostic detail and stays off until the user enables it."""
    entry = entity_registry.async_get(f"sensor.{DEVICE}_wifi_network")

    assert entry is not None
    assert entry.unique_id == "aa:bb:cc:dd:ee:ff_wifi_network"
    assert entry.disabled_by is er.RegistryEntryDisabler.INTEGRATION


@pytest.mark.usefixtures("init_integration")
@pytest.mark.parametrize(
    ("domain", "service", "entity_id", "path", "data"),
    [
        pytest.param(
            SWITCH_DOMAIN,
            SERVICE_TURN_ON,
            f"switch.{DEVICE}_vacation_mode",
            SET_VACATION_PATH,
            {"macAddress": MAC, "vacationModeOn": "true"},
            id="vacation_on",
        ),
        pytest.param(
            BUTTON_DOMAIN,
            SERVICE_PRESS,
            f"button.{DEVICE}_regenerate_now",
            MANUAL_REGEN_PATH,
            {"macAddress": MAC},
            id="regenerate_now",
        ),
        pytest.param(
            BUTTON_DOMAIN,
            SERVICE_PRESS,
            f"button.{DEVICE}_silence_alarms",
            SILENCE_ALARMS_PATH,
            {"macAddress": MAC},
            id="silence_alarms",
        ),
    ],
)
async def test_controls_send_the_portal_command(
    hass: HomeAssistant,
    portal_calls: Callable[[str, str], list[Any]],
    domain: str,
    service: str,
    entity_id: str,
    path: str,
    data: dict[str, str],
) -> None:
    """Each control posts the same form the portal's own page sends, for its own device."""
    await hass.services.async_call(domain, service, {ATTR_ENTITY_ID: entity_id}, blocking=True)

    assert portal_calls("POST", path) == [data]


@pytest.mark.usefixtures("init_integration")
async def test_rejected_vacation_change_raises_translated_error(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_portal: Callable[..., None],
) -> None:
    """A change the portal reports as unsuccessful surfaces as a translated HomeAssistantError."""
    aioclient_mock.clear_requests()
    aioclient_mock.post(f"{BASE_URL}{SET_VACATION_PATH}", json={"success": False})
    mock_portal()

    with pytest.raises(HomeAssistantError) as err:
        await hass.services.async_call(
            SWITCH_DOMAIN,
            SERVICE_TURN_ON,
            {ATTR_ENTITY_ID: f"switch.{DEVICE}_vacation_mode"},
            blocking=True,
        )

    assert err.value.translation_key == "vacation_mode_failed"


async def test_entities_go_unavailable_when_the_poll_fails(
    init_integration: MockConfigEntry,
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_portal: Callable[..., None],
) -> None:
    """A failed refresh makes the entities unavailable rather than stale."""
    aioclient_mock.clear_requests()
    mock_portal(dashboard="<html>maintenance</html>")

    await hass.services.async_call(
        DOMAIN, SERVICE_REFRESH_DATA, {ATTR_CONFIG_ENTRY_ID: init_integration.entry_id}, blocking=True
    )
    await hass.async_block_till_done()

    assert hass.states.get(f"sensor.{DEVICE}_current_flow").state == STATE_UNAVAILABLE
