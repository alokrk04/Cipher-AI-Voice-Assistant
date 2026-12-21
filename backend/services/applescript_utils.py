from datetime import datetime


def escape_applescript_string(value: str) -> str:
    """Escape a value for safe inclusion inside an AppleScript double-quoted string."""
    return (
        value.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\r\n", "\\n")
        .replace("\r", "\\n")
        .replace("\n", "\\n")
    )


def applescript_quote(value: str) -> str:
    return f'"{escape_applescript_string(value)}"'


def local_date(value: datetime) -> str:
    """Construct a local date without locale-dependent text parsing or month rollover."""
    return f"""
    set startDate to (current date)
    set day of startDate to 1
    set year of startDate to {value.year}
    set month of startDate to {value.month}
    set day of startDate to {value.day}
    set time of startDate to {value.hour * 3600 + value.minute * 60 + value.second}
    """
