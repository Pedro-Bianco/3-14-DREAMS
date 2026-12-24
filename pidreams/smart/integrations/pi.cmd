@echo off
rem The `pi` command for cmd and PowerShell: runs pi.ps1 next to it.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0pi.ps1" %*
