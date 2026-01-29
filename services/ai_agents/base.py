"""
LeadCleaner AI - AI Agent Base
Base class and utilities for AI agents.
"""

import json
import logging
from abc import ABC, abstractmethod
from typing import Any, Optional, Type, TypeVar

from openai import OpenAI
from pydantic import BaseModel, ValidationError
from tenacity import retry, stop_after_attempt, wait_exponential

from app.config import settings
from app.exceptions import OpenAIError


logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)


class AIAgentBase(ABC):
    """Base class for AI agents."""

    def __init__(self):
        self.client = OpenAI(api_key=settings.openai_api_key)
        self.model = settings.openai_model
        self.max_retries = settings.openai_max_retries

    @abstractmethod
    def get_system_prompt(self) -> str:
        """Get system prompt for the agent."""
        pass

    @abstractmethod
    def get_user_prompt(self, **kwargs) -> str:
        """Get user prompt with input data."""
        pass

    @abstractmethod
    def get_result_schema(self) -> Type[BaseModel]:
        """Get Pydantic schema for result validation."""
        pass

    @abstractmethod
    def get_fallback_result(self) -> BaseModel:
        """Get fallback result on error."""
        pass

    def call(self, **kwargs) -> BaseModel:
        """
        Make AI call with validation and fallback.

        Returns:
            Validated result or fallback on error
        """
        if not settings.openai_api_key or settings.openai_api_key == "your_openai_api_key_here":
            logger.warning("OpenAI API key not configured, returning fallback")
            return self.get_fallback_result()

        try:
            result = self._make_api_call(**kwargs)
            return result
        except Exception as e:
            logger.error(f"AI call failed: {str(e)}")
            return self.get_fallback_result()

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=10),
        reraise=True,
    )
    def _make_api_call(self, **kwargs) -> BaseModel:
        """Make the actual API call with retry logic."""
        system_prompt = self.get_system_prompt()
        user_prompt = self.get_user_prompt(**kwargs)

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                response_format={"type": "json_object"},
                max_tokens=500,
                temperature=0.3,
            )

            content = response.choices[0].message.content
            if not content:
                raise OpenAIError("Empty response from API")

            # Parse JSON
            try:
                data = json.loads(content)
            except json.JSONDecodeError as e:
                logger.error(f"Invalid JSON from API: {content[:200]}")
                raise OpenAIError(f"Invalid JSON response: {str(e)}")

            # Validate with Pydantic
            schema = self.get_result_schema()
            try:
                result = schema(**data)
                return result
            except ValidationError as e:
                logger.error(f"Validation failed: {e.errors()}, raw: {data}")
                raise OpenAIError(f"Validation failed: {str(e)}")

        except OpenAIError:
            raise
        except Exception as e:
            logger.error(f"API call error: {str(e)}")
            raise OpenAIError(f"API error: {str(e)}", retryable=True)


def ai_call(
    agent: AIAgentBase,
    cache: Optional[dict] = None,
    cache_key: Optional[str] = None,
    **kwargs,
) -> BaseModel:
    """
    Convenience function for AI calls with optional caching.

    Args:
        agent: AI agent instance
        cache: Optional cache dict
        cache_key: Optional cache key
        **kwargs: Arguments for agent

    Returns:
        AI result (from cache or fresh call)
    """
    # Check cache
    if cache is not None and cache_key:
        if cache_key in cache:
            return cache[cache_key]

    # Make call
    result = agent.call(**kwargs)

    # Store in cache
    if cache is not None and cache_key:
        cache[cache_key] = result

    return result
