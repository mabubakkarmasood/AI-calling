"""Per-store price API field mapping, editable instead of hand-written JSONB."""
from types import SimpleNamespace

from app.services.catalog_live_service import update_catalog_live_config
from app.services.catalog_price_service import DEFAULT_PRICE_API_CONFIG, price_api_config


class _FakeDB:
    def add(self, obj):
        pass

    def commit(self):
        pass

    def refresh(self, obj):
        pass


def _project(**kwargs):
    return SimpleNamespace(
        catalog_price_api_url=kwargs.get("url"),
        catalog_price_api_auth=kwargs.get("auth"),
        catalog_price_api_config=kwargs.get("config"),
    )


def test_defaults_apply_when_a_store_configures_nothing():
    assert price_api_config(_project()) == DEFAULT_PRICE_API_CONFIG


def test_a_store_overrides_only_the_fields_it_needs():
    project = _project(config={"price_field": "unit_price"})

    config = price_api_config(project)

    assert config["price_field"] == "unit_price"
    assert config["currency_field"] == DEFAULT_PRICE_API_CONFIG["currency_field"]


def test_saving_keeps_only_real_overrides():
    """Storing values identical to the defaults would freeze this store on them."""
    project = _project()

    update_catalog_live_config(
        _FakeDB(),
        project,
        price_api_config_update={
            "price_field": "unit_price",
            "currency_field": DEFAULT_PRICE_API_CONFIG["currency_field"],
            "discount_price_field": "",
        },
    )

    assert project.catalog_price_api_config == {"price_field": "unit_price"}


def test_saving_nothing_but_defaults_clears_the_override():
    project = _project(config={"price_field": "unit_price"})

    update_catalog_live_config(
        _FakeDB(),
        project,
        price_api_config_update=dict(DEFAULT_PRICE_API_CONFIG),
    )

    assert project.catalog_price_api_config is None
    assert price_api_config(project) == DEFAULT_PRICE_API_CONFIG


def test_unknown_keys_are_not_stored():
    project = _project()

    update_catalog_live_config(
        _FakeDB(),
        project,
        price_api_config_update={"price_field": "cost", "sneaky": "value"},
    )

    assert project.catalog_price_api_config == {"price_field": "cost"}


def test_leaving_the_mapping_out_does_not_touch_it():
    project = _project(config={"price_field": "unit_price"})

    update_catalog_live_config(_FakeDB(), project, catalog_price_api_url="https://x.test")

    assert project.catalog_price_api_config == {"price_field": "unit_price"}
