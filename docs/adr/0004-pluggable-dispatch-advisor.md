# ADR 0004: Pluggable Dispatch Advisor Behind a Protocol

- **Status:** Accepted
- **Date:** 2026-12-25

## Context

An AI-powered dispatch assistant (RAG over SOP/policy docs + tool calling) is planned for the next iteration. Calling an external LLM during local tests or before documents/evals exist adds cost, flakiness, and fake precision.

## Decision

Define a `DispatchAdvisor` Protocol (`app/domain/dispatch_advisor.py`) injected via FastAPI `Depends`. Ship `RuleBasedDispatchAdvisor` (`engine="rule-based-v1"`) as a deterministic, testable baseline that classifies SLA risk and recommends next dispatcher actions without any external model call.

## Trade-offs

- **Gain:** Clean swap point for an LLM + pgvector RAG adapter later, deterministic CI tests, and honest reporting of which engine produced each recommendation.
- **Cost:** Current recommendations use transparent heuristic rules rather than semantic policy retrieval.
