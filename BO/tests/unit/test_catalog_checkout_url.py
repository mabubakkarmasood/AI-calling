"""Tests for merchant checkout URL builder."""
from uuid import uuid4

from app.models.product import Product
from app.models.product_project import ProductProject
from app.services.catalog_checkout_url import (
    build_checkout_action,
    build_checkout_url,
    preview_checkout_url,
    preview_checkout_warning,
    product_checkout_id,
)


def _catalog(**kwargs) -> ProductProject:
    c = ProductProject(
        id=uuid4(),
        tenant_id=uuid4(),
        name="Molako",
        store_domain="molako.com",
        checkout_base_url="https://molako.com/checkout/",
        checkout_url_pattern="{base}{id}",
        whatsapp_buy_now_enabled=True,
    )
    for k, v in kwargs.items():
        setattr(c, k, v)
    return c


def _product(**kwargs) -> Product:
    p = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        name="Sneakers",
        store_product_id="42",
        sort_order=1,
    )
    for k, v in kwargs.items():
        setattr(p, k, v)
    return p


def test_build_checkout_url_base_and_id():
    url = build_checkout_url(_catalog(), _product())
    assert url == "https://molako.com/checkout/42"


def test_build_checkout_url_uses_sort_order_fallback():
    url = build_checkout_url(_catalog(), _product(store_product_id=None, sort_order=7))
    assert url == "https://molako.com/checkout/7"


def test_build_checkout_url_rejects_wrong_domain():
    cat = _catalog(store_domain="alphagroup.com")
    url = build_checkout_url(cat, _product())
    assert url is None


def test_product_checkout_id_prefers_store_product_id():
    assert product_checkout_id(_product(store_product_id="abc", sort_order=3)) == "abc"


def test_build_checkout_url_base_only_pattern():
    cat = _catalog(checkout_url_pattern="{base}")
    url = build_checkout_url(cat, _product(store_product_id=None, sort_order=0))
    assert url == "https://molako.com/checkout/"


def test_build_checkout_url_with_https_store_domain():
    cat = _catalog(store_domain="https://molako.com")
    url = build_checkout_url(cat, _product())
    assert url == "https://molako.com/checkout/42"


def test_preview_checkout_url_with_https_store_domain():
    cat = _catalog(store_domain="https://molako.com")
    url = preview_checkout_url(cat, sample_product_id="1")
    assert url == "https://molako.com/checkout/1"


def test_preview_checkout_url_base_only_pattern():
    cat = _catalog(
        checkout_base_url="https://molako.com/checkout/",
        checkout_url_pattern="{base}",
    )
    url = preview_checkout_url(cat, sample_product_id="1")
    assert url == "https://molako.com/checkout/"


def test_compose_checkout_url_query_pattern():
    cat = _catalog(
        checkout_base_url="https://molako.com/checkout",
        checkout_url_pattern="{base}?id={id}",
    )
    url = preview_checkout_url(cat, sample_product_id="1")
    assert url == "https://molako.com/checkout?id=1"


def test_preview_checkout_url():
    url = preview_checkout_url(_catalog(), sample_product_id="1")
    assert url == "https://molako.com/checkout/1"


def test_build_checkout_action_post_pattern():
    cat = _catalog(
        checkout_base_url="https://www.molako.com/checkout/add-to-cart.html|https://www.molako.com/checkout/cart.html",
        checkout_url_pattern="POST|item[product_id]={id}&item[quantity]=1&item[product_option_value_id]=",
        store_domain="https://molako.com",
    )
    action = build_checkout_action(cat, _product(store_product_id="1759"))
    assert action is not None
    assert action.method == "post"
    assert action.url == "https://www.molako.com/checkout/add-to-cart.html"
    assert action.redirect_url == "https://www.molako.com/checkout/cart.html"
    assert action.fields == {
        "item[product_id]": "1759",
        "item[quantity]": "1",
        "item[product_option_value_id]": "",
    }
    payload = action.as_product_payload()
    assert payload["checkout_method"] == "post"
    assert payload["checkout_url"] == action.url
    assert payload["checkout_redirect_url"] == action.redirect_url


def test_preview_checkout_warning_post_without_pipe():
    cat = _catalog(
        checkout_base_url="https://molako.com/add-to-cart",
        checkout_url_pattern="POST|id={id}",
    )
    msg = preview_checkout_warning(cat, sample_product_id="1")
    assert msg is not None
    assert "pipe-separated" in msg


def test_preview_checkout_warning_missing_base():
    cat = _catalog(checkout_base_url="")
    assert preview_checkout_warning(cat) is not None
