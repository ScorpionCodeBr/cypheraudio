@echo off
rem VOX - double-click launcher for Windows. No administrator rights needed.
rem VOX - clique duas vezes para abrir. Nao precisa ser administrador.
setlocal
cd /d "%~dp0.."
title VOX - conhecimento que ninguem pode calar
where py >nul 2>nul
if %errorlevel%==0 (
  py -3 packaging\launch_vox.py
  goto :done
)
where python >nul 2>nul
if %errorlevel%==0 (
  python packaging\launch_vox.py
  goto :done
)
where python3 >nul 2>nul
if %errorlevel%==0 (
  python3 packaging\launch_vox.py
  goto :done
)
echo.
echo O VOX precisa do Python 3.10 ou mais novo, que nao foi encontrado.
echo Instale o Python pela Microsoft Store ou em python.org, marcando
echo a opcao de adicionar ao PATH, e clique neste arquivo de novo.
echo.
echo VOX needs Python 3.10 or newer, which was not found.
echo Install Python from the Microsoft Store or python.org, tick the
echo option to add it to PATH, then double-click this file again.
echo.
echo Sem Python, voce ainda pode abrir packaging\VOX.html no navegador:
echo e o tocador em um arquivo unico, sem instalar nada.
echo Without Python, open packaging\VOX.html in your browser instead:
echo it is the single-file player, nothing to install.
:done
echo.
echo O VOX foi fechado. / VOX has stopped.
pause
endlocal
