$ErrorActionPreference = 'Stop'
$Hb = 'D:\qoderproject\qiansai\dist\ab_hb2.txt'
Set-Content -Path $Hb -Value ('start ' + (Get-Date -Format 'HH:mm:ss')) -Encoding UTF8
function Step($m) { Add-Content -Path $Hb -Value ((Get-Date -Format 'HH:mm:ss') + '  ' + $m) -Encoding UTF8 }

$src = 'D:\qoderproject\qiansai\report\_ab_src.docx'
$dst = 'D:\qoderproject\qiansai\report\_ab_out2.pdf'
if (Test-Path $dst) { Remove-Item $dst -Force }

$word = New-Object -ComObject Word.Application
$word.Visible = $false
$word.DisplayAlerts = 0
Step 'B: 全新 Word 实例'
$doc = $word.Documents.Open($src, $false, $true, $false)
Step ('B: 打开完成，页数=' + $doc.ComputeStatistics(2))
$doc.SaveAs2($dst, 17)
Step ('B: SaveAs2 返回，存在=' + (Test-Path $dst))
$doc.Close($false)
$word.Quit()
Step 'B: 收尾完成'
