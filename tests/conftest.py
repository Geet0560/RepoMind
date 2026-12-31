import os

# Tests never call a hosted model or download one.
os.environ["EMBEDDING_MODEL"] = ""
os.environ["LLM_API_KEY"] = ""
