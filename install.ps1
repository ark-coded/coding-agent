param([string]$PythonExe = "python")
$ErrorActionPreference = "Stop"

& $PythonExe -m pip install --upgrade pip
& $PythonExe -m pip install .
& $PythonExe -c "import agent; agent.ensure_api_key(True)"