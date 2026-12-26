from tools.export_solution import clean


def test_time_zone_is_replaced_in_flows_only():
    settings = {"TIME_ZONE": "Mars Standard Time"}
    assert clean("Workflows/Daily.json", b'{"timeZone": "Mars Standard Time"}', settings) == b'{"timeZone": "UTC"}'
    assert clean("solution.xml", b"Mars Standard Time", settings) == b"Mars Standard Time"
