#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Quick manual test of API"""
import requests
import time

print("Testing API...")
print()

# Wait a moment
time.sleep(2)

# Test 1: Session creation
print("[TEST 1] Creating session...")
try:
    response = requests.post("http://localhost:8000/session/start", timeout=60)
    if response.status_code == 200:
        session = response.json()
        session_id = session.get("session_id")
        print(f"[OK] Session ID: {session_id}")
    else:
        print(f"[FAIL] Status {response.status_code}")
except Exception as e:
    print(f"[ERROR] {e}")

print()

# Test 2: Health check
print("[TEST 2] Health check...")
try:
    response = requests.get("http://localhost:8000/health", timeout=10)
    if response.status_code == 200:
        health = response.json()
        print(f"[OK] Status: {health.get('status')}")
    else:
        print(f"[FAIL] Status {response.status_code}")
except Exception as e:
    print(f"[ERROR] {e}")
