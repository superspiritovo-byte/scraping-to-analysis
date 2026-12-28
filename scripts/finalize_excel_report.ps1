# 用本机 Excel 补充原生透视表、重算公式并核对缓存值。
$ErrorActionPreference = 'Stop'
$output = Join-Path (Get-Location) 'outputs/resume-evidence'
$file = Join-Path $output '商品数据分析.xlsx'
$workingFile = Join-Path ([IO.Path]::GetTempPath()) ('report-' + [guid]::NewGuid().ToString() + '.xlsx')
Copy-Item -LiteralPath $file -Destination $workingFile
$excel = $null
$book = $null
try {
    $excel = New-Object -ComObject Excel.Application
    $excel.Visible = $false
    $excel.DisplayAlerts = $false
    $book = $excel.Workbooks.Open($workingFile)
    $source = $book.Worksheets.Item('清洗明细')
    $target = $book.Worksheets.Item('数据透视')
    $cache = $book.PivotCaches().Create(1, "'清洗明细'!R5C1:R55C9")
    $cache.RefreshOnFileOpen = $true
    $pivot = $cache.CreatePivotTable($target.Range('A5'), 'PriceBandPivot')
    $pivot.PivotFields('价格区间').Orientation = 1
    $pivot.AddDataField($pivot.PivotFields('编号'), '商品数量', -4112) | Out-Null
    $pivot.AddDataField($pivot.PivotFields('页面展示价格（元）'), '平均展示价', -4106).NumberFormat = '#,##0.00'
    $pivot.AddDataField($pivot.PivotFields('页面展示价格（元）'), '最低展示价', -4139).NumberFormat = '#,##0.00'
    $pivot.AddDataField($pivot.PivotFields('页面展示价格（元）'), '最高展示价', -4136).NumberFormat = '#,##0.00'
    $pivot.TableStyle2 = 'PivotStyleMedium9'
    $second = $cache.CreatePivotTable($target.Range('A16'), 'PriceNotePivot')
    $second.PivotFields('价格说明').Orientation = 1
    $second.AddDataField($second.PivotFields('编号'), '商品数量', -4112) | Out-Null
    $second.AddDataField($second.PivotFields('页面展示价格（元）'), '平均展示价', -4106).NumberFormat = '#,##0.00'
    $second.TableStyle2 = 'PivotStyleMedium9'
    $target.Range('A25:E27').Merge()
    $target.Range('A25').Value2 = '原生透视表：点击表内单元格可调整字段。刷新只更新现有清洗明细范围，新增行时需扩展原始数据、清洗公式和核对范围。'
    $target.Range('A25:E27').WrapText = $true
    $book.RefreshAll()
    $excel.CalculateFullRebuild()
    $checks = $book.Worksheets.Item('函数核对')
    foreach ($r in @(6,7,8,9,10,11,12,17,18,19,20)) {
        if ($checks.Cells.Item($r,4).Text -ne '通过') { throw "公式核对未通过：D$r" }
    }
    if ($book.Worksheets.Item('分析看板').Range('A6').Value2 -ne 50) { throw '样本总数错误' }
    foreach ($sheet in $book.Worksheets) {
        foreach ($cell in $sheet.UsedRange.Cells) {
            if ($cell.Text -match '^#(REF!|DIV/0!|VALUE!|NAME\?|N/A|NUM!|SPILL!|CALC!)$') { throw "公式错误：$($sheet.Name)!$($cell.Address())" }
        }
    }
    foreach ($sheet in $book.Worksheets) {
        $sheet.Range('A1:L2').UnMerge()
        $sheet.Range('A1:L2').Merge()
        $sheet.Range('A1').Value2 = $sheet.Name
        $sheet.Range('A1:L2').Interior.Color = 5051925
        $sheet.Range('A1:L2').Font.Color = 16777215
        $sheet.Range('A1:L2').Font.Size = 20
    }
    $book.Worksheets.Item('分析看板').Activate()
    $excel.ActiveWindow.Zoom = 85
    $book.Save()
    $book.Close($false)
    $excel.Quit()
    [Runtime.InteropServices.Marshal]::ReleaseComObject($excel) | Out-Null
    $excel = New-Object -ComObject Excel.Application
    $excel.Visible = $false
    $excel.DisplayAlerts = $false
    $book = $excel.Workbooks.Open($workingFile)
    Start-Sleep -Seconds 2
    # 文件重新打开时 Excel 可能正在刷新透视缓存，等待其完成。
    $pivotCount = $null
    for ($attempt = 0; $attempt -lt 15; $attempt++) {
        try { $pivotCount = $book.Worksheets.Item('数据透视').PivotTables().Count; break }
        catch [System.Runtime.InteropServices.COMException] { Start-Sleep -Milliseconds 1000 }
    }
    if ($pivotCount -ne 2) { throw '重新打开后原生透视表缺失或 Excel 未就绪' }
    $verification = [ordered]@{
        excel_version = $excel.Version
        pivot_tables = $pivotCount
        formula_checks_passed = 11
        sample_count = $book.Worksheets.Item('分析看板').Range('A6').Value2
        mean = $book.Worksheets.Item('分析看板').Range('B6').Value2
        median = $book.Worksheets.Item('分析看板').Range('C6').Value2
        note = '已在 Excel 重算、保存并重新打开验证；不包含在线淘宝采集验证。'
    }
    $verification | ConvertTo-Json | Set-Content -Encoding UTF8 (Join-Path $output 'verification.json')
    $verification | ConvertTo-Json
    Copy-Item -LiteralPath $workingFile -Destination $file -Force
} finally {
    if ($book) { $book.Close($false); [Runtime.InteropServices.Marshal]::ReleaseComObject($book) | Out-Null }
    if ($excel) { $excel.Quit(); [Runtime.InteropServices.Marshal]::ReleaseComObject($excel) | Out-Null }
}
