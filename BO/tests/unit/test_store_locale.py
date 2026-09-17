"""Per-tenant store locale resolution and the chat locale packs."""
from types import SimpleNamespace
from unittest.mock import patch

from app.services import chat_locale_packs as packs
from app.services import store_locale


def _settings(currency="USD", timezone="UTC", language=""):
    return SimpleNamespace(
        DEFAULT_STORE_CURRENCY=currency,
        DEFAULT_STORE_TIMEZONE=timezone,
        DEFAULT_STORE_LANGUAGE=language,
    )


def _tenant(**kwargs):
    return SimpleNamespace(
        store_currency=kwargs.get("currency"),
        store_timezone=kwargs.get("timezone"),
        store_language=kwargs.get("language"),
        product_display_country=kwargs.get("country"),
        billing_address_country=kwargs.get("billing_country"),
    )


def test_tenant_setting_wins_over_the_deployment_default():
    with patch("app.config.get_settings", return_value=_settings(currency="USD")):
        assert store_locale.store_currency(_tenant(currency="pkr")) == "PKR"


def test_deployment_default_applies_when_the_tenant_has_none():
    with patch("app.config.get_settings", return_value=_settings(currency="AED")):
        assert store_locale.store_currency(_tenant()) == "AED"
        assert store_locale.store_currency(None) == "AED"


def test_country_implies_the_currency_when_none_is_set():
    with patch("app.config.get_settings", return_value=_settings(currency="USD")):
        assert store_locale.store_currency(_tenant(country="PK")) == "PKR"
        assert store_locale.store_currency(_tenant(billing_country="GB")) == "GBP"


def test_explicit_currency_beats_the_country_guess():
    with patch("app.config.get_settings", return_value=_settings()):
        assert store_locale.store_currency(_tenant(country="PK", currency="AED")) == "AED"


def test_neutral_fallback_when_nothing_is_configured():
    with patch("app.config.get_settings", return_value=_settings(currency="", timezone="")):
        assert store_locale.store_currency(None) == "USD"
        assert store_locale.store_timezone_name(None) == "UTC"


def test_two_tenants_on_one_deployment_get_their_own_timezone():
    with patch("app.config.get_settings", return_value=_settings(timezone="UTC")):
        karachi = store_locale.store_timezone(_tenant(timezone="Asia/Karachi"))
        london = store_locale.store_timezone(_tenant(timezone="Europe/London"))

    assert str(karachi) == "Asia/Karachi"
    assert str(london) == "Europe/London"


def test_unknown_timezone_falls_back_to_utc():
    with patch("app.config.get_settings", return_value=_settings()):
        assert str(store_locale.store_timezone(_tenant(timezone="Not/AZone"))) == "UTC"


def test_blank_language_means_mirror_the_customer():
    with patch("app.config.get_settings", return_value=_settings(language="")):
        assert store_locale.store_language(_tenant()) == ""


def test_normalize_locale_accepts_what_people_actually_type():
    assert packs.normalize_locale("urdu") == "ur_roman"
    assert packs.normalize_locale("Roman Urdu") == "ur_roman"
    assert packs.normalize_locale("ur") == "ur_roman"
    assert packs.normalize_locale("") == "en"
    assert packs.normalize_locale("klingon") == "en"


def test_label_keeps_a_language_we_have_no_pack_for():
    assert packs.label_for("ur_roman") == "Roman Urdu"
    assert packs.label_for("French") == "French"


def test_render_falls_back_to_english_for_a_missing_template():
    assert packs.render("ur_roman", "price_intro") == packs.get_pack("ur_roman").templates["price_intro"]
    assert packs.render("ur_roman", "no_such_key") == ""


def test_render_fills_placeholders():
    text = packs.render("en", "size_intro", size="36", names="A, B")

    assert "36" in text
    assert "A, B" in text


def test_detect_message_locale_reads_everyday_words():
    assert packs.detect_message_locale("mujhe bhejo") == "ur_roman"
    assert packs.detect_message_locale("do you have this in blue") is None
