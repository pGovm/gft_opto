# Defines the station's DC supplies (batteries): a name and a nominal voltage for each.

"""Named DC supplies.

Loads are totalled per named supply, never per voltage: two batteries at the
same voltage are separate supplies with separate totals. The voltage is
recorded for the reports; it does not scale any current.

Layouts and netlists keep the list under ``"dc_supplies"``. Files written
before the list existed have none, so it is built from the names they use.
"""

import math
import re

from gft_opto.gui import messages
from gft_opto.logic.breaker_settings import SUPPLY_KEYS, breaker_settings

DEFAULT_VOLTAGE_V = 125.0
DEFAULT_NAMES = ("DC 1", "DC 2")
# Station batteries are 24 to 250 V; this only rejects typing mistakes.
MAX_VOLTAGE_V = 1000.0


def default_supplies(voltage=DEFAULT_VOLTAGE_V):
    """The list a new layout starts with: DC 1 and DC 2."""
    return [{"name": name, "voltage_V": float(voltage)} for name in DEFAULT_NAMES]


def name_key(name):
    """Names that differ only in case or spacing count as the same name."""
    return " ".join(name.split()).casefold()


def natural_key(name):
    """Sort "DC 2" before "DC 10"."""
    return [int(part) if part.isdigit() else part.casefold() for part in re.split(r"(\d+)", name)]


def valid_voltage(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        return math.isfinite(value) and 0 < value <= MAX_VOLTAGE_V
    except OverflowError:
        return False


def validate_supplies(supplies):
    """Return a cleaned copy of a supply list, or raise ValueError naming the problem."""
    if not isinstance(supplies, list) or not all(isinstance(entry, dict) for entry in supplies):
        raise ValueError(messages.DC_SUPPLIES_INVALID_LIST)
    if not supplies:
        raise ValueError(messages.DC_SUPPLIES_NONE)
    cleaned, seen = [], set()
    for entry in supplies:
        name = entry.get("name")
        if not isinstance(name, str) or not name.strip():
            raise ValueError(messages.DC_SUPPLIES_NAME_REQUIRED)
        name = name.strip()
        if name_key(name) in seen:
            raise ValueError(messages.DC_SUPPLIES_DUPLICATE_NAME.format(name))
        seen.add(name_key(name))
        voltage = entry.get("voltage_V")
        if not valid_voltage(voltage):
            raise ValueError(messages.DC_SUPPLIES_INVALID_VOLTAGE.format(name, MAX_VOLTAGE_V))
        cleaned.append({"name": name, "voltage_V": float(voltage)})
    return cleaned


def default_supply_name(netlist):
    """Supply for breaker coils that have none chosen.

    This is DC 1, as in every earlier version, unless the list no longer has a
    DC 1; then it is the first supply in the list. Never raises: a broken list
    is reported by validate_supplies instead.
    """
    supplies = netlist.get("dc_supplies") if isinstance(netlist, dict) else None
    if isinstance(supplies, list):
        names = [entry["name"].strip() for entry in supplies
                 if isinstance(entry, dict) and isinstance(entry.get("name"), str) and entry["name"].strip()]
        if names and "DC 1" not in names:
            return names[0]
    return "DC 1"


def supply_users(netlist, zones):
    """Map each supply name in use to the loads that use it, for messages.

    Breakers count with the supply each coil and motor would use, including
    the default for coils with none chosen. Load rows count with the supply
    they name.
    """
    from gft_opto.logic.protection_study import kind  # imports this module
    default = default_supply_name(netlist)
    users = {}
    components = sorted(netlist.get("components", []),
                        key=lambda c: natural_key(str(c.get("label") or c.get("id"))))
    for component in components:
        if kind(component) != "breaker":
            continue
        label = component.get("label") or component.get("id")
        settings = breaker_settings(component, zones, default_supply=default)
        for load, key in SUPPLY_KEYS.items():
            if load == "motor_run_a":
                continue  # Inrush and running share the motor's supply.
            name = settings.get(key)
            if isinstance(name, str) and name.strip():
                title = key.removesuffix("_supply").replace("_", " ").title()
                users.setdefault(name.strip(), []).append(f"{label} ({title})")
    for zone in zones:
        for action in zone.get("actions", []):
            name = action.get("supply")
            if isinstance(name, str) and name.strip():
                users.setdefault(name.strip(), []).append(f"a load row in {zone.get('name', zone.get('id'))}")
    return {name: list(dict.fromkeys(entries)) for name, entries in users.items()}


def supplies_for(netlist, zones=()):
    """The netlist's supply list, or one built from the names in use.

    Files from before the list existed get DC 1, DC 2 and each other name they
    use, at the netlist's voltage (125 V unless it says otherwise), the same
    list the application gives them when they are opened.
    """
    if "dc_supplies" in netlist:
        return validate_supplies(netlist["dc_supplies"])
    voltage = netlist.get("voltage_V", DEFAULT_VOLTAGE_V)
    if not valid_voltage(voltage):
        voltage = DEFAULT_VOLTAGE_V
    return merged_with_defaults([], supply_users(netlist, zones), voltage)


def merged_with_defaults(supplies, used_names, voltage=DEFAULT_VOLTAGE_V):
    """A list with DC 1, DC 2 and any name in use added if missing.

    Used for files from before the list existed.
    """
    voltage = float(voltage)
    result = list(supplies)
    known = {name_key(entry["name"]) for entry in result}
    for name in sorted(set(DEFAULT_NAMES) | set(used_names), key=natural_key):
        if name_key(name) not in known:
            result.append({"name": name, "voltage_V": voltage})
            known.add(name_key(name))
    return result


def supply_label(name, supplies):
    """ "DC 1 (125 V)" for a defined supply, or the bare name if it is not defined."""
    for entry in supplies or ():
        if entry["name"] == name:
            return f"{name} ({entry['voltage_V']:g} V)"
    return name


def supply_list_text(report):
    """One line naming each supply and its voltage, for the reports."""
    supplies = report.get("dc_supplies") or []
    if not supplies:
        return "DC supplies: not recorded."
    return ("DC supplies: " + ", ".join(supply_label(entry["name"], supplies) for entry in supplies)
            + ". Voltages are nominal and do not scale the currents.")
