# Installs Chess Line Interface, Python if needed, and Stockfish on Windows:
#   irm https://raw.githubusercontent.com/Sujay2004-real/chess-line-interface/HEAD/install.ps1 | iex
# Run it again to update. Everything goes in your own user folders; no administrator access.
# CHESS_LINE_PACKAGE installs something other than the latest PyPI release, such as a wheel.
# Works in Windows PowerShell 5.1 and PowerShell 7. Keep this file plain ASCII.

# The script block keeps settings out of your session, and keeps a partly downloaded
# script from doing anything.
& {
    $ErrorActionPreference = 'Stop'
    $ProgressPreference = 'SilentlyContinue' # Progress bars make PowerShell 5.1 downloads crawl.
    $uvVersion = '0.14.0'

    if ($PSVersionTable.PSVersion.Major -ge 6 -and -not $IsWindows) {
        throw 'This installer is for Windows. On macOS and Linux, use install.sh.'
    }

    # uv (https://github.com/astral-sh/uv) fetches Python and the app. The download is
    # checked against these SHA-256 values, used once, and removed.
    $machine = $env:PROCESSOR_ARCHITEW6432
    if (-not $machine) { $machine = $env:PROCESSOR_ARCHITECTURE }
    switch ($machine) {
        'AMD64' {
            $target = 'x86_64-pc-windows-msvc'
            $digest = '4599e5fcab7f4eb1c1524c2ead0a95f825971b5d32015cdc22477193b4b7e27f'
        }
        'ARM64' {
            $target = 'aarch64-pc-windows-msvc'
            $digest = '8499027486706f43a068b484e8ff22cc2eafe84d9207da46de848832544ff404'
        }
        default { throw "There is no automatic setup for $machine Windows. Install with pipx instead." }
    }

    $data = Join-Path ([Environment]::GetFolderPath('LocalApplicationData')) 'chess-line-interface'
    $temporary = Join-Path ([IO.Path]::GetTempPath()) ('chess-line-' + [guid]::NewGuid().ToString('N'))
    $settings = @{
        UV_TOOL_DIR           = Join-Path $data 'runtime\tools'
        UV_PYTHON_INSTALL_DIR = Join-Path $data 'runtime\python'
        UV_CACHE_DIR          = Join-Path $temporary 'cache'
        UV_NO_CONFIG          = '1'
    }
    $previous = @{}

    try {
        New-Item -ItemType Directory -Path $temporary | Out-Null
        foreach ($name in $settings.Keys) {
            $previous[$name] = [Environment]::GetEnvironmentVariable($name)
            [Environment]::SetEnvironmentVariable($name, $settings[$name])
        }

        Write-Host 'Installing Chess Line Interface'
        Write-Host ''
        Write-Host '[1/3] Getting the installer tools...'
        [Net.ServicePointManager]::SecurityProtocol =
            [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
        $archive = Join-Path $temporary 'uv.zip'
        Invoke-WebRequest -UseBasicParsing -OutFile $archive `
            -Uri "https://github.com/astral-sh/uv/releases/download/$uvVersion/uv-$target.zip"
        if ((Get-FileHash -Algorithm SHA256 $archive).Hash -ne $digest) {
            throw 'The uv download is damaged. Please try again.'
        }
        Expand-Archive -Path $archive -DestinationPath $temporary
        $uv = Join-Path $temporary 'uv.exe'

        Write-Host '[2/3] Installing the game, and Python if it is missing. This can take a minute...'
        $package = $env:CHESS_LINE_PACKAGE
        if (-not $package) { $package = 'chess-line-interface' }
        # --force also takes over a chess-line command that pipx installed earlier.
        & $uv --quiet tool install --force --upgrade --link-mode copy --python '>=3.11,<3.15' $package
        if ($LASTEXITCODE -ne 0) {
            throw 'The game could not be installed. If it is open, close it and try again.'
        }
        $bin = (& $uv tool dir --bin | Out-String).Trim()
        $command = Join-Path $bin 'chess-line.exe'

        Write-Host '[3/3] Setting up Stockfish for computer play and analysis...'
        & $command --setup-stockfish
        $engineReady = $LASTEXITCODE -eq 0

        if (($env:Path -split ';') -notcontains $bin) {
            $saved = [Environment]::GetEnvironmentVariable('Path', 'User')
            if (($saved -split ';') -notcontains $bin) {
                & $uv --quiet tool update-shell
                if ($LASTEXITCODE -ne 0) { Write-Host "Add this folder to your PATH: $bin" }
            }
            # Clearing an unused variable tells Windows to give new terminals the new PATH.
            [Environment]::SetEnvironmentVariable('CHESS_LINE_PATH_REFRESH', $null, 'User')
            $env:Path = "$bin;$env:Path"
        }

        Write-Host ''
        & $command --version
        if (-not $engineReady) {
            Write-Host 'The game is installed, but Stockfish is not. Two-player games work without it.'
            Write-Host 'To try Stockfish again, run: chess-line --setup-stockfish'
        }
        Write-Host 'Ready. To play, type: chess-line'
    }
    finally {
        foreach ($name in $previous.Keys) {
            [Environment]::SetEnvironmentVariable($name, $previous[$name])
        }
        Remove-Item -Recurse -Force $temporary -ErrorAction SilentlyContinue
    }
}
