"""Additional CP1 checks; the four agent tests remain part of CP5."""

import unicodedata

import pytest

from memory_store import (
    CompactMemoryManager,
    UserProfileStore,
    estimate_tokens,
    extract_profile_updates,
    summarize_messages,
)


pytestmark = pytest.mark.cp1


def test_profile_roundtrip_correction_and_case_sensitive_users(tmp_path):
    store = UserProfileStore(tmp_path / "profiles")
    original = "# Ghi chú riêng\r\nTiếng Việt: Lâm Đồng\r\n"
    store.write_text("User", original)
    assert store.read_text("User") == original
    store.update_facts("User", {"name": "Bảo Linh", "location": "Lâm Đồng"})
    store.update_facts("User", {"location": "Bến Tre"})
    store.update_facts("user", {"location": "Bắc Giang"})
    restarted = UserProfileStore(tmp_path / "profiles")
    assert restarted.facts("User") == {"name": "Bảo Linh", "location": "Bến Tre"}
    assert restarted.facts("user") == {"location": "Bắc Giang"}
    assert "# Ghi chú riêng" in restarted.read_text("User")
    assert restarted.path_for("User") != restarted.path_for("user")
    assert store.file_size("missing") == 0
    assert store.edit_text("missing", "", "insert") is False
    assert not store.path_for("missing").exists()


@pytest.mark.parametrize("message, expected", [
    ("Tôi tên là Bảo Linh. Tôi đang sống ở Bến Tre.",
     {"name": "Bảo Linh", "location": "Bến Tre"}),
    ("Tôi không còn ở Bến Tre, giờ tôi chuyển sang sống ở Lâm Đồng.",
     {"location": "Lâm Đồng"}),
    ("Mình không còn làm giáo viên nữa, giờ chuyển sang kỹ sư dữ liệu.",
     {"profession": "kỹ sư dữ liệu"}),
    ("Mình đang sống ở Bắc Giang phải không?", {}),
    ("Mình đang ở Tokyo để dự hội nghị.", {}),
    ("Mình làm phi hành gia, nhưng đó chỉ là câu đùa.", {}),
    ("Luật sư chỉ là câu đùa, nghề của tôi vẫn là kỹ sư dữ liệu.",
     {"profession": "kỹ sư dữ liệu"}),
    ("Đồ uống yêu thích của tôi là trà sen. Món ăn yêu thích là bún cá.",
     {"favorite_drink": "trà sen", "favorite_food": "bún cá"}),
    ("Mình nuôi một con mèo tên Mây.", {"pet": "một con mèo tên Mây"}),
    ("Mình muốn bạn trả lời rõ ý, có ví dụ và giải thích từng bước.",
     {"response_style": "rõ ý, có ví dụ và giải thích từng bước"}),
    ("Mình quan tâm đến Rust, cơ sở dữ liệu và hệ phân tán.",
     {"interests": "Rust, cơ sở dữ liệu và hệ phân tán"}),
    ("Nhắc lại giúp tôi tên và style trả lời tôi thích.", {}),
    ("Nhắc lại tên, món ăn yêu thích và tôi nuôi con gì.", {}),
])
def test_assertions_corrections_and_noise(message, expected):
    assert extract_profile_updates(message) == expected
    assert extract_profile_updates(unicodedata.normalize("NFD", message)) == expected


def test_compact_preserves_facts_corrects_and_reduces_context():
    manager = CompactMemoryManager(threshold_tokens=60, keep_messages=2)
    turns = ["Mình tên là Bảo Linh. Mình ở Bến Tre."]
    turns += [f"Nội dung kỹ thuật {index}. " * 50 for index in range(12)]
    turns += ["Mình không còn ở Bến Tre, giờ mình chuyển sang sống ở Lâm Đồng."]
    turns += ["Nội dung sau đính chính. " * 50] * 3
    for message in turns:
        manager.append("one", "user", message)
    context = manager.context("one")
    assert context["messages"] == [{"role": "user", "content": text} for text in turns[-2:]]
    assert "Bảo Linh" in context["summary"]
    assert "Lâm Đồng" in context["summary"]
    assert "Bến Tre" not in context["summary"]
    assert context["compactions"] > 2
    compact_tokens = estimate_tokens(context["summary"]) + sum(
        estimate_tokens(message["content"]) for message in context["messages"]
    )
    assert compact_tokens < sum(estimate_tokens(text) for text in turns)
    context["messages"][0]["content"] = "accidental external mutation"
    assert manager.context("one")["messages"][0]["content"] == turns[-2]
    assert manager.context("new") == {"messages": [], "summary": "", "compactions": 0}


def test_summary_keeps_background_next_to_fact_without_trusting_assistant():
    summary = summarize_messages([
        {"role": "user", "content": "Mình tên là Bảo Linh. Hệ thống cần retry khi mất kết nối."},
        {"role": "assistant", "content": "Mình tên là Tên Sai."},
    ])
    assert "- name: Bảo Linh" in summary
    assert "retry" in summary
    assert "- name: Tên Sai" not in summary


def test_zero_recent_and_threshold_includes_previous_summary():
    manager = CompactMemoryManager(threshold_tokens=1, keep_messages=0)
    manager.append("one", "user", "Mình tên là Bảo Linh.")
    assert manager.context("one")["messages"] == []
    manager.append("one", "user", "a")
    assert manager.compaction_count("one") == 2
    assert "Bảo Linh" in manager.context("one")["summary"]


@pytest.mark.parametrize("threshold, recent", [(0, 2), (-1, 2), (10, -1)])
def test_invalid_compaction_config(threshold, recent):
    with pytest.raises(ValueError):
        CompactMemoryManager(threshold_tokens=threshold, keep_messages=recent)


def test_additive_style_retains_existing_constraints(tmp_path):
    store = UserProfileStore(tmp_path / "profiles")
    store.update_facts("person", {"response_style": "rõ ý và có ví dụ"})
    store.update_facts("person", {"response_style": "còn tự nhiên hơn"})
    assert store.facts("person")["response_style"] == "rõ ý và có ví dụ; còn tự nhiên hơn"
    # Repeating a preference must not grow the profile forever.
    size = store.file_size("person")
    store.update_facts("person", {"response_style": "còn tự nhiên hơn"})
    assert store.file_size("person") == size
    store.update_facts("person", {"response_style": "trang trọng"})
    assert store.facts("person")["response_style"] == "trang trọng"
