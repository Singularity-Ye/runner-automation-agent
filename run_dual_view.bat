@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
if exist ".venv-gpu\Scripts\python.exe" (
  if exist "datasets\subway-surfers\runs\gpu-finetune-50e-w0-20261027\weights\best.onnx" (
    ".venv-gpu\Scripts\python.exe" -X utf8 play_subway_surfers_sandbox.py --weights "datasets\subway-surfers\runs\gpu-finetune-50e-w0-20261027\weights\best.onnx" %*
  ) else if exist "datasets\subway-surfers\runs\benchmark-real\weights\best.onnx" (
    ".venv-gpu\Scripts\python.exe" -X utf8 play_subway_surfers_sandbox.py --weights "datasets\subway-surfers\runs\benchmark-real\weights\best.onnx" %*
  ) else (
    ".venv-gpu\Scripts\python.exe" -X utf8 play_subway_surfers_sandbox.py %*
  )
 ) else (
  python -X utf8 play_subway_surfers_sandbox.py %*
)
exit /b %errorlevel%
