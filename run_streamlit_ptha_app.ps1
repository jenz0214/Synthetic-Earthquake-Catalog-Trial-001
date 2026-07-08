$PythonExe = "C:\Users\rhomm\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"
$AppPath = Join-Path $PSScriptRoot "streamlit_ptha_app.py"

& $PythonExe -m streamlit run $AppPath --server.address 127.0.0.1 --server.port 8501 --browser.gatherUsageStats false
