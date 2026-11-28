@echo off
setlocal
cd /d "%~dp0"
set "PY="
python -c "import sys" >nul 2>nul && set "PY=python"
if not defined PY py -3 -c "import sys" >nul 2>nul && set "PY=py -3"
if not defined PY goto nopython
%PY% -c "import reportlab" >nul 2>nul || (echo Preparing one small helper package, please wait... & %PY% -m pip install -q -r requirements.txt >nul 2>nul)
echo Comparing the candidates in the inputs folder (candidate_*.json) and ranking which to request quotes for...
set "LIST="
for %%f in (inputs\candidate_*.json) do call set "LIST=%%LIST%% "%%f""
%PY% src\screen.py %LIST% --out "%~dp0outputs\screening"
if errorlevel 1 goto fail
if /i not "%~1"=="nostart" for /f "delims=" %%p in ('dir /b /o-d "%~dp0outputs\screening\screening_*.pdf"') do (start "" "%~dp0outputs\screening\%%p" & goto opened)
:opened
echo.
echo Done. Add more candidates as inputs\candidate_NAME.json and run this again.
if /i not "%~1"=="nostart" pause
exit /b 0
:nopython
echo Python was not found on this PC. Please read START_HERE.txt (Korean).
if /i not "%~1"=="nostart" (start "" notepad "%~dp0START_HERE.txt" & pause)
exit /b 1
:fail
echo Something went wrong. Please read START_HERE.txt (Korean) in this folder.
if /i not "%~1"=="nostart" (start "" notepad "%~dp0START_HERE.txt" & pause)
exit /b 1
