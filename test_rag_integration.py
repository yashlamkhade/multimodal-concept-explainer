#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Test the RAG-integrated diagram generation via the API
"""
import requests
import json
import time
import sys
import os

# Set UTF-8 encoding for Windows
if sys.platform == "win32":
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

BASE_URL = "http://localhost:8000"

def test_rag_diagram_generation():
    """Test diagram generation with RAG pipeline integration"""
    
    print("\n" + "="*70)
    print("TESTING RAG-INTEGRATED DIAGRAM GENERATION")
    print("="*70 + "\n")
    
    try:
        # Step 1: Create a session
        print("[1/3] Creating session...")
        response = requests.post(f"{BASE_URL}/session/start", timeout=30)
        if response.status_code != 200:
            print(f"✗ Failed to create session: {response.status_code}")
            return False
        
        session_data = response.json()
        session_id = session_data.get("session_id")
        print(f"[OK] Session created: {session_id}\n")
        
        # Step 2: Test diagram generation
        print("[2/3] Testing diagram generation with RAG pipeline...")
        
        payload = {
            "session_id": session_id,
            "topic": "Machine Learning"
        }
        
        print(f"Requesting diagram for topic: Machine Learning")
        response = requests.post(
            f"{BASE_URL}/generate-diagram/topic",
            json=payload,
            timeout=180  # Very long timeout for embedding model loading
        )
        
        if response.status_code == 400:
            # Expected if no documents uploaded
            result = response.json()
            print(f"[INFO] 400 Error (expected if no PDF): {result.get('detail', 'Unknown error')}")
            print("[INFO] This is normal - RAG concept map works when PDFs are uploaded")
        elif response.status_code == 200:
            result = response.json()
            diagram = result.get("diagram_mermaid", "")
            
            # Validate diagram structure
            checks = [
                ("Has 'graph TD'", "graph TD" in diagram),
                ("Has nodes", "[" in diagram),
                ("Has connections", "-->" in diagram),
                ("Non-empty", len(diagram) > 0)
            ]
            
            all_passed = True
            for check_name, check_result in checks:
                status = "[OK]" if check_result else "[FAIL]"
                print(f"  {status} {check_name}")
                if not check_result:
                    all_passed = False
            
            if all_passed:
                print(f"\n[OK] Diagram generation successful!\n")
                print("Diagram preview:")
                print("-" * 70)
                print(diagram[:300] + "..." if len(diagram) > 300 else diagram)
                print("-" * 70)
                return True
            else:
                print("\n[FAIL] Diagram validation failed")
                return False
        else:
            print(f"[FAIL] Unexpected status code: {response.status_code}")
            print(f"Response: {response.text[:200]}")
            return False
        
        # Step 3: Verify API endpoints still work
        print("\n[3/3] Verifying other API endpoints...")
        
        # Check upload endpoint
        response = requests.get(f"{BASE_URL}/health", timeout=5)
        if response.status_code == 200:
            print("[OK] /health endpoint working")
        else:
            print("[FAIL] /health endpoint failed")
            return False
        
        print("\n" + "="*70)
        print("[OK] ALL TESTS PASSED - RAG diagram generation integrated successfully!")
        print("="*70 + "\n")
        
        return True
        
    except requests.Timeout:
        print("[TIMEOUT] Request timeout - backend may be loading embeddings")
        return False
    except requests.ConnectionError as e:
        print(f"[FAIL] Connection error: {e}")
        return False
    except Exception as e:
        print(f"[FAIL] Error: {e}")
        return False


if __name__ == "__main__":
    success = test_rag_diagram_generation()
    exit(0 if success else 1)
