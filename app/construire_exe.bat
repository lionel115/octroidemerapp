@echo off
rem Construit l'application Windows : dist\OctroiDeMer.exe
rem A lancer depuis n'importe ou (double-clic possible).

cd /d "%~dp0\.."

echo [1/3] Installation des outils...
python -m pip install -r requirements.txt -r app\requirements.txt || goto erreur

echo [2/3] Construction de l'application (1 a 2 minutes)...
python -m PyInstaller --noconfirm --clean --onefile --windowed ^
  --name OctroiDeMer ^
  --icon ihm\icons\app.ico ^
  --paths . ^
  --hidden-import api.main ^
  --collect-submodules uvicorn ^
  --add-data "data\octroi.db;data" ^
  --add-data "data\sirene_cache;data\sirene_cache" ^
  --add-data "ihm;ihm" ^
  app\bureau.py || goto erreur

echo [3/3] Verification...
dist\OctroiDeMer.exe --verifier
if errorlevel 1 goto erreur

echo.
echo Termine : dist\OctroiDeMer.exe
pause
exit /b 0

:erreur
echo.
echo La construction a echoue : lire les messages ci-dessus.
pause
exit /b 1
