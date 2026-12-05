param(
    [DateTimeOffset]$RunAt = [DateTimeOffset]::Parse('2026-12-05T14:45:00+01:00'),
    [string]$ThreadId = '01a231a9-3ae3-79a0-9413-4ecad0aee195',
    [switch]$DryRun
)
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$runtime = Join-Path $projectRoot 'data\runtime'
$statePath = Join-Path $runtime 'avatar_resume_20261205_1445.json'
$logPath = Join-Path $runtime 'avatar_resume_20261205_1445.log'
$codexProgram = (Get-Command codex.cmd -ErrorAction Stop).Source
$resumePrompt = 'Automatic resume requested by the user for 5 Dec 2026 at 14:45 Europe/Rome after the token quota reset. Continue the existing avatar goal from docs/avatar-generation/checkpoint.json and data/runtime/session_progress_20261203.json. Inspect references, use only builtin image_gen, review and install in batches, save checkpoints and Git commits. Do not use paid image API/CLI fallback, overwrite installed avatars, or change unrelated code. Continue across batches without requesting confirmation. If the quota is still exhausted, record the blocker without claiming progress.'
if ($DryRun) {
    [ordered]@{
        run_at = $RunAt.ToString('o')
        run_at_utc = $RunAt.ToUniversalTime().ToString('o')
        thread_id = $ThreadId
        executable = $codexProgram
        command = 'codex queue --thread <id> --message <avatar-resume> --resume'
        project_root = $projectRoot
    } | ConvertTo-Json
    exit 0
}
[System.IO.Directory]::CreateDirectory($runtime) | Out-Null
if (Test-Path -LiteralPath $statePath) {
    $previous = Get-Content -LiteralPath $statePath -Raw | ConvertFrom-Json
    if ($previous.status -eq 'waiting' -and $previous.pid -ne $PID -and (Get-Process -Id $previous.pid -ErrorAction SilentlyContinue)) {
        throw 'A resume timer is already waiting.'
    }
}
$state = [ordered]@{
    status = 'waiting'
    pid = $PID
    thread_id = $ThreadId
    run_at = $RunAt.ToString('o')
    run_at_utc = $RunAt.ToUniversalTime().ToString('o')
    created_at = [DateTimeOffset]::Now.ToString('o')
    updated_at = [DateTimeOffset]::Now.ToString('o')
    method = 'codex queue --resume'
    attempts = 0
}
function Save-ResumeState {
    $state.updated_at = [DateTimeOffset]::Now.ToString('o')
    [System.IO.File]::WriteAllText($statePath, ($state | ConvertTo-Json), [System.Text.UTF8Encoding]::new($false))
}
Save-ResumeState
try {
    while ([DateTimeOffset]::UtcNow -lt $RunAt.ToUniversalTime()) {
        $remaining = ($RunAt.ToUniversalTime() - [DateTimeOffset]::UtcNow).TotalSeconds
        Start-Sleep -Seconds ([Math]::Max(1, [Math]::Min(30, [Math]::Ceiling($remaining))))
        Save-ResumeState
    }
    $state.status = 'dispatching'
    $state.attempts = 1
    Save-ResumeState
    Set-Location -LiteralPath $projectRoot
    $queueOutput = & $codexProgram queue --thread $ThreadId --message $resumePrompt --resume 2>&1 | Out-String
    $queueExit = $LASTEXITCODE
    [System.IO.File]::WriteAllText($logPath, $queueOutput, [System.Text.UTF8Encoding]::new($false))
    $state.exit_code = $queueExit
    $state.dispatched_at = [DateTimeOffset]::Now.ToString('o')
    if ($queueExit -ne 0) {
        $state.status = 'failed'
    } elseif ($queueOutput -match '(?i)(failed to resume|could not resume|cannot resume|unable to resume|no running daemon|not connected)') {
        $state.status = 'queued_resume_unconfirmed'
    } else {
        $state.status = 'queued'
    }
    Save-ResumeState
} catch {
    $state.status = 'failed'
    $state.error_type = $_.Exception.GetType().Name
    Save-ResumeState
    throw
}
