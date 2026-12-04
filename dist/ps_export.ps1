$ErrorActionPreference = 'Stop'
$Report = 'D:\qoderproject\qiansai\report'
$Log    = 'D:\qoderproject\qiansai\dist\ps_export_log.txt'
$lines  = @()

$before = @(Get-Process WINWORD -ErrorAction SilentlyContinue | ForEach-Object { $_.Id })
$word = New-Object -ComObject Word.Application
$after = @(Get-Process WINWORD -ErrorAction SilentlyContinue | ForEach-Object { $_.Id })
$fresh = @($after | Where-Object { $before -notcontains $_ })
$lines += ("WINWORD pids before = " + ($before -join ','))
$lines += ("WINWORD pids after  = " + ($after -join ','))
$lines += ("newly started pid   = " + ($fresh -join ','))

$word.Visible = $false
$word.DisplayAlerts = 0

$src = Join-Path $Report '_exp_src.docx'
$dst = Join-Path $Report '_exp_out.pdf'
if (Test-Path $dst) { Remove-Item $dst -Force }

$doc = $word.Documents.Open($src, $false, $true)
$pages = $doc.ComputeStatistics(2)
$words = $doc.ComputeStatistics(0)
$lines += ("opened read-only, pages=" + $pages + ", words=" + $words)

try {
    $doc.SaveAs2($dst, 17)
    $lines += 'SaveAs2(wdFormatPDF=17) ok'
} catch {
    $doc.SaveAs($dst, 17)
    $lines += 'SaveAs fallback ok'
}

$doc.Close($false)
$lines += ("pdf exists = " + (Test-Path $dst) + ", bytes = " + (Get-Item $dst).Length)

if ($fresh.Count -gt 0) {
    $word.Quit()
    $lines += 'Quit called on the instance we started'
} else {
    $lines += 'ATTACHED TO AN EXISTING WINWORD - did NOT call Quit'
}
[System.Runtime.InteropServices.Marshal]::ReleaseComObject($word) | Out-Null
$lines | Set-Content -Path $Log -Encoding UTF8
