$ErrorActionPreference = 'Stop'
$Report = 'D:\qoderproject\qiansai\report'
$Hb     = 'D:\qoderproject\qiansai\dist\ps_export_hb.txt'
$Log    = 'D:\qoderproject\qiansai\dist\ps_export_log.txt'
Set-Content -Path $Hb -Value ("start " + (Get-Date -Format 'HH:mm:ss')) -Encoding UTF8
function Step($m) { Add-Content -Path $Hb -Value ((Get-Date -Format 'HH:mm:ss') + '  ' + $m) -Encoding UTF8 }

$before = @(Get-Process WINWORD -ErrorAction SilentlyContinue | ForEach-Object { $_.Id })
$word = New-Object -ComObject Word.Application
Step 'app created'
$after = @(Get-Process WINWORD -ErrorAction SilentlyContinue | ForEach-Object { $_.Id })
$fresh = @($after | Where-Object { $before -notcontains $_ })
Step ("new pid = " + ($fresh -join ','))

$word.Visible = $false
$word.DisplayAlerts = 0
try { $word.AutomationSecurity = 3; Step 'AutomationSecurity=3 (macros disabled)' } catch { Step 'AutomationSecurity unsupported' }

$src = Join-Path $Report '_exp_src.docx'
$dst = Join-Path $Report '_exp_out.pdf'
Step ("src exists = " + (Test-Path $src))
if (Test-Path $dst) { Remove-Item $dst -Force }

$doc = $word.Documents.Open($src, $false, $true, $false)
Step 'opened'
$pages = $doc.ComputeStatistics(2)
Step ("pages = " + $pages)

try {
    $doc.SaveAs2($dst, 17)
    Step 'SaveAs2(17) ok'
} catch {
    Step ('SaveAs2 failed: ' + $_.Exception.Message)
    $doc.ExportAsFixedFormat($dst, 17)
    Step 'ExportAsFixedFormat ok'
}

$doc.Close($false)
Step ("closed; pdf exists = " + (Test-Path $dst) + " bytes = " + (Get-Item $dst).Length)

if ($fresh.Count -gt 0) { $word.Quit(); Step 'quit our instance' } else { Step 'attached to existing - NOT quitting' }
Step 'done'
