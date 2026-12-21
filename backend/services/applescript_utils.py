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
