@echo off
rem OpenPipeline launcher
setlocal
set "GITBASH=%ProgramFiles%\Git\bin\bash.exe"
if not exist "%GITBASH%" set "GITBASH=%LOCALAPPDATA%\Programs\Git\bin\bash.exe"
if not exist "%GITBASH%" for /f "delims=" %%g in ('where git.exe 2^>nul') do if exist "%%~dpg..\bin\bash.exe" set "GITBASH=%%~dpg..\bin\bash.exe"
if not exist "%GITBASH%" (
  if /i not "%~1"=="init" if /i not "%~1"=="init\" goto missing
  if /i "%~2"=="--no-install" goto missing
  winget install --id Git.Git --exact --source winget --accept-package-agreements --accept-source-agreements || exit /b 1
  set "GITBASH=%ProgramFiles%\Git\bin\bash.exe"
)
if not exist "%GITBASH%" goto missing
"%GITBASH%" "%~dp0openpipeline" %*
exit /b %ERRORLEVEL%
:missing
echo Git Bash not found. Install Git for Windows and reopen the terminal. 1>&2
exit /b 1
