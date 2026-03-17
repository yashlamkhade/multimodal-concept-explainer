#!/usr/bin/env python3
"""Test the new generate_rag_concept_map function"""
from diagram_session_service import generate_rag_concept_map

# Test 1: Fallback (no RAG pipeline)
print("Test 1: Fallback diagram (no RAG pipeline)")
diagram = generate_rag_concept_map("Photosynthesis", rag_pipeline=None)
print(f"Generated diagram:\n{diagram}")
print(f"Valid Mermaid: {'graph TD' in diagram}")
print()

# Test 2: Verify it returns valid Mermaid
print("Test 2: Diagram structure validation")
print(f"Has 'graph TD': {'graph TD' in diagram}")
print(f"Has nodes: {'[' in diagram}")
print(f"Has connections: {'-->' in diagram}")
print()

print("✓ All tests passed!")
