const fs = require("fs"),
  dirs = new Set();
for (const name of Object.keys(require("./meta.json").inputs)) {
  const dir = name.match(/^node_modules\/(?:@[^/]+\/)?[^/]+/);
  if (dir) dirs.add(dir[0]);
}
fs.writeFileSync(
  "../static/LICENSE-editor",
  [...dirs]
    .map((dir) => {
      const f = fs.readdirSync(dir).find((x) => /^license/i.test(x));
      if (!f) throw Error(dir);
      return dir + "\n" + fs.readFileSync(dir + "/" + f, "utf8");
    })
    .join("\n\n"),
);
