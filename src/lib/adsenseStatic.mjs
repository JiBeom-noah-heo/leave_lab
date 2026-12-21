// public/**/*.html(순수 HTML 계산기)은 Base.astro를 거치지 않아서 애드센스 스크립트가 들어가지 않는다.
// 빌드가 끝난 뒤 dist/에 복사된 그 파일들의 </head> 앞에 Base.astro와 같은 스크립트를 한 번 넣는다.
// PUBLIC_ADSENSE_CLIENT가 없으면 아무것도 하지 않는다(로컬 개발·미리보기 빌드).
import { readdirSync, readFileSync, writeFileSync, existsSync } from 'node:fs';
import { join, relative } from 'node:path';
import { fileURLToPath } from 'node:url';

function htmlFiles(dir) {
  return readdirSync(dir, { withFileTypes: true }).flatMap(e => {
    const p = join(dir, e.name);
    return e.isDirectory() ? htmlFiles(p) : e.name.endsWith('.html') ? [p] : [];
  });
}

export default function adsenseStatic(client) {
  return {
    name: 'adsense-static-html',
    hooks: {
      'astro:build:done': ({ dir, logger }) => {
        if (!client) return;
        const out = fileURLToPath(dir);
        const pub = fileURLToPath(new URL('../../public/', import.meta.url));
        const tag = `<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=${client}" crossorigin="anonymous"></script>`;
        let n = 0;
        for (const src of htmlFiles(pub)) {
          const target = join(out, relative(pub, src));
          if (!existsSync(target)) continue;
          const html = readFileSync(target, 'utf-8');
          if (html.includes('pagead/js/adsbygoogle.js') || !html.includes('</head>')) continue;
          writeFileSync(target, html.replace('</head>', `${tag}\n</head>`));
          n++;
        }
        logger.info(`애드센스 스크립트를 정적 HTML ${n}개에 넣음`);
      },
    },
  };
}
