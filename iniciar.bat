@echo off
title Consultorio Psico - Streamlit
cd /d "%~dp0"
echo ========================================================
echo   Iniciando Servidor do Consultorio Psico (Streamlit)...
echo ========================================================
echo.
echo No computador, acesse:
echo http://localhost:8502
echo ========================================================
echo.
py -3.14 -m streamlit run app.py --server.port 8502
pause
