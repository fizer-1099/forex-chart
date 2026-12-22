// بررسی سینتکس همه‌ی اسکریپت‌های داخلی index.html (بدون اجرا)
const fs = require('fs'), vm = require('vm');
const html = fs.readFileSync(process.argv[2] || 'app/index.html', 'utf8');
const re = /<script(?![^>]*\bsrc=)[^>]*>([\s\S]*?)<\/script>/g;
let m, n = 0, bad = 0;
while ((m = re.exec(html))) {
  n++;
  try { new vm.Script(m[1], { filename: 'inline-' + n + '.js' }); }
  catch (e) { bad++; console.error('inline script #' + n + ': ' + e.message); }
}
console.log(n + ' inline scripts checked, ' + bad + ' with errors');
process.exit(bad ? 1 : 0);
