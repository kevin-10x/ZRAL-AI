import test from 'node:test';
import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { createServer } from 'node:net';
import { setTimeout as delay } from 'node:timers/promises';

test('actual Node demo refuses all billing even with test configuration', async () => {
  const listener = createServer();
  await new Promise((resolve) => listener.listen(0, '127.0.0.1', resolve));
  const { port } = listener.address();
  await new Promise((resolve) => listener.close(resolve));
  const base = `http://127.0.0.1:${port}/api/v1`;
  const child = spawn(process.execPath, ['server.ts'], {
    cwd: new URL('../../', import.meta.url),
    env: {
      ...process.env, NODE_ENV: 'production', PORT: String(port), API_V1_PREFIX: '/api/v1',
      APP_ENV: 'billing-test', GEMINI_API_KEY: '', SECRET_KEY: 'synthetic-local-test-only-secret',
      PAYSTACK_BILLING_MODE: 'test', PAYSTACK_SECRET_KEY: 'sk_test_synthetic_no_provider_call',
      PAYSTACK_MONTHLY_AMOUNT_MINOR: '10000',
    },
    stdio: ['ignore', 'pipe', 'pipe'],
  });
  let output = '';
  child.stdout.on('data', (chunk) => { output += chunk.toString(); });
  child.stderr.on('data', (chunk) => { output += chunk.toString(); });
  try {
    let available = false;
    for (let attempt = 0; attempt < 60; attempt++) {
      if (child.exitCode !== null) break;
      try { available = (await fetch(base + '/health')).ok; } catch {}
      if (available) break;
      await delay(200);
    }
    assert.ok(available, output);
    const register = await fetch(base + '/auth/register', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ full_name: 'Synthetic Demo Owner', email: 'demo-billing@example.org', password: 'synthetic password example' }),
    });
    assert.equal(register.status, 201);
    const login = await fetch(base + '/auth/login', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email: 'demo-billing@example.org', password: 'synthetic password example' }),
    });
    assert.ok(login.ok);
    const token = (await login.json()).access_token;
    const headers = { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' };
    const workspaces = await (await fetch(base + '/workspaces', { headers })).json();
    const path = base + '/workspaces/' + workspaces[0].id + '/billing';
    assert.equal((await fetch(path)).status, 401);
    for (const [suffix, method] of [['', 'GET'], ['/checkout', 'POST'], ['/resume', 'POST'], ['/verify', 'POST']]) {
      const response = await fetch(path + suffix, { method, headers, ...(method === 'POST' ? { body: '{}' } : {}) });
      assert.equal(response.status, 503);
      assert.match((await response.json()).detail, /isolated PostgreSQL/);
    }
    const webhook = await fetch(base + '/billing/paystack/webhook', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' });
    assert.equal(webhook.status, 503);
  } finally {
    child.kill('SIGTERM');
    await Promise.race([new Promise((resolve) => child.once('exit', resolve)), delay(2500).then(() => child.kill('SIGKILL'))]);
  }
});
