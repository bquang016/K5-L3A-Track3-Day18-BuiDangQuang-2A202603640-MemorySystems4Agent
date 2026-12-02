from __future__ import annotations

from dataclasses import dataclass, field
from hashlib import sha256
from pathlib import Path
import re

from vi_text import normalize_text, split_sentences


PROFILE_FIELDS = {
    "name": "Tên",
    "location": "Nơi ở hiện tại",
    "profession": "Nghề nghiệp hiện tại",
    "response_style": "Style trả lời mong muốn",
    "interests": "Mối quan tâm kỹ thuật",
    "favorite_drink": "Đồ uống yêu thích",
    "favorite_food": "Món ăn yêu thích",
    "pet": "Thú cưng",
}


def estimate_tokens(text: str) -> int:
    """Deterministic character-based estimate, not a provider tokenizer."""
    return (len(text.strip()) + 3) // 4


def _read_fields(text: str) -> dict[str, str]:
    fields = {}
    for line in text.splitlines():
        match = re.fullmatch(r"- (\w+): (.+)", line)
        if match and match[1] in PROFILE_FIELDS:
            fields[match[1]] = match[2]
    return fields


def _field_lines(facts: dict[str, str]) -> list[str]:
    return [f"- {key}: {facts[key]}" for key in PROFILE_FIELDS if key in facts]


@dataclass
class UserProfileStore:
    """UTF-8 profiles with separate, Windows-safe user directories."""

    root_dir: Path

    def path_for(self, user_id: str) -> Path:
        if not isinstance(user_id, str) or not user_id.strip():
            raise ValueError("user_id must be a nonempty string")
        if any(char in user_id for char in "/\\:\x00") or user_id in {".", ".."}:
            raise ValueError("Unsafe user_id")
        # Hash exact IDs so case-sensitive IDs stay distinct on Windows too.
        directory = sha256(user_id.encode("utf-8")).hexdigest()
        root = Path(self.root_dir).resolve()
        path = root / directory / "User.md"
        if not path.resolve().is_relative_to(root):
            raise ValueError("Profile path escapes root_dir")
        return path

    def read_text(self, user_id: str) -> str:
        try:
            with self.path_for(user_id).open(encoding="utf-8", newline="") as stream:
                return stream.read()
        except FileNotFoundError:
            return ""

    def write_text(self, user_id: str, content: str) -> Path:
        path = self.path_for(user_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8", newline="")
        return path

    def edit_text(self, user_id: str, search_text: str, replacement: str) -> bool:
        content = self.read_text(user_id)
        if not search_text or search_text not in content:
            return False
        self.write_text(user_id, content.replace(search_text, replacement, 1))
        return True

    def file_size(self, user_id: str) -> int:
        try:
            return self.path_for(user_id).stat().st_size
        except FileNotFoundError:
            return 0

    def facts(self, user_id: str) -> dict[str, str]:
        return _read_fields(self.read_text(user_id))

    def update_facts(self, user_id: str, updates: dict[str, str]) -> None:
        """Replace fields without discarding unrelated markdown or other facts."""
        if not updates:
            return
        for key, value in updates.items():
            if key not in PROFILE_FIELDS or not isinstance(value, str) or not value.strip():
                raise ValueError("Expected a known profile field and nonempty text")
        content = self.read_text(user_id)
        facts = _read_fields(content)
        for key, value in updates.items():
            value = normalize_text(value)
            # An additive style request refines, rather than erases, prior style.
            if (key == "response_style" and key in facts
                    and re.match(r"(?:còn|thêm)\s+", value, re.IGNORECASE)):
                if value.casefold() not in facts[key].casefold():
                    facts[key] += "; " + value
            else:
                facts[key] = value
        extra = []
        for line in content.splitlines():
            match = re.fullmatch(r"- (\w+): (.+)", line)
            if not match or match[1] not in PROFILE_FIELDS:
                extra.append(line)
        prefix = "\n".join(extra).rstrip() or "# User profile"
        self.write_text(user_id, prefix + "\n\n" + "\n".join(_field_lines(facts)) + "\n")


_SELF = r"(?:mình|tôi|tớ|em)"
_FLAGS = re.IGNORECASE


def _clean_value(value: str) -> str:
    value = re.split(
        rf"[,;.!?]|\s+(?:chứ|nhưng|dù|vì)\b|\s+và\s+(?={_SELF}\b|đang\b)",
        value, maxsplit=1, flags=_FLAGS,
    )[0]
    return value.strip(" :\"'“”")


def extract_profile_updates(message: str) -> dict[str, str]:
    """Conservative Vietnamese assertion rules; later positive corrections win.

    Unknown phrasings are deliberately ignored rather than guessed. No expected
    benchmark answers or network calls are involved.
    """
    facts: dict[str, str] = {}
    patterns = {
        "name": rf"\b{_SELF}\s+tên\s+(?:là\s+)?(.+)",
        "location": (
            rf"\b{_SELF}\s+(?:vẫn\s+)?(?:đang\s+)?(?:sống\s+)?ở\s+(.+)"
            rf"|\bchuyển\s+(?:sang|đến|về)\s+(?:sống\s+ở|ở)\s+(.+)"
            rf"|\bnơi ở hiện tại\s+(?:của\s+{_SELF}\s+)?là\s+(.+)"
        ),
        "profession": (
            rf"\b{_SELF}\s+(?:vẫn\s+)?(?:đang\s+)?làm\s+(?!việc\b)(.+)"
            rf"|\bvà đang làm\s+(?!việc\b)(.+)"
            rf"|\bnghề(?:\s+nghiệp)?(?:\s+hiện tại)?\s+(?:của\s+{_SELF}\s+)?(?:thì\s+)?(?:vẫn\s+)?là\s+(.+)"
        ),
        "favorite_drink": rf"\bđồ uống yêu thích\s+(?:của\s+{_SELF}\s+)?là\s+(.+)",
        "favorite_food": rf"\bmón ăn yêu thích\s+(?:của\s+{_SELF}\s+)?là\s+(.+)",
        "pet": rf"\b{_SELF}\s+(?:đang\s+)?nuôi\s+(.+)",
    }
    for sentence in split_sentences(message):
        text = normalize_text(sentence)
        if "?" in text or re.search(
            r"\b(?:phải không|là gì|tên gì|ở đâu|nghề gì|con gì|như thế nào)\b", text, _FLAGS
        ):
            continue
        if re.match(
            r"^(?:bạn\s+)?(?:hãy\s+)?(?:nhắc lại|nhớ lại|tóm tắt)\b", text, _FLAGS
        ):
            continue
        # A trailing joke disclaimer invalidates the preceding claim. A new
        # assertion after the disclaimer can still reaffirm the real fact.
        if re.search(r"\b(?:chỉ là (?:một )?câu đùa|nói đùa)\b", text, _FLAGS):
            text = re.split(
                r"\b(?:chỉ là (?:một )?câu đùa|nói đùa)\b", text, flags=_FLAGS
            )[-1]
        # Split contrasts so a negated old value cannot swallow a correction.
        clauses = re.split(r"[,;]|\b(?:nhưng|chứ)\b", text, flags=_FLAGS)
        for clause in clauses:
            if re.search(
                r"\b(?:không|chưa|nếu|giả sử|có thể|sẽ|đùa|đi họp|công tác|du lịch|dự hội nghị)\b",
                clause, _FLAGS,
            ):
                continue
            for key, pattern in patterns.items():
                match = re.search(pattern, clause, _FLAGS)
                if match:
                    value = _clean_value(next(group for group in match.groups() if group))
                    if value:
                        facts[key] = value
            # Career correction with an omitted subject: "giờ chuyển sang ...".
            if re.search(r"\bnghề|\blàm\b", text, _FLAGS):
                match = re.search(r"\bgiờ\s+(?:mình\s+)?chuyển sang\s+(.+)", clause, _FLAGS)
                if match and not re.match(r"(?:sống|ở)\b", match[1], _FLAGS):
                    facts["profession"] = _clean_value(match[1])
        # Keep comma-separated preference lists intact.
        interests = re.search(
            rf"\b{_SELF}\s+(?:vẫn\s+)?(?:đang\s+)?(?:quan tâm(?:\s+nhiều)?\s+(?:đến|tới)|thích)\s+(.+)",
            text, _FLAGS,
        )
        if interests and not re.search(r"\b(?:nếu|đùa|không|sẽ)\b", text, _FLAGS):
            facts["interests"] = interests[1].rstrip(".!")
        style = re.search(
            rf"\b{_SELF}\s+(?:vẫn\s+)?muốn\s+(?:bạn\s+)?(?:style\s+)?(?:câu\s+)?trả lời\s+(.+)"
            r"|\bstyle trả lời\s+(?:(?:cũng\s+)?vẫn\s+)?(?:giữ nguyên\s*:\s*|là\s+)(.+)",
            text, _FLAGS,
        )
        if style and not re.search(r"\b(?:đùa|không muốn)\b", text, _FLAGS):
            facts["response_style"] = next(group for group in style.groups() if group).rstrip(".!")
    return facts


def summarize_messages(messages: list[dict[str, str]], max_items: int = 6) -> str:
    """Retain facts plus bounded background excerpts, including prior summary.

    max_items limits excerpts, not profile fields. This deterministic heuristic
    is lossy: excerpts preserve topic cues, not every detail of older messages.
    """
    facts: dict[str, str] = {}
    notes: list[str] = []
    for message in messages:
        content = message["content"]
        if message["role"] == "summary":
            facts.update(_read_fields(content))
            notes.extend(line[8:] for line in content.splitlines() if line.startswith("- note: "))
            continue
        sentences = split_sentences(content)
        background = []
        for sentence in sentences:
            updates = extract_profile_updates(sentence) if message["role"] == "user" else {}
            facts.update(updates)
            if not updates:
                background.append(sentence)
        unique = list(dict.fromkeys(background))
        excerpt = normalize_text(" ".join(unique))
        if len(excerpt) > 140:
            excerpt = excerpt[:137].rstrip() + "..."
        if excerpt:
            notes.append(excerpt)
    distinct: dict[str, str] = {}
    for note in notes:
        distinct[normalize_text(note).casefold()] = note
    selected = list(distinct.values())[-max_items:] if max_items > 0 else []
    return "\n".join(_field_lines(facts) + [f"- note: {note}" for note in selected])


def context_facts(summary: str, messages: list[dict[str, str]]) -> dict[str, str]:
    """Recover facts from the summary and subsequent user assertions only."""
    facts = _read_fields(summary)
    for message in messages:
        if message["role"] == "user":
            facts.update(extract_profile_updates(message["content"]))
    return facts


def render_memory_reply(message: str, facts: dict[str, str]) -> str:
    """Shared deterministic recall behavior so both agents have the same rules.

    Only the supplied facts differ. This is an offline memory demonstration,
    not a general question-answering model or a source of new information.
    """
    text = normalize_text(message).casefold()
    recall = "?" in text or re.search(
        r"\b(?:nhắc lại|nhớ lại|tóm tắt|là ai|tên gì|là gì|ở đâu|nghề gì)\b", text
    )
    if not recall:
        return "Mình đã ghi nhận thông tin trong ngữ cảnh hiện tại."
    requests = {
        "name": r"\btên\b|\blà ai\b",
        "location": r"\b(?:ở|sống)\b",
        "profession": r"\bnghề|\blàm (?:gì|công việc gì)\b",
        "response_style": r"\b(?:style|phong cách|kiểu trả lời|cách trả lời|trả lời)\b",
        "interests": r"\b(?:quan tâm|sở thích)\b",
        "favorite_drink": r"\bđồ uống\b",
        "favorite_food": r"\bmón ăn\b",
        "pet": r"\b(?:nuôi|thú cưng|con gì)\b",
    }
    selected = [key for key, pattern in requests.items() if re.search(pattern, text)]
    if not selected and re.search(r"\b(?:tóm tắt|nhớ lại|nhắc lại)\b", text):
        selected = list(PROFILE_FIELDS)
    if not selected:
        return "Mình chưa có đủ thông tin để trả lời câu hỏi này trong chế độ offline."
    lines = [f"{PROFILE_FIELDS[key]}: {facts[key]}." for key in selected if key in facts]
    missing = [PROFILE_FIELDS[key].lower() for key in selected if key not in facts]
    if missing:
        lines.append("Mình chưa có thông tin về " + ", ".join(missing) + ".")
    return "\n".join(lines)


@dataclass
class CompactMemoryManager:
    """Independent thread histories with rolling, bounded summaries."""

    threshold_tokens: int
    keep_messages: int
    state: dict[str, dict[str, object]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.threshold_tokens <= 0 or self.keep_messages < 0:
            raise ValueError("threshold_tokens must be positive; keep_messages must be nonnegative")

    def append(self, thread_id: str, role: str, content: str) -> None:
        state = self.state.setdefault(thread_id, {"messages": [], "summary": "", "compactions": 0})
        messages = state["messages"]
        messages.append({"role": role, "content": content})
        tokens = estimate_tokens(state["summary"]) + sum(estimate_tokens(m["content"]) for m in messages)
        if tokens <= self.threshold_tokens or len(messages) <= self.keep_messages:
            return
        split = len(messages) - self.keep_messages
        older = messages[:split]
        previous = [{"role": "summary", "content": state["summary"]}] if state["summary"] else []
        state["summary"] = summarize_messages(previous + older)
        state["messages"] = messages[split:]
        state["compactions"] += 1

    def context(self, thread_id: str) -> dict[str, object]:
        state = self.state.get(thread_id, {"messages": [], "summary": "", "compactions": 0})
        # Return copies so inspecting context cannot mutate stored history.
        return {"messages": [dict(m) for m in state["messages"]],
                "summary": state["summary"], "compactions": state["compactions"]}

    def compaction_count(self, thread_id: str) -> int:
        return self.state.get(thread_id, {}).get("compactions", 0)
