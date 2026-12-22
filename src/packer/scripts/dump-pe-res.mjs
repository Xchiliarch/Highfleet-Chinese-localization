// scripts/dump-pe-res.mjs —— 诊断工具：解析 PE 资源目录，打印指定名称的资源条目
// 用法：node scripts/dump-pe-res.mjs <exe路径> [资源名，默认 NODE_SEA_BLOB]
import { readFileSync } from 'node:fs';

const file = process.argv[2];
const wanted = process.argv[3] ?? 'NODE_SEA_BLOB';
const b = readFileSync(file);

const u16 = (o) => b.readUInt16LE(o);
const u32 = (o) => b.readUInt32LE(o);

const eLfanew = u32(0x3c);
if (b.readUInt32LE(eLfanew) !== 0x00004550) throw new Error('不是 PE 文件');
const numSections = u16(eLfanew + 6);
const sizeOpt = u16(eLfanew + 20);
const magic = u16(eLfanew + 24); // 0x10B=PE32, 0x20B=PE32+
const dataDirOff = eLfanew + 24 + (magic === 0x20b ? 112 : 96);
const resRVA = u32(dataDirOff + 2 * 8); // 数据目录 index 2 = 资源表
const resSize = u32(dataDirOff + 2 * 8 + 4);

const sections = [];
const secOff = eLfanew + 24 + sizeOpt;
for (let i = 0; i < numSections; i++) {
  const o = secOff + i * 40;
  sections.push({
    name: b.toString('ascii', o, o + 8).replace(/\0+$/, ''),
    va: u32(o + 12),
    vs: u32(o + 8),
    raw: u32(o + 20),
  });
}
const rvaToFile = (rva) => {
  for (const s of sections) {
    if (rva >= s.va && rva < s.va + Math.max(s.vs, 0)) return rva - s.va + s.raw;
  }
  return null;
};

const rsrcFileOff = rvaToFile(resRVA);
if (rsrcFileOff == null) throw new Error('找不到 .rsrc 的文件偏移');
console.log(`资源目录: RVA=0x${resRVA.toString(16)} file=0x${rsrcFileOff.toString(16)} size=${resSize}`);

function dirEntries(off) {
  const nNamed = u16(off + 12);
  const nId = u16(off + 14);
  const out = [];
  for (let i = 0; i < nNamed + nId; i++) {
    const e = off + 16 + i * 8;
    const nameField = u32(e);
    const valueField = u32(e + 4);
    const isId = (nameField & 0x80000000) === 0;
    let name = isId ? String(nameField & 0xffff) : null;
    if (!isId) {
      const so = rsrcFileOff + (nameField & 0x7fffffff);
      const len = u16(so);
      name = b.toString('utf16le', so + 2, so + 2 + len * 2);
    }
    out.push({ name, isId, value: valueField });
  }
  return out;
}

let found = false;
for (const t of dirEntries(rsrcFileOff)) {
  if (t.isId && (t.name & 0xffff) !== 10) continue; // 只看 RT_RCDATA
  const typeStr = t.name & 0xffff === 10 ? 'RT_RCDATA(10)' : String(t.name);
  for (const n of dirEntries(rsrcFileOff + (t.value & 0x7fffffff))) {
    for (const lang of dirEntries(rsrcFileOff + (n.value & 0x7fffffff))) {
      const dataEntryOff = rsrcFileOff + (lang.value & 0x7fffffff);
      const dataRVA = u32(dataEntryOff);
      const size = u32(dataEntryOff + 4);
      const codePage = u32(dataEntryOff + 8);
      if (n.name === wanted) {
        found = true;
        console.log(`[命中] type=${typeStr} name=${n.name} lang=0x${lang.name} size=${size} dataRVA=0x${dataRVA.toString(16)} fileOff=${rvaToFile(dataRVA)}`);
        console.log('  blob 头 16 字节:', b.subarray(rvaToFile(dataRVA), rvaToFile(dataRVA) + 16).toString('hex'));
      } else {
        console.log(`[其他] type=${typeStr} name=${n.name} lang=0x${lang.name} size=${size}`);
      }
    }
  }
}
if (!found) console.log(`未在 RT_RCDATA 下找到名为 ${wanted} 的资源`);
