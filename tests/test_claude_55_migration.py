"""Offline provider-contract checks for the Claude 5.5 upgrade."""
import os
import types
from unittest.mock import Mock, patch

import pytest
import writer_room_v3_1 as writer


def request(model, stop_reason="end_turn"):
    messages = Mock()
    messages.create.return_value = types.SimpleNamespace(
        stop_reason=stop_reason,
        content=[
            types.SimpleNamespace(type="thinking", text="Must not become dialogue"),
            types.SimpleNamespace(type="text", text="ALEX: The result."),
        ],
    )
    provider = types.SimpleNamespace(
        Anthropic=lambda **kwargs: types.SimpleNamespace(messages=messages)
    )
    with patch.dict(os.environ, {"ANTHROPIC_API_KEY": "offline-test"}), patch.dict(
        "sys.modules", {"anthropic": provider}
    ):
        result = writer._anthropic_text({}, "Write a scene", model, max_tokens=8000)
    return result, messages.create.call_args.kwargs


@pytest.mark.parametrize("model", ["claude-opus-5-5", "claude-sonnet-5-5"])
def test_55_request_and_response_contract(model):
    result, kwargs = request(model)
    assert result == "ALEX: The result."
    assert kwargs["max_tokens"] == 12096
    assert kwargs["output_config"] == {"effort": "medium"}
    assert not {"temperature", "top_p", "top_k", "thinking", "tool_choice"} & kwargs.keys()
    assert kwargs["messages"][-1]["role"] == "user"


def test_truncated_response_is_rejected_for_existing_fallback():
    result, _ = request("claude-opus-5-5", "max_tokens")
    assert result == ""


def test_older_model_override_keeps_original_token_budget():
    result, kwargs = request("claude-sonnet-4-6")
    assert result == "ALEX: The result."
    assert kwargs["max_tokens"] == 8000
    assert "output_config" not in kwargs
