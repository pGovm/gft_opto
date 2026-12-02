"""Shared error, warning and diagnostic text for the application.

Edit wording here. Numbered fields are filled with str.format() at the call site.
This module has no GUI dependencies so both logic and GUI code can use it.
"""


# Circuit Check
CIRCUIT_CHECK_NO_COMPONENTS_ON_THE_CANVAS = 'No components on the canvas.'
CIRCUIT_CHECK_JUNCTION_IS_NOT_CONNECTED = '{0}: junction is not connected'
CIRCUIT_CHECK_DANGLING_WIRE_ONLY_ONE_CONNECTION = '{0}: dangling wire (only one connection)'
CIRCUIT_CHECK_BUS_IS_NOT_CONNECTED = '{0}: bus is not connected'
CIRCUIT_CHECK_IS_NOT_CONNECTED = '{0}: {1} is not connected'
CIRCUIT_CHECK_AND_ARE_ON_THE_SAME_NODE = '{0}: {1} and {2} are on the same node'
CIRCUIT_CHECK_IS_TIED_DIRECTLY_TO = '{0} is tied directly to {1}'
CIRCUIT_CHECK_DUPLICATE_ID = '{0} is shown on {1} components'

# Layout Io
LAYOUT_IO_LAYOUT_CONTAINS_AN_INVALID_NUMBER = 'Layout contains an invalid number.'
LAYOUT_IO_COMPONENT_PROPERTIES_MUST_BE_AN_OBJECT = 'Component properties must be an object.'
LAYOUT_IO_SYMBOL_CONFLICTS_WITH_PROPERTIES_SYMBOL_TYPE = 'Symbol {0!r} conflicts with properties.symbol_type {1!r}.'
LAYOUT_IO_INVALID_BREAKER_SETTING = 'Invalid breaker setting: {0}'
LAYOUT_IO_BREAKER_POLE_COUNT_MUST_BE_BETWEEN_1_AND_3 = 'Breaker pole count must be between 1 and 3.'
LAYOUT_IO_A_DC_SUPPLY_IS_REQUIRED_FOR = 'A DC supply is required for {0}.'
LAYOUT_IO_INVALID_VALUE_FOR = 'Invalid value for {0}.'
LAYOUT_IO_UNSUPPORTED_LAYOUT_FORMAT_OR_VERSION = 'Unsupported layout format or version.'
LAYOUT_IO_A_PROJECT_NAME_IS_REQUIRED = 'A project name is required.'
LAYOUT_IO_INVALID_DRAWING_DIMENSIONS = 'Invalid drawing dimensions.'
LAYOUT_IO_INVALID_GRID_OPACITY = 'Invalid grid opacity.'
LAYOUT_IO_INVALID_SETTING = 'Invalid setting: {0}'
LAYOUT_IO_INVALID_PDF_REFERENCE = 'Invalid PDF reference.'
LAYOUT_IO_INVALID_EQUIPMENT_LIBRARY = 'Invalid equipment library.'
LAYOUT_IO_INVALID_LIBRARY_ENTRY = 'Invalid library entry.'
LAYOUT_IO_UNKNOWN_LIBRARY_SYMBOL = 'Unknown library symbol.'
LAYOUT_IO_MISSING_OR_DUPLICATE_COMPONENT_ID = 'Missing or duplicate component ID.'
LAYOUT_IO_UNKNOWN_SYMBOL = 'Unknown symbol: {0}'
LAYOUT_IO_INVALID_COMPONENT_NAME_OR_DISPLAYED_ID = 'Invalid component name or displayed ID.'
LAYOUT_IO_COMPONENT_HAS_NO_PORTS = 'Component has no ports.'
LAYOUT_IO_INVALID_COMPONENT_PORTS = 'Invalid component ports.'
LAYOUT_IO_BUS_ENDPOINTS_ARE_MISSING = 'Bus endpoints are missing.'
LAYOUT_IO_INVALID_BUS_GEOMETRY = 'Invalid bus geometry.'
LAYOUT_IO_UNEXPECTED_COMPONENT_TERMINALS = 'Unexpected component terminals.'
LAYOUT_IO_INVALID_COMPONENT_SCALE = 'Invalid component scale.'
LAYOUT_IO_INVALID_COMPONENT_POSITION = 'Invalid component position.'
LAYOUT_IO_WIRE_REFERENCES_AN_UNKNOWN_COMPONENT_OR_TERMINAL = 'Wire references an unknown component or terminal.'

# Substation Gui4
SUBSTATION_GUI4_CIRCUIT_PROBLEMS = 'Circuit check: problems found'
SUBSTATION_GUI4_OPEN_ENDS = 'Open ends:'
SUBSTATION_GUI4_CIRCUIT_COUNTS = 'Circuit check: {0} open, {1} short'
SUBSTATION_GUI4_PLACE_COMPONENTS_BEFORE_CHECK = 'Place components before checking the circuit'
SUBSTATION_GUI4_PLACE_COMPONENTS_BEFORE_EVALUATION = 'Place components before evaluating protection zones'
SUBSTATION_GUI4_REVIEW_WARNING = 'REVIEW: {0}'
SUBSTATION_GUI4_INDENTED_REVIEW_WARNING = '  REVIEW: {0}'
SUBSTATION_GUI4_SAVE_FAILED = 'Save Failed'
SUBSTATION_GUI4_COULD_NOT_SAVE_THE_LAYOUT = 'Could not save the layout:\n{0}'
SUBSTATION_GUI4_LOCATE_MISSING_OR_UNREADABLE_BACKGROUND_PDF_CANCEL_TO_OPEN = 'Locate Missing or Unreadable Background PDF (Cancel to open without it)'
SUBSTATION_GUI4_OPEN_FAILED = 'Open Failed'
SUBSTATION_GUI4_COULD_NOT_OPEN_THE_LAYOUT = 'Could not open the layout:\n{0}'
SUBSTATION_GUI4_COULD_NOT_DECODE_PDF_BACKGROUND = 'Could not decode PDF background.'
PDF_BACKGROUND_NOT_FOUND = 'Could not open {0}. The file was not found or cannot be read.'
PDF_BACKGROUND_UNREADABLE = '{0} could not be read as a PDF. It may be damaged or not a PDF file.'
PDF_BACKGROUND_PASSWORD = '{0} is password-protected. Save a copy without a password, then import that copy.'
PDF_BACKGROUND_NO_PAGES = '{0} has no page to show.'
PDF_BACKGROUND_RENDER_FAILED = '{0} could not be drawn as a background ({1}).'
PDF_BACKGROUND_FIRST_PAGE_ONLY = '{0} has {1} pages. Only page 1 is used as the drawing background.'
SUBSTATION_GUI4_SHORT_CIRCUITS = 'Short circuits:'
SUBSTATION_GUI4_SHORT_CIRCUITS_NONE = 'Short circuits: none'
SUBSTATION_GUI4_VALIDATE = 'Validate'
SUBSTATION_GUI4_PROTECTION_ZONE_SETTINGS = 'Protection Zone Settings'
SUBSTATION_GUI4_NO_COMPONENTS_TO_EVALUATE_REBUILD_THE_ONE_LINE_AND = 'No components to evaluate. Rebuild the one-line and enter its current loads.'
SUBSTATION_GUI4_ALL_CONFIGURED_ZONES_DASHED_INCOMPLETE = 'All configured zones (dashed = incomplete)'
SUBSTATION_GUI4_REVIEW_REQUIRED = 'review required'
SUBSTATION_GUI4_INCOMPLETE_CONFIGURE_REVIEW_FLAGGED_ZONES_PARTIAL_TOTALS_ARE_NOT = 'INCOMPLETE — configure/review flagged zones; partial totals are not final.'
DIAGNOSTIC_WITH_CONTEXT = '{0}: {1}'
SUBSTATION_GUI4_PROVISIONAL = 'Provisional '
SUBSTATION_GUI4_NOT_AVAILABLE_UNTIL_ZONE_ASSIGNMENTS_AND_CURRENTS_ARE_COMPLETE = '  Not available until zone assignments and currents are complete.'
SUBSTATION_GUI4_INCOMPLETE_STUDY = 'Incomplete study'
SUBSTATION_GUI4_STAGES_AND_SEPARATE_ZONE_FAULTS_ARE_NOT_ADDED_TOGETHER = 'Stages and separate zone faults are not added together. Flagged zones have provisional results only.'
SUBSTATION_GUI4_ZONE_EVALUATION_NEEDS_REVIEW_CONFIGURE_PROTECTION_ZONES = 'Zone evaluation needs review — Configure Protection Zones'
SUBSTATION_GUI4_EVALUATION_FAILED = 'Evaluation failed:\n{0}'
SUBSTATION_GUI4_ZONE_EVALUATION_FAILED_SEE_ANALYSIS_OUTPUT = 'Zone evaluation failed; see analysis output'
SUBSTATION_GUI4_INCOMPLETE_PROVISIONAL_STUDY = 'INCOMPLETE — provisional study'
SUBSTATION_GUI4_TR_TD_COLSPAN_3_NO_LOADS_RETURNED_TD_TR = "<tr><td colspan='3'>No loads returned.</td></tr>"
SUBSTATION_GUI4_THE_PDF_FILE_WAS_NOT_CREATED_OR_IS_EMPTY = 'The PDF file was not created or is empty.'
SUBSTATION_GUI4_COULD_NOT_CREATE_THE_PDF = 'Could not create the PDF:\n{0}'
SUBSTATION_GUI4_CREATE_COMPONENT = 'Create Component'
SUBSTATION_GUI4_PLEASE_ENTER_A_COMPONENT_NAME = 'Please enter a component ID.'
SUBSTATION_GUI4_IMPORT_FAILED = 'Import failed: {0}'
SUBSTATION_GUI4_IMPORT_FAILED_COULD_NOT_DECODE_RENDERED_PNG = 'Import failed: could not decode rendered PNG'
SUBSTATION_GUI4_CURRENT_MUST_BE_A_FINITE_NUMBER_GREATER_THAN_OR = 'Current must be a finite number greater than or equal to zero'
SUBSTATION_GUI4_ID_ALREADY_USED = '{0} is already used by another component. Choose a different ID.'
SUBSTATION_GUI4_CURRENT_OUTSIDE_RANGE = 'Current must be a number from 0 to {0:,.0f} A. Check the value and its units.'
SUBSTATION_GUI4_BUS_VOLTAGE_MUST_BE_A_FINITE_POSITIVE_NUMBER_OR = 'Bus voltage must be a finite positive number, or blank'

# Workspace
WORKSPACE_COULD_NOT_PASTE_COMPONENTS = 'Could not paste components: {0}'
WORKSPACE_PASTED_COMPONENT_S_REVIEW_PROTECTION_ZONE_ASSIGNMENTS = 'Pasted {0} component(s) — review protection-zone assignments'

# Zone Dialog
ZONE_DIALOG_LEGACY_SUPPLY_CONFLICTS = '\nLegacy supply conflicts: {0}'
ZONE_DIALOG_REVIEW_THESE_BREAKER_S_SUPPLY_SETTINGS_BEFORE_CONFIRMING = ". Review these breaker's supply settings before confirming."
ZONE_DIALOG_SELECT_ONLY_THE_OUTER_CT_BOUNDARIES_FOR_THIS_SCHEME = 'Select only the outer CT boundaries for this scheme. Unchecked CTs inside the zone do not split it. Review draft boundaries against the relay drawing.'
ZONE_DIALOG_OPERATING_LOADS_USE_A_SEPARATE_STAGE_FOR_RECLOSE_MOTOR = 'Operating loads — use a separate stage for reclose, motor operation, or breaker failure:'
ZONE_DIALOG_MISSING = 'Missing: {0}'
ZONE_DIALOG_MISSING_CT = 'Missing CT: {0}'
ZONE_DIALOG_REVIEW_THE_LEGACY_MULTIPLIER_AND_SELECT_WHOLE_DEVICE = 'Review the legacy multiplier and select Whole device.'
ZONE_DIALOG_INCOMPLETE_ZONE_SETTINGS = 'Incomplete Zone Settings'
ZONE_DIALOG_UNCHECK_CONFIRMATION_TO_SAVE_THESE_SETTINGS_AS_A_DRAFT = '\nUncheck confirmation to save these settings as a draft.'

# Breaker Settings
BREAKER_SETTINGS_REVIEW_THE_BREAKER_S_CURRENT_BASIS_AND_MECHANISM_ARRANGEMENT = "Review the breaker's current basis and mechanism arrangement."
BREAKER_SETTINGS_REPLACE_THE_LEGACY_UNITS_WITH_AN_OPERATING_ACTION_IN = 'Replace the legacy units with an operating action in Configure Protection Zones.'
BREAKER_SETTINGS_ONE_POLE_OPERATION_REQUIRES_INDEPENDENT_MECHANISMS_AND_A_PER = 'One-pole operation requires independent mechanisms and a per-mechanism coil current.'
BREAKER_SETTINGS_SET_THIS_COIL_S_DC_SUPPLY_IN_THE_SELECTED = "Set this coil's DC supply in the selected breaker's properties."

# Momentary Calc2
MOMENTARY_CALC2_NO_LOADS_ADDED_TO_THIS_SCENARIO = 'No loads added to this scenario!'
MOMENTARY_CALC2_PEAK_CURRENT_IS_A_THAT_S_OVER_1000_A = "Peak current is {0} A — that's over 1000 A, please double-check your inputs."
MOMENTARY_CALC2_HAS_ZERO_OR_NEGATIVE_AMPS_PLEASE_CHECK = "'{0}' has zero or negative amps — please check."
MOMENTARY_CALC2_YOU_VE_REACHED_THE_MAXIMUM_OF_SCENARIOS_REMOVE_ONE = "You've reached the maximum of {0} scenarios. Remove one before adding another."

# Protection Study
PROTECTION_STUDY_MUST_BE = '{0} must be {1}.'
PROTECTION_STUDY_NETLIST_MUST_BE_AN_OBJECT = 'Netlist must be an object.'
PROTECTION_STUDY_NETLIST_COMPONENTS_AND_CONNECTIONS_MUST_BE_LISTS = 'Netlist components and connections must be lists.'
PROTECTION_STUDY_EACH_NETLIST_COMPONENT_MUST_BE_AN_OBJECT = 'Each netlist component must be an object.'
PROTECTION_STUDY_DUPLICATE_COMPONENT_ID = 'Duplicate component ID: {0}'
PROTECTION_STUDY_PROPERTIES_MUST_BE_AN_OBJECT = '{0}: properties must be an object.'
PROTECTION_STUDY_EACH_CONNECTION_NEEDS_TWO_COMPONENT_IDS_AND_TWO_TERMINALS = 'Each connection needs two component IDs and two terminals.'
PROTECTION_STUDY_WIRE_REFERENCES_AN_UNKNOWN_COMPONENT = 'Wire references an unknown component: {0!r}, {1!r}'
PROTECTION_STUDY_DETECTED_REGION_MUST_CONTAIN_CORE_BOUNDARY_AND_CONNECTIONS = 'Detected region must contain core, boundary and connections.'
PROTECTION_STUDY_DETECTED_REGION_MUST_BE_A_LIST = 'Detected-region {0} must be a list.'
PROTECTION_STUDY_DUPLICATE_DETECTED_REGION_ID = 'Duplicate detected-region {0} ID.'
PROTECTION_STUDY_DETECTED_REGION_CORE_AND_BOUNDARIES_MUST_BE_DISJOINT = 'Detected-region core and boundaries must be disjoint.'
PROTECTION_STUDY_DETECTED_REGION_CONNECTIONS_MUST_BE_A_LIST = 'Detected-region connections must be a list.'
PROTECTION_STUDY_INVALID_DETECTED_REGION_CONNECTION = 'Invalid detected-region connection.'
PROTECTION_STUDY_INVALID_DETECTED_REGION_TERMINAL = 'Invalid detected-region terminal.'
PROTECTION_STUDY_ZONES_MUST_BE_A_LIST = 'Zones must be a list.'
PROTECTION_STUDY_EACH_SAVED_ZONE_MUST_BE_AN_OBJECT_NOT_A = 'Each saved zone must be an object, not a live Zone.'
PROTECTION_STUDY_DUPLICATE_ZONE_ID = 'Duplicate zone ID: {0}'
PROTECTION_STUDY_UNKNOWN_ZONE_KIND = '{0}: unknown zone kind.'
PROTECTION_STUDY_CONFIRMED_MUST_BE_TRUE_OR_FALSE = '{0}: confirmed must be true or false.'
PROTECTION_STUDY_BOUNDARY_CTS_MUST_BE_A_LIST = '{0}: boundary_cts must be a list.'
PROTECTION_STUDY_DUPLICATE_BOUNDARY_CTS = '{0}: duplicate boundary CTs.'
PROTECTION_STUDY_ACTIONS_MUST_BE_A_LIST = '{0}: actions must be a list.'
PROTECTION_STUDY_EACH_ACTION_MUST_BE_AN_OBJECT = '{0}: each action must be an object.'
PROTECTION_STUDY_UNKNOWN_LOAD_PROPERTY = '{0}: unknown load property.'
PROTECTION_STUDY_UNKNOWN_OPERATING_ACTION = '{0}: unknown operating action.'
PROTECTION_STUDY_UNITS_MUST_BE_AN_INTEGER_FROM_1_TO_100 = '{0}: units must be an integer from 1 to 100.'
PROTECTION_STUDY_MUST_BE_A_STRING = '{0}: {1} must be a string.'
PROTECTION_STUDY_NO_BOUNDARY_CTS_ASSIGNED_REVIEW_THE_REGION_OR_USE = 'No boundary CTs assigned. Review the region or use an explicit Manual switching scenario.'
PROTECTION_STUDY_BOUNDARY_CT_IS_MISSING = 'Boundary CT {0} is missing.'
PROTECTION_STUDY_BOUNDARY_IS_NOT_A_CT = 'Boundary {0} is not a CT.'
PROTECTION_STUDY_BOUNDARY_CT_IS_DISCONNECTED_FROM_THE_PROTECTED_REGION = 'Boundary CT {0} is disconnected from the protected region.'
PROTECTION_STUDY_BOUNDARY_CT_HAS_AN_UNNAMED_TERMINAL_VERIFY_ITS_TWO = 'Boundary CT {0} has an unnamed terminal; verify its two sides.'
PROTECTION_STUDY_BOUNDARY_CT_HAS_AN_UNCONNECTED_TERMINAL = 'Boundary CT {0} has an unconnected terminal.'
PROTECTION_STUDY_BOUNDARY_CT_IS_BYPASSED_MULTIPLE_CT_TERMINALS_REACH_THIS = 'Boundary CT {0} is bypassed: multiple CT terminals reach this region.'
PROTECTION_STUDY_THE_SELECTED_DETECTED_REGION_CHANGED_OR_IS_MISSING_SELECT = 'The selected detected region changed or is missing. Select its current region again.'
PROTECTION_STUDY_STORED_CT_BOUNDARIES_DO_NOT_MATCH_THE_SELECTED_DETECTED = 'Stored CT boundaries do not match the selected detected region.'
PROTECTION_STUDY_PROTECTED_EQUIPMENT_DOES_NOT_BELONG_TO_THE_SELECTED_DETECTED = 'Protected equipment does not belong to the selected detected region.'
PROTECTION_STUDY_PROTECTED_EQUIPMENT_IS_MISSING_OR_NOT_SELECTED = 'Protected equipment {0!r} is missing or not selected.'
PROTECTION_STUDY_PROTECTED_EQUIPMENT_MUST_BE_INSIDE_THE_REGION_NOT_AN = 'Protected equipment must be inside the region, not an assigned boundary CT.'
PROTECTION_STUDY_NO_OPERATING_LOADS_ASSIGNED_TO_THIS_ZONE = 'No operating loads assigned to this zone.'
PROTECTION_STUDY_AN_OPERATING_STAGE_IS_MISSING = 'An operating stage is missing.'
PROTECTION_STUDY_DC_SUPPLY_ASSIGNMENT_IS_MISSING = '{0}: DC supply assignment is missing.'
PROTECTION_STUDY_MOTOR_INRUSH_AND_RUNNING_CURRENT_OVERLAP_IN_STAGE = '{0}: motor inrush and running current overlap in stage {1!r}.'
PROTECTION_STUDY_DUPLICATE_PHYSICAL_LOAD_HAS_INCONSISTENT_UNITS_OR_DC_SUPPLY = '{0}: duplicate physical load has inconsistent units or DC supply in {1!r}.'
PROTECTION_STUDY_DUPLICATE_PHYSICAL_LOAD_IS_ASSIGNED_MORE_THAN_ONCE_IN_STAGE = '{0}: duplicate physical load is assigned more than once in stage {1!r}.'
PROTECTION_STUDY_OPERATING_EQUIPMENT_IS_MISSING = 'Operating equipment {0!r} is missing.'
PROTECTION_STUDY_PASSIVE_EQUIPMENT_CANNOT_SUPPLY_AN_OPERATING_COIL_MOTOR_LOAD = '{0}: passive equipment cannot supply an operating coil/motor load.'
PROTECTION_STUDY_CURRENT_IS_MISSING_OR_NOT_NUMERIC = '{0}: {1} current is missing or not numeric.'
PROTECTION_STUDY_CURRENT_MUST_BE_FINITE_AND_GREATER_THAN_ZERO = '{0}: {1} current must be finite and greater than zero.'
PROTECTION_STUDY_DUPLICATE_IDS = (
    'More than one component shows the same ID: {0}. Give each component its own '
    'ID so the results can tell them apart.'
)
PROTECTION_STUDY_CURRENT_ABOVE_DEVICE_LIMIT = (
    '{0}: {1} current of {2} A is above the {3:,.0f} A limit for one device. '
    'Check the value and its units. It is left out of this calculation.'
)
PROTECTION_STUDY_STAGE_TOTAL_CURRENT_EXCEEDS_THE_SUPPORTED_NUMERIC_RANGE = 'Stage {0!r}: total current exceeds the supported numeric range.'
PROTECTION_STUDY_REVIEW_THIS_DEVICE_S_OPERATING_ACTION = "Review this device's operating action."
PROTECTION_STUDY_DC_VOLTAGE_MUST_BE_A_FINITE_POSITIVE_NUMBER = 'DC voltage must be a finite positive number.'
PROTECTION_STUDY_HAS_INCONSISTENT_DC_SUPPLY_ASSIGNMENTS_ACROSS_THE_STUDY = '{0} / {1} has inconsistent DC supply assignments across the study.'
PROTECTION_STUDY_CONFIRM_THIS_ZONE_S_CT_BOUNDARIES_OPERATING_LOADS_STAGES = "Confirm this zone's CT boundaries, operating loads, stages, DC supplies and units."
PROTECTION_STUDY_RECONFIRM_THIS_ZONE_CONNECTIVITY_SWITCHING_STATE_OR_BREAKER_SETTINGS = 'Reconfirm this zone: connectivity, switching state or breaker settings changed, or its approval predates this detector.'
PROTECTION_STUDY_RECONFIRM_THIS_ZONE_ITS_SAVED_OPERATING_ASSIGNMENTS_OR_CT = 'Reconfirm this zone: its saved operating assignments or CT settings changed, or its configuration approval signature is missing.'
PROTECTION_STUDY_PROTECTED_EQUIPMENT_NOT_COVERED_BY_A_CONFIGURED_ZONE = 'Protected equipment not covered by a configured zone: {0}'
PROTECTION_STUDY_NO_OPERATING_ZONES_CONFIGURED_DETECTED_TOPOLOGY_REGIONS_ARE_DISPLAY = 'No operating zones configured. Detected topology regions are display-only.'

# Protection Zones
PROTECTION_ZONES_EVERY_COMPONENT_MUST_HAVE_A_NONEMPTY_STRING_INSTANCE_ID = 'Every component must have a nonempty string instance_id'
PROTECTION_ZONES_MUST_BE_A_NONEMPTY_STRING_OR_NONE = '{0} must be a nonempty string or None'
PROTECTION_ZONES_NAMESPACE_MUST_BE_A_NONEMPTY_STRING = 'namespace must be a nonempty string'
PROTECTION_ZONES_BOUNDARY_TYPES_MUST_CONTAIN_CLASSES = 'boundary_types must contain classes'
PROTECTION_ZONES_EXPECTED_A_CONNECTIONS_METHOD = '{0}: expected a connections() method'
PROTECTION_ZONES_EVERY_ZONE_MUST_HAVE_A_NONEMPTY_STRING_ZONE_ID = 'Every zone must have a nonempty string zone_id'
PROTECTION_ZONES_CORE_AND_BOUNDARY_COMPONENTS_MUST_BE_DISJOINT = '{0}: core and boundary components must be disjoint'
ZONE_DIALOG_DELETE_LOADS_TITLE = "Delete Operating Loads"
ZONE_DIALOG_DELETE_ONE_LOAD = "Delete the operating load in row {0}?"
ZONE_DIALOG_DELETE_MULTIPLE_LOADS = "Delete the {0} selected operating loads?"
LAYOUT_IO_INVALID_PDF_BOUNDS = (
    "The saved PDF background must have positive dimensions and coordinates "
    "within 1,000,000 drawing units."
)
MOMENTARY_CALC2_EXPLICIT_OPERATING_ACTIONS_REQUIRED = (
    "Automatic all-load scenarios are no longer supported. Use evaluate_netlist with "
    "configured protection zones, or build a Scenario with explicit simultaneous loads."
)
MOMENTARY_CALC2_SAVED_ZONES_REQUIRED = (
    "Saved protection-zone assignments are required. Configure zones and operating "
    "loads in the application, then save the layout before evaluating it here."
)
MOMENTARY_CALC2_NO_ZONES_IN_FILE = (
    "{0} has no saved protection zones. Configure zones and operating loads in the "
    "application and save the layout, then run this on the saved layout, or pass it "
    "with --zones when the input is a netlist."
)
MOMENTARY_CALC2_ZONES_FILE_INVALID = (
    "{0} must be a saved layout with protection zones, or a JSON list of zones."
)
DC_SUPPLIES_INVALID_LIST = "DC supplies must be a list, each with a name and a voltage."
DC_SUPPLIES_NONE = "Define at least one DC supply."
DC_SUPPLIES_NAME_REQUIRED = "Every DC supply needs a name."
DC_SUPPLIES_DUPLICATE_NAME = (
    "More than one DC supply is named {0}. Give each supply its own name; "
    "names that differ only in capitals or spaces count as the same."
)
DC_SUPPLIES_INVALID_VOLTAGE = "{0}: the voltage must be a number greater than 0 and at most {1:g} V."
DC_SUPPLIES_UNDEFINED = (
    "DC supply {0} is not in the list of DC supplies. Add it under "
    "Analysis > DC Supplies, or choose a supply from the list."
)
DC_SUPPLIES_IN_USE = (
    "{0} is still used by {1}. Choose another supply for these loads before removing it."
)
DC_SUPPLIES_LAST = "The layout needs at least one DC supply."
PROTECTION_STUDY_ASSIGNED_DEVICE_CUT_OFF_BY = (
    "{0} is assigned to this zone but is cut off from it by {1}. In Configure Zones, "
    "remove its loads, or keep them if {0} still operates for this zone "
    "(for example breaker failure or transfer trip)."
)
PROTECTION_STUDY_ASSIGNED_DEVICE_NOT_CONNECTED = (
    "{0} is assigned to this zone but is not connected to it. In Configure Zones, "
    "remove its loads, or keep them if {0} still operates for this zone "
    "(for example breaker failure or transfer trip)."
)
PROTECTION_STUDY_ASSIGNED_DEVICE_IS_OPEN = (
    "{0} is assigned to this zone but is set to {1}. In Configure Zones, remove its "
    "loads, or keep them if {0} still operates for this zone."
)
PROTECTION_STUDY_OUTSIDE_ZONE_MUST_BE_TRUE_OR_FALSE = "{0}: outside_zone must be true or false."
ZONE_DIALOG_REMOVE_CUT_OFF_LOADS = "Remove These Loads"
ZONE_DIALOG_KEEP_CUT_OFF_LOADS = "Keep Them"
ZONE_DIALOG_KEEP_CUT_OFF_LOADS_TIP = (
    "Keep these loads in this zone because the equipment still operates for it, "
    "for example for breaker failure or transfer trip."
)
CUT_OFF_PROMPT_TITLE = "Equipment Cut Off From Zones"
CUT_OFF_PROMPT_TEXT = (
    "Setting {0} to {1} cuts equipment off from zones it has loads in:\n\n{2}\n\n"
    "Remove those loads from the zones?"
)
CUT_OFF_PROMPT_DETAIL = (
    "Removed loads come back by themselves if the equipment is reconnected. Keep "
    "them if the equipment still operates for these zones, for example for breaker "
    "failure or transfer trip; the zones then need review in Configure Zones."
)
CUT_OFF_PROMPT_REMOVE = "Remove Loads"
CUT_OFF_PROMPT_KEEP = "Keep for Review"
PROTECTION_STUDY_CUT_OFF_ACTIONS_INVALID = (
    "{0}: cut_off_actions must be a list of set-aside loads, each with its action and position."
)
CUT_OFF_RESTORED = "Loads are back for {0}."
