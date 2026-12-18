@echo off
title Nois e Bao - Karaoke Open Source
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0iniciar_noisebao.ps1" %*
if errorlevel 1 pause
