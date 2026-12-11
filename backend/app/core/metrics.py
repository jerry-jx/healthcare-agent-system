"""Prometheus 指标：请求耗时、LLM 调用、图节点、RAG、通知、队列。"""
from __future__ import annotations

from prometheus_client import Counter, Gauge, Histogram

HTTP_REQUESTS = Counter(
    "http_requests_total", "HTTP 请求总数", ["method", "path", "status"]
)
HTTP_LATENCY = Histogram(
    "http_request_duration_seconds", "HTTP 请求耗时", ["method", "path"],
    buckets=(0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30),
)

LLM_CALLS = Counter(
    "llm_calls_total", "LLM 调用总数", ["agent", "outcome"]  # outcome: ok|timeout|error|invalid_json
)
LLM_LATENCY = Histogram(
    "llm_call_duration_seconds", "LLM 调用耗时", ["agent"],
    buckets=(0.5, 1, 2, 5, 10, 20, 60),
)

GRAPH_NODE_LATENCY = Histogram(
    "graph_node_duration_seconds", "图节点耗时", ["node"],
    buckets=(0.05, 0.1, 0.25, 0.5, 1, 2, 5, 10, 30),
)

RAG_RETRIEVAL = Counter(
    "rag_retrievals_total", "RAG 检索次数", ["org", "outcome"]  # outcome: hit|no_evidence
)

NOTIFICATIONS = Counter(
    "notification_sends_total", "通知发送结果", ["channel", "outcome"]  # sent|failed|unconfigured
)

OUTBOX_BACKLOG = Gauge(
    "outbox_backlog", "outbox 待处理任务数"
)

ALERT_EVENTS = Counter(
    "alert_events_total", "高风险事件数", ["org", "status"]
)
