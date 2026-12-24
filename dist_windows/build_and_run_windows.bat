@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

echo [1/3] Checking Microsoft.Web.WebView2 1.0.2903.40 SDK DLLs...
if not exist "Microsoft.Web.WebView2.Core.dll" (
  powershell -NoProfile -ExecutionPolicy Bypass -Command ^
    "$ErrorActionPreference='Stop'; " ^
    "$url='https://api.nuget.org/v3-flatcontainer/microsoft.web.webview2/1.0.2903.40/microsoft.web.webview2.1.0.2903.40.nupkg'; " ^
    "$zip='webview2_pkg.zip'; " ^
    "Invoke-WebRequest -Uri $url -OutFile $zip; " ^
    "$sha=(Get-FileHash $zip -Algorithm SHA256).Hash.ToLower(); " ^
    "if($sha -ne 'ef128016dd1e51c59178c827ed5b8aa3322c57afa8675d930f8109505542ad74'){ throw 'SHA256 mismatch' }; " ^
    "Expand-Archive -Path $zip -DestinationPath '_wv2_tmp' -Force; " ^
    "Copy-Item '_wv2_tmp\lib\net462\Microsoft.Web.WebView2.Core.dll' . -Force; " ^
    "Copy-Item '_wv2_tmp\lib\net462\Microsoft.Web.WebView2.WinForms.dll' . -Force; " ^
    "Copy-Item '_wv2_tmp\runtimes\win-x64\native\WebView2Loader.dll' . -Force; " ^
    "Remove-Item $zip -Force; Remove-Item '_wv2_tmp' -Recurse -Force;"
)

set "CSC=%WINDIR%\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
if not exist "%CSC%" (
  echo [ERROR] Built-in .NET Framework 4.x csc.exe not found at %CSC%
  pause
  exit /b 1
)

echo [2/3] Compiling transparent desktop pet client (PawCompanionWin.cs)...
"%CSC%" /nologo /target:winexe /platform:x64 /optimize+ ^
  /r:System.dll /r:System.Core.dll /r:System.Drawing.dll /r:System.Windows.Forms.dll /r:System.Web.Extensions.dll ^
  /r:Microsoft.Web.WebView2.Core.dll /r:Microsoft.Web.WebView2.WinForms.dll ^
  /out:"喵爪桌伴.exe" PawCompanionWin.cs
if errorlevel 1 (
  echo [ERROR] Compilation failed.
  pause
  exit /b 1
)

echo [3/3] Launching 喵爪桌伴.exe (Bottom-Right Transparent Desktop Mode)...
start "" "喵爪桌伴.exe"
echo Done! Look at the bottom-right corner of your Windows screen.
