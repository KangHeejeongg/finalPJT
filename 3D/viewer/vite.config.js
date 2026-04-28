import fs from 'node:fs';
import path, { resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { defineConfig, loadEnv } from 'vite';

const __dirname = path.dirname(fileURLToPath(import.meta.url));

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, __dirname, '');
  const dataRoot = env.VITE_VIEWER_DATA_ROOT ?? env.THREE_D_PUBLIC_DATA_ROOT;
  const videoRoot = env.VITE_VIEWER_VIDEO_ROOT ?? env.THREE_D_PUBLIC_VIDEO_ROOT;

  return {
    plugins: [
      externalStaticPlugin('/data', dataRoot),
      externalStaticPlugin('/videos', videoRoot),
    ],
    server: {
      fs: {
        allow: [
          __dirname,
          ...(dataRoot ? [dataRoot] : []),
          ...(videoRoot ? [videoRoot] : []),
        ],
      },
    },
    build: {
      rollupOptions: {
        input: {
          main: resolve(__dirname, 'index.html'),
          compare: resolve(__dirname, 'compare.html'),
        },
      },
    },
  };
});

function externalStaticPlugin(urlPrefix, rootDir) {
  return {
    name: `external-static:${urlPrefix}`,
    configureServer(server) {
      if (!rootDir) {
        return;
      }

      const absoluteRoot = path.resolve(rootDir);

      server.middlewares.use((req, res, next) => {
        const requestUrl = req.url?.split('?')[0] ?? '';

        if (!requestUrl.startsWith(`${urlPrefix}/`) && requestUrl !== urlPrefix) {
          next();
          return;
        }

        const relativePath = decodeURIComponent(requestUrl.slice(urlPrefix.length));
        const filePath = path.resolve(absoluteRoot, `.${relativePath}`);
        const relativeToRoot = path.relative(absoluteRoot, filePath);

        if (relativeToRoot.startsWith('..') || path.isAbsolute(relativeToRoot)) {
          res.statusCode = 403;
          res.end('Forbidden');
          return;
        }

        fs.stat(filePath, (statError, stats) => {
          if (statError || !stats.isFile()) {
            next();
            return;
          }

          res.setHeader('Content-Type', contentTypeFor(filePath));
          fs.createReadStream(filePath).pipe(res);
        });
      });
    },
  };
}

function contentTypeFor(filePath) {
  const extension = path.extname(filePath).toLowerCase();

  if (extension === '.json') {
    return 'application/json; charset=utf-8';
  }

  if (extension === '.mp4') {
    return 'video/mp4';
  }

  if (extension === '.glb') {
    return 'model/gltf-binary';
  }

  return 'application/octet-stream';
}
