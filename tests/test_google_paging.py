"""Verify the SDK query shape without credentials or a live index."""
from types import SimpleNamespace

from google.auth.credentials import AnonymousCredentials
from google.cloud import firestore_v1
from google.cloud.firestore_v1.aggregation import AggregationQuery

from advisory.career import Application, ApplicationCreate, ApplicationStatus
from advisory.google_persistence import GoogleCareerRepository


def test_firestore_pages_and_counts_keep_legacy_records_visible(monkeypatch) -> None:
    db = firestore_v1.Client(project="unit", credentials=AnonymousCredentials())
    repo = GoogleCareerRepository.__new__(GoogleCareerRepository)
    repo.db = db
    # Execute the actual repository callback, substituting only transaction/RPC transport.
    monkeypatch.setattr(firestore_v1, "transactional", lambda callback: callback)
    item = Application.new("alice", ApplicationCreate(company="X", role="Engineer"))
    legacy = item.model_dump(mode="json")
    del legacy["archive_id"]
    history = []
    reads = []
    counts = []

    def get(query, *, transaction):
        assert transaction is not None
        path = query._parent._path
        assert path[:2] == ("users", "alice")
        if path[-1] == "workspace_archives":
            assert query._limit == 1
            return history
        assert path[-1] == "applications"
        assert query._limit == 2
        reads.append(query._to_protobuf())
        return [SimpleNamespace(to_dict=lambda: legacy)] * 2

    def aggregate(aggregation, *, transaction):
        assert transaction is not None
        counts.append(aggregation._nested_query._to_protobuf())
        return [[SimpleNamespace(value=7)]]

    monkeypatch.setattr(firestore_v1.Query, "get", get)
    monkeypatch.setattr(AggregationQuery, "get", aggregate)
    page = repo.application_page("alice", ApplicationStatus.INTERESTED, 1, None)
    assert page.items[0].id == item.id
    assert page.next_cursor
    first = reads[0]
    assert first.where.field_filter.field.field_path == "status"
    assert first.where.field_filter.value.string_value == "interested"
    assert [order.field.field_path for order in first.order_by] == ["updated_at", "id"]
    assert all(order.direction.name == "DESCENDING" for order in first.order_by)
    history.append(object())
    repo.application_page("alice", ApplicationStatus.INTERESTED, 1, page.next_cursor)
    second = reads[1]
    filters = second.where.composite_filter.filters
    assert filters[0].unary_filter.field.field_path == "archive_id"
    assert filters[0].unary_filter.op.name == "IS_NULL"
    assert filters[1].field_filter.field.field_path == "status"
    assert [v.string_value for v in second.start_at.values] == [legacy["updated_at"], item.id]
    assert not second.start_at.before
    assert repo.application_totals("alice") == dict.fromkeys(ApplicationStatus, 7)
    assert len(counts) == len(ApplicationStatus)
    assert len(reads) == 2
