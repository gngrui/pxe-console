@echo off
setlocal
set "TARGET=geng@192.168.253.10"
if not "%~2"=="" set "TARGET=%~2"
if "%~1"=="" (
  echo Usage: Upload-PXE-Tools.cmd "path-to-packages" [user@host] [amd64 or arm64]
  exit /b 2
)
set "ARCH=amd64"
if not "%~3"=="" set "ARCH=%~3"
if not "%ARCH%"=="amd64" if not "%ARCH%"=="arm64" exit /b 2
set "SOURCE=%~f1"
if exist "%SOURCE%\packages\%ARCH%" set "SOURCE=%SOURCE%\packages"
if not exist "%SOURCE%\%ARCH%\*.deb" (
  echo Missing %ARCH% DEBs in packages directory.
  exit /b 2
)
set "FOLDER=pxe-tools-%RANDOM%-%RANDOM%"
set "FILE=%TEMP%\%FOLDER%.tar"
tar.exe -cf "%FILE%" -C "%SOURCE%" "%ARCH%" || exit /b 1
for /f "tokens=*" %%i in ('powershell.exe -NoProfile -Command "(Get-FileHash -LiteralPath $env:FILE -Algorithm SHA256).Hash.ToLowerInvariant()"') do set "DIGEST=%%i"
if not defined DIGEST goto fail
ssh.exe "%TARGET%" "umask 077 && mkdir %FOLDER%" || goto fail
scp.exe "%FILE%" "%~dp0import-tools.sh" "%TARGET%:%FOLDER%/" || goto fail
ssh.exe -t "%TARGET%" "cd %FOLDER% && echo '%DIGEST%  %FOLDER%.tar' | sha256sum -c - && tar -xf %FOLDER%.tar && sudo bash import-tools.sh %ARCH%" || goto fail
ssh.exe "%TARGET%" "rm -rf -- %FOLDER%"
del "%FILE%"
echo Complete. Refresh Software Packages in PXE Fleet.
exit /b 0
:fail
if exist "%FILE%" del "%FILE%"
echo Upload failed. Check the output and remote staging directory %FOLDER%.
exit /b 1
