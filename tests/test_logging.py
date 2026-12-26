import json
import logging

from app.common.logging import JsonFormatter


def test_writes_one_json_object_with_the_request_fields() -> None:
    record = logging.LogRecord("app.request", logging.ERROR, __file__, 1, "Failed %s", ("x",), None)
    record.request_id = "abc"
    record.status_code = 502

    entry = json.loads(JsonFormatter("production").format(record))

    assert entry["service"] == "worker"
    assert entry["level"] == "error"
    assert entry["message"] == "Failed x"
    assert entry["requestId"] == "abc"
    assert entry["statusCode"] == 502
    assert "durationMs" not in entry
