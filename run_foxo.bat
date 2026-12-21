@echo off
setlocal
cd /d "%~dp0"
for %%V in (.venv312 .venv) do (
    if exist "%%V\Scripts\pythonw.exe" (
        start "" "%%V\Scripts\pythonw.exe" -m foxo
        exit /b
    )
    if exist "%%V\Scripts\python.exe" (
        set "foxo_python=%%V\Scripts\python.exe"
        goto :console
    )
)
set "foxo_python=python"
:console
"%foxo_python%" -m foxo
exit /b %errorlevel%
