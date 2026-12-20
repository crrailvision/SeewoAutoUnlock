@echo off
chcp 936 >nul
cd /d "%~dp0"
echo 正在打包 AutoUnlock.exe ...
echo 注意：如果 AutoUnlock 正在运行，请先退出再打包。
echo.
"C:\Users\Admin\AppData\Local\Programs\Python\Python314\python.exe" -m PyInstaller -F -w --name "AutoUnlock" --add-binary "C:\Users\Admin\AppData\Local\Programs\Python\Python314\Lib\site-packages\pyzbar\libzbar-64.dll;pyzbar" --add-binary "C:\Users\Admin\AppData\Local\Programs\Python\Python314\Lib\site-packages\pyzbar\libiconv.dll;pyzbar" --hidden-import pyzbar._zbar --collect-all cv2 --collect-all PIL --collect-submodules Crypto --clean --noconfirm main.py
echo.
echo 打包完成，exe 位于 dist\AutoUnlock.exe
echo 请把它复制到 U 盘根目录（和校验文件 AUTO_UNLOCK_VERIFY.token 放一起）。
pause
