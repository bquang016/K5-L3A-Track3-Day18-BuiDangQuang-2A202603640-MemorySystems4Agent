from __future__ import annotations

from dataclasses import dataclass
import json
from typing import Any

from config import LabConfig, load_config
from memory_store import (
    CompactMemoryManager, UserProfileStore, context_facts, estimate_tokens,
    extract_profile_updates, render_memory_reply,
)


@dataclass
class AgentContext:
    user_id: str
    memory_path: str


class AdvancedAgent:
    """Offline Agent B with profile persistence and compacted thread context.

    Required memory layers:
    1. within-session memory
    2. persistent `User.md`
    3. compact memory for long threads
    """

    def __init__(self, config: LabConfig | None = None, force_offline: bool = False) -> None:
        self.config = config or load_config()
        self.force_offline = force_offline
        self.profile_store = UserProfileStore(self.config.state_dir / "profiles")
        self.compact_memory = CompactMemoryManager(
            threshold_tokens=self.config.compact_threshold_tokens,
            keep_messages=self.config.compact_keep_messages,
        )
        self.thread_tokens: dict[str, int] = {}
        self.thread_prompt_tokens: dict[str, int] = {}
        self._thread_keys: dict[str, set[str]] = {}

        # (Tuỳ chọn, bonus) bật live mode khi config cho phép, ví dụ:
        # if not force_offline and self.config.live_mode:
        #     self.langchain_agent = self._maybe_build_langchain_agent()
        self.langchain_agent = None

    def reply(self, user_id: str, thread_id: str, message: str) -> dict[str, Any]:
        """Core is deterministic and offline; live mode remains optional bonus."""
        return self._reply_offline(user_id, thread_id, message)

    @staticmethod
    def _thread_key(user_id: str, thread_id: str) -> str:
        return json.dumps([user_id, thread_id], ensure_ascii=False)

    def token_usage(self, thread_id: str) -> int:
        return self.thread_tokens.get(thread_id, 0)

    def prompt_token_usage(self, thread_id: str) -> int:
        return self.thread_prompt_tokens.get(thread_id, 0)

    def memory_file_size(self, user_id: str) -> int:
        return self.profile_store.file_size(user_id)

    def compaction_count(self, thread_id: str) -> int:
        return sum(self.compact_memory.compaction_count(key)
                   for key in self._thread_keys.get(thread_id, ()))

    def _reply_offline(self, user_id: str, thread_id: str, message: str) -> dict[str, Any]:
        """Persist facts before constructing the current turn's context."""
        updates = extract_profile_updates(message)
        self.profile_store.update_facts(user_id, updates)
        # Validate the user even when no facts were extracted.
        self.profile_store.path_for(user_id)
        key = self._thread_key(user_id, thread_id)
        self._thread_keys.setdefault(thread_id, set()).add(key)
        self.compact_memory.append(key, "user", message)
        prompt_tokens = self._estimate_prompt_context_tokens(user_id, thread_id)
        response = self._offline_response(user_id, thread_id, message)
        self.compact_memory.append(key, "assistant", response)
        self.thread_tokens[thread_id] = self.token_usage(thread_id) + estimate_tokens(message) + estimate_tokens(response)
        self.thread_prompt_tokens[thread_id] = self.prompt_token_usage(thread_id) + prompt_tokens
        return {"response": response, "prompt_tokens": prompt_tokens, "mode": "offline"}

    def _estimate_prompt_context_tokens(self, user_id: str, thread_id: str) -> int:
        """The user message is already in recent/summary; never add it again."""
        context = self.compact_memory.context(self._thread_key(user_id, thread_id))
        return (estimate_tokens(self.profile_store.read_text(user_id))
                + estimate_tokens(context["summary"])
                + sum(estimate_tokens(item["content"]) for item in context["messages"]))

    def _offline_response(self, user_id: str, thread_id: str, message: str) -> str:
        """Profile wins over stale assertions remaining in an older thread."""
        context = self.compact_memory.context(self._thread_key(user_id, thread_id))
        facts = context_facts(context["summary"], context["messages"])
        facts.update(self.profile_store.facts(user_id))
        return render_memory_reply(message, facts)

    def _maybe_build_langchain_agent(self):
        """TUỲ CHỌN (bonus live mode) — bỏ qua được nếu chỉ làm offline.

        Wire a live agent with tools and compact middleware.

        High-level design:
        - `build_chat_model(self.config.model)` for the selected provider
        - `InMemorySaver` for short-term thread state
        - tool to read `User.md`
        - tool to write/edit `User.md`
        - dynamic prompt that injects profile memory
        - summarization middleware for long threads
        """

        raise NotImplementedError
