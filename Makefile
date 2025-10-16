# Makefile for running self-tests

.PHONY: test-smoke test-alsa test-ocr test-all clean

test-smoke:
	@echo "🧪 Running Smoke Tests (No Hardware Required)..."
	python examples/selftest_smoke.py

test-alsa:
	@echo "🔊 Running ALSA Integration Tests (Hardware Required)..."
	python examples/selftest_alsa.py

test-ocr:
	@echo "📄 Running OCR Round-Trip Tests..."
	python examples/selftest_ocr_roundtrip.py

test-all: test-smoke test-alsa test-ocr
	@echo "🎉 All tests completed!"

clean:
	@echo "🧹 Cleaning up test artifacts..."
	find . -name "*.pyc" -delete
	find . -name "__pycache__" -type d -exec rm -rf {} + 2>/dev/null || true
	find . -name "*.log" -delete
