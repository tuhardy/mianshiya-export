@echo off
rem Double-click: remove local-only files (config.json, __pycache__) from git tracking
cd /d "%~dp0"
git rm -r --cached __pycache__
git rm --cached config.json
git add .gitignore
git commit -m "chore: untrack local config.json and __pycache__" -m "Co-Authored-By: Claude Code <noreply@anthropic.com>"
git push
echo.
echo Done. Local files are kept, only git tracking removed.
pause