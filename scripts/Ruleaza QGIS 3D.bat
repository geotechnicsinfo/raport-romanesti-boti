@echo off
rem Lanseaza QGIS 4.2.3 si ruleaza romanesti_3d.py (scena 3D + animatie). Modul: mod.txt (preview / full).
set "D=%~dp0"
set "Q="
for %%f in ("C:\Program Files\QGIS 4.2.3\bin\qgis-bin.exe" "C:\Program Files\QGIS 4.2.3\bin\qgis-ltr-bin.exe" "C:\Program Files\QGIS 4.2.3\bin\qgis.exe") do if not defined Q if exist %%f set "Q=%%~f"
echo %date% %time% exe=%Q% > "%D%lansare_log.txt"
if not defined Q (echo Nu am gasit executabilul QGIS >> "%D%lansare_log.txt" & dir "C:\Program Files\QGIS 4.2.3\bin\qgis*" >> "%D%lansare_log.txt" & exit /b 1)
start "" "%Q%" --nologo --code "%D%romanesti_3d.py"
