"""Independent WPE/Cog evaluation and audit module for Whale (0.0.12).

Evaluates Cage, URL tiles, VA-API/codecs, 4K60 readiness, input, cookie
persistence, clean return/handoff and resource consumption against Firefox
without altering Whale's production Firefox kiosk or runtime configuration.
"""

from .metrics import MetricSample, ProcessTreeSampler, RunMetrics, summarise_samples
from .probe import EnvironmentReport, probe_environment
from .profiles import AuditProfilePaths, build_cog_command, build_firefox_command, prepare_profile_paths
from .tiles import UrlTile, discover_url_tiles, resolve_audit_target

__all__ = [
    "AuditProfilePaths",
    "EnvironmentReport",
    "MetricSample",
    "ProcessTreeSampler",
    "RunMetrics",
    "UrlTile",
    "build_cog_command",
    "build_firefox_command",
    "discover_url_tiles",
    "prepare_profile_paths",
    "probe_environment",
    "resolve_audit_target",
    "summarise_samples",
]
