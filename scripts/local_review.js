// Validate only the reviewed self-report formats. No network, storage or evaluation.
function inspectOrchidReport(text, baseline, length, update) {
  'use strict';
  const fail=hint=>{throw new Error(hint)};
  function require(value,hint='报告字段不完整或格式不符。请直接选择应用导出的 JSON。'){
    if(!value)fail(hint);
  }
  function keys(item,fields) {
    require(item!==null && typeof item==='object' && !Array.isArray(item));
    const list=fields.split(' ');
    require(Object.keys(item).length===list.length && list.every(k=>Object.prototype.hasOwnProperty.call(item,k)));
  }
  // App reports use only integer numbers and fixed keys. Reject duplicate
  // fields and non-integer tokens, including values rounded by JSON.parse.
  function parse(input){
    const parsed=JSON.parse(input);
    const tok=/"(?:[^"\\]|\\.)*"|[{}\[\],:]|-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?|true|false|null/g;
    let match,previous='',levels=[];
    while((match=tok.exec(input))!==null){
      const item=match[0];
      if(item==='{'||item==='[')levels.push(new Set());
      else if(item==='}'||item===']')levels.pop();
      else if(item===':'){
        const k=JSON.parse(previous),set=levels[levels.length-1];
        require(!set.has(k),'报告有重复字段。请重新导出。');
        set.add(k);
      }else if(/^-?\d/.test(item))require(/^(0|[1-9]\d*)$/.test(item) && Number.isSafeInteger(Number(item)));
      require(levels.length<=6);
      previous=item;
    }
    return parsed;
  }
  function components(data){
    keys(data,'schema build target components specs');
    require(length<16384);
    require(data.target==='device','请选择设备版组件报告，模拟器数据不能用于实机验收。');
    const expected=update && update.build===data.build?update:baseline;
    require(expected && data.build===expected.build,'构建编号不匹配。请使用与本页对应的设备版本。');
    const parts=['Orchid','AppKitShim','OrcCC','OrchidPlan'];
    keys(data.components,parts.join(' '));
    for(const part of parts){
      const item=data.components[part];
      keys(item,'ready text');
      require(item.ready===true,part+' 未载入。请核对主程序和内嵌框架的签名。');
      require(item.text===expected.components[part].text,part+' 的指令段与本页原包不符。请排查版本、重签设置或读取错误。');
    }
    keys(data.specs,'count digest');
    require(data.specs.count===132 && data.specs.digest===expected.specs.digest,
            '构建规则数量或摘要不符。请核对 8 个 Swift Build 资源包。');
    return 'Orchid 构建 '+expected.build+' 自报的 4 个指令段和 132 份规则均与对应设备 IPA 匹配。下一步可尝试运行 TrailStats 并打包 Orchard。';
  }
  function touch(data){
    keys(data,'schema system platform simulator pad classes preflight nested taps');
    require(length<=8192);
    require(data.platform===2 && data.simulator===false && data.pad===true,
            '需要来自 iPad 设备版的 Orchid Check 报告。模拟器记录不能用于验收。');
    require(typeof data.system==='string' && /^\d{1,3}\.\d{1,3}\.\d{1,3}$/.test(data.system) && parseInt(data.system,10)>=17);
    const c=data.classes,p=data.preflight,n=data.nested;
    keys(c,'UIApplication NSApplication NSAlert IDEApplication NSOpenPanel UIViewController');
    keys(p,'UIKit Foundation AppKit AppKitC ServiceManagement absent');
    keys(n,'OrchidOne OrchidTwo');
    require([...Object.values(c),...Object.values(p)].every(k=>typeof k==='boolean'));
    require(c.UIApplication && c.UIViewController && p.UIKit && p.Foundation && !p.absent,'系统框架的对照检查未通过。');
    for(const key of ['OrchidOne','OrchidTwo'])require(n[key]==='pass',key+' 未通过。请检查框架是否齐全，是否已和主程序一起签名。');
    require(Number.isSafeInteger(data.taps) && data.taps>=3 && data.taps<=100000,'请在小包内点“触摸测试”至少三次，然后重新选择报告。');
    return 'Orchid Check 自报两套小框架均已执行，触摸测试达到三次。可继续试装主编辑器。';
  }
  function plan(data){
    keys(data,'schema environment system platform recorded passed attempt');
    require(data.environment==='device' && data.platform===2,'请选择设备版的 OrchidBuild 报告。');
    require(typeof data.system==='string' && /^\d{2}\.\d+(\.\d+)?$/.test(data.system) && parseInt(data.system,10)>=18);
    require(Number.isSafeInteger(data.attempt) && data.attempt>0 && data.passed===true,'构建服务自检未完成。');
    const items=data.recorded;
    require(Array.isArray(items) && items.length===17 && items.every(s=>typeof s==='string' && s.length<256 && !/[\r\n/]/.test(s)));
    const sequence=['SWB_PIF_READY device 12 1 4','SWB_LIVE device 0','SWB_SESSION_OPEN device 1',
      'SWB_TOOLCHAIN device org.localtest.orchid.aggregate metadata-only','SWB_PIF_ACCEPTED device',
      'SWB_WORKSPACE device T1=Model,T2=Views,T3=Orchard,T4=Unused',/^SWB_CLOSURE device T[123],T[123],T[123]$/,
      'SWB_SETTING device TARGET_NAME=Orchard','SWB_REGISTRY device orchid orchid1.0'];
    for(const mode of ['description','aggregate']){
      sequence.push(new RegExp('^SWB_DESCRIPTION device '+mode+' [a-f0-9]{32}$'),'SWB_COMPLETED '+mode+' ok',
         new RegExp('^SWB_OP device '+mode+' succeeded events=[1-9][0-9]* tasks=[1-9][0-9]*$'));
    }
    sequence.push('SWB_SESSION_CLOSED device 0','SWB_PLAN_PASS device in-process');
    require(sequence.every((value,index)=>typeof value==='string'?value===items[index]:value.test(items[index])) &&
            items[6].split(' ')[2].split(',').sort().join(',')==='T1,T2,T3','构建服务的依赖图或会话记录有差异。');
    return 'OrchidBuild 自报的 17 项构建事件顺序和依赖关系正确。该检查仅覆盖进程内的构建服务。';
  }
  try{
    require(typeof text==='string' && length>0 && length<=65536 && text.length<=65536,'仅接受 64 KiB 以内的应用报告。');
    const data=parse(text);
    require(data && data.schema===1);
    const hint='components' in data?components(data):'nested' in data?touch(data):plan(data);
    return {ok:true,hint};
  }catch(error){
    return {ok:false,hint:error instanceof Error && error.constructor===Error?error.message:'无法解析报告。请使用应用导出的原始 UTF-8 JSON。'};
  }
}
// Compare the bytes of a small exported sample without unpacking or running it.
async function inspectOrchidExport(file,samples,api=globalThis.crypto){
  const fail=hint=>({ok:false,hint});
  if(!file || !/\.(ipa|wasm)$/i.test(file.name)||file.size<1||file.size>8388608)
    return fail('请选择不超过 8 MiB 的示例 IPA 或 WASM 文件。主编辑器安装包请用外部校验清单核对。');
  if(!api || !api.subtle)
    return fail('此浏览器无法在本页计算 SHA-256。请在本机 Edge 或 Chrome 中打开离线文件。');
  const ext=file.name.slice(file.name.lastIndexOf('.')).toLowerCase();
  const raw=await file.arrayBuffer();
  if(raw.byteLength!==file.size)return fail('文件读取不完整，请重新导出。');
  const bytes=new Uint8Array(await api.subtle.digest('SHA-256',raw));
  const sha=Array.from(bytes,n=>n.toString(16).padStart(2,'0')).join('');
  const hit=samples.find(s=>s.ext===ext && s.size===file.size && s.sha===sha);
  const hint=hit?'与实测示例逐字节匹配。'+hit.name+'。':
    '与四份示例都不匹配。请检查是否是原始导出、是否更改过源码或签过名。不同的结果不一定表示故障。';
  return {ok:!!hit,hint:hint+' SHA-256　'+sha};
}
// Only exact originals are matched here. The offline Python tool also accepts reordered JSON.
async function inspectInkDocuments(files,expected,api=globalThis.crypto){
  const fail=hint=>({ok:false,hint});
  const names=Object.keys(expected);
  if(!files || files.length!==5 || names.length!==5)
    return fail('请同时选择三份 JSON 和两份 RGBA 文稿，共五个原始文件。');
  const byName=new Map(Array.from(files,f=>[f.name,f]));
  if(byName.size!==5 || !names.every(n=>byName.has(n)))
    return fail('文件名或数量不符。请使用 Orchid Ink 生成的五份原始文稿，不要改名。');
  if(!api || !api.subtle)return fail('此浏览器无法在本页计算 SHA-256，请在本机 Edge 或 Chrome 中打开。');
  const differences=[];
  for(const name of names){
    const file=byName.get(name);
    const info=expected[name];
    if(file.size!==info.size || file.size<1 || file.size>1075200){
      differences.push(name);
      continue;
    }
    const raw=await file.arrayBuffer();
    if(raw.byteLength!==info.size)return fail('文稿读取不完整，请重新复制。');
    const hash=new Uint8Array(await api.subtle.digest('SHA-256',raw));
    const sha=Array.from(hash,n=>n.toString(16).padStart(2,'0')).join('');
    if(sha!==info.sha)differences.push(name);
  }
  if(differences.length)return fail(differences.join('、')+' 与对照不同。请保留原件，检查操作顺序并用随包的 compare_ink.py 复核。');
  return {ok:true,hint:'五份文稿逐字节一致。42 → 49 → 42 的操作顺序符合预期，两帧共 537,600 个像素与 Mac 对照相同。文稿无法证明设备来源。'};
}
if(typeof module!=='undefined' && module.exports){
  module.exports=inspectOrchidReport;
  module.exports.sample=inspectOrchidExport;
  module.exports.ink=inspectInkDocuments;
}
