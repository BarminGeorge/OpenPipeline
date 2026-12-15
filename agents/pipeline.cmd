@echo off
setlocal
set "SCRIPT=%~dp0pipeline"
set "BASH=C:\Program Files\Git\bin\bash.exe"
if not exist "%BASH%" set "BASH=bash"
"%BASH%" "%SCRIPT%" %*
exit /b %ERRORLEVEL%
