@echo off
chcp 936 >nul
title USBMonitor 启动项管理
cd /d "%~dp0"

set "SRC=%~dp0USBMonitor.exe"
set "WORKDIR=%~dp0"

echo ============================================
echo   USBMonitor 启动项管理
echo ============================================
echo.

if not exist "%SRC%" (
    echo [错误] 未找到 USBMonitor.exe
    echo 请把本脚本和 USBMonitor.exe 放在同一个文件夹里再运行。
    echo.
    pause
    exit /b 1
)

echo   1 = 部署到启动项（开机自动运行）
echo   2 = 从启动项移除
echo.
set /p OPT=请输入选项 (1 或 2):

if "%OPT%"=="1" goto DEPLOY
if "%OPT%"=="2" goto REMOVE
echo 无效输入，已退出。
pause
exit /b 1

:DEPLOY
echo.
echo 正在部署...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$startup=[Environment]::GetFolderPath('Startup');$sh=New-Object -ComObject WScript.Shell;$lnk=$sh.CreateShortcut((Join-Path $startup 'USBMonitor.lnk'));$lnk.TargetPath=$env:SRC;$lnk.WorkingDirectory=$env:WORKDIR;$lnk.Description='USB Monitor';$lnk.Save();Write-Host ('[完成] 已创建启动项快捷方式: '+(Join-Path $startup 'USBMonitor.lnk'));Write-Host ('        指向程序: '+$env:SRC)"
echo.
echo 下次开机将自动运行 USBMonitor。
pause
exit /b 0

:REMOVE
echo.
echo 正在移除...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$lnk=Join-Path ([Environment]::GetFolderPath('Startup')) 'USBMonitor.lnk';if(Test-Path $lnk){Remove-Item $lnk -Force;Write-Host '[完成] 已从启动项移除 USBMonitor'}else{Write-Host '[提示] 启动项中没有找到 USBMonitor'}"
echo.
pause
exit /b 0
