"""M3 AI/ML/DL NLP Engine.

MVP baseline is fast, dependency-light and explainable (lexicons + scikit-learn), built for
English, Hindi (Devanagari), Hinglish (romanised Hindi) and emoji-only comments. Heavier
models plug in behind the same functions (see sentiment.TransformerSentiment) and the LLM
handles low-confidence cases (M4).
"""
