'use strict';
// Fixed binary pipe protocol. Never emit input or exceptions. No filesystem/network I/O
// except stdin/stdout. No plaintext released until final() verifies the tag.
const fs = require('node:fs');
const crypto = require('node:crypto');
const LIMIT = 32 * 1024 * 1024;
try {
  const b = fs.readFileSync(0);
  if (b.length < 49 || b.length > LIMIT + 65536) throw new Error();
  const op = b[0], key = b.subarray(1,33), nonce = b.subarray(33,45);
  const n = b.readUInt32BE(45);
  if (n > 16384 || 49+n > b.length) throw new Error();
  const aad = b.subarray(49,49+n), data = b.subarray(49+n);
  let result;
  if (op === 1 && data.length <= LIMIT) {
    const cipher = crypto.createCipheriv('aes-256-gcm',key,nonce,{authTagLength:16});
    cipher.setAAD(aad);
    result = Buffer.concat([cipher.update(data),cipher.final(),cipher.getAuthTag()]);
  } else if (op === 2 && data.length >= 16 && data.length <= LIMIT+16) {
    const decipher = crypto.createDecipheriv('aes-256-gcm',key,nonce,{authTagLength:16});
    decipher.setAAD(aad);
    decipher.setAuthTag(data.subarray(data.length-16));
    const pending = decipher.update(data.subarray(0,data.length-16));
    result = Buffer.concat([pending,decipher.final()]);
  } else throw new Error();
  // Sync write with partial-write handling; avoids async stdout races on Windows.
  let offset=0;
  while(offset<result.length) {
    const count=fs.writeSync(1,result,offset,result.length-offset);
    if(count <= 0) throw new Error();
    offset+=count;
  }
} catch (_) {
  process.exitCode=1;
}
