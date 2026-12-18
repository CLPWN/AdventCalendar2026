import { once } from 'node:events';
import { readFile } from 'node:fs/promises';
import { createServer } from 'node:http';
import { resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

export async function startServer() {
  const html = await readFile(new URL('./index.html', import.meta.url));
  const host = '127.0.0.1';
  const server = createServer((request, response) => {
    if (request.url === '/') {
      response.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8' });
      response.end(html);
      return;
    }

    response.writeHead(request.url === '/favicon.ico' ? 204 : 404);
    response.end();
  });

  const listening = once(server, 'listening');
  server.listen(0, host);
  await listening;

  return {
    url: `http://${host}:${server.address().port}/`,
    close: () => new Promise((done, fail) => {
      server.close((error) => error ? fail(error) : done());
    }),
  };
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const server = await startServer();
  console.log(server.url);
  for (const signal of ['SIGINT', 'SIGTERM']) {
    process.once(signal, () => server.close());
  }
}
