import sys
sys.stdout.reconfigure(encoding='utf-8')
import database

database.init_db()

test_cases = [
    ("not interested", "Opted Out"),
    ("no thanks", "Opted Out"),
    ("yes please send it", "Interested"),
    ("ok", "Question")
]

print("\n--- RUNNING REPLY CLASSIFIER TEST SUITE ---")
all_passed = True
for text, expected in test_cases:
    res = database.classify_and_handle_reply("919999999999", text)
    passed = (res == expected)
    if not passed: all_passed = False
    print(f"Input: '{text}' ==> Result: {res} | Status: {'PASS' if passed else f'FAIL (expected {expected})'}")

print(f"\nALL TESTS PASSED: {all_passed}\n")
