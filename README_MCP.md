# LinkedIn MCP server

The backend talks to LinkedIn through `mcp-server-linkedin` running **on the host** (not in Docker) at `http://127.0.0.1:3001/mcp`.

## Start it

```powershell
uvx mcp-server-linkedin@4.31.0 --login   # one-time, opens a browser to sign in
uvx mcp-server-linkedin@4.31.0 --transport streamable-http --host 127.0.0.1 --port 3001 --path /mcp
```

Run these from PowerShell. Git Bash rewrites `/mcp` into a Windows path.

## Check that it is running

**1. Is anything listening on port 3001?**

```powershell
Get-NetTCPConnection -LocalPort 3001 -State Listen -ErrorAction SilentlyContinue | Select-Object LocalAddress, LocalPort, OwningProcess
```

No output means nothing is listening, so the server is not running.

**2. Is that process really mcp-server-linkedin?** This shows the command line of the process that owns the port:

```powershell
$p = (Get-NetTCPConnection -LocalPort 3001 -State Listen).OwningProcess; Get-CimInstance Win32_Process -Filter "ProcessId=$p" | Select-Object ProcessId, CommandLine
```

You can also find it by name, even if it is using a different port:

```powershell
Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like "*mcp-server-linkedin*" } | Select-Object ProcessId, CommandLine
```

**3. Does it answer HTTP?** Any response, even an error status like 400 or 406, means the server is up. "Unable to connect" means it is down.

```powershell
try { (Invoke-WebRequest http://127.0.0.1:3001/mcp -UseBasicParsing -TimeoutSec 5).StatusCode } catch { if ($_.Exception.Response) { "up: HTTP $([int]$_.Exception.Response.StatusCode)" } else { "down: $($_.Exception.Message)" } }
```

**4. Can the backend reach it?** This is the best end-to-end check. Look for `"mcp": true` in the response:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/v1/ready
```

To check that the LinkedIn login session is still valid, not just that the server is up:

```powershell
Invoke-RestMethod -Method Post http://127.0.0.1:8000/api/v1/session/ensure
```

If the session has expired, run the `--login` command again.

## Stop it

End the process that owns the port:

```powershell
Stop-Process -Id (Get-NetTCPConnection -LocalPort 3001 -State Listen).OwningProcess
```
