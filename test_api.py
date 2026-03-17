#!/usr/bin/env python3
"""
Test script for the diagram generation API endpoints.
Run this after starting the server with: uvicorn main:app --reload

Usage:
  1. Start the server in one terminal: uvicorn main:app --reload
  2. Run this test in another terminal: python test_api.py
"""

import requests
import json
import time
import sys

BASE_URL = "http://localhost:8000"

def test_health_endpoint():
    """Test the /health endpoint."""
    print("[TEST] /health endpoint")
    try:
        response = requests.get(f"{BASE_URL}/health")
        print(f"  Status: {response.status_code}")
        data = response.json()
        print(f"  Response keys: {list(data.keys())}")
        if 'diagram_generator' in data:
            print(f"  Diagram Generator Status: {json.dumps(data['diagram_generator'], indent=2)}")
        else:
            print("  WARNING: diagram_generator status not found in health response")
        return response.status_code == 200
    except Exception as e:
        print(f"  ERROR: {e}")
        return False

def test_root_endpoint():
    """Test the root / endpoint."""
    print("\n[TEST] / (root) endpoint")
    try:
        response = requests.get(f"{BASE_URL}/")
        print(f"  Status: {response.status_code}")
        data = response.json()
        print(f"  Name: {data.get('name')}")
        print(f"  Version: {data.get('version')}")
        endpoints = data.get('endpoints', {})
        print(f"  Available endpoints: {list(endpoints.keys())}")
        if 'generate_diagram' in endpoints:
            print(f"  [OK] /generate-diagram endpoint listed")
        else:
            print(f"  WARNING: /generate-diagram endpoint not listed")
        return response.status_code == 200
    except Exception as e:
        print(f"  ERROR: {e}")
        return False

def test_generate_diagram_endpoint():
    """Test the /generate-diagram endpoint."""
    print("\n[TEST] /generate-diagram endpoint")
    try:
        payload = {
            "concept": "Photosynthesis process"
        }
        print(f"  Request payload: {json.dumps(payload)}")
        response = requests.post(f"{BASE_URL}/generate-diagram", json=payload)
        print(f"  Status: {response.status_code}")
        
        if response.status_code in [200, 206, 500]:
            data = response.json()
            print(f"  Response keys: {list(data.keys())}")
            print(f"  Status field: {data.get('status')}")
            print(f"  Concept: {data.get('concept')}")
            
            if 'image_url' in data:
                print(f"  Image URL: {data.get('image_url')}")
            elif 'mermaid_code' in data:
                print(f"  Mermaid Code present: {len(data.get('mermaid_code', ''))} chars")
            
            if 'message' in data:
                print(f"  Message: {data.get('message')}")
            
            return response.status_code in [200, 206]
        else:
            print(f"  ERROR: Unexpected status code {response.status_code}")
            print(f"  Response: {response.text[:500]}")
            return False
    except Exception as e:
        print(f"  ERROR: {e}")
        return False

def main():
    """Run all tests."""
    print("="*60)
    print("Multimodal Concept Explainer - API Tests")
    print("="*60)
    print(f"\nTarget: {BASE_URL}")
    print("Make sure the server is running: uvicorn main:app --reload\n")
    
    try:
        # Check if server is running
        print("[INFO] Checking if server is running...")
        response = requests.get(f"{BASE_URL}/health", timeout=2)
        print("[OK] Server is running\n")
    except requests.ConnectionError:
        print("[ERROR] Cannot connect to server at {BASE_URL}")
        print("[INFO] Start the server with: uvicorn main:app --reload")
        sys.exit(1)
    
    results = {}
    results['health'] = test_health_endpoint()
    results['root'] = test_root_endpoint()
    results['diagram'] = test_generate_diagram_endpoint()
    
    print("\n" + "="*60)
    print("Test Results:")
    print("="*60)
    for test_name, passed in results.items():
        status = "[PASS]" if passed else "[FAIL]"
        print(f"{status} {test_name}")
    
    all_passed = all(results.values())
    print("\n" + ("="*60))
    if all_passed:
        print("All tests PASSED!")
    else:
        print("Some tests FAILED. Please check the errors above.")
    print("="*60 + "\n")
    
    return 0 if all_passed else 1

if __name__ == "__main__":
    sys.exit(main())
