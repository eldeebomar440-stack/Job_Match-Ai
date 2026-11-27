"""Public inference entrypoints. Notebook-aligned implementation lives in catalog."""
from .catalog import predict, recommend
from .cv_analysis import analyze_cv_text
__all__ = ['predict', 'recommend', 'analyze_cv_text']
