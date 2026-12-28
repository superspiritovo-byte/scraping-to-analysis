$ErrorActionPreference = 'Stop'
$excel = $null
$book = $null
try {
    $excel = New-Object -ComObject Excel.Application
    $excel.Visible = $false
    $excel.DisplayAlerts = $false
    # 在副本上测试，避免 OneDrive/Excel 自动保存影响正式交付。
    $testFile = Join-Path (Get-Location) '.work/excel/interaction-test.xlsx'
    Copy-Item -LiteralPath (Join-Path (Get-Location) 'outputs/resume-evidence/商品数据分析.xlsx') -Destination $testFile -Force
    $book = $excel.Workbooks.Open($testFile)
    try { $book.AutoSaveOn = $false } catch { }
    Start-Sleep -Seconds 2
    $checks = $book.Worksheets.Item('函数核对')
    $checks.Range('A24').Value2 = 29
    $excel.CalculateFullRebuild()
    if ($checks.Range('C24').Value2 -ne 945) { throw '编号查找未更新' }
    $source = $book.Worksheets.Item('原始样本')
    $source.Range('C6').Value2 = 1000
    $excel.CalculateFullRebuild()
    $dash = $book.Worksheets.Item('分析看板')
    if ($dash.Range('B10').Value2 -ne 17) { throw '价格区间计数未更新' }
    if ([math]::Abs($dash.Range('B6').Value2 - 4871.371) -gt 0.000001) { throw '均价未更新' }
    if ($checks.Range('D7').Text -ne '需核查') { throw '独立基准核对未识别改动' }
    $book.RefreshAll()
    $excel.CalculateFullRebuild()
    $p = $book.Worksheets.Item('数据透视').PivotTables('PriceBandPivot')
    $found = $false
    foreach ($row in $p.TableRange1.Rows) {
        if ($row.Cells.Item(1,1).Text -eq '低于3000') {
            if ($row.Cells.Item(1,2).Value2 -ne 17) { throw '透视表刷新未更新' }
            $found = $true
        }
    }
    if (-not $found) { throw '透视区间未找到' }
    Write-Output 'PASS: INDEX/MATCH lookup, formula recalculation, independent baseline detection, native pivot refresh.'
} finally {
    # 所有变更只用于测试，不保存，原始交付保持不变。
    if ($book) { $book.Close($false); [Runtime.InteropServices.Marshal]::ReleaseComObject($book) | Out-Null }
    if ($excel) { $excel.Quit(); [Runtime.InteropServices.Marshal]::ReleaseComObject($excel) | Out-Null }
}
