@echo off
chcp 936 >nul
cd /d "%~dp0"
echo 正在打包 USBMonitor.exe ...
echo 注意：打包会覆盖当前 USBMonitor.exe，请先退出正在运行的监控程序。
echo.
"C:\Users\Admin\AppData\Local\Programs\Python\Python314\python.exe" -m PyInstaller -F -w --name "USBMonitor" --clean --noconfirm --hidden-import pystray._win32 --collect-all pystray USBMonitor.py
echo.
echo 打包完成，exe 位于 dist\USBMonitor.exe
echo 请手动把 dist\USBMonitor.exe 复制到本文件夹，覆盖旧文件。
pause
