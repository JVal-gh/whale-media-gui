"""Names shared by the GUI and its optional supervisor."""

HANDOFF_EXIT_STATUS = 42
RETURN_FROM_FAILSAFE_STATUS = 43
RESTART_EXIT_STATUS = 44
DRM_HOTPLUG_RESTART_STATUS = 45
UPDATE_RESTART_STATUS = 46
RESTART_FOCUS_PATH_ENV = "WHALE_RESTART_FOCUS_PATH"
PHYSICAL_OUTPUT_BUSY_STATUS = 75
SUPERVISED_ENV = "WHALE_SUPERVISED"
CONTROLLER_POLICY_ENV = "WHALE_CONTROLLER_POLICY"
MOONLIGHT_COMMAND = ("flatpak", "run", "com.moonlight_stream.Moonlight")
REQUEST_PATH_ENV = "WHALE_SESSION_REQUEST"
ACTIONS_ENV = "WHALE_SESSION_ACTIONS"
RETURN_TILE_ENV = "WHALE_RETURN_TILE_ID"
RETURN_ERROR_ENV = "WHALE_SESSION_FAILED"
AUTO_ROLLBACK_NOTICE_ENV = "WHALE_AUTO_ROLLBACK_NOTICE"
READY_FD_ENV = "WHALE_STARTUP_READY_FD"
X11_RECOVERY_ENV = "WHALE_RECOVERED_TO_X11"
X11_FAILSAFE_ENV = "WHALE_X11_FAILSAFE"


def controller_policy(env) -> str:
    """Resolve the cooperative capture policy, defaulting the test display to disabled."""
    if CONTROLLER_POLICY_ENV in env:
        return "enabled" if env[CONTROLLER_POLICY_ENV] == "enabled" else "disabled"
    display = env.get("DISPLAY", "").partition(".")[0]
    return "disabled" if display in (":2", "unix:2") else "enabled"


def take_controller_permission(env) -> bool:
    """Keep the permission in the recipient and deny capture to its descendants."""
    allowed = controller_policy(env) == "enabled"
    env[CONTROLLER_POLICY_ENV] = "disabled"
    return allowed
