@echo off
REM Batch script for running self-tests on Windows

echo 🧪 Running Self-Tests for OCR → TTS → OutputService Flow
echo =========================================================

if "%1"=="smoke" goto smoke
if "%1"=="alsa" goto alsa
if "%1"=="ocr" goto ocr
if "%1"=="all" goto all
if "%1"=="" goto all

echo Usage: %0 [smoke^|alsa^|ocr^|all]
exit /b 1

:smoke
echo.
echo Running Smoke Tests (No Hardware Required)...
python examples\selftest_smoke.py
goto end

:alsa
echo.
echo Running ALSA Integration Tests (Hardware Required)...
python examples\selftest_alsa.py
goto end

:ocr
echo.
echo Running OCR Round-Trip Tests...
python examples\selftest_ocr_roundtrip.py
goto end

:all
echo.
echo Running All Tests...
python examples\selftest_smoke.py
if errorlevel 1 goto fail

python examples\selftest_alsa.py
if errorlevel 1 goto fail

python examples\selftest_ocr_roundtrip.py
if errorlevel 1 goto fail

echo.
echo 🎉 All tests passed!
goto end

:fail
echo.
echo 💥 Some tests failed!
exit /b 1

:end
