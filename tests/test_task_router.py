from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PATH = ROOT / "integrations" / "task_router.py"
SPEC = importlib.util.spec_from_file_location("blun_test_task_router", PATH)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


class TaskRouterTests(unittest.TestCase):
    def test_source_and_target_locale_automatically_route_to_translation(self) -> None:
        route = MODULE.route_host_context({
            "source_text": "Please confirm your choice.",
            "target_language": "sv-SE",
        })
        self.assertEqual(route.task_kind, "translation")
        self.assertEqual(route.language, "sv-SE")

    def test_structured_translation_operation_requires_source(self) -> None:
        with self.assertRaises(MODULE.RoutingBlocked):
            MODULE.route_host_context({"operation": "translate", "target_language": "de-DE"})

    def test_agent_cannot_downgrade_translation_source_to_response(self) -> None:
        with self.assertRaises(MODULE.RoutingBlocked):
            MODULE.route_host_context({
                "task_kind": "response",
                "source_text": "Translate this source.",
                "response_language": "de-DE",
            })

    def test_ordinary_chat_routes_to_response(self) -> None:
        route = MODULE.route_host_context({
            "operation": "chat",
            "response_language": "de-AT",
        })
        self.assertEqual(route.task_kind, "response")
        self.assertEqual(route.source_text, "")
        route = MODULE.route_host_context({
            "operation": "chat",
            "response_language": "de-AT",
            "session_id": "ordinary-chat-session",
        })
        self.assertEqual(route.task_kind, "response")

    def test_explicit_same_language_rewrite_requires_host_profile_and_request(self) -> None:
        route = MODULE.route_host_context({
            "task_kind": "rewrite",
            "operation": "rewrite",
            "source_text": "On tärkeää huomata, että teksti on selkeä.",
            "language": "fi-FI",
            "profile_id": "native-fi-general-v1",
            "request_id": "document-42-revision-1",
            "session_id": "rewrite-session",
            "session_epoch": "a" * 64,
            "content_type": "marketing",
        })
        self.assertEqual(route.task_kind, "rewrite")
        self.assertEqual(route.source_text, "On tärkeää huomata, että teksti on selkeä.")
        self.assertEqual(route.profile_id, "native-fi-general-v1")
        self.assertEqual(route.request_id, "document-42-revision-1")

    def test_source_alone_stays_translation_and_rewrite_conflicts_block(self) -> None:
        inferred = MODULE.route_host_context({
            "source_text": "Same-language text is not enough evidence.",
            "target_language": "en-GB",
        })
        self.assertEqual(inferred.task_kind, "translation")
        cases = (
            {"task_kind": "rewrite", "source_text": "Text", "language": "en-GB"},
            {"task_kind": "rewrite", "operation": "translate", "source_text": "Text",
             "language": "en-GB", "profile_id": "profile", "request_id": "one"},
            {"task_kind": "translation", "operation": "rewrite", "source_text": "Text",
             "target_language": "de-DE"},
            {"task_kind": "response", "response_language": "de-DE", "profile_id": "profile"},
        )
        for context in cases:
            with self.subTest(context=context), self.assertRaises(MODULE.RoutingBlocked):
                MODULE.route_host_context(context)

    def test_auto_all_unknown_operation_and_wrong_types_block(self) -> None:
        cases = (
            {"response_language": "auto"},
            {"operation": "maybe", "response_language": "de-DE"},
            {"source_text": ["not", "text"], "target_language": "sv-SE"},
        )
        for context in cases:
            with self.subTest(context=context), self.assertRaises(MODULE.RoutingBlocked):
                MODULE.route_host_context(context)

    def test_conflicting_host_operation_blocks(self) -> None:
        with self.assertRaises(MODULE.RoutingBlocked):
            MODULE.route_host_context({
                "task_kind": "translation",
                "operation": "chat",
                "source_text": "Hello",
                "target_language": "sv-SE",
            })

    def test_publication_operations_stay_protected_and_cannot_downgrade_to_response(self) -> None:
        for op in ("publish", "publication"):
            with self.subTest(operation=op):
                routed = MODULE.route_host_context({
                    "operation": op,
                    "source_text": "Launch announcement copy.",
                    "target_language": "de-DE",
                    "content_type": "marketing",
                })
                self.assertEqual(routed.task_kind, "translation")
                self.assertEqual(routed.source_text, "Launch announcement copy.")

                rewritten = MODULE.route_host_context({
                    "task_kind": "rewrite",
                    "operation": op,
                    "source_text": "On tärkeää huomata, että teksti on selkeä.",
                    "language": "fi-FI",
                    "profile_id": "native-fi-general-v1",
                    "request_id": "pub-doc-1",
                    "session_id": "pub-session",
                    "session_epoch": "a" * 64,
                    "content_type": "marketing",
                })
                self.assertEqual(rewritten.task_kind, "rewrite")

                for blocked_context in (
                    {"operation": op, "target_language": "de-DE"},
                    {"task_kind": "response", "operation": op, "response_language": "de-DE"},
                    {"task_kind": "response", "operation": op, "source_text": "Original", "response_language": "de-DE"},
                    {"task_kind": "response", "operation": "unknown-op", "response_language": "de-DE"},
                ):
                    with self.assertRaises(MODULE.RoutingBlocked):
                        MODULE.route_host_context(blocked_context)


if __name__ == "__main__":
    unittest.main()
