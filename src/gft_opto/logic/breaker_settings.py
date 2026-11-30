# Interprets breaker current basis, mechanisms, pole count, and coil supplies to calculate action multipliers.

"""Equipment settings shared by every protection-zone action for a breaker."""

from gft_opto.gui import messages
import math


def voltage_supply(voltage):
    """Stable calculation group for a nominal DC voltage."""
    try:
        valid = (not isinstance(voltage, bool) and isinstance(voltage, (int, float))
                 and math.isfinite(voltage) and voltage > 0)
    except OverflowError:
        valid = False
    if not valid:
        raise ValueError(messages.BREAKER_SETTINGS_INVALID_DC_VOLTAGE)
    return f"{float(voltage)} V DC" if not float(voltage).is_integer() else f"{int(voltage)} V DC"

SUPPLY_KEYS = {
    "trip_coil_1_a": "trip_coil_1_supply", "trip_coil_2_a": "trip_coil_2_supply",
    "close_coil_a": "close_coil_supply", "motor_inrush_a": "motor_supply",
    "motor_run_a": "motor_supply",
}
SETTING_KEYS = ("coil_current_basis", "mechanism_arrangement", "pole_count", "dc_supply_voltage_v",
                *dict.fromkeys(SUPPLY_KEYS.values()))


def breaker_settings(component, zones=()):
    """Use explicit equipment values, or infer compatible defaults for older layouts."""
    props = component.get("properties", {})
    actions = [a for z in zones for a in z["actions"] if a["component"] == component["id"]]
    per_pole = any(a.get("units") == 3 and a["load"] in ("trip_coil_1_a", "trip_coil_2_a", "close_coil_a") for a in actions)
    settings = {"coil_current_basis": "per_mechanism" if per_pole else "whole_breaker",
                "mechanism_arrangement": "independent" if per_pole else "shared", "pole_count": 3,
                "dc_supply_voltage_v": 125.0}
    for supply_key in set(SUPPLY_KEYS.values()):
        supplies = {a["supply"] for a in actions if SUPPLY_KEYS[a["load"]] == supply_key and a.get("supply")}
        # A conflict is unresolved, not evidence for a third supply named DC 1.
        settings[supply_key] = next(iter(supplies)) if len(supplies) == 1 else "" if supplies else "DC 1"
    settings.update({key: props[key] for key in SETTING_KEYS if key in props})
    return settings


def resolve_breaker_action(component, action, zones, *, by_voltage=False):
    settings = breaker_settings(component, zones)
    basis, arrangement, poles = (settings[key] for key in ("coil_current_basis", "mechanism_arrangement", "pole_count"))
    if basis not in ("whole_breaker", "per_mechanism") or arrangement not in ("shared", "independent"):
        raise ValueError(messages.BREAKER_SETTINGS_REVIEW_THE_BREAKER_S_CURRENT_BASIS_AND_MECHANISM_ARRANGEMENT)
    if isinstance(poles, bool) or not isinstance(poles, int) or not 1 <= poles <= 3:
        raise ValueError(messages.LAYOUT_IO_BREAKER_POLE_COUNT_MUST_BE_BETWEEN_1_AND_3)
    if "operation" not in action:
        legacy_units = action.get("units", 1)
        allowed = (1,) if action["load"].startswith("motor_") else (1, 3)
        if isinstance(legacy_units, bool) or legacy_units not in allowed:
            raise ValueError(messages.BREAKER_SETTINGS_REPLACE_THE_LEGACY_UNITS_WITH_AN_OPERATING_ACTION_IN)
    operation = action.get("operation", "all_poles")
    if operation not in ("all_poles", "one_pole", "device"):
        raise ValueError(messages.BREAKER_SETTINGS_REPLACE_THE_LEGACY_UNITS_WITH_AN_OPERATING_ACTION_IN)
    motor = action["load"].startswith("motor_")
    if motor:
        units = 1
    elif operation == "one_pole":
        if arrangement != "independent" or basis != "per_mechanism":
            raise ValueError(messages.BREAKER_SETTINGS_ONE_POLE_OPERATION_REQUIRES_INDEPENDENT_MECHANISMS_AND_A_PER)
        units = 1
    else:
        units = poles if arrangement == "independent" and basis == "per_mechanism" else 1
    supply = (voltage_supply(settings["dc_supply_voltage_v"]) if by_voltage
              else settings[SUPPLY_KEYS[action["load"]]])
    if not isinstance(supply, str) or not supply.strip():
        raise ValueError(messages.BREAKER_SETTINGS_SET_THIS_COIL_S_DC_SUPPLY_IN_THE_SELECTED)
    return supply.strip(), units
