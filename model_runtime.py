"""Shared Gemma context limit for the installed profile."""

from model_profiles import active_profile

CONTEXT_TOKENS = active_profile().context
