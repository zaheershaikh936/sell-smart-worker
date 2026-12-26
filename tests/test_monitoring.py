from unittest.mock import patch

from app.common.monitoring import DATA_COLLECTION, init_monitoring
from tests.conftest import make_settings

DSN = "https://public@o0.ingest.sentry.io/0"


def test_stays_off_without_a_dsn() -> None:
    with patch("sentry_sdk.init") as init:
        init_monitoring(make_settings(app_env="development"))

    init.assert_not_called()


def test_starts_without_collecting_request_data() -> None:
    with patch("sentry_sdk.init") as init:
        init_monitoring(make_settings(app_env="production", sentry_dsn=DSN))

    options = init.call_args.kwargs
    assert options["traces_sample_rate"] == 0.1
    assert options["data_collection"] == DATA_COLLECTION
    assert DATA_COLLECTION["http_bodies"] == []
    assert DATA_COLLECTION["http_headers"]["request"] == {"mode": "off"}
