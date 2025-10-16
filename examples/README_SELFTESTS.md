# Self-Tests for OCR → TTS → OutputService Flow

This directory contains comprehensive self-tests to verify the end-to-end pipeline from OCR text detection through TTS synthesis to audio playback.

## Test Files

### 1. `selftest_smoke.py` - Smoke Test (No Hardware Required)
- **Purpose**: Verify event flow and request ID integrity without ALSA dependencies
- **What it tests**: 
  - ReadingSession auto and single modes
  - Event emission and handling
  - Request ID tracking through the pipeline
  - Mock OutputService simulation
- **Run**: `python examples/selftest_smoke.py`

### 2. `selftest_alsa.py` - ALSA Integration Test (Hardware Required)
- **Purpose**: Test real audio playback on Raspberry Pi hardware
- **What it tests**:
  - Real OutputService with ALSA
  - Audio playback through analog jack
  - Hardware-specific event timing
  - Single mode behavior with real audio
- **Run**: `python examples/selftest_alsa.py`

### 3. `selftest_ocr_roundtrip.py` - OCR Round-Trip Test
- **Purpose**: Complete pipeline from OCR to audio playback
- **What it tests**:
  - OCR JSON schema validation
  - ReadingSession with real OCR results
  - End-to-end request ID flow
  - Mock audio playback for testing
- **Run**: `python examples/selftest_ocr_roundtrip.py`

## Running Tests

### Linux/macOS
```bash
# Run individual tests
make test-smoke
make test-alsa  
make test-ocr

# Run all tests
make test-all
```

### Windows
```cmd
# Run individual tests
selftest.bat smoke
selftest.bat alsa
selftest.bat ocr

# Run all tests
selftest.bat all
```

### Direct Python
```bash
# Run individual tests
python examples/selftest_smoke.py
python examples/selftest_alsa.py
python examples/selftest_ocr_roundtrip.py
```

## Expected Log Output

### Single Line Trace Sample
```
2025-01-XX XX:XX:XX - ReadingSession - INFO - [ReadingSession] Playing line 1/3: Hello world...
2025-01-XX XX:XX:XX - Bus - INFO - [Bus] Emitting event: READING_LINE_START with data: {'line_index': 0, 'line_text': 'Hello world', 'request_id': 'abc-123-def', 'total_lines': 3}
2025-01-XX XX:XX:XX - Voice - INFO - [Voice] Delivering audio bytes (size: 88200, request_id: abc-123-def)
2025-01-XX XX:XX:XX - OutputService - INFO - [OutputService] Starting audio playback (request_id: abc-123-def, size: 88200 bytes)
2025-01-XX XX:XX:XX - Bus - INFO - [Bus] Emitting event: AUDIO_DONE with data: {'request_id': 'abc-123-def'}
2025-01-XX XX:XX:XX - Bus - INFO - [Bus] Received AUDIO_DONE: {'request_id': 'abc-123-def'}
2025-01-XX XX:XX:XX - Bus - INFO - [Bus] Emitting event: READING_LINE_END with data: {'line_index': 0, 'request_id': 'abc-123-def', 'total_lines': 3}
```

## Test Assertions & Acceptance Criteria

### Request ID Integrity
- ✅ The `request_id` generated at `ReadingSession.play_current()` must be identical in:
  - Voice delivery meta
  - OutputService `play_wav_bytes(..., request_id=...)`
  - Emitted `AUDIO_DONE` event payload

### Auto Mode Behavior
- ✅ Receives exactly N `AUDIO_DONE` events for N lines
- ✅ Emits `READING_DONE` at the end automatically
- ✅ Advances through all lines without user intervention

### Single Mode Behavior
- ✅ Pauses after each line (`state == "paused"`)
- ✅ Only advances on `next()`/`resume()` calls
- ✅ Maintains correct line index progression

### Event Sequence
- ✅ Proper event order: `READING_START` → `LINE_START` → `AUDIO_DONE` → `LINE_END` → (pause/advance) → ... → `READING_DONE`
- ✅ All events contain expected data fields
- ✅ Request IDs match between corresponding events

## Troubleshooting

### Audio Issues
- **Silent audio**: Check `aplay -l` for available devices
- **Volume issues**: Check `amixer sget Master` and adjust with `amixer sset Master 75%`
- **Device detection**: Check `aplay -L` for device names
- **Permission issues**: Ensure user is in `audio` group on Linux

### Model Issues
- **Missing models**: Ensure `.onnx` and `.onnx.json` files are in `models/` directory
- **Import errors**: Check Python path includes `app/` directory
- **Model loading**: Verify model files are not corrupted

### OCR Issues
- **Missing dependencies**: Install with `pip install easyocr opencv-python-headless`
- **Image not found**: Check `app/services/vision/pic.jpg` exists
- **OCR failures**: Verify image format is supported (JPG, PNG)

### General Issues
- **Import errors**: Ensure you're running from the project root directory
- **Permission errors**: Check file permissions and user groups
- **Timeout errors**: Increase timeout values in test scripts if needed

## Test Results

Each test provides a structured summary:
- ✅ PASS / ❌ FAIL for each assertion
- Detailed error messages for failures
- Exit code 0 for success, non-zero for failure
- Troubleshooting tips for common issues

## Integration with CI/CD

These tests are designed to be run in automated environments:

```bash
# In CI pipeline
make test-smoke  # Always run (no hardware)
make test-alsa   # Run only on Pi hardware
make test-ocr    # Run if OCR dependencies available
```

The smoke test should always pass in any environment, while the ALSA test requires actual Raspberry Pi hardware with audio output configured.
