"""Ingestion package.

Keep this package import lightweight so text-only workflows do not pull in
multimodal dependencies such as faiss or large model wrappers at import time.
"""

__all__ = []
