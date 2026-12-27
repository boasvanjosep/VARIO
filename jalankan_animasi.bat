@echo off
title VARIO Algorithm Server
echo ==============================================
echo   VARIO Algorithm Animation - Localhost Server
echo ==============================================
echo.
echo Membuka browser ke http://localhost:8000/vario_algorithm_animation.html ...
start http://localhost:8000/vario_algorithm_animation.html
echo.
echo Server berjalan di port 8000.
echo JANGAN TUTUP jendela ini selama ingin membuka halaman!
echo Tekan Ctrl+C atau tutup jendela ini untuk mematikan server.
echo.
cd /d "%~dp0"
python -m http.server 8000 --directory docs
