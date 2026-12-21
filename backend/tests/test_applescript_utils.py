from services.applescript_utils import applescript_quote, escape_applescript_string


def test_escapes_quotes_and_backslashes():
    assert escape_applescript_string('say "hi" \\ now') == 'say \\"hi\\" \\\\ now'


def test_escapes_newlines():
    assert escape_applescript_string("line one\nline two") == "line one\\nline two"


def test_quotes_value():
    assert applescript_quote("hello") == '"hello"'
