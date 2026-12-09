@echo off
rem Double-click: commit and push this project to GitHub
cd /d "%~dp0"
git add .
git commit -m "feat: add auto-organizer (organize.py), export marker file, README update" -m "Co-Authored-By: Claude Code <noreply@anthropic.com>"
git push
echo.
echo Done. If any error above, screenshot it to Claude.
pause