// Copie le site (../ihm) dans www/ pour Cordova et y branche cordova.js + config.js.
// Lancer avant chaque construction : node preparer.js
const fs = require('fs');
const path = require('path');

const ici = __dirname;
const ihm = path.join(ici, '..', 'ihm');
const www = path.join(ici, 'www');

fs.rmSync(www, { recursive: true, force: true });
fs.mkdirSync(path.join(www, 'icons'), { recursive: true });

fs.copyFileSync(path.join(ihm, 'favicon.svg'), path.join(www, 'favicon.svg'));
for (const f of fs.readdirSync(path.join(ihm, 'icons'))) {
  if (f.endsWith('.png')) fs.copyFileSync(path.join(ihm, 'icons', f), path.join(www, 'icons', f));
}
const img = path.join(ihm, 'img');
if (fs.existsSync(img)) {
  fs.mkdirSync(path.join(www, 'img'), { recursive: true });
  for (const f of fs.readdirSync(img)) {
    if (/\.(jpe?g|png)$/i.test(f)) fs.copyFileSync(path.join(img, f), path.join(www, 'img', f));
  }
}
fs.copyFileSync(path.join(ici, 'src', 'config.js'), path.join(www, 'config.js'));

let page = fs.readFileSync(path.join(ihm, 'index.html'), 'utf8');
page = page
  .replace('<link rel="manifest" href="/manifest.webmanifest">\n', '')   // pas de PWA dans l'application
  .replace('</head>', '<script src="cordova.js"></script>\n<script src="config.js"></script>\n</head>');
if (!page.includes('src="config.js"')) throw new Error('index.html : balise </head> introuvable');
fs.writeFileSync(path.join(www, 'index.html'), page);

console.log('www/ prêt :', fs.readdirSync(www).join(', '));
