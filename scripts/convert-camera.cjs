// Run after Blender's render_web.py. Requires the project's sharp dependency.
// R8_FRAMES=blender/r8v2-frames converts the v2 renders from create_r8_v2.py.
const fs = require('node:fs');
const path = require('node:path');
const sharp = require('sharp');
const root = path.resolve(__dirname, '..');

// The shadow catcher writes pure-black pixels with partial alpha. Keep the contact shadow
// under the camera, drop the faint haze, and fade it out radially so it never meets the
// frame border (which would show a rectangle on the page). Camera pixels are untouched.
function shapeShadow(px, width, height) {
  for (let y = 0; y < height; y++) {
    for (let x = 0; x < width; x++) {
      const i = (y * width + x) * 4;
      const a = px[i + 3];
      if (a === 0 || a >= 250 || Math.max(px[i], px[i + 1], px[i + 2]) > 3) continue;
      const d = Math.hypot(x / width - 0.5, (y / height - 0.55) * 1.15);
      const t = Math.min(1, Math.max(0, (0.48 - d) / 0.14));
      px[i + 3] = Math.round(Math.max(0, a - 16) * (255 / 239) * t * t * (3 - 2 * t));
    }
  }
  return px;
}

(async () => {
  const output = path.join(root, 'assets/camera');
  fs.mkdirSync(output, { recursive: true });
  for (let i = 0; i < 80; i++) {
    const name = `r8_${String(i).padStart(4, '0')}`;
    const input = path.join(root, process.env.R8_FRAMES || 'blender/r8-web-frames', name + '.png');
    const { data, info } = await sharp(input).ensureAlpha().raw().toBuffer({ resolveWithObject: true });
    const raw = { raw: { width: info.width, height: info.height, channels: 4 } };
    const shaped = shapeShadow(data, info.width, info.height);
    await sharp(shaped, raw)
      .webp({ quality: 90, alphaQuality: 100, effort: 5 })
      .toFile(path.join(output, name + '.webp'));
    await sharp(shaped, raw).resize(640)
      .webp({ quality: 87, alphaQuality: 100, effort: 5 })
      .toFile(path.join(output, name.replace('r8_', 'r8-mobile_') + '.webp'));
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
