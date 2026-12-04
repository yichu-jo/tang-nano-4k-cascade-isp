$ErrorActionPreference = 'Stop'
$Report = 'D:\qoderproject\qiansai\report'
$Hb     = 'D:\qoderproject\qiansai\dist\ps_export_hb.txt'
Set-Content -Path $Hb -Value ('start ' + (Get-Date -Format 'HH:mm:ss')) -Encoding UTF8
function Step($m) { Add-Content -Path $Hb -Value ((Get-Date -Format 'HH:mm:ss') + '  ' + $m) -Encoding UTF8 }

$before = @(Get-Process WINWORD -ErrorAction SilentlyContinue | ForEach-Object { $_.Id })
$word = New-Object -ComObject Word.Application
$after = @(Get-Process WINWORD -ErrorAction SilentlyContinue | ForEach-Object { $_.Id })
$fresh = @($after | Where-Object { $before -notcontains $_ })
Step ('app created, new pid = ' + ($fresh -join ','))

$word.Visible = $true
$word.DisplayAlerts = 0
try { $word.AutomationSecurity = 3 } catch { }

$src = Join-Path $Report '_exp_src.docx'
$dst = Join-Path $Report '_exp_out.pdf'
if (Test-Path $dst) { Remove-Item $dst -Force }

$doc = $word.Documents.Open($src, $false, $false, $false)
Step 'opened read-write'
Step ('pages = ' + $doc.ComputeStatistics(2))

Step 'calling ExportAsFixedFormat'
$doc.ExportAsFixedFormat($dst, 17, $false, 0, 0)
Step 'ExportAsFixedFormat returned'

Step ('pdf exists = ' + (Test-Path $dst) + ' bytes = ' + (Get-Item $dst).Length)
$doc.Close($false)
Step 'closed'
if ($fresh.Count -gt 0) { $word.Quit(); Step 'quit ours' } else { Step 'attached - not quitting' }
Step 'done'
