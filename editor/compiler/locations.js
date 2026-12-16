// Swift frontend reports one-based UTF-8 byte columns. The editor uses UTF-16.
// Ignore plugin buffers and invalid coordinates instead of guessing a destination.
const encoder=new TextEncoder(),decoder=new TextDecoder("utf-8",{fatal:true});
export function diagnosticChoices(files,diagnostics) {
  const out=[],seen=new Set(),cache=new Map();
  for(const d of diagnostics) {
    if (out.length>=40) break;
    const f=files.find(x=>x.filename===d.file);
    if(!f || !Number.isInteger(d.line) || !Number.isInteger(d.column) || d.line<1 || d.column<1)continue;
    if(!cache.has(f)) {
      const lines=f.content.split('\n');
      const positions=[0];
      for (const s of lines) positions.push(positions.at(-1)+s.length+1);
      cache.set(f,{lines,positions});
    }
    const {lines,positions}=cache.get(f);
    if (d.line>lines.length)continue;
    const line=lines[d.line-1],bytes=encoder.encode(line),offset=d.column-1;
    if(offset>bytes.length)continue;
    let column;
    try { column=decoder.decode(bytes.subarray(0,offset)).length; }catch{continue;}
    const start=positions[d.line-1]+column;
    const length=line.slice(column).match(/^[\p{Letter}\p{Number}_]+|^./u)?.[0].length || 0;
    const key=d.file+':'+start;
    if (seen.has(key))continue;
    seen.add(key);
    const userFile=f.path||d.file;
    const title=userFile+':'+d.line+':'+(column+1)+'   '+d.severity;
    out.push({title,file:d.file,line:d.line,column:column+1,start,length});
  }
  return out;
}
