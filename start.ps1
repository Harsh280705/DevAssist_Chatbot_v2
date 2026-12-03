$ErrorActionPreference = 'Stop'

$root = $PSScriptRoot
$backendPython = Join-Path $root 'backend\venv\Scripts\python.exe'
$backendDirectory = Join-Path $root 'backend'
$frontendDirectory = Join-Path $root 'frontend'
$viteEntry = Join-Path $frontendDirectory 'node_modules\vite\bin\vite.js'
$children = New-Object 'System.Collections.Generic.List[object]'
$state = [hashtable]::Synchronized(@{
    TunnelUrl = $null
})
$exitCode = 0

function Start-TrackedProcess {
    param(
        [string]$Name,
        [string]$FilePath,
        [string[]]$Arguments,
        [string]$WorkingDirectory,
        [bool]$CaptureTunnelUrl = $false
    )

    $startInfo = New-Object System.Diagnostics.ProcessStartInfo
    $startInfo.FileName = $FilePath
    $startInfo.WorkingDirectory = $WorkingDirectory
    $startInfo.UseShellExecute = $false
    $startInfo.CreateNoWindow = $true
    $startInfo.RedirectStandardOutput = $true
    $startInfo.RedirectStandardError = $true
    $startInfo.Arguments = (($Arguments | ForEach-Object {
        '"' + $_.Replace('"', '\"') + '"'
    }) -join ' ')

    $process = New-Object System.Diagnostics.Process
    $process.StartInfo = $startInfo

    if (-not $process.Start()) {
        throw "Could not start $Name."
    }

    $child = [pscustomobject]@{
        Name = $Name
        Process = $process
        CaptureTunnelUrl = $CaptureTunnelUrl
        OutputJob = $null
        ErrorJob = $null
    }
    $children.Add($child)

    $eventId = [guid]::NewGuid().ToString('N')
    $child.OutputJob = Register-ObjectEvent `
        -InputObject $process `
        -EventName OutputDataReceived `
        -SourceIdentifier "DevAssist-$eventId-stdout" `
        -Action {
            if ($null -ne $Event.SourceEventArgs.Data) {
                $Event.SourceEventArgs.Data
            }
        }
    $child.ErrorJob = Register-ObjectEvent `
        -InputObject $process `
        -EventName ErrorDataReceived `
        -SourceIdentifier "DevAssist-$eventId-stderr" `
        -Action {
            if ($null -ne $Event.SourceEventArgs.Data) {
                $Event.SourceEventArgs.Data
            }
        }
    $process.BeginOutputReadLine()
    $process.BeginErrorReadLine()

    Write-Host "Started $Name (PID $($process.Id))."
    return $child
}

function Receive-ChildOutput {
    param([object]$Child)

    foreach ($job in @($Child.OutputJob, $Child.ErrorJob)) {
        if (-not $job) {
            continue
        }

        foreach ($line in @(Receive-Job -Job $job -ErrorAction SilentlyContinue)) {
            Write-Host "[$($Child.Name)] $line"
            if ($Child.CaptureTunnelUrl -and $line -match 'https://[a-z0-9-]+\.trycloudflare\.com') {
                $url = $Matches[0]
                if ($state.TunnelUrl -ne $url) {
                    $state.TunnelUrl = $url
                    Write-Host "Cloudflare public URL: $url"
                }
            }
        }
    }
}

function Receive-AllChildOutput {
    foreach ($child in $children) {
        Receive-ChildOutput -Child $child
    }
}

function Wait-ForHttp {
    param(
        [string]$Name,
        [string]$Uri,
        [System.Diagnostics.Process]$Process,
        [int]$TimeoutSeconds
    )

    $deadline = [DateTime]::UtcNow.AddSeconds($TimeoutSeconds)
    while ([DateTime]::UtcNow -lt $deadline) {
        Receive-AllChildOutput
        if ($Process.HasExited) {
            throw "$Name exited during startup (exit code $($Process.ExitCode))."
        }

        try {
            $response = Invoke-WebRequest -Uri $Uri -UseBasicParsing -TimeoutSec 3
            if ($response.StatusCode -ge 200 -and $response.StatusCode -lt 400) {
                Write-Host "$Name is ready at $Uri."
                return
            }
        }
        catch {
        }

        Start-Sleep -Seconds 1
    }

    throw "$Name did not become ready at $Uri within $TimeoutSeconds seconds."
}

function Stop-TrackedProcesses {
    for ($index = $children.Count - 1; $index -ge 0; $index--) {
        $child = $children[$index]
        $process = $child.Process

        if (-not $process.HasExited) {
            Write-Host "Stopping $($child.Name)..."
            try {
                $process.Kill()
                $process.WaitForExit(5000) | Out-Null
            }
            catch {
                [Console]::Error.WriteLine("Could not stop {0}: {1}", $child.Name, $_.Exception.Message)
            }
        }

        if ($process.HasExited) {
            $process.WaitForExit()
        }
        Receive-ChildOutput -Child $child
        foreach ($job in @($child.OutputJob, $child.ErrorJob)) {
            if ($job) {
                Unregister-Event -SourceIdentifier $job.Name -ErrorAction SilentlyContinue
                Remove-Job -Job $job -Force -ErrorAction SilentlyContinue
            }
        }
        $process.Dispose()
    }
}

try {
    if (-not (Test-Path $backendPython -PathType Leaf)) {
        throw "The backend virtual environment was not found at $backendPython."
    }
    if (-not (Test-Path $viteEntry -PathType Leaf)) {
        throw "Vite was not found at $viteEntry. Install the frontend dependencies with npm install."
    }

    $nodeCommand = Get-Command node.exe -CommandType Application -ErrorAction SilentlyContinue
    if (-not $nodeCommand) {
        throw 'node.exe was not found on PATH.'
    }

    $cloudflaredPath = Join-Path $root 'cloudflared.exe'
    if (-not (Test-Path $cloudflaredPath -PathType Leaf)) {
        throw "cloudflared.exe was not found at $cloudflaredPath."
    }

    $backend = Start-TrackedProcess `
        -Name 'Backend' `
        -FilePath $backendPython `
        -Arguments @('-m', 'uvicorn', 'main:app', '--host', '127.0.0.1', '--port', '8000') `
        -WorkingDirectory $backendDirectory
    Wait-ForHttp -Name 'Backend' -Uri 'http://127.0.0.1:8000/health' -Process $backend.Process -TimeoutSeconds 300

    $frontend = Start-TrackedProcess `
        -Name 'Frontend' `
        -FilePath $nodeCommand.Source `
        -Arguments @($viteEntry, '--host', '127.0.0.1', '--port', '5173', '--strictPort') `
        -WorkingDirectory $frontendDirectory
    Wait-ForHttp -Name 'Frontend' -Uri 'http://127.0.0.1:5173/' -Process $frontend.Process -TimeoutSeconds 60

    $tunnel = Start-TrackedProcess `
        -Name 'Cloudflare Tunnel' `
        -FilePath $cloudflaredPath `
        -Arguments @('tunnel', '--url', 'http://127.0.0.1:5173') `
        -WorkingDirectory $root `
        -CaptureTunnelUrl $true

    $tunnelDeadline = [DateTime]::UtcNow.AddSeconds(120)
    while (-not $state.TunnelUrl -and [DateTime]::UtcNow -lt $tunnelDeadline) {
        Receive-AllChildOutput
        if ($tunnel.Process.HasExited) {
            throw "Cloudflare Tunnel exited during startup (exit code $($tunnel.Process.ExitCode))."
        }
        Start-Sleep -Milliseconds 250
    }
    if (-not $state.TunnelUrl) {
        throw 'Cloudflare Tunnel did not provide a public URL within 120 seconds.'
    }

    while ($true) {
        Receive-AllChildOutput
        foreach ($child in $children) {
            if ($child.Process.HasExited) {
                throw "$($child.Name) stopped unexpectedly (exit code $($child.Process.ExitCode))."
            }
        }
        Start-Sleep -Seconds 1
    }
}
catch {
    [Console]::Error.WriteLine("Startup failed: {0}", $_.Exception.Message)
    $exitCode = 1
}
finally {
    [Console]::WriteLine('Stopping child processes...')
    Stop-TrackedProcesses
}

if ($exitCode -ne 0) {
    exit $exitCode
}
