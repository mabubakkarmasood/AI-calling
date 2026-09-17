"""Unit tests for live price DB persistence, daily cache, and cache patch."""
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from uuid import uuid4
from zoneinfo import ZoneInfo

from app.models.product import Product
from app.services.catalog_cache_service import patch_cache_product_prices
from app.services.catalog_price_service import (
    _persist_live_prices_to_db,
    _price_sync_calendar_date,
    apply_live_prices_to_products,
    is_price_synced_today,
)


def test_is_price_synced_today_same_calendar_day():
    tz = ZoneInfo("Asia/Karachi")
    today_local = datetime.now(tz)
    synced = today_local.astimezone(ZoneInfo("UTC")).replace(tzinfo=None)
    assert is_price_synced_today(synced) is True


def test_is_price_synced_today_yesterday():
    synced = datetime.utcnow() - timedelta(days=1)
    assert is_price_synced_today(synced) is False


def test_is_price_synced_today_none():
    assert is_price_synced_today(None) is False


def test_price_sync_calendar_date_follows_configured_store_timezone():
    utc_evening = datetime(2026, 7, 27, 19, 0, 0)
    assert _price_sync_calendar_date(utc_evening) == datetime(2026, 7, 27).date()
    with patch("app.config.get_settings") as mock_settings:
        mock_settings.return_value = SimpleNamespace(DEFAULT_STORE_TIMEZONE="Asia/Karachi")
        assert _price_sync_calendar_date(utc_evening) == datetime(2026, 7, 28).date()


def test_patch_cache_product_prices_updates_rows():
    from app.services.catalog_cache_service import (
        CacheProductRow,
        CatalogCacheData,
        load_catalog_cache,
        save_catalog_cache,
    )

    catalog_id = uuid4()
    item = CacheProductRow(
        id=str(uuid4()),
        store_product_id="7761",
        name="Test Bra",
        price=2000.0,
        discount_price=1500.0,
        currency="PKR",
    )
    data = CatalogCacheData(
        product_project_id=str(catalog_id),
        version=5,
        items=[item],
        categories=["Bras"],
        by_category={"bras": [0]},
        by_token={"test": [0]},
        profile={},
    )
    save_catalog_cache(data)

    patch_cache_product_prices(catalog_id, {"7761": {"price": 2500.0, "discount_price": 1999.0, "currency": "PKR"}})
    cached = load_catalog_cache(catalog_id)
    assert cached is not None
    assert cached.items[0].price == 2500.0
    assert cached.items[0].discount_price == 1999.0


def test_persist_live_prices_to_db_updates_product_and_cache():
    catalog_id = uuid4()
    product = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="Item",
        store_product_id="7761",
        price=100.0,
        discount_price=80.0,
        currency="USD",
        is_active=True,
    )

    db = MagicMock()
    db.query.return_value.filter.return_value.all.return_value = [product]

    live = {"7761": {"price": 120.0, "discount_price": 90.0, "currency": "PKR"}}

    with patch("app.services.catalog_cache_service.patch_cache_product_prices") as patch_cache:
        _persist_live_prices_to_db(db, catalog_id, live)
        db.commit.assert_called_once()
        patch_cache.assert_called_once()
        assert product.price == 120.0
        assert product.discount_price == 90.0
        assert product.currency == "PKR"
        assert product.price_synced_at is not None


def test_apply_live_prices_skips_api_when_synced_today():
    catalog_id = uuid4()
    product = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="Item",
        store_product_id="7761",
        price=2000.0,
        discount_price=1500.0,
        currency="PKR",
        price_synced_at=datetime.utcnow(),
        is_active=True,
    )
    db = MagicMock()
    db.query.return_value.filter.return_value.all.return_value = [product]
    cards = [{"store_product_id": "7761", "price": 999.0, "discount_price": 888.0, "currency": "PKR"}]

    with patch("app.services.catalog_price_service.fetch_live_prices") as fetch_live:
        result = apply_live_prices_to_products(db, catalog_id, cards)
        fetch_live.assert_not_called()
        assert result[0]["price"] == 2000.0
        assert result[0]["discount_price"] == 1500.0
        assert result[0]["price_source"] == "db"


def test_apply_live_prices_fetches_only_stale_skus():
    catalog_id = uuid4()
    fresh = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="Fresh",
        store_product_id="100",
        price=10.0,
        price_synced_at=datetime.utcnow(),
        is_active=True,
    )
    stale = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="Stale",
        store_product_id="200",
        price=20.0,
        price_synced_at=datetime.utcnow() - timedelta(days=2),
        is_active=True,
    )
    db = MagicMock()
    db.query.return_value.filter.return_value.all.side_effect = [[fresh, stale], [stale]]

    cards = [
        {"store_product_id": "100", "price": 10.0},
        {"store_product_id": "200", "price": 20.0},
    ]
    live = {"200": {"price": 25.0, "discount_price": None, "currency": "PKR"}}

    with patch("app.services.catalog_price_service.fetch_live_prices", return_value=live) as fetch_live:
        with patch("app.services.catalog_price_service._persist_live_prices_to_db") as persist:
            result = apply_live_prices_to_products(db, catalog_id, cards)
            fetch_live.assert_called_once_with(db, catalog_id, ["200"])
            persist.assert_called_once()
            assert result[0]["price_source"] == "db"
            assert result[1]["price"] == 25.0
            assert result[1]["price_source"] == "live"


def test_apply_live_prices_api_failure_falls_back_to_card():
    catalog_id = uuid4()
    stale = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="Stale",
        store_product_id="200",
        price=20.0,
        price_synced_at=None,
        is_active=True,
    )
    db = MagicMock()
    db.query.return_value.filter.return_value.all.return_value = [stale]
    cards = [{"store_product_id": "200", "price": 99.0, "currency": "PKR"}]

    with patch("app.services.catalog_price_service.fetch_live_prices", return_value={}):
        result = apply_live_prices_to_products(db, catalog_id, cards)
        assert result[0]["price"] == 99.0
        assert "price_source" not in result[0]
