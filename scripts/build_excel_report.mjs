// 通过官方 artifact-tool 制作工作簿，再由 Excel 原生补充透视表。
import fs from 'node:fs/promises';
import path from 'node:path';
import {createRequire} from 'node:module';
const base=process.cwd();
const runtime=process.env.ARTIFACT_NODE_MODULES || path.join(process.env.USERPROFILE,'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules');
const require=createRequire(path.join(runtime,'_loader.cjs'));
const {Workbook,SpreadsheetFile}=require('@oai/artifact-tool');
const out=path.join(base,'outputs/resume-evidence');
const {rows,summary}=JSON.parse(await fs.readFile(path.join(out,'data.json'),'utf8'));
const wb=Workbook.create();
const names=['分析看板','函数核对','清洗明细','原始样本','数据透视'];
const sheets=Object.fromEntries(names.map(n=>[n,wb.worksheets.add(n)]));
for(const s of Object.values(sheets)){
  s.showGridLines=false;
  s.getRange('A1:L60').format.font.name='Microsoft YaHei';
  s.getRange('A1:L60').format.font.size=11;
  s.getRange('A1:L60').format.rowHeight=23;
}
function title(s,text,subtitle){
 s.mergeCells('A1:L2');s.getRange('A1').values=[[text]];
 s.getRange('A1:L2').format.fill='#15364D';s.getRange('A1:L2').format.font.color='#FFFFFF';s.getRange('A1:L2').format.font.size=21;
 s.mergeCells('A3:L3');s.getRange('A3').values=[[subtitle]];
 s.getRange('A3:L3').format.font.color='#536779';
}
function header(s,range){s.getRange(range).format.fill='#236E8A';s.getRange(range).format.font.color='#FFFFFF';s.getRange(range).format.font.bold=true;}
const raw=sheets['原始样本'];
title(raw,'原始商品样本','来源：taobao_laptops_50.csv，手动保存的淘宝搜索列表 HTML 离线解析；采集时间未记录，非实时行情。');
raw.getRange('A5:E55').values=[['编号','名称','页面展示价格（元）','价格说明','商品链接'],...rows];
raw.tables.add('A5:E55',true,'RawSamples');header(raw,'A5:E5');
raw.getRange('A:A').format.columnWidth=9;raw.getRange('B:B').format.columnWidth=65;raw.getRange('C:D').format.columnWidth=23;raw.getRange('E:E').format.columnWidth=48;
raw.getRange('C6:C55').setNumberFormat('#,##0.00');raw.freezePanes.freezeRows(5);
const clean=sheets['清洗明细'];
title(clean,'商品清洗与核查','原始数据保留；同名仅标记，不自动删除。价格有效性和字段空值独立核对。');
clean.getRange('A5:I5').values=[['编号','名称','页面展示价格（元）','价格说明','商品链接','价格区间','同名记录数','价格有效性','名称状态']];
for(let r=6;r<=55;r++){
 clean.getRange(`A${r}:I${r}`).formulas=[[
 `='原始样本'!A${r}`,`=TRIM('原始样本'!B${r})`,`='原始样本'!C${r}`,
 `=IF(TRIM('原始样本'!D${r})="","未标注",TRIM('原始样本'!D${r}))`,
 `=TRIM('原始样本'!E${r})`,
 `=IF(C${r}<3000,"低于3000",IF(C${r}<5000,"3000至不足5000",IF(C${r}<8000,"5000至不足8000","8000及以上")))`,
 `=COUNTIF($B$6:$B$55,B${r})`, `=IF(ISNUMBER(C${r}),IF(C${r}>=0,"有效","待核查"),"待核查")`,
 `=IF(B${r}="","待核查","完整")`]];
}
clean.tables.add('A5:I55',true,'CleanSamples');header(clean,'A5:I5');clean.freezePanes.freezeRows(5);
clean.getRange('A:A').format.columnWidth=9;clean.getRange('B:B').format.columnWidth=65;clean.getRange('C:D').format.columnWidth=23;clean.getRange('E:E').format.columnWidth=42;clean.getRange('F:I').format.columnWidth=22;clean.getRange('C6:C55').setNumberFormat('#,##0.00');
clean.getRange('G6:G55').conditionalFormats.add('cellIs',{operator:'greaterThan',formula:'1',format:{fill:'#FFF0D4'}});
const checks=sheets['函数核对'];title(checks,'Excel 函数与 pandas 独立核对','B 列由 Excel 计算；C 列为本次原始样本的 pandas 基准快照。更新源数据后需重新运行构建脚本更新基准。');
checks.getRange('A5:D5').values=[['核对项目','Excel 计算','pandas 基准','核对结果']];header(checks,'A5:D5');
const price="'清洗明细'!$C$6:$C$55";
const specs=[['商品数量',`COUNT(${price})`,summary.count],['平均展示价',`AVERAGE(${price})`,summary.mean],['中位展示价',`MEDIAN(${price})`,summary.median],['最低展示价',`MIN(${price})`,summary.min],['最高展示价',`MAX(${price})`,summary.max],['缺失价格说明',"COUNTBLANK('原始样本'!D6:D55)",summary.missing],['同名待核查记录数',"COUNTIF('清洗明细'!G6:G55,\">1\")",summary.duplicates]];
for(let i=0;i<specs.length;i++){const r=i+6;checks.getRange(`A${r}`).values=[[specs[i][0]]];checks.getRange(`B${r}`).formulas=[['='+specs[i][1]]];checks.getRange(`C${r}`).values=[[specs[i][2]]];checks.getRange(`D${r}`).formulas=[[`=IF(ABS(B${r}-C${r})<0.000001,"通过","需核查")`]];}
checks.getRange('A16:D16').values=[['价格区间','COUNTIFS 数量','pandas 基准','核对结果']];header(checks,'A16:D16');
const bands=['低于3000','3000至不足5000','5000至不足8000','8000及以上'];
const limits=[[0,3000],[3000,5000],[5000,8000],[8000,null]];
for(let i=0;i<4;i++){let r=17+i;checks.getRange(`A${r}`).values=[[bands[i]]];checks.getRange(`B${r}`).formulas=[[`=COUNTIFS(${price},">=${limits[i][0]}"${limits[i][1]===null?'':`,${price},"<${limits[i][1]}"`})`]];checks.getRange(`C${r}`).values=[[summary.bands[i]]];checks.getRange(`D${r}`).formulas=[[`=IF(B${r}=C${r},"通过","需核查")`]];}
checks.getRange('A23:D23').values=[['查找商品编号','查找结果：名称','查找结果：展示价','用途']];header(checks,'A23:D23');checks.getRange('A24').values=[[17]];
checks.getRange('B24').formulas=[["=INDEX('清洗明细'!B6:B55,MATCH(A24,'清洗明细'!A6:A55,0))"]];checks.getRange('C24').formulas=[["=INDEX('清洗明细'!C6:C55,MATCH(A24,'清洗明细'!A6:A55,0))"]];checks.getRange('D24').values=[['修改编号，核对商品明细']];
checks.getRange('A:A').format.columnWidth=30;checks.getRange('B:B').format.columnWidth=65;checks.getRange('C:D').format.columnWidth=24;checks.getRange('B7:C10').setNumberFormat('#,##0.00');checks.getRange('C24').setNumberFormat('#,##0.00');
const dash=sheets['分析看板'];title(dash,'笔记本商品样本分析','50 条搜索样本的页面展示价格；结果用于核查样本结构，不代表销量、市场份额或成交价。');dash.getRange('A:L').format.columnWidth=12;
dash.getRange('A5:F5').values=[['商品数量','平均展示价','中位展示价','最低展示价','最高展示价','未标注说明']];header(dash,'A5:F5');
dash.getRange('A6:F6').formulas=[[`=COUNT(${price})`,`=AVERAGE(${price})`,`=MEDIAN(${price})`,`=MIN(${price})`,`=MAX(${price})`,"=COUNTIF('清洗明细'!D6:D55,\"未标注\")"]];dash.getRange('B6:E6').setNumberFormat('#,##0.00');dash.getRange('A6:F6').format.font.size=15;dash.getRange('A6:F6').format.rowHeight=34;
dash.getRange('A9:D9').values=[['价格区间','样本数量','占比','平均展示价']];header(dash,'A9:D9');
for(let i=0;i<4;i++){const r=i+10;dash.getRange(`A${r}`).values=[[bands[i]]];dash.getRange(`B${r}:D${r}`).formulas=[[`=COUNTIF('清洗明细'!$F$6:$F$55,A${r})`,`=B${r}/$A$6`,`=AVERAGEIF('清洗明细'!$F$6:$F$55,A${r},${price})`]];}
dash.getRange('A:A').format.columnWidth=23;dash.getRange('B:F').format.columnWidth=17;dash.getRange('C10:C13').setNumberFormat('0.0%');dash.getRange('D10:D13').setNumberFormat('#,##0.00');
const chart=dash.charts.add('bar',dash.getRange('A9:B13'));chart.title='各价格区间样本数量';chart.setPosition('F9','M24');chart.series.items[0].fill='#236E8A';
dash.mergeCells('A16:E16');dash.getRange('A16').values=[['分析发现与下一步核查']];header(dash,'A16:E16');
const conclusions=[
'50 条样本中，低于 5000 元共 29 条，占 58%。',
'均价 5161.35 元，中位数 4063.50 元，均价高出 27.0%。',
'高价记录拉高均价，描述典型样本时应同时展示中位数。',
'缺失价格说明 4 条；同名待核查记录 2 条，均保留。',
'价格说明与配置不同：需核查同款配置及优惠口径后再比价。',
'样本非随机抽样；不据此推断市场需求、销量或品牌性价比。'];
conclusions.forEach((t,i)=>{let r=17+i*2;dash.mergeCells(`A${r}:E${r+1}`);dash.getRange(`A${r}`).values=[[t]];dash.getRange(`A${r}:E${r+1}`).format.wrapText=true;});
dash.mergeCells('A31:L32');dash.getRange('A31').values=[['使用：原始样本保留来源；清洗明细通过公式生成；函数核对可修改商品编号；数据透视页可在 Excel 中刷新并调整字段。']];dash.getRange('A31:L32').format.wrapText=true;
const pivot=sheets['数据透视'];title(pivot,'原生数据透视表','按价格区间与价格说明汇总；修改清洗明细后，在 Excel 中选择“数据 → 全部刷新”。');pivot.getRange('A:L').format.columnWidth=23;
await wb.recalculate();
console.log((await wb.inspect({kind:'region',sheetId:'函数核对',range:'A5:D12',maxChars:1500,tableMaxRows:8,tableMaxCols:4})).ndjson);
await (await SpreadsheetFile.exportXlsx(wb)).save(path.join(out,'商品数据分析.xlsx'));
await fs.writeFile(path.join(out,'dashboard-preview.png'),new Uint8Array(await (await wb.render({sheetName:'分析看板',range:'A1:M33',scale:1.5,format:'png'})).arrayBuffer()));
console.log('Workbook exported');
