"""Build merchant checkout URLs from catalog base URL + store product id.

Checkout model (per catalog / any store):
- GET path:  pattern ``{base}{id}``  -> ``https://store.com/checkout/42``
- GET query: pattern ``{base}?id={id}`` -> ``https://store.com/checkout?id=42``
- GET only:  pattern ``{base}``       -> shared checkout page (no product in URL)
- POST cart: pattern ``POST|item[product_id]={id}&item[quantity]=1``
  with base ``https://store.com/add-to-cart|https://store.com/cart``
  -> embed chat POSTs add-to-cart; WhatsApp opens the cart URL (GET).

WhatsApp Buy now always uses an openable GET URL (``build_checkout_url``).
Embed Buy now uses POST fields when the catalog pattern starts with ``POST|``.
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from typing import Any, Optional
from urllib.parse import parse_qsl, urlparse
from urllib.request import Request, urlopen

from app.utils.domain_utils import store_domain_host

from app.models.product import Product
from app.models.product_project import ProductProject

logger = logging.getLogger(__name__)

DEFAULT_PATTERN = "{base}{id}"
POST_PREFIX = "POST|"
# Platform-neutral ways a storefront exposes its numeric product id.
FORM_INPUT_PRODUCT_ID_RE = re.compile(
    r'(?:id|name)=["\'][^"\']*product[_-]?id[^"\']*["\'][^>]*value=["\'](\d{1,12})["\']'
    r'|value=["\'](\d{1,12})["\'][^>]*(?:id|name)=["\'][^"\']*product[_-]?id[^"\']*["\']',
    re.I,
)
META_PRODUCT_ID_RE = re.compile(
    r'(?:property|name)=["\'](?:product:retailer_item_id|product_id)["\'][^>]*content=["\'](\d{1,12})["\']',
    re.I,
)
GENERIC_PRODUCT_ID_RE = re.compile(
    r'(?:product[_-]?id|data-product-id|add-to-cart)["\'\s:=]+["\']?(\d{1,12})',
    re.I,
)
PRODUCT_ID_PATTERNS = (
    FORM_INPUT_PRODUCT_ID_RE,
    META_PRODUCT_ID_RE,
    GENERIC_PRODUCT_ID_RE,
)


@dataclass
class CheckoutAction:
    method: str = "get"
    url: Optional[str] = None
    fields: Optional[dict[str, str]] = None
    redirect_url: Optional[str] = None

    def as_product_payload(self) -> dict[str, Any]:
        out: dict[str, Any] = {}
        if self.url:
            out["checkout_url"] = self.url
        if self.method == "post":
            out["checkout_method"] = "post"
            if self.fields:
                out["checkout_fields"] = self.fields
            if self.redirect_url:
                out["checkout_redirect_url"] = self.redirect_url
        return out


def _scrape_store_product_id_from_url(store_url: str) -> Optional[str]:
    """Best-effort: read merchant product id from a public product page."""
    url = (store_url or "").strip()
    if not url:
        return None
    try:
        req = Request(url, headers={"User-Agent": "AdvancallCatalogBot/1.0"})
        with urlopen(req, timeout=8) as resp:
            html = resp.read().decode("utf-8", errors="ignore")
        for pattern in PRODUCT_ID_PATTERNS:
            match = pattern.search(html)
            if match:
                return next(g for g in match.groups() if g)
    except Exception as exc:
        logger.debug("store product id lookup failed for %s: %s", url, exc)
    return None


def product_checkout_id(product: Product) -> Optional[str]:
    """Merchant-facing id appended to checkout_base_url (not Advancall UUID)."""
    explicit = (product.store_product_id or "").strip()
    if explicit:
        return explicit
    if product.store_url and str(product.store_url).strip():
        scraped = _scrape_store_product_id_from_url(str(product.store_url).strip())
        if scraped:
            return scraped
    if product.sort_order and int(product.sort_order) > 0:
        return str(int(product.sort_order))
    return None


def _normalize_base(base: str) -> str:
    b = base.strip()
    if not b:
        return ""
    if not b.startswith(("http://", "https://")):
        b = f"https://{b}"
    return b


def _split_checkout_base(base_raw: str) -> tuple[str, Optional[str]]:
    """Support action|redirect in checkout_base_url for POST add-to-cart flows."""
    raw = (base_raw or "").strip()
    if "|" not in raw:
        return raw, None
    action, redirect = raw.split("|", 1)
    return action.strip(), redirect.strip() or None


def _url_host(url: str) -> str:
    raw = (url or "").strip()
    if not raw:
        return ""
    if not raw.startswith(("http://", "https://")):
        raw = f"https://{raw}"
    return (urlparse(raw).netloc or "").lower().removeprefix("www.")


def _host_matches_store(url: str, store_domain: Optional[str]) -> bool:
    if not store_domain or not str(store_domain).strip():
        return True
    expected = store_domain_host(store_domain)
    if not expected:
        return True
    host = _url_host(url)
    return host == expected or host.endswith(f".{expected}")


def _compose_checkout_url(base_raw: str, pid: str, pattern: str) -> str:
    """Apply URL pattern to base + product id (shared by live links and admin preview)."""
    base = _normalize_base(base_raw)
    pat = (pattern or DEFAULT_PATTERN).strip() or DEFAULT_PATTERN
    if pat.upper().startswith(POST_PREFIX):
        pat = pat[len(POST_PREFIX) :]
    if "{base}" in pat and "{id}" in pat:
        return pat.replace("{base}", base).replace("{id}", pid)
    if "{base}" in pat:
        return pat.replace("{base}", base)
    if "{id}" in pat:
        return pat.replace("{id}", pid)
    return f"{base.rstrip('/')}/{pid}"


def _parse_post_fields(template: str, pid: str) -> dict[str, str]:
    """Parse POST|a=1&b={id} into form fields."""
    body = (template or "").strip()
    if body.upper().startswith(POST_PREFIX):
        body = body[len(POST_PREFIX) :]
    body = body.replace("{id}", pid or "")
    fields: dict[str, str] = {}
    for key, value in parse_qsl(body, keep_blank_values=True):
        fields[key] = value
    return fields


def build_checkout_action(catalog: ProductProject, product: Product) -> Optional[CheckoutAction]:
    """
    Build checkout/add-to-cart action for a product.
    GET patterns open a link; POST patterns add item then optional redirect URL.
    """
    base_raw = (catalog.checkout_base_url or "").strip()
    if not base_raw:
        fallback = (product.store_url or "").strip()
        if fallback and _host_matches_store(fallback, catalog.store_domain):
            return CheckoutAction(method="get", url=fallback)
        return None

    pid = product_checkout_id(product)
    pattern = (catalog.checkout_url_pattern or DEFAULT_PATTERN).strip() or DEFAULT_PATTERN
    action_base, redirect_raw = _split_checkout_base(base_raw)
    is_post = pattern.upper().startswith(POST_PREFIX)

    if is_post:
        if not pid:
            return None
        action_url = _normalize_base(action_base)
        if not _host_matches_store(action_url, catalog.store_domain):
            return None
        fields = _parse_post_fields(pattern, pid)
        redirect_url = None
        if redirect_raw:
            redirect_url = _normalize_base(redirect_raw.replace("{id}", pid))
            if not _host_matches_store(redirect_url, catalog.store_domain):
                redirect_url = None
        return CheckoutAction(
            method="post",
            url=action_url,
            fields=fields,
            redirect_url=redirect_url,
        )

    requires_product_id = "{id}" in pattern or "{base}" not in pattern
    if requires_product_id and not pid:
        fallback = (product.store_url or "").strip()
        if fallback and _host_matches_store(fallback, catalog.store_domain):
            return CheckoutAction(method="get", url=fallback)
        return None

    url = _compose_checkout_url(action_base, pid or "", pattern)
    if not _host_matches_store(url, catalog.store_domain):
        return None
    return CheckoutAction(method="get", url=url)


def build_checkout_url(catalog: ProductProject, product: Product) -> Optional[str]:
    """Backward-compatible URL for GET checkout or POST redirect target."""
    action = build_checkout_action(catalog, product)
    if not action:
        return None
    if action.method == "post":
        return action.redirect_url or action.url
    return action.url


def preview_checkout_url(
    catalog: ProductProject,
    *,
    sample_product_id: str = "1",
) -> Optional[str]:
    """Admin UI preview without a real product row."""
    base_raw = (catalog.checkout_base_url or "").strip()
    if not base_raw:
        return None
    pid = (sample_product_id or "1").strip() or "1"
    pattern = (catalog.checkout_url_pattern or DEFAULT_PATTERN).strip() or DEFAULT_PATTERN
    action_base, redirect_raw = _split_checkout_base(base_raw)

    if pattern.upper().startswith(POST_PREFIX):
        action_url = _normalize_base(action_base)
        if not _host_matches_store(action_url, catalog.store_domain):
            return None
        if redirect_raw:
            redirect_url = _normalize_base(redirect_raw.replace("{id}", pid))
            if _host_matches_store(redirect_url, catalog.store_domain):
                return redirect_url
        return action_url

    url = _compose_checkout_url(action_base, pid, pattern)
    if _host_matches_store(url, catalog.store_domain):
        return url
    return None


def preview_checkout_warning(
    catalog: ProductProject,
    *,
    sample_product_id: str = "1",
) -> Optional[str]:
    """Human-readable admin warning when Buy now preview may not work."""
    base_raw = (catalog.checkout_base_url or "").strip()
    if not base_raw:
        return "Set a checkout base URL to enable Buy now on product cards."
    pattern = (catalog.checkout_url_pattern or DEFAULT_PATTERN).strip() or DEFAULT_PATTERN
    host = store_domain_host(catalog.store_domain) or (catalog.store_domain or "").strip()
    if pattern.upper().startswith(POST_PREFIX) and "|" not in base_raw:
        return (
            "POST add-to-cart stores need pipe-separated base URLs, e.g. "
            "https://store.com/add-to-cart|https://store.com/cart"
        )
    requires_id = "{id}" in pattern or pattern.upper().startswith(POST_PREFIX)
    if requires_id and not (sample_product_id or "").strip():
        return "Enter a sample store product ID to preview the checkout link."
    url = preview_checkout_url(catalog, sample_product_id=sample_product_id)
    if not url:
        return (
            f"Preview URL could not be built - checkout base must match store domain"
            f"{f' ({host})' if host else ''}. Ask your web team for the correct product checkout URL."
        )
    if pattern.upper().startswith(POST_PREFIX):
        return (
            "POST pattern: embed chat POSTs add-to-cart; WhatsApp opens the cart URL (GET). "
            "Test Buy now on one real product before go-live."
        )
    if "{id}" not in pattern and "{base}" in pattern:
        return "Pattern has no {id} - every product shares the same checkout page. Confirm that matches your store."
    return None
