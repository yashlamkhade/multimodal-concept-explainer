#!/usr/bin/env python3
"""Quick test of concept map functions"""
from diagram_session_service import generate_concept_map, _extract_keywords_simple

# Test keyword extraction
keywords = _extract_keywords_simple('Python is a powerful programming language used for machine learning and data science')
print(f'Extracted keywords: {keywords}')

# Test concept map
concept_map = generate_concept_map('Python', 'Python is great for ML and data analysis')
print(f'\nConcept map generated successfully: {"graph TD" in concept_map}')
print(f'\nConcept map preview:')
print(concept_map)
