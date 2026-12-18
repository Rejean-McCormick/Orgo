// Fixture only: no application code runs before the parent attaches the job.
const fs = require('node:fs');
const byte = Buffer.alloc(1);
if (fs.readSync(0, byte, 0, 1, null) !== 1 || byte[0] !== 71) process.exit(91);
