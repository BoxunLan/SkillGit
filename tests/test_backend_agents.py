from __future__ import annotations

import io
import json
import unittest
import urllib.error

from skillgit.agents import parse_commit_proposal
from skillgit.backends.base import ChatMessage
from skillgit.backends.openai_compatible import OpenAICompatibleBackend


class BackendTests(unittest.TestCase):
    def test_openai_compatible_request_and_response(self) -> None:
        captured = {}

        def reader(request, timeout):
            captured["url"] = request.full_url
            captured["auth"] = request.get_header("Authorization")
            captured["payload"] = json.loads(request.data.decode("utf-8"))
            return json.dumps(
                {"choices": [{"message": {"content": "<answer>42</answer>"}}]}
            ).encode()

        backend = OpenAICompatibleBackend(
            model="test-model",
            base_url="https://example.test/v1",
            api_key="top-secret",
            reader=reader,
        )
        result = backend.complete(
            [ChatMessage(role="user", content="hello")],
            role="executor",
        )
        self.assertEqual(result, "<answer>42</answer>")
        self.assertEqual(captured["url"], "https://example.test/v1/chat/completions")
        self.assertEqual(captured["auth"], "Bearer top-secret")
        self.assertEqual(captured["payload"]["model"], "test-model")

    def test_http_error_redacts_api_key(self) -> None:
        def reader(request, timeout):
            raise urllib.error.HTTPError(
                request.full_url,
                401,
                "unauthorized",
                {},
                io.BytesIO(b"bad key top-secret"),
            )

        backend = OpenAICompatibleBackend(
            model="test-model",
            base_url="https://example.test/v1",
            api_key="top-secret",
            max_retries=0,
            reader=reader,
        )
        with self.assertRaisesRegex(Exception, "HTTP 401") as raised:
            backend.complete([], role="optimizer")
        self.assertNotIn("top-secret", str(raised.exception))

    def test_plaintext_remote_endpoint_is_rejected(self) -> None:
        with self.assertRaisesRegex(Exception, "require HTTPS"):
            OpenAICompatibleBackend(
                model="test-model",
                base_url="http://provider.example/v1",
                api_key="top-secret",
            )

    def test_loopback_plaintext_endpoint_is_allowed(self) -> None:
        backend = OpenAICompatibleBackend(
            model="local-model",
            base_url="http://127.0.0.1:8000/v1",
            api_key="local",
        )
        self.assertEqual(backend.base_url, "http://127.0.0.1:8000/v1")


class AgentParsingTests(unittest.TestCase):
    def test_json_is_extracted_from_prose_and_fence(self) -> None:
        response = """
        Here is the proposal.
        ```json
        {
          "edits": [
            {"operation": "append", "target": "addition", "content": "Add.", "evidence": ["e1"]}
          ],
          "experience": {
            "summary": "Addition fails.",
            "failure_patterns": ["addition"],
            "expected_effect": "Improve addition."
          }
        }
        ```
        """
        proposal = parse_commit_proposal(response, edit_budget=1)
        self.assertEqual(len(proposal.edits), 1)
        self.assertEqual(proposal.edits[0].target, "addition")

    def test_edit_budget_is_enforced(self) -> None:
        response = json.dumps(
            {
                "edits": [
                    {"operation": "append", "target": "a", "content": "A", "evidence": []},
                    {"operation": "append", "target": "b", "content": "B", "evidence": []},
                ],
                "experience": {"summary": "x", "failure_patterns": []},
            }
        )
        with self.assertRaisesRegex(Exception, "exceeding budget"):
            parse_commit_proposal(response, edit_budget=1)


if __name__ == "__main__":
    unittest.main()
