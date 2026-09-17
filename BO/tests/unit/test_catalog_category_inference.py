"""Category inference for catalogs whose feed has no category column."""
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.services import catalog_category_inference as svc


def _completion(text: str):
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=text))]
    )


class FakeClient:
    """Returns each queued response in turn and records the prompts it saw."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.prompts: list[str] = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.prompts.append(kwargs["messages"][0]["content"])
        return _completion(self.responses.pop(0) if self.responses else "")


@pytest.fixture
def has_key(monkeypatch):
    monkeypatch.setattr(
        svc, "get_settings", lambda: SimpleNamespace(OPENAI_API_KEY="test-key")
    )


def test_spread_sample_covers_the_whole_catalog():
    values = [str(i) for i in range(100)]
    sample = svc._spread_sample(values, 5)

    assert len(sample) == 5
    assert sample[0] == "0"
    # An even spread, not just the first five rows.
    assert int(sample[-1]) > 50


def test_spread_sample_returns_everything_when_small():
    assert svc._spread_sample(["a", "b"], 10) == ["a", "b"]


def test_extract_json_handles_fenced_output():
    assert svc._extract_json('```json\n["A", "B"]\n```', "[", "]") == ["A", "B"]
    assert svc._extract_json('here you go: {"0": "Lipstick"} ok', "{", "}") == {
        "0": "Lipstick"
    }
    assert svc._extract_json("no json here", "[", "]") is None


def test_propose_category_set_dedupes_and_caps(monkeypatch):
    client = FakeClient(['["Lipstick", "lipstick", "Shampoo", "Hair Colour"]'])
    monkeypatch.setattr(svc, "openai_client", lambda **kw: client)

    result = svc.propose_category_set(["Matte Lipstick 01", "Anti Dandruff Shampoo"])

    assert result == ["Lipstick", "Shampoo", "Hair Colour"]


def test_propose_category_set_survives_a_bad_response(monkeypatch):
    monkeypatch.setattr(svc, "openai_client", lambda **kw: FakeClient(["sorry, no"]))

    assert svc.propose_category_set(["Anything"]) == []


def test_assign_categories_rejects_labels_outside_the_allowed_set(monkeypatch):
    client = FakeClient(['{"0": "Lipstick", "1": "Invented Category", "2": "Other"}'])
    monkeypatch.setattr(svc, "openai_client", lambda **kw: client)

    result = svc.assign_categories(
        ["Matte Lipstick 01", "Mystery Item", "Odd Thing"], ["Lipstick", "Shampoo"]
    )

    assert result == {"Matte Lipstick 01": "Lipstick", "Odd Thing": "Other"}


def test_assign_categories_batches_large_inputs(monkeypatch):
    names = [f"Product {i}" for i in range(130)]
    responses = [
        "{" + ", ".join(f'"{i}": "Widget"' for i in range(60)) + "}",
        "{" + ", ".join(f'"{i}": "Widget"' for i in range(60)) + "}",
        "{" + ", ".join(f'"{i}": "Widget"' for i in range(10)) + "}",
    ]
    client = FakeClient(responses)
    monkeypatch.setattr(svc, "openai_client", lambda **kw: client)

    result = svc.assign_categories(names, ["Widget"])

    assert len(client.prompts) == 3
    assert len(result) == 130


class _FakeUpdateQuery:
    def __init__(self, store, pid):
        self.store = store
        self.pid = pid

    def update(self, values):
        self.store[self.pid] = values["category"]
        return 1


class _FakeSelect:
    def __init__(self, rows):
        self.rows = rows

    def filter(self, *args, **kwargs):
        return self

    def all(self):
        return self.rows


class _FakeDB:
    def __init__(self, rows):
        self.rows = rows
        self.written: dict = {}
        self.commits = 0
        self._pid = None

    def query(self, *entities):
        if len(entities) == 1:
            return self
        return _FakeSelect(self.rows)

    def filter(self, criterion):
        # Product.id == pid -> pull the bound value back out of the clause.
        self._pid = criterion.right.value
        return _FakeUpdateQuery(self.written, self._pid)

    def commit(self):
        self.commits += 1


def test_backfill_skips_without_an_api_key(monkeypatch):
    monkeypatch.setattr(
        svc, "get_settings", lambda: SimpleNamespace(OPENAI_API_KEY="")
    )

    result = svc.backfill_catalog_categories(_FakeDB([]), uuid4())

    assert result["status"] == "skipped"
    assert result["updated"] == 0


def test_backfill_is_a_no_op_when_everything_is_categorized(has_key):
    rows = [(uuid4(), "Matte Lipstick", "Lipstick")]

    result = svc.backfill_catalog_categories(_FakeDB(rows), uuid4())

    assert result["status"] == "already_categorized"
    assert result["updated"] == 0


def test_backfill_writes_one_category_per_distinct_name(has_key, monkeypatch):
    p1, p2, p3 = uuid4(), uuid4(), uuid4()
    rows = [
        (p1, "Matte Lipstick 01", None),
        (p2, "Matte Lipstick 01", ""),   # same title, different colour variant
        (p3, "Anti Dandruff Shampoo", None),
    ]
    db = _FakeDB(rows)
    monkeypatch.setattr(svc, "propose_category_set", lambda *a, **k: ["Lipstick", "Shampoo"])
    monkeypatch.setattr(
        svc,
        "assign_categories",
        lambda names, cats: {
            "Matte Lipstick 01": "Lipstick",
            "Anti Dandruff Shampoo": "Shampoo",
        },
    )

    result = svc.backfill_catalog_categories(db, uuid4())

    assert result["status"] == "ok"
    assert result["updated"] == 3
    assert result["distinct_names"] == 2
    assert db.written == {p1: "Lipstick", p2: "Lipstick", p3: "Shampoo"}


def test_backfill_leaves_existing_categories_alone(has_key, monkeypatch):
    keep, fill = uuid4(), uuid4()
    rows = [(keep, "Matte Lipstick 01", "Cosmetics"), (fill, "Shampoo", None)]
    db = _FakeDB(rows)
    monkeypatch.setattr(svc, "propose_category_set", lambda *a, **k: ["Shampoo"])
    monkeypatch.setattr(svc, "assign_categories", lambda names, cats: {"Shampoo": "Shampoo"})

    result = svc.backfill_catalog_categories(db, uuid4())

    assert result["updated"] == 1
    assert keep not in db.written
    assert db.written == {fill: "Shampoo"}


def test_backfill_reports_error_when_no_categories_come_back(has_key, monkeypatch):
    db = _FakeDB([(uuid4(), "Mystery Item", None)])
    monkeypatch.setattr(svc, "propose_category_set", lambda *a, **k: [])

    result = svc.backfill_catalog_categories(db, uuid4())

    assert result["status"] == "error"
    assert result["updated"] == 0
