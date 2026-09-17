"""Unit tests for catalog cache service."""
import json
import unittest.mock
from uuid import uuid4

from app.models.product import Product
from app.services.catalog_cache_service import (
    _CACHE_VERSION,
    _deserialize_cache,
    _serialize_cache,
    adaptive_candidate_cap,
    build_catalog_cache,
    collect_analyze_candidate_indices,
    collect_candidate_indices,
    ensure_catalog_cache,
    expand_search_tokens,
    get_catalog_categories,
    invalidate_catalog_cache,
    load_catalog_cache,
    patch_catalog_cache_from_product,
    rebuild_catalog_cache,
    remove_product_from_catalog_cache,
    refresh_catalog_cache_profile,
    upgrade_catalog_cache_in_place,
    representative_catalog_indices,
    singularize,
    token_variants,
    save_catalog_cache,)


class _FakeProductQuery:
    def __init__(self, products):
        self._products = products

    def filter(self, *args, **kwargs):
        return self

    def order_by(self, *args):
        return self

    def all(self):
        return self._products


class _FakeDB:
    def __init__(self, products):
        self._products = products

    def query(self, model):
        if model.__name__ == "Product":
            return _FakeProductQuery(self._products)
        return _FakeProductQuery([])


def test_build_catalog_cache_indexes_categories_and_tokens():
    catalog_id = uuid4()
    perfume = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="YSL Libre EDP 90ML",
        category="Perfume",
        is_active=True,
    )
    wash = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="Body Wash Grapefruit",
        category="Body Care",
        is_active=True,
    )
    db = _FakeDB([perfume, wash])
    cache = build_catalog_cache(db, catalog_id)
    assert "Perfume" in cache.categories
    assert len(cache.items) == 2
    assert cache.by_category["perfume"] == [0]
    assert "edp" in cache.by_token or "ysl" in cache.by_token


def test_collect_candidate_indices_category_filter():
    catalog_id = uuid4()
    perfume = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="Luxury Perfume",
        category="Perfume",
        is_active=True,
    )
    wash = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="Body Wash",
        category="Body Care",
        is_active=True,
    )
    db = _FakeDB([perfume, wash])
    cache = build_catalog_cache(db, catalog_id)
    indices = collect_candidate_indices(cache, category_filter="Perfume", max_candidates=50)
    assert indices == [0]


def test_ensure_catalog_cache_builds_token_cache_on_miss_without_blocking():
    catalog_id = uuid4()
    product = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="Live Miss Widget",
        is_active=True,
    )
    db = _FakeDB([product])

    with unittest.mock.patch(
        "app.services.catalog_cache_service.load_catalog_cache",
        return_value=None,
    ), unittest.mock.patch(
        "app.services.catalog_cache_service.schedule_catalog_cache_rebuild",
    ) as schedule, unittest.mock.patch(
        "app.services.catalog_embedding_service.rebuild_catalog_embeddings",
    ) as embeddings:
        cache = ensure_catalog_cache(db, catalog_id)

    schedule.assert_not_called()
    embeddings.assert_not_called()
    assert cache.items[0].name == "Live Miss Widget"
    invalidate_catalog_cache(catalog_id)


def test_ensure_catalog_cache_upgrades_stale_version_in_place():
    catalog_id = uuid4()
    product = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="Stale Cache Widget",
        meta_keywords="nightie, lingerie",
        is_active=True,
    )
    db = _FakeDB([product])
    rebuild_catalog_cache(db, catalog_id)
    cached = load_catalog_cache(catalog_id)
    assert cached is not None
    cached.version = _CACHE_VERSION - 1
    save_catalog_cache(cached)

    with unittest.mock.patch(
        "app.services.catalog_cache_service.schedule_catalog_cache_rebuild",
    ) as schedule:
        out = ensure_catalog_cache(db, catalog_id)

    schedule.assert_not_called()
    assert out.items[0].name == "Stale Cache Widget"
    assert out.version == _CACHE_VERSION
    assert "nightie" in out.by_token or "lingerie" in out.by_token
    invalidate_catalog_cache(catalog_id)


def test_deserialize_allows_stale_when_requested():
    catalog_id = uuid4()
    legacy_payload = {
        "product_project_id": str(catalog_id),
        "version": _CACHE_VERSION - 1,
        "categories": ["Widgets"],
        "items": [{
            "id": str(uuid4()),
            "name": "Legacy Widget",
            "category": "Widgets",
            "size": "",
            "color": "",
            "cup_size": "",
            "price": 100.0,
            "currency": "USD",
            "tokens": ["legacy", "widget"],
        }],
        "by_category": {"widgets": [0]},
        "by_token": {"legacy": [0], "widget": [0]},
        "built_at": 1.0,
    }
    raw = json.dumps(legacy_payload)
    assert _deserialize_cache(raw) is None
    stale = _deserialize_cache(raw, allow_stale=True)
    assert stale is not None
    assert stale.items[0].name == "Legacy Widget"


def test_cache_isolation_between_catalogs():
    cat_a = uuid4()
    cat_b = uuid4()
    p_a = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=cat_a,
        name="Catalog A Product",
        is_active=True,
    )
    p_b = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=cat_b,
        name="Catalog B Product",
        is_active=True,
    )
    db_a = _FakeDB([p_a])
    db_b = _FakeDB([p_b])
    rebuild_catalog_cache(db_a, cat_a)
    rebuild_catalog_cache(db_b, cat_b)
    cache_a = ensure_catalog_cache(db_a, cat_a)
    cache_b = ensure_catalog_cache(db_b, cat_b)
    assert cache_a.items[0].name == "Catalog A Product"
    assert cache_b.items[0].name == "Catalog B Product"
    invalidate_catalog_cache(cat_a)
    invalidate_catalog_cache(cat_b)


def test_get_catalog_categories_from_cache():
    catalog_id = uuid4()
    product = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="Test",
        category="Bras",
        is_active=True,
    )
    db = _FakeDB([product])
    rebuild_catalog_cache(db, catalog_id)
    cats = get_catalog_categories(catalog_id, db=db)
    assert cats == ["Bras"]


def test_category_not_inferred_from_title_when_csv_empty():
    catalog_id = uuid4()
    lipstick = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="Matt Moist Long-Lasting Lipstick - Chili Red",
        category="",
        is_active=True,
    )
    db = _FakeDB([lipstick])
    cache = build_catalog_cache(db, catalog_id)
    assert cache.items[0].category == ""
    assert cache.categories == []


def test_cache_row_includes_full_product_fields():
    catalog_id = uuid4()
    product = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="Silk Nighty",
        description="<p>Soft silk nightwear</p>",
        image_url="https://cdn.example/nighty.jpg",
        store_url="https://shop.example/nighty",
        color="Red",
        color_hex="#FF0000",
        size="M",
        cup_size="",
        store_product_id="SKU-99",
        price=2500,
        currency="PKR",
        category="Nightwear",
        is_active=True,
    )
    db = _FakeDB([product])
    cache = build_catalog_cache(db, catalog_id)
    row = cache.row_dict(0)
    assert row["name"] == "Silk Nighty"
    assert row["description"] == "Soft silk nightwear"
    assert row["image_url"] == "https://cdn.example/nighty.jpg"
    assert row["store_url"] == "https://shop.example/nighty"
    assert row["color"] == "Red"
    assert row["color_hex"] == "#FF0000"
    assert row["size"] == "M"
    assert row["store_product_id"] == "SKU-99"
    assert cache.version == _CACHE_VERSION


def test_cache_row_includes_discount_price():
    catalog_id = uuid4()
    product = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="Sale Bra",
        price=1500,
        discount_price=1400,
        currency="PKR",
        is_active=True,
    )
    db = _FakeDB([product])
    cache = build_catalog_cache(db, catalog_id)
    row = cache.row_dict(0)
    assert row["price"] == 1500
    assert row["discount_price"] == 1400
    assert cache.version == _CACHE_VERSION


def test_cache_row_includes_audience():
    catalog_id = uuid4()
    product = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="Women Perfume For Her",
        audience="women",
        is_active=True,
    )
    db = _FakeDB([product])
    cache = build_catalog_cache(db, catalog_id)
    row = cache.row_dict(0)
    assert row["audience"] == "women"
    assert cache.profile.get("audience_counts", {}).get("women") == 1


def test_catalog_profile_built_with_cache():
    catalog_id = uuid4()
    product = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="Matt Moist Lipstick Red",
        category="Lipstick",
        description="For dry chapped lips",
        is_active=True,
    )
    db = _FakeDB([product])
    cache = build_catalog_cache(db, catalog_id)
    assert cache.profile.get("total_products") == 1
    assert cache.profile.get("categories")
    assert "lipstick" in (cache.profile.get("product_type_vocabulary") or [])


def test_deserialize_rejects_old_cache_version():
    catalog_id = uuid4()
    legacy_payload = {
        "product_project_id": str(catalog_id),
        "categories": ["Bras"],
        "items": [{
            "id": str(uuid4()),
            "name": "Legacy Bra",
            "category": "Bras",
            "size": "",
            "color": "",
            "cup_size": "",
            "price": 100.0,
            "currency": "USD",
            "tokens": ["legacy", "bra"],
        }],
        "by_category": {"bras": [0]},
        "by_token": {"legacy": [0], "bra": [0]},
        "built_at": 1.0,
    }
    assert _deserialize_cache(json.dumps(legacy_payload)) is None


def test_serialize_roundtrip_full_cache():
    catalog_id = uuid4()
    product = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="Cache Roundtrip",
        description="A test product",
        image_url="https://cdn.example/p.jpg",
        store_url="https://shop.example/p",
        is_active=True,
    )
    db = _FakeDB([product])
    cache = build_catalog_cache(db, catalog_id)
    raw = _serialize_cache(cache)
    loaded = _deserialize_cache(raw)
    assert loaded is not None
    assert loaded.version == _CACHE_VERSION
    assert loaded.items[0].description == "A test product"
    assert loaded.row_dict(0)["image_url"] == "https://cdn.example/p.jpg"


def test_patch_catalog_cache_add_update_remove():
    catalog_id = uuid4()
    p1 = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="First Bra",
        category="Bras",
        store_product_id="100",
        is_active=True,
    )
    db = _FakeDB([p1])
    rebuild_catalog_cache(db, catalog_id)
    assert len(load_catalog_cache(catalog_id).items) == 1

    p2 = Product(
        id=uuid4(),
        tenant_id=p1.tenant_id,
        product_project_id=catalog_id,
        name="Second Bra",
        category="Bras",
        store_product_id="101",
        is_active=True,
    )
    assert patch_catalog_cache_from_product(db, catalog_id, p2, action="add")
    cache = load_catalog_cache(catalog_id)
    assert len(cache.items) == 2
    assert cache.profile.get("total_products") == 2

    p1.name = "First Bra Updated"
    assert patch_catalog_cache_from_product(db, catalog_id, p1, action="update")
    cache = load_catalog_cache(catalog_id)
    assert cache.items[0].name == "First Bra Updated"

    p1.is_active = False
    assert patch_catalog_cache_from_product(db, catalog_id, p1, action="remove")
    cache = load_catalog_cache(catalog_id)
    assert len(cache.items) == 1
    assert cache.items[0].store_product_id == "101"

    assert remove_product_from_catalog_cache(catalog_id, str(cache.items[0].id))
    cache = load_catalog_cache(catalog_id)
    assert len(cache.items) == 0

    invalidate_catalog_cache(catalog_id)


def test_refresh_catalog_cache_profile_without_db_rescan():
    catalog_id = uuid4()
    db = _FakeDB([
        Product(
            id=uuid4(),
            tenant_id=uuid4(),
            product_project_id=catalog_id,
            name="Nighty Set Red",
            is_active=True,
        ),
    ])
    rebuild_catalog_cache(db, catalog_id)
    cached = load_catalog_cache(catalog_id)
    assert cached is not None
    cached.profile = {}
    save_catalog_cache(cached)

    assert refresh_catalog_cache_profile(catalog_id) is True
    refreshed = load_catalog_cache(catalog_id)
    assert refreshed.profile.get("total_products") == 1

    invalidate_catalog_cache(catalog_id)


def test_upgrade_catalog_cache_in_place_reindexes_meta_keywords():
    catalog_id = uuid4()
    db = _FakeDB([
        Product(
            id=uuid4(),
            tenant_id=uuid4(),
            product_project_id=catalog_id,
            name="Silk Nightie",
            meta_keywords="nighty, night dress",
            is_active=True,
        ),
    ])
    rebuild_catalog_cache(db, catalog_id)
    cached = load_catalog_cache(catalog_id)
    cached.version = _CACHE_VERSION - 1
    save_catalog_cache(cached)

    assert upgrade_catalog_cache_in_place(catalog_id) is True
    upgraded = load_catalog_cache(catalog_id)
    assert upgraded.version == _CACHE_VERSION
    assert "nighty" in upgraded.by_token

    invalidate_catalog_cache(catalog_id)


def _product(catalog_id, name, category, tenant_id=None):
    return Product(
        id=uuid4(),
        tenant_id=tenant_id or uuid4(),
        product_project_id=catalog_id,
        name=name,
        category=category,
        is_active=True,
    )


def test_singularize_handles_common_plurals():
    assert singularize("shoes") == "shoe"
    assert singularize("boxes") == "box"
    assert singularize("berries") == "berry"
    assert singularize("dress") == "dress"
    assert singularize("bra") == "bra"


def test_token_variants_cover_hyphen_and_plural():
    variants = token_variants("make-up")
    assert "make-up" in variants
    assert "makeup" in variants
    assert "makeup" in expand_search_tokens(["makeups"])


def test_cache_tokens_match_plural_and_spaced_forms():
    catalog_id = uuid4()
    db = _FakeDB([_product(catalog_id, "Matte Make Up Kit", "Makeup")])
    cache = build_catalog_cache(db, catalog_id)
    assert "makeup" in cache.by_token
    assert collect_candidate_indices(cache, search_tokens=expand_search_tokens(["makeups"])) == [0]
    assert collect_candidate_indices(cache, search_tokens=["telescope"]) == []


def test_representative_indices_spread_across_categories():
    catalog_id = uuid4()
    tenant_id = uuid4()
    products = [
        _product(catalog_id, "Lipstick One", "Makeup", tenant_id),
        _product(catalog_id, "Lipstick Two", "Makeup", tenant_id),
        _product(catalog_id, "Shampoo One", "Hair", tenant_id),
        _product(catalog_id, "Shampoo Two", "Hair", tenant_id),
    ]
    cache = build_catalog_cache(_FakeDB(products), catalog_id)
    picked = representative_catalog_indices(cache, limit=2)
    categories = {cache.items[i].category for i in picked}
    assert categories == {"Makeup", "Hair"}


def test_analyze_candidates_fill_with_catalog_sample_when_no_keyword_hit():
    catalog_id = uuid4()
    tenant_id = uuid4()
    products = [
        _product(catalog_id, "Lipstick One", "Makeup", tenant_id),
        _product(catalog_id, "Shampoo One", "Hair", tenant_id),
    ]
    cache = build_catalog_cache(_FakeDB(products), catalog_id)
    indices = collect_analyze_candidate_indices(cache, message="do you have anything nice")
    assert len(indices) == 2


def test_adaptive_candidate_cap_scales_with_catalog():
    assert adaptive_candidate_cap(0) == 200
    assert adaptive_candidate_cap(500) == 200
    assert adaptive_candidate_cap(5000) == 500
    assert adaptive_candidate_cap(100000) == 800


def test_token_variants_bridge_british_and_american_spelling():
    assert "moisturizer" in token_variants("moisturiser")
    assert "moisturiser" in token_variants("moisturizer")
    assert "color" in token_variants("colour")
    assert "catalog" in token_variants("catalogue")


def test_spelling_rules_leave_short_lookalikes_alone():
    """"four" must not become "for" and start matching "For Men" products."""
    assert "for" not in token_variants("four")
    assert "wize" not in token_variants("wise")


def test_expand_search_tokens_joins_adjacent_words():
    """Indexing joins "make up" into "makeup", so the query side must too."""
    expanded = expand_search_tokens(["make", "up"])

    assert "make" in expanded
    assert "up" in expanded
    assert "makeup" in expanded
    # Real tokens rank ahead of speculative joins because callers truncate.
    assert expanded.index("make") < expanded.index("makeup")


def test_expand_search_tokens_skips_joins_for_non_words():
    expanded = expand_search_tokens(["34", "c"])

    assert "34c" not in expanded


def test_large_category_honours_the_callers_cap_when_tokens_match():
    catalog_id = uuid4()
    tenant_id = uuid4()
    products = [
        _product(catalog_id, f"Lipstick Shade {i}", "Makeup", tenant_id)
        for i in range(600)
    ]
    cache = build_catalog_cache(_FakeDB(products), catalog_id)

    indices = collect_candidate_indices(
        cache,
        category_filter="makeup",
        search_tokens=["lipstick"],
        max_candidates=400,
    )

    # Used to clamp to LARGE_CATEGORY_CANDIDATE_CAP (150) and drop real matches.
    assert len(indices) == 400


def test_large_category_without_token_hits_samples_across_the_bucket():
    catalog_id = uuid4()
    tenant_id = uuid4()
    products = [
        _product(catalog_id, f"Lipstick Shade {i}", "Makeup", tenant_id)
        for i in range(600)
    ]
    cache = build_catalog_cache(_FakeDB(products), catalog_id)

    indices = collect_candidate_indices(
        cache,
        category_filter="makeup",
        search_tokens=["telescope"],
        max_candidates=400,
    )

    assert len(indices) == 150
    # A spread, not the first 150 rows of whichever brand was imported first.
    assert max(indices) > 400


def _branded(catalog_id, name, brand, tenant_id, description=None):
    return Product(
        id=uuid4(),
        tenant_id=tenant_id,
        product_project_id=catalog_id,
        name=name,
        brand=brand,
        description=description,
        is_active=True,
    )


def test_profile_vocabulary_excludes_filler_and_measurements():
    catalog_id = uuid4()
    tenant_id = uuid4()
    products = [
        _branded(
            catalog_id,
            "Rose Perfume 100ml",
            "Acme",
            tenant_id,
            description="This is the product that your friends will love. Note that it comes in a set.",
        ),
        _branded(catalog_id, "Rose Perfume 50ml", "Acme", tenant_id),
    ]
    profile = build_catalog_cache(_FakeDB(products), catalog_id).profile
    vocab = profile["search_vocabulary"]

    assert "perfume" in vocab
    assert "rose" in vocab
    # Prose from the description must not become "what this store sells".
    for filler in ("that", "your", "note", "comes", "product"):
        assert filler not in vocab
    for measurement in ("100ml", "50ml"):
        assert measurement not in vocab


def test_brand_hints_collapse_case_variants():
    catalog_id = uuid4()
    tenant_id = uuid4()
    products = [
        _branded(catalog_id, "Item One", "Calvin Klein", tenant_id),
        _branded(catalog_id, "Item Two", "CALVIN KLEIN", tenant_id),
        _branded(catalog_id, "Item Three", "Calvin Klein", tenant_id),
    ]
    brands = build_catalog_cache(_FakeDB(products), catalog_id).profile["brand_hints"]

    assert brands == ["Calvin Klein"]


def test_search_vocabulary_keeps_words_that_also_appear_in_a_brand():
    """A brand called "Color" must not delete "color" from the store vocabulary."""
    catalog_id = uuid4()
    tenant_id = uuid4()
    products = [
        _branded(catalog_id, "Hair Serum", "Color", tenant_id),
        _branded(catalog_id, "Hair Mask", "Color", tenant_id),
    ]
    profile = build_catalog_cache(_FakeDB(products), catalog_id).profile

    assert "hair" in profile["search_vocabulary"]
    assert "serum" in profile["search_vocabulary"]
    # The prompt-facing list still drops the word that is only there as a brand.
    assert "color" not in profile["product_type_vocabulary"]


def test_search_vocabulary_is_wider_than_the_prompt_list():
    catalog_id = uuid4()
    tenant_id = uuid4()
    products = [
        _branded(catalog_id, f"Widget{i} Gadget{i} Doohickey{i}", "Acme", tenant_id)
        for i in range(60)
    ]
    profile = build_catalog_cache(_FakeDB(products), catalog_id).profile

    assert len(profile["product_type_vocabulary"]) == 40
    assert len(profile["search_vocabulary"]) > 40
