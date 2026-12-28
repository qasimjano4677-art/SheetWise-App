@echo off
cd /d "%~dp0"
if not exist .env copy .env.example .env >nul
if exist venv\Scripts\python.exe goto run
echo First run: installing. This takes a few minutes and needs internet.
py -3.12 -m venv venv 2>nul || python -m venv venv
if not exist venv\Scripts\python.exe goto nopython
:run
venv\Scripts\python.exe -m pip install -q --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto failed
venv\Scripts\python.exe -m streamlit run app.py
goto end
:nopython
echo Python was not found. Install Python 3.12 from python.org and tick "Add python.exe to PATH".
goto end
:failed
echo The install failed. Take a screenshot of the red lines above.
:end
pause
