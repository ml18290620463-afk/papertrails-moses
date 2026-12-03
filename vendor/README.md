# Three.js runtime

`three.module.min.js` is a minified copy of the checked-in `three.module.js`.
The page preloads and imports the same minified URL. The source, license notice,
exports, rendering settings and artwork are retained.

Regenerate after updating the source:

```sh
npx --yes esbuild@0.28.2 vendor/three.module.js --minify --format=esm --target=es2020 --outfile=vendor/three.module.min.js
```
