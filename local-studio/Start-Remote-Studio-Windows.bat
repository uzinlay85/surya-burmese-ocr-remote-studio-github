@echo off
setlocal
cd /d "%~dp0"
echo ============================================================
echo   Surya Burmese OCR - Lightweight Remote GPU Studio
echo   Zero local AI RAM/CPU load - connects to Colab/Kaggle T4
echo ============================================================
if exist ".venv\Scripts\python.exe" goto RUN_APP

echo [1/2] Creating lightweight Python virtual environment...
python -m venv .venv
if errorlevel 1 goto NO_PYTHON

echo [2/2] Installing lightweight GUI packages: pypdfium2, pillow, python-docx, bs4...
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto PIP_FAIL

:RUN_APP
echo Starting Local Remote Studio on http://127.0.0.1:8766 ...
".venv\Scripts\python.exe" -m app.server --port 8766
pause
exit /b 0

:NO_PYTHON
echo Python 3.10+ not found! Install Python from python.org and check Add to PATH.
pause
exit /b 1

:PIP_FAIL
echo Package installation failed. Check your internet connection and try again.
pause
exit /b 1