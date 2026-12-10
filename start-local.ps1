$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
if (-not (Test-Path -LiteralPath '.venv/Scripts/python.exe')) { python -m venv .venv }
& .venv/Scripts/python.exe -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw 'Python installation failed' }
npm ci
if ($LASTEXITCODE -ne 0) { throw 'Node installation failed' }
npm run build
if ($LASTEXITCODE -ne 0) { throw 'Frontend build failed' }
New-Item -ItemType Directory -Force artifacts | Out-Null
Copy-Item -LiteralPath node_modules/swagger-ui-dist/swagger-ui-bundle.js -Destination artifacts/swagger-ui-bundle.js
Copy-Item -LiteralPath node_modules/swagger-ui-dist/swagger-ui.css -Destination artifacts/swagger-ui.css
& .venv/Scripts/python.exe -m alembic upgrade head
if ($LASTEXITCODE -ne 0) { throw 'Migration failed' }
Write-Host 'Portal: http://localhost:8000 | API docs: http://localhost:8000/docs'
& .venv/Scripts/python.exe -m uvicorn backend.main:app --host 0.0.0.0 --port 8000
