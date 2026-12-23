@echo off
rem Builds tools\refresh-data.exe from refresh-data.cs with the C# compiler that ships with Windows (.NET Framework 4).
rem Nothing to install. Double-click it once, and again after changing refresh-data.cs.
setlocal
set "CSC=%WINDIR%\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
if not exist "%CSC%" set "CSC=%WINDIR%\Microsoft.NET\Framework\v4.0.30319\csc.exe"
if not exist "%CSC%" (
    echo The .NET Framework 4 C# compiler was not found on this machine.
    pause
    exit /b 1
)
"%CSC%" /nologo /target:exe /optimize+ /out:"%~dp0refresh-data.exe" "%~dp0refresh-data.cs"
if errorlevel 1 (
    echo Build failed.
    pause
    exit /b 1
)
echo Built %~dp0refresh-data.exe
pause
