"""LLM Handler — thin adapter over llm_client for QC-specific concerns."""

import logging
from typing import Any, Callable, Optional, Type

from pydantic import BaseModel

from llm_client import (
    ObservabilityContentPolicy,
    OpenRouterRoutePolicyV1,
    acall_llm_structured,
    acall_llm_structured_batch,
)
from llm_client.execution.call_contracts import StructuredOutputPolicy
from qc_clean.core.utils.error_handler import LLMError

logger = logging.getLogger(__name__)
DEFAULT_EXECUTION_MODEL = "openrouter/deepseek/deepseek-v4-flash"


class LLMHandler:
    """Thin adapter over llm_client.acall_llm_structured.

    Handles QC-specific concerns:
    - UnifiedConfig / GroundedTheoryConfig → model/temperature extraction
    - LLMError wrapping (QC error type)
    - System prompt for structured extraction
    - QC-specific logging format
    """

    def __init__(
        self,
        model_name: str = DEFAULT_EXECUTION_MODEL,
        model_justification: Optional[str] = None,
        reasoning_effort: str = "none",
        temperature: float = 1.0,
        config=None,
        max_retries: int = 4,
        base_delay: float = 1.0,
    ):
        if config:
            self.model_name = config.model_preference
            self.model_justification = getattr(
                config, "model_justification", model_justification
            )
            self.reasoning_effort = getattr(config, "reasoning_effort", reasoning_effort)
            self.temperature = config.temperature
            self.max_retries = getattr(config, "max_llm_retries", max_retries)
            self.base_delay = getattr(config, "base_retry_delay", base_delay)
        else:
            self.model_name = model_name
            self.model_justification = model_justification
            self.reasoning_effort = reasoning_effort
            self.temperature = temperature
            self.max_retries = max_retries
            self.base_delay = base_delay
        self.default_max_tokens = getattr(config, "max_tokens", None) if config else None

    async def extract_structured(
        self,
        prompt: str,
        schema: Type[BaseModel],
        instructions: Optional[str] = None,
        max_tokens: Optional[int] = None,
        task: str = "qualitative_coding.structured_extraction",
        trace_id: str = "qualitative_coding/manual",
        max_budget: float = 5.0,
        budget_reservation: float = 0.0,
        reasoning_effort: str | None = None,
        provider_preferences: dict[str, Any] | None = None,
        openrouter_route_policy: OpenRouterRoutePolicyV1 | None = None,
        observability_content_policy: ObservabilityContentPolicy | None = None,
        timeout: int | None = None,
        num_retries: int | None = None,
        require_native_json_schema: bool = False,
        structured_contract_validator: Callable[[BaseModel], None] | None = None,
        structured_contract_ref: str | None = None,
    ) -> BaseModel:
        """Extract structured data from text using LLM.

        Args:
            prompt: The prompt/text to process
            schema: Pydantic model class for the expected output
            instructions: Additional instructions for extraction
            max_tokens: Maximum tokens (None = use maximum available)
            task: Observability task name passed to llm_client
            trace_id: Observability trace ID passed to llm_client
            max_budget: Maximum allowed spend for the trace, in dollars
            timeout: Optional per-attempt timeout forwarded to llm_client
            num_retries: Optional retry override; zero permits one attempt
            require_native_json_schema: Fail rather than use a fallback mode.

        Returns:
            Validated instance of the schema model
        """
        user_content = prompt
        if instructions:
            user_content += f"\n\nADDITIONAL INSTRUCTIONS:\n{instructions}"

        messages = [
            {
                "role": "system",
                "content": (
                    "You are an expert at extracting structured information from text. "
                    "Return your response as valid JSON that matches the provided schema."
                ),
            },
            {"role": "user", "content": user_content},
        ]

        kwargs = {"temperature": self.temperature}
        effective_max_tokens = max_tokens or self.default_max_tokens
        if effective_max_tokens:
            kwargs["max_tokens"] = effective_max_tokens
        if provider_preferences is not None:
            kwargs["provider"] = dict(provider_preferences)

        logger.info(
            "LLM call: model=%s, schema=%s, prompt_len=%d",
            self.model_name,
            schema.__name__,
            len(prompt),
        )
        client_options = {
            "model_justification": self.model_justification,
            "reasoning_effort": (
                self.reasoning_effort
                if reasoning_effort is None
                else reasoning_effort
            ),
            "response_model": schema,
            "num_retries": (
                self.max_retries if num_retries is None else num_retries
            ),
            "base_delay": self.base_delay,
            "task": task,
            "trace_id": trace_id,
            "max_budget": max_budget,
            "budget_reservation": budget_reservation,
            **kwargs,
        }
        if structured_contract_validator is not None:
            client_options["structured_contract_validator"] = structured_contract_validator
            client_options["structured_contract_ref"] = structured_contract_ref
        if timeout is not None:
            client_options["timeout"] = timeout
        if openrouter_route_policy is not None:
            client_options["openrouter_route_policy"] = openrouter_route_policy
        if observability_content_policy is not None:
            client_options["observability_content_policy"] = (
                observability_content_policy
            )
        if require_native_json_schema:
            client_options["structured_output_policy"] = StructuredOutputPolicy(
                mode="require_native_json_schema"
            )

        try:
            result, meta = await acall_llm_structured(
                self.model_name,
                messages,
                **client_options,
            )
            logger.info(
                "LLM response: model=%s, schema=%s, cost=$%.6f, tokens=%s",
                self.model_name,
                schema.__name__,
                meta.cost,
                meta.usage,
            )
            return result
        except Exception as e:
            if (
                observability_content_policy is not None
                and observability_content_policy.mode == "metadata_only"
            ):
                logger.error(
                    "Structured extraction failed: model=%s, schema=%s, "
                    "error_type=%s",
                    self.model_name,
                    schema.__name__,
                    type(e).__name__,
                )
                raise LLMError(
                    f"Failed to extract {schema.__name__}: {type(e).__name__}"
                ) from e
            logger.error(
                "Structured extraction failed: model=%s, schema=%s, error=%s",
                self.model_name,
                schema.__name__,
                e,
            )
            raise LLMError(f"Failed to extract {schema.__name__}: {e}") from e

    async def extract_structured_batch(
        self,
        prompts: list[str],
        schema: Type[BaseModel],
        instructions: Optional[str] = None,
        max_tokens: Optional[int] = None,
        max_concurrent: int = 5,
        task: str = "qualitative_coding.structured_batch_extraction",
        trace_id: str = "qualitative_coding/manual",
        max_budget: float = 5.0,
    ) -> list[BaseModel]:
        """Extract structured data from multiple prompts concurrently.

        Args:
            prompts: List of prompts to process
            schema: Pydantic model class for the expected output
            instructions: Additional instructions (applied to all prompts)
            max_tokens: Maximum tokens per call
            max_concurrent: Max concurrent LLM calls
            task: Observability task name passed to llm_client
            trace_id: Observability trace ID passed to llm_client
            max_budget: Maximum allowed spend for the trace, in dollars

        Returns:
            List of validated schema instances (same order as prompts)
        """
        if not prompts:
            return []

        messages_list = []
        for prompt in prompts:
            user_content = prompt
            if instructions:
                user_content += f"\n\nADDITIONAL INSTRUCTIONS:\n{instructions}"
            messages_list.append([
                {
                    "role": "system",
                    "content": (
                        "You are an expert at extracting structured information from text. "
                        "Return your response as valid JSON that matches the provided schema."
                    ),
                },
                {"role": "user", "content": user_content},
            ])

        kwargs = {"temperature": self.temperature}
        effective_max_tokens = max_tokens or self.default_max_tokens
        if effective_max_tokens:
            kwargs["max_tokens"] = effective_max_tokens

        logger.info(
            "LLM batch call: model=%s, schema=%s, items=%d, max_concurrent=%d",
            self.model_name, schema.__name__, len(prompts), max_concurrent,
        )
        try:
            results = await acall_llm_structured_batch(
                self.model_name,
                messages_list,
                model_justification=self.model_justification,
                reasoning_effort=self.reasoning_effort,
                response_model=schema,
                max_concurrent=max_concurrent,
                num_retries=self.max_retries,
                base_delay=self.base_delay,
                task=task,
                trace_id=trace_id,
                max_budget=max_budget,
                **kwargs,
            )
            total_cost = sum(meta.cost for _, meta in results)
            logger.info(
                "LLM batch response: model=%s, schema=%s, items=%d, total_cost=$%.6f",
                self.model_name, schema.__name__, len(results), total_cost,
            )
            return [parsed for parsed, _meta in results]
        except Exception as e:
            logger.error(
                "Structured batch extraction failed: model=%s, schema=%s, error=%s",
                self.model_name, schema.__name__, e,
            )
            raise LLMError(f"Failed to batch extract {schema.__name__}: {e}") from e
