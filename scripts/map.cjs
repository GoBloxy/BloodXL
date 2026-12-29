const fs = require("node:fs");
const readline = require("node:readline");

// The fixture has one record per line and an unquoted first field.
// Compare the full serialized row, including any quoted commas.
async function scan(path, visit) {
  const lines = readline.createInterface({ input: fs.createReadStream(path), crlfDelay: Infinity });
  let header = true;
  for await (const line of lines) {
    if (!header) visit(line.slice(0, line.indexOf(",")), line);
    header = false;
  }
}

async function main() {
  const left = new Map();
  await scan("left.csv", (key, line) => left.set(key, line));
  await scan("right.csv", (key, line) => {
    const previous = left.get(key);
    if (previous === undefined) console.log("added", key);
    else if (previous !== line) console.log("changed", key);
    left.delete(key);
  });
  for (const key of left.keys()) console.log("removed", key);
}

main().catch(error => { console.error(error); process.exitCode = 1; });
