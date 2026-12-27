// Portable HTML for private use. No cached data, server settings or tokens are embedded.
const fs = require('node:fs');
const path = require('node:path');
const read = name => fs.readFileSync(path.join(__dirname, '../app', name), 'utf8');
const inline = source => '<script>' + source.replace(/<\/script/gi, '<\\/script') + '</script>';
const license = read('LICENSE-lightweight-charts.txt');
const html = read('index.html')
  .replace('<link rel="manifest" href="manifest.webmanifest">','')
  .replace('<link rel="apple-touch-icon" href="icon-192.png">','')
  .replace('<script src="config.js"></script>', () => inline("window.SERVER='';window.FX_PORTABLE=true;"))
  .replace('<script src="lw.js"></script>', () => inline(read('lw.js')))
  .replace('<script src="pro82.js"></script>', () => inline(read('pro82.js')))
  .replace('<script src="pro81.js"></script>', () => inline(read('pro81.js')))
  .replace('</body>', () => '<script type="text/plain" id="lightweight-charts-license">'+license+'</script>\n</body>');
if (/<script src=/.test(html) || !html.includes('TradingView Lightweight Charts')) throw Error('Missing local assets');
fs.writeFileSync(process.argv[2] || 'ForexChart-v84.html', html);
