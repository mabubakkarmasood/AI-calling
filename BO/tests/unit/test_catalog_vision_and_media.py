"""Tests for catalog colors, vision metadata, and chat message media persistence."""
from uuid import uuid4

from app.models.chat_conversation import ChatConversation, ChatMessage
from app.models.product import Product
from app.services.catalog_color_service import list_catalog_colors
from app.services.catalog_query_plan import known_color_tokens
from app.services.chat_conversation_service import add_message, update_message_media_metadata
from app.services.support_chat_service import _load_conversation_history


def test_known_color_tokens_includes_catalog_colors():
    extra = ["Rose Gold", "Midnight Blue"]
    parts = known_color_tokens(extra_colors=extra)
    assert "rose" in parts
    assert "gold" in parts
    assert "midnight" in parts
    assert "blue" in parts


def test_list_catalog_colors_from_products():
    catalog_id = uuid4()
    tenant_id = uuid4()
    db_products = [
        Product(
            id=uuid4(),
            tenant_id=tenant_id,
            product_project_id=catalog_id,
            name="Red Lipstick",
            color="Rose Gold",
            is_active=True,
        ),
        Product(
            id=uuid4(),
            tenant_id=tenant_id,
            product_project_id=catalog_id,
            name="Blue Nighty",
            color="Midnight Blue",
            is_active=True,
        ),
        Product(
            id=uuid4(),
            tenant_id=tenant_id,
            product_project_id=catalog_id,
            name="Plain Cream",
            color="Rose Gold",
            is_active=True,
        ),
    ]

    class _FakeDB:
        def __init__(self, rows):
            self._rows = rows

        def query(self, model):
            assert model is Product.color
            return self

        def filter(self, *args, **kwargs):
            return self

        def distinct(self):
            return self

        def all(self):
            return [(p.color,) for p in self._rows]

    colors = list_catalog_colors(_FakeDB(db_products), catalog_id)
    assert "Rose Gold" in colors
    assert "Midnight Blue" in colors
    assert len(colors) == 2


def test_chat_message_media_metadata_and_history():
    tenant_id = uuid4()
    project_id = uuid4()
    conv = ChatConversation(
        id=uuid4(),
        tenant_id=tenant_id,
        chat_project_id=project_id,
        channel="whatsapp",
        customer_phone="+923001234567",
    )

    class _FakeDB:
        def __init__(self):
            self.messages: list[ChatMessage] = []

        def add(self, obj):
            if isinstance(obj, ChatMessage):
                self.messages.append(obj)

        def commit(self):
            pass

        def refresh(self, obj):
            pass

        def query(self, model):
            return self

        def filter(self, *args, **kwargs):
            return self

        def order_by(self, *args, **kwargs):
            return self

        def limit(self, n):
            return self

        def first(self):
            return self.messages[0] if self.messages else None

        def all(self):
            return list(self.messages)

    db = _FakeDB()
    msg = add_message(
        db,
        conv,
        sender_type="customer",
        body="nighty",
        media_metadata={
            "media_type": "image",
            "vision_summary": "Pink satin nightgown on a mannequin.",
            "search_query_initial": "satin",
        },
    )
    update_message_media_metadata(
        db,
        msg.id,
        {"search_query_final": "nighty", "matched_count": 0},
    )
    history = _load_conversation_history(db, conv.id, limit=5)
    assert history
    assert "customer photo" in history[0]["content"].lower()
    assert "nightgown" in history[0]["content"].lower()
    assert db.messages[0].media_metadata["search_query_final"] == "nighty"


def test_vision_vocabulary_for_catalog():
    from app.services.catalog_product_vision_service import vision_vocabulary_for_catalog

    catalog_id = uuid4()
    tenant_id = uuid4()

    class _FakeDB:
        def query(self, model):
            return self

        def filter(self, *args, **kwargs):
            return self

        def all(self):
            return [
                (
                    {
                        "product_type": "satin nightgown",
                        "description": "Pink lingerie nighty set",
                        "search_terms": ["nightgown", "nighty"],
                    },
                )
            ]

    vocab = vision_vocabulary_for_catalog(_FakeDB(), catalog_id)
    assert "nightgown" in vocab
    assert "nighty" in vocab
