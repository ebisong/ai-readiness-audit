"""Names vulture can't see being used (entry points and fields read from JSON by other tools)."""

# fmt: off
main  # noqa: F821 - CLI entry points called from collect_stats.py / render_report.py and the tools
