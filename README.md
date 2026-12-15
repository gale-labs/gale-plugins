# gale-plugins

[WorkBuddy AI setup and testing / WorkBuddy AI 配置与测试](docs/workbuddy-provider.md)

Official and curated community plugin registry for [Gale](https://github.com/gale-labs/gale).

- **`main` branch**: `registry.json`, `packages/<id>/` (`gale.json` + `index.mjs`), `scripts/dist.mjs`, `scripts/tagged.mjs`, GitHub Actions.
- **`dist` branch**: `index.json`, `registry.json`, `tagged.json`, `files/<id>/*` (mirrored byte-for-byte via jsDelivr: `https://cdn.jsdelivr.net/gh/gale-labs/gale-plugins@dist/index.json`).

---

## 3-Minute Plugin Publishing Guide

### Option 1: Submit a PR to `gale-plugins` (Recommended — one-click install, China mirror & online updates)

1. Create `packages/<plugin-id>/` containing at least `gale.json` and `index.mjs`:

   **`packages/my-plugin/gale.json`**
   ```json
   {
     "id": "my-plugin",
     "name": "My Plugin",
     "entry": "index.mjs",
     "hooks": ["beforeRequest"]
   }
   ```

   **`packages/my-plugin/index.mjs`**
   ```js
   export function beforeRequest(body, context, state, options) {
     return body;
   }
   ```

2. Add an entry to `registry.json`:
   ```json
   {
     "id": "my-plugin",
     "name": "My Plugin",
     "kind": "middleware",
     "version": "0.1.0",
     "source": "community",
     "official": false,
     "url": "https://github.com/yourname/my-plugin",
     "summary": {
       "en": "Short English description",
       "zh": "简短中文说明"
     }
   }
   ```

3. Open a Pull Request against `main`. Once merged, `dist.yml` automatically computes SHA-256 / SHA-512 hashes and publishes `files/<plugin-id>/*` + `index.json` to the `dist` branch (immediately available in Gale's Plugin Marketplace and via jsDelivr).

### Option 2: Self-hosted GitHub Repo (Discovery via Topic)

1. Host your plugin (`gale.json` + `index.mjs`) in a public GitHub repository.
2. Add the **`gale-plugin`** topic to your repository.
3. `tagged.yml` refreshes `tagged.json` every 30 minutes so users can discover your plugin in Gale.
