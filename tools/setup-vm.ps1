<#
.SYNOPSIS
    Bootstrap the senior-design repository on an ephemeral Windows HFSS VM over Tailscale.

.DESCRIPTION
    Runs on a freshly-started Windows VM in Omnissa Horizon to connect to Tailscale,
    ensure Git is ready, clone/pull the senior-design repo from Forgejo on brickbook,
    set up git credentials, and provide a quick Save-HFSS helper to push work before logoff.

.EXAMPLE
    # One-liner execution from PowerShell:
    irm http://brickbook.tail60a452.ts.net:3001/gingerfocus/senior-design/raw/branch/main/tools/setup-vm.ps1 | iex
#>

[CmdletBinding()]
param(
    [string]$TailscaleAuthKey = "",
    [string]$Token = "07e1a4c29648133700a6505479f5777ea9118ce8",
    [string]$TailnetHost = "brickbook.tail60a452.ts.net",
    [int]$ForgejoPort = 3001,
    [string]$RepoSlug = "gingerfocus/senior-design",
    [string]$TargetDir = "$env:USERPROFILE\senior-design"
)

Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "  Senior Design HFSS VM Bootstrap (Forgejo + Tailscale)"   -ForegroundColor Cyan
Write-Host "==========================================================" -ForegroundColor Cyan

# 1. Connect Tailscale if needed
if (Get-Command tailscale -ErrorAction SilentlyContinue) {
    $tsStatus = tailscale status 2>&1 | Out-String
    if ($tsStatus -match "Logged out" -or $tsStatus -match "stopped" -or $tsStatus -match "Tailscale is stopped") {
        if ($TailscaleAuthKey) {
            Write-Host "[*] Connecting Tailscale using ephemeral auth key..." -ForegroundColor Yellow
            & tailscale up --authkey=$TailscaleAuthKey --ephemeral --unattended
        } else {
            Write-Host "[!] Tailscale is logged out. Run 'tailscale up --authkey=tskey-auth-...' to connect." -ForegroundColor Yellow
        }
    } else {
        Write-Host "[+] Tailscale is active." -ForegroundColor Green
    }
} else {
    Write-Host "[i] Tailscale CLI not found in PATH (assuming network route or proxy is active)." -ForegroundColor DarkGray
}

# 2. Check Git
if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
    Write-Host "[*] Git not detected. Attempting to install via winget..." -ForegroundColor Yellow
    if (Get-Command winget -ErrorAction SilentlyContinue) {
        winget install --id Git.Git -e --silent --accept-source-agreements --accept-package-agreements
        $env:Path = [System.Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [System.Environment]::GetEnvironmentVariable("Path", "User")
    } else {
        Write-Error "Git is required but not installed and winget is unavailable. Please install Git."
        return
    }
}
Write-Host "[+] Git is available: $((git --version).Trim())" -ForegroundColor Green

# 3. Configure Git globals
Write-Host "[*] Configuring Git environment..." -ForegroundColor DarkGray
git config --global user.name "Evan Stokdyk"
git config --global user.email "evan.stokdyk@gmail.com"
git config --global core.autocrlf true

# 4. Clone or Pull repository
$AuthenticatedUrl = "http://gingerfocus:${Token}@${TailnetHost}:${ForgejoPort}/${RepoSlug}.git"

if (Test-Path "$TargetDir\.git") {
    Write-Host "[*] Repository already exists at $TargetDir. Pulling latest..." -ForegroundColor Yellow
    Set-Location $TargetDir
    git pull origin main
} else {
    Write-Host "[*] Cloning repository to $TargetDir..." -ForegroundColor Yellow
    git clone $AuthenticatedUrl $TargetDir
    if ($LASTEXITCODE -ne 0) {
        Write-Host "`n[!] Failed to clone over Tailscale." -ForegroundColor Red
        Write-Host "    Check if http://${TailnetHost}:${ForgejoPort} is reachable from this VM." -ForegroundColor Red
        return
    }
    Set-Location $TargetDir
}

# Ensure origin remote is authenticated for seamless pushing
git remote set-url origin $AuthenticatedUrl

# 5. Define helper functions for the session
function global:Save-HFSS {
    param(
        [Parameter(Mandatory=$false, Position=0)]
        [string]$Message = "HFSS simulation update"
    )
    $RepoRoot = "$env:USERPROFILE\senior-design"
    if (-not (Test-Path $RepoRoot)) {
        Write-Error "Repo directory $RepoRoot not found."
        return
    }
    Push-Location $RepoRoot
    try {
        Write-Host "[*] Staging HFSS designs (simulation caches excluded by .gitignore)..." -ForegroundColor Cyan
        git add hfss/
        git status -s
        $diff = git diff --cached
        if (-not $diff) {
            Write-Host "[i] No new changes to commit in hfss/." -ForegroundColor Yellow
            return
        }
        git commit -m $Message
        Write-Host "[*] Pushing to Forgejo on brickbook..." -ForegroundColor Cyan
        git push origin main
        Write-Host "[+] Successfully pushed changes to brickbook!" -ForegroundColor Green
    } finally {
        Pop-Location
    }
}

function global:Pull-HFSS {
    $RepoRoot = "$env:USERPROFILE\senior-design"
    Push-Location $RepoRoot
    try {
        Write-Host "[*] Pulling latest changes from brickbook..." -ForegroundColor Cyan
        git pull origin main
    } finally {
        Pop-Location
    }
}

# 6. Navigate to HFSS folder
$HfssDir = Join-Path $TargetDir "hfss"
if (Test-Path $HfssDir) {
    Set-Location $HfssDir
}

Write-Host "`n==========================================================" -ForegroundColor Green
Write-Host "  Ready! Working directory: $((Get-Location).Path)"          -ForegroundColor Green
Write-Host "==========================================================" -ForegroundColor Green
Write-Host "Helpful commands in this session:"
Write-Host "  Save-HFSS `"message`"  -> Stages hfss/, commits, and pushes to Forgejo" -ForegroundColor White
Write-Host "  Pull-HFSS            -> Pulls latest commits from Forgejo"             -ForegroundColor White
