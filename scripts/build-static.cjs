const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const root = path.join(__dirname, '..');
const output = path.join(root, 'public');
fs.mkdirSync(output, { recursive: true });
for (const file of ['index.html', 'styles.css', 'script.js', 'rig.js', 'assets', 'sitemap.xml', 'robots.txt']) {
  fs.cpSync(path.join(root, file), path.join(output, file), { recursive: true });
}

// Static Estonian and English pages, so search engines and link previews get real text.
const site = 'https://www.valentinashestero.ee';
const source = fs.readFileSync(path.join(root, 'script.js'), 'utf8');
const html = fs.readFileSync(path.join(root, 'index.html'), 'utf8');
const block = source.slice(source.indexOf('const I18N = {'), source.indexOf('// /et and /en are separate pages'));
const I18N = vm.runInNewContext(block.replace('const I18N =', 'globalThis.I18N =') + '; globalThis.I18N');
const attr = value => value.replace(/&/g, '&amp;').replace(/"/g, '&quot;');
const text = value => value.replace(/&/g, '&amp;').replace(/</g, '&lt;');
for (const [lang, locale] of [['et', 'et_EE'], ['en', 'en_US']]) {
  const dict = I18N[lang];
  const page = html
    .replace('<html lang="ru"', `<html lang="${lang}"`)
    .replace(/<title>.*?<\/title>/, () => `<title>${text(dict.__doc)}</title>`)
    .replace(/(<meta (?:name="description"|property="og:description") content=")[^"]*/g, (_, start) => start + attr(dict.__desc))
    .replace(/(<meta property="og:title" content=")[^"]*/, (_, start) => start + attr(dict.__doc))
    .replace('content="ru_RU"', `content="${locale}"`)
    .replace(`rel="canonical" href="${site}/"`, `rel="canonical" href="${site}/${lang}"`)
    .replace(`property="og:url" content="${site}/"`, `property="og:url" content="${site}/${lang}"`)
    .replace(/alt="[^"]*" data-i18n-alt="(\w+)"/g, (_, key) => `alt="${attr(dict[key])}" data-i18n-alt="${key}"`)
    .replace(/(<(\w+)\b[^>]*\sdata-i18n(-html)?="(\w+)"[^>]*>)[\s\S]*?(<\/\2>)/g, (match, open, tag, isHtml, key, end) =>
      dict[key] == null ? match : open + (isHtml ? dict[key] : text(dict[key])) + end);
  fs.writeFileSync(path.join(output, `${lang}.html`), page);
}
console.log('Static site copied to public/. Server code is not included.');
