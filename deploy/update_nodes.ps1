<#
.SYNOPSIS
  Bring the laptop's current branch onto the Pi nodes over SSH and restart their services.

.DESCRIPTION
  The nodes have no internet on the isolated switch (NF-VLT-28), so the code travels as a git
  bundle: the script bundles the current branch, copies it with deploy/update_node.sh to each
  node (scp) and runs update_node.sh there (ssh). That checks the branch out exactly as on the
  laptop, reruns setup_pi.sh if deploy files changed, restarts the node service and checks that
  it stays up. Only committed changes travel; addresses come from deploy/network.toml.

  With password SSH, every node asks for the password twice (scp, ssh). After the key-only
  switch (deployment.md) it runs without prompts.

.EXAMPLE
  .\deploy\update_nodes.ps1                      # camera0, camera1, camera2
.EXAMPLE
  .\deploy\update_nodes.ps1 camera0              # one node
.EXAMPLE
  .\deploy\update_nodes.ps1 camera0,control -User pi
#>
param(
    [Parameter(Position = 0)]
    [ValidateSet("camera0", "camera1", "camera2", "control")]
    [string[]]$Nodes = @("camera0", "camera1", "camera2"),

    # SSH user on the nodes; default: the node name (camera0 logs in as camera0, ...)
    [string]$User
)

$ErrorActionPreference = "Stop"
$repo = Split-Path -Parent $PSScriptRoot

# --- addresses from deploy/network.toml ([addresses] section) ---
$addresses = @{}
$inSection = $false
foreach ($line in Get-Content (Join-Path $PSScriptRoot "network.toml")) {
    $text = ($line -split "#", 2)[0].Trim()
    if ($text -match '^\[(.+)\]$') { $inSection = ($Matches[1] -eq "addresses"); continue }
    if ($inSection -and $text -match '^(\w+)\s*=\s*"([^"]+)"$') { $addresses[$Matches[1]] = $Matches[2] }
}

# --- what to ship ---
$branch = (git -C $repo rev-parse --abbrev-ref HEAD).Trim()
if ($LASTEXITCODE -ne 0 -or $branch -eq "HEAD") { throw "Check out a branch first (detached HEAD cannot be shipped)." }
$dirty = git -C $repo status --porcelain --untracked-files=no
if ($dirty) { Write-Warning "Uncommitted changes are NOT shipped; only the last commit of '$branch' is." }
$commit = (git -C $repo log --oneline -1).Trim()
Write-Host "Shipping $branch ($commit) to: $($Nodes -join ', ')"

$bundle = Join-Path $env:TEMP "vlt-update.bundle"
git -C $repo bundle create -q $bundle $branch
if ($LASTEXITCODE -ne 0) { throw "git bundle failed" }
$nodeScript = Join-Path $PSScriptRoot "update_node.sh"

# Node side: strip CR (a Windows checkout may have CRLF), run as root, always clean up.
$remoteTemplate = 'sed -i ''s/\r$//'' ~/update_node.sh && sudo bash ~/update_node.sh {0} {1} ~/vlt-update.bundle; rc=$?; rm -f ~/update_node.sh ~/vlt-update.bundle; exit $rc'

$results = [ordered]@{}
try {
    foreach ($node in $Nodes) {
        $ip = $addresses[$node]
        $role = if ($node -eq "control") { "control" } else { $node.Substring(6) }   # camera0 -> 0
        $login = if ($User) { $User } else { $node }
        $target = "$login@$ip"
        Write-Host ""
        Write-Host "=== $node ($target) ==="
        if (-not (Test-Connection -ComputerName $ip -Count 1 -Quiet)) {
            Write-Warning "$node does not answer at $ip; skipped."
            $results[$node] = "unreachable"
            continue
        }
        scp -q $bundle $nodeScript "${target}:"
        if ($LASTEXITCODE -ne 0) { $results[$node] = "copy failed"; continue }
        ssh -t $target ($remoteTemplate -f $role, $branch)
        $results[$node] = if ($LASTEXITCODE -eq 0) { "ok" } else { "FAILED (exit $LASTEXITCODE)" }
    }
}
finally {
    Remove-Item -ErrorAction SilentlyContinue $bundle
}

Write-Host ""
Write-Host "Summary ($commit):"
foreach ($node in $results.Keys) { Write-Host ("  {0,-8} {1}" -f $node, $results[$node]) }
if ($results.Values | Where-Object { $_ -ne "ok" }) { exit 1 }
