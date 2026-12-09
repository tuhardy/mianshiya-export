@echo off
rem Double-click: start auto-organizer (first run asks for folders)
py -I "%~dp0organize.py" %*
pause