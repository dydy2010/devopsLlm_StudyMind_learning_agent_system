"""
Unit tests for core.config — SM-003
Owner: Robin Girardin
"""

import os
from pathlib import Path

import pytest
from pydantic import ValidationError

from studymind.core.config import Settings, settings


class TestSettingsDefaults:
    """Verify default values are applied when no env vars are set."""

    def test_llm_defaults(self, monkeypatch):
        """All API keys default to None and model names have expected values."""
        for key in ("anthropic_api_key", "openai_api_key", "ollama_api_key", "gemini_api_key"):
            monkeypatch.delenv(key, raising=False)
        s = Settings()
        assert s.anthropic_api_key is None
        assert s.openai_api_key is None
        assert s.ollama_api_key is None
        assert s.gemini_api_key is None
        assert s.llm_model == "claude-sonnet-4-20250514"
        assert s.embedding_model == "text-embedding-3-small"

    def test_rag_defaults(self, monkeypatch):
        """RAG hyper-parameters and paths default correctly."""
        for key in (
            "chunk_size",
            "chunk_overlap",
            "retriever_top_k",
            "vector_store_backend",
            "vector_store_path",
        ):
            monkeypatch.delenv(key, raising=False)
        s = Settings()
        assert s.chunk_size == 512
        assert s.chunk_overlap == 50
        assert s.retriever_top_k == 5
        assert s.vector_store_backend == "chroma"
        assert s.vector_store_path == "data/vectordb"

    def test_app_defaults(self, monkeypatch):
        """App-level settings default to development values."""
        for key in ("app_env", "log_level"):
            monkeypatch.delenv(key, raising=False)
        s = Settings()
        assert s.app_env == "dev"
        assert s.log_level == "INFO"


class TestSettingsFromEnvironment:
    """Verify that environment variables override defaults."""

    def test_api_keys_from_env(self, monkeypatch):
        """Optional API keys are picked up from the environment."""
        monkeypatch.setenv("anthropic_api_key", "sk-ant-test")
        monkeypatch.setenv("openai_api_key", "sk-openai-test")
        monkeypatch.setenv("ollama_api_key", "sk-ollama-test")
        monkeypatch.setenv("gemini_api_key", "sk-gemini-test")
        s = Settings()
        assert s.anthropic_api_key == "sk-ant-test"
        assert s.openai_api_key == "sk-openai-test"
        assert s.ollama_api_key == "sk-ollama-test"
        assert s.gemini_api_key == "sk-gemini-test"

    def test_model_names_from_env(self, monkeypatch):
        """Model identifiers can be overridden via env vars."""
        monkeypatch.setenv("llm_model", "gpt-4o")
        monkeypatch.setenv("embedding_model", "text-embedding-3-large")
        s = Settings()
        assert s.llm_model == "gpt-4o"
        assert s.embedding_model == "text-embedding-3-large"

    def test_rag_params_from_env(self, monkeypatch):
        """Integer RAG parameters are parsed from strings in the environment."""
        monkeypatch.setenv("chunk_size", "1024")
        monkeypatch.setenv("chunk_overlap", "100")
        monkeypatch.setenv("retriever_top_k", "10")
        monkeypatch.setenv("vector_store_backend", "faiss")
        monkeypatch.setenv("vector_store_path", "/tmp/vectordb")
        s = Settings()
        assert s.chunk_size == 1024
        assert s.chunk_overlap == 100
        assert s.retriever_top_k == 10
        assert s.vector_store_backend == "faiss"
        assert s.vector_store_path == "/tmp/vectordb"

    def test_app_params_from_env(self, monkeypatch):
        """App environment and log level can be overridden."""
        monkeypatch.setenv("app_env", "prod")
        monkeypatch.setenv("log_level", "DEBUG")
        s = Settings()
        assert s.app_env == "prod"
        assert s.log_level == "DEBUG"


class TestSettingsValidation:
    """Ensure pydantic validates types correctly."""

    def test_invalid_chunk_size_type(self, monkeypatch):
        """A non-integer chunk_size should raise ValidationError."""
        monkeypatch.setenv("chunk_size", "not-an-int")
        with pytest.raises(ValidationError):
            Settings()

    def test_invalid_chunk_overlap_type(self, monkeypatch):
        """A non-integer chunk_overlap should raise ValidationError."""
        monkeypatch.setenv("chunk_overlap", "fifty")
        with pytest.raises(ValidationError):
            Settings()

    def test_invalid_retriever_top_k_type(self, monkeypatch):
        """A non-integer retriever_top_k should raise ValidationError."""
        monkeypatch.setenv("retriever_top_k", "five")
        with pytest.raises(ValidationError):
            Settings()

    def test_api_keys_accept_none(self, monkeypatch):
        """API key fields are optional and accept explicit unset state."""
        for key in ("anthropic_api_key", "openai_api_key", "ollama_api_key", "gemini_api_key"):
            monkeypatch.delenv(key, raising=False)
        s = Settings()
        assert s.anthropic_api_key is None
        assert s.openai_api_key is None


class TestSettingsExtraBehavior:
    """The model is configured with extra='ignore'."""

    def test_unknown_env_vars_ignored(self, monkeypatch):
        """Arbitrary unrelated env vars must not cause validation errors."""
        monkeypatch.setenv("some_random_var", "random_value")
        monkeypatch.setenv("another_unrelated_key", "123")
        # Should instantiate without raising
        s = Settings()
        assert isinstance(s, Settings)


class TestSettingsSingleton:
    """Sanity checks for the module-level singleton."""

    def test_singleton_importable(self):
        """The pre-created ``settings`` object must be a Settings instance."""
        assert settings is not None
        assert isinstance(settings, Settings)

    def test_singleton_has_all_fields(self):
        """The singleton exposes every expected attribute."""
        expected_attrs = [
            "anthropic_api_key",
            "openai_api_key",
            "ollama_api_key",
            "gemini_api_key",
            "llm_model",
            "embedding_model",
            "chunk_size",
            "chunk_overlap",
            "retriever_top_k",
            "vector_store_backend",
            "vector_store_path",
            "app_env",
            "log_level",
        ]
        for attr in expected_attrs:
            assert hasattr(settings, attr), f"missing attribute: {attr}"

    def test_model_config(self):
        """The inner model_config must declare the expected options."""
        assert Settings.model_config.get("env_file") == ".env.dev"
        assert Settings.model_config.get("env_file_encoding") == "utf-8"
        assert Settings.model_config.get("extra") == "ignore"


class TestSettingsEnvFile:
    """Ensure the env file directive behaves correctly."""

    def test_env_file_is_relative_dev(self):
        """The default env_file path is '.env.dev'."""
        assert Settings.model_config.get("env_file") == ".env.dev"

    def test_utf8_encoding_declared(self):
        """The encoding is explicitly set to utf-8."""
        assert Settings.model_config.get("env_file_encoding") == "utf-8"
