$ErrorActionPreference = "Continue"
$PSNativeCommandUseErrorActionPreference = $false
$root='D:\Academy\shcolar\article\skills_paper_poblisher_history'
$script=Join-Path $root 'window_orchestrator.py'
$codexSkill='C:\Users\Administrator\.codex\skills\paper-polisher\SKILL.md'
$claudeSkill='D:\Academy\.claude\skills\paper-polisher\SKILL.md'

$ts=Get-Date -Format 'yyyyMMdd_HHmmss'
$bak=Join-Path $root ("_qa_fulltest_"+$ts)
New-Item -ItemType Directory -Path $bak | Out-Null
$files=@('task_queue.json','window_registry.json','window_inbox.json','window_status.md','event_log.ndjson','context_compact.md','context_compact.json','subtask_memory_index.json')
foreach($f in $files){
  $src=Join-Path $root $f
  if(Test-Path $src){ Copy-Item $src (Join-Path $bak $f) -Force }
}
if(Test-Path (Join-Path $root 'subtask_memories')){ Copy-Item (Join-Path $root 'subtask_memories') (Join-Path $bak 'subtask_memories') -Recurse -Force }

$results = New-Object System.Collections.Generic.List[object]
function Add-Result($id,$name,$pass,$details){
  $results.Add([pscustomobject]@{ID=$id;Name=$name;Result=if($pass){'PASS'}else{'FAIL'};Details=$details})
}
function Last-Json($arr){
  $line=($arr | Where-Object {$_ -ne $null -and $_.ToString().Trim() -ne ''} | Select-Object -Last 1)
  if($null -eq $line){ return $null }
  try { return ($line | ConvertFrom-Json) } catch { return $null }
}

try {
  & python -m py_compile $script 2>$null
  Add-Result 'T01' 'py_compile window_orchestrator.py' ($LASTEXITCODE -eq 0) ("exit=$LASTEXITCODE")

  $h=& python $script --help 2>&1
  $ok=($LASTEXITCODE -eq 0) -and (($h -join "`n") -match 'open-window') -and (($h -join "`n") -match 'auto-bootstrap') -and (($h -join "`n") -match 'compress-context')
  Add-Result 'T02' 'CLI help contains key commands' $ok ("exit=$LASTEXITCODE")

  & python $script summary 2>&1 | Out-Null
  $ok=($LASTEXITCODE -eq 0) -and (Test-Path (Join-Path $root 'window_status.md')) -and (Test-Path (Join-Path $root 'window_registry.json'))
  Add-Result 'T03' 'summary regenerates dashboard/registry' $ok ("exit=$LASTEXITCODE")

  & python $script compress-context --max-event-lines 9999 --keep-event-lines 9999 2>&1 | Out-Null
  $ok=($LASTEXITCODE -eq 0) -and (Test-Path (Join-Path $root 'context_compact.md')) -and (Test-Path (Join-Path $root 'context_compact.json'))
  Add-Result 'T04' 'compress-context generates compact files' $ok ("exit=$LASTEXITCODE")

  $o=& python $script open-window --window-id W20 --role figure --agent "Codex (GPT-5)" --task-id FIG2-FORWARD-EVIDENCE --note "qa-fulltest" 2>&1
  $j=Last-Json $o
  $ok=($LASTEXITCODE -eq 0) -and ($null -ne $j) -and ($j.window_id -eq 'W20')
  Add-Result 'T05' 'open-window Codex pending assignment' $ok ("assign_id=" + ($(if($j){$j.assign_id}else{'N/A'})))

  $o=& python $script auto-bootstrap --agent "Codex (GPT-5)" --skill paper-polisher --window-id W20 2>&1
  $j=Last-Json $o
  $ok=($LASTEXITCODE -eq 0) -and ($null -ne $j) -and ($j.window_id -eq 'W20') -and ($j.status -eq 'claimed')
  Add-Result 'T06' 'auto-bootstrap Codex claims W20' $ok ("exit=$LASTEXITCODE")

  & python $script open-window --window-id W21 --role experiment --agent "Claude Code" --task-id P3-CONVERGENCE-COMPARISON 2>&1 | Out-Null
  Add-Result 'T07' 'Claude assignment gate blocks without confirm' ($LASTEXITCODE -ne 0) ("exit=$LASTEXITCODE")

  $o=& python $script open-window --window-id W21 --role experiment --agent "Claude Code" --task-id P3-CONVERGENCE-COMPARISON --confirm-claude true 2>&1
  $j=Last-Json $o
  $ok=($LASTEXITCODE -eq 0) -and ($null -ne $j) -and ($j.window_id -eq 'W21')
  Add-Result 'T08' 'open-window Claude with confirm succeeds' $ok ("exit=$LASTEXITCODE")

  $o=& python $script auto-bootstrap --agent "Claude Code" --skill paper-polisher --window-id W21 2>&1
  $j=Last-Json $o
  $ok=($LASTEXITCODE -eq 0) -and ($null -ne $j) -and ($j.window_id -eq 'W21') -and ($j.status -eq 'claimed')
  Add-Result 'T09' 'auto-bootstrap Claude claims W21' $ok ("exit=$LASTEXITCODE")

  & python $script claim-task --window-id W21 --task-id P2-FEM-VALIDATION --owner "Claude Code" 2>&1 | Out-Null
  Add-Result 'T10' 'claim-task Claude without confirm blocked' ($LASTEXITCODE -ne 0) ("exit=$LASTEXITCODE")

  & python $script claim-task --window-id W20 --task-id P3-CONVERGENCE-COMPARISON --owner "Codex (GPT-5)" 2>&1 | Out-Null
  Add-Result 'T11' 'claim-task steal protection works' ($LASTEXITCODE -ne 0) ("exit=$LASTEXITCODE")

  & python $script complete-task --window-id W20 --task-id P1-INVERSE-CASES --summary "qa" 2>&1 | Out-Null
  Add-Result 'T12' 'complete-task rejects non-in-progress task' ($LASTEXITCODE -ne 0) ("exit=$LASTEXITCODE")

  & python $script complete-task --window-id W20 --task-id P3-CONVERGENCE-COMPARISON --summary "qa" 2>&1 | Out-Null
  Add-Result 'T13' 'complete-task owner mismatch protection works' ($LASTEXITCODE -ne 0) ("exit=$LASTEXITCODE")

  & python $script complete-task --window-id W20 --task-id FIG2-FORWARD-EVIDENCE --summary "qa complete" 2>&1 | Out-Null
  Add-Result 'T14' 'complete-task success on matching owner/task' ($LASTEXITCODE -eq 0) ("exit=$LASTEXITCODE")

  & python $script heartbeat --window-id W20 --status running --note "qa heartbeat" 2>&1 | Out-Null
  Add-Result 'T15' 'heartbeat updates window status' ($LASTEXITCODE -eq 0) ("exit=$LASTEXITCODE")

  $idxPath=Join-Path $root 'subtask_memory_index.json'
  $ok=$false
  if(Test-Path $idxPath){
    $idx=Get-Content $idxPath -Raw | ConvertFrom-Json
    if($idx.tasks.'FIG2-FORWARD-EVIDENCE'){
      $f=$idx.tasks.'FIG2-FORWARD-EVIDENCE'.path
      if(Test-Path $f){
        $txt=Get-Content $f -Raw
        $ok = $txt -match 'event=completed'
      }
    }
  }
  Add-Result 'T16' 'per-subtask memory file updated on completion' $ok 'check FIG2 memory'

  $ws=Get-Content (Join-Path $root 'window_status.md') -Raw
  Add-Result 'T17' 'window_status includes pending + subtask sections' (($ws -match 'Pending Window Assignments') -and ($ws -match 'Subtask Memory')) 'dashboard sections'

  $cc=Get-Content (Join-Path $root 'context_compact.md') -Raw
  Add-Result 'T18' 'context_compact includes pending + subtask sections' (($cc -match 'Pending Assignments') -and ($cc -match 'Subtask Memory')) 'compact sections'

  $c1=Get-Content $codexSkill -Raw
  $c2=Get-Content $claudeSkill -Raw
  $ok=($c1 -match 'auto-bootstrap --agent "Codex \(GPT-5\)"') -and ($c2 -match 'auto-bootstrap --agent "Claude Code"')
  Add-Result 'T19' 'paper-polisher boot auto-bootstrap hooks exist (both)' $ok 'skill hooks'

  $reportPath=Join-Path $root 'qa_test_report_latest.json'
  $results | ConvertTo-Json -Depth 4 | Set-Content -Path $reportPath -Encoding UTF8
  $passCount=($results | Where-Object {$_.Result -eq 'PASS'}).Count
  $failCount=($results | Where-Object {$_.Result -eq 'FAIL'}).Count
  Write-Output "REPORT_PATH=$reportPath"
  Write-Output "PASS_COUNT=$passCount"
  Write-Output "FAIL_COUNT=$failCount"
  $results | Format-Table -AutoSize | Out-String -Width 240 | Write-Output
}
finally {
  foreach($f in $files){
    $src=Join-Path $bak $f
    $dst=Join-Path $root $f
    if(Test-Path $src){ Copy-Item $src $dst -Force }
  }
  $srcDir=Join-Path $bak 'subtask_memories'
  $dstDir=Join-Path $root 'subtask_memories'
  if(Test-Path $srcDir){
    if(Test-Path $dstDir){ Remove-Item $dstDir -Recurse -Force }
    Copy-Item $srcDir $dstDir -Recurse -Force
  }
}

