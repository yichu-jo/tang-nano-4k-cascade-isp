// Generates cam/ov5640_regs_rom.v (synchronous-read 512x24 ROM) from the proven
// alebal register table, whose entries are `assign cfg_data_reg[i] = {24'hRRRRVV};`
const fs = require('fs');
const path = require('path');
const src = fs.readFileSync(path.join(__dirname, 'src', 'ov5640', 'ov5640_cfg.v'), 'utf8');

const re = /cfg_data_reg\[(\d+)\]\s*=\s*\{24'h([0-9a-fA-F]{6})\}/g;
const map = new Map();
let m;
while ((m = re.exec(src))) map.set(Number(m[1]), m[2].toUpperCase());
const n = map.size;
for (let i = 0; i < n; i++) {
  if (!map.has(i)) throw new Error('missing entry ' + i);
}
// The source table leaves 0x3008 at 0x02 (power down / standby), so streaming never
// actually starts. Append the stream-on write.
map.set(n, '300800');

const DEPTH = 512;
const TOTAL = n + 1;  // includes the appended stream-on write
let out = `// OV5640 register table: ${TOTAL} entries of {addr[15:0], data[7:0]}, read one per SCCB write.\n`;
out += `// Kept in a synchronous ROM so the table costs BSRAM instead of ~2k LUT4.\n`;
out += `module ov5640_regs_rom (\n`;
out += `    input  wire        clk,\n`;
out += `    input  wire [8:0]  addr,\n`;
out += `    output reg [23:0]  q\n`;
out += `);\n\n`;
out += `  localparam [8:0] REG_NUM = 9'd${TOTAL};\n\n`;
out += `  reg [23:0] mem [0:${DEPTH - 1}];\n\n`;
out += `  initial begin\n`;
for (let i = 0; i < DEPTH; i++) out += `    mem[${i}] = 24'h${map.has(i) ? map.get(i) : 'FFFFFF'};\n`;
out += `  end\n\n`;
out += `  always @(posedge clk) q <= mem[addr];\n\n`;
out += `endmodule\n`;

fs.writeFileSync(path.join(__dirname, 'src', 'cam', 'ov5640_regs_rom.v'), out);
console.log(`entries=${TOTAL} depth=${DEPTH} -> cam/ov5640_regs_rom.v`);
