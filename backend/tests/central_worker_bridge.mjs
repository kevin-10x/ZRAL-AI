// Optional test bridge only: execute the exact supplied central Worker handler
// against disposable SQLite, with simulated Paystack responses. Zero network.
import { DatabaseSync } from 'node:sqlite';
import fs from 'node:fs';
import path from 'node:path';
import { pathToFileURL } from 'node:url';
import crypto from 'node:crypto';
import assert from 'node:assert/strict';
const [source, file, controlFile, auditFile] = process.argv.slice(2);
const payload = JSON.parse(fs.readFileSync(0, 'utf8'));
const { createHandler } = await import(pathToFileURL(path.join(source, 'src/worker.mjs')));
const { CATALOG } = await import(pathToFileURL(path.join(source, 'src/catalog.mjs')));
assert.equal(CATALOG['zral-ai'].amount, 50000);
const exists = fs.existsSync(file);
const db = new DatabaseSync(file);
db.exec('PRAGMA foreign_keys=ON; PRAGMA busy_timeout=5000');
if (!exists) {
  db.exec(fs.readFileSync(path.join(source,'migrations/0001_billing.sql'),'utf8'));
  db.exec(fs.readFileSync(path.join(source,'migrations/0002_popup_access.sql'),'utf8'));
}
const DB = {prepare(sql) { return {bind(...values) { const statement = db.prepare(sql); return {async first(column) {const row=statement.get(...values)??null;return column?row?.[column]??null:row},async run(){return statement.run(...values)}} }}}};
const fixtureKey = 'sk_test_fixtureonly';
const env = {DB,BILLING_MODE:'test',ALLOW_TEST_CHECKOUT:'1',ALLOW_LIVE_PAYMENTS:'0',PUBLISH_APPROVED_PRICES:'0',
  BILLING_TEST_PRODUCTS:Object.keys(CATALOG).join(','),BILLING_CALLBACK_ORIGIN:'https://billing.example.test',
  PAYSTACK_TEST_SECRET_KEY:fixtureKey,PAYSTACK_WEBHOOK_MODE:'legacy-test',ALLOW_TEST_POPUP:'1',PAYSTACK_TEST_POPUP_ENCRYPTION_KEY:Buffer.alloc(32,17).toString('base64url'),
  ERP_ASSERTION_KEY:'E'.repeat(43),NEXUS_ASSERTION_KEY:'N'.repeat(43),SCHOOL_ASSERTION_KEY:'S'.repeat(43),
  PHARMACY_ASSERTION_KEY:'P'.repeat(43),ZRAL_ASSERTION_KEY:'Z'.repeat(43)};
const providerFetch = async (url, opts) => {
  assert.ok(url.startsWith('https://api.paystack.co/transaction/'));
  assert.equal(opts.headers.Authorization, 'Bearer '+fixtureKey);
  assert.equal(opts.redirect, 'error');
  const control = JSON.parse(fs.readFileSync(controlFile,'utf8'));
  if (url.endsWith('/initialize')) {
    const b=JSON.parse(opts.body);
    assert.equal(b.amount,50000);assert.equal(b.currency,'KES');assert.equal(b.callback_url,'https://billing.example.test/return');
    assert.equal(JSON.parse(b.metadata).product,'zral-ai');assert.match(b.email,/@example\.(com|org|net)$/);
    fs.appendFileSync(auditFile,'initialize\n');
    if (control.loseInitialize) throw Error('synthetic lost provider reply');
    return Response.json({status:true,data:{reference:b.reference,authorization_url:'https://checkout.paystack.com/fixture-'+b.reference,...(control.noCode?{}:{access_code:control.invalidCode?'sk_test_should_not_expose':'fixturePopup'+b.reference.replaceAll('-','')})}});
  }
  fs.appendFileSync(auditFile,'verify\n');
  const ref=url.split('/').at(-1);
  const row=db.prepare('SELECT * FROM billing_intents WHERE reference=?').get(ref);
  assert.ok(row);
  const id=parseInt(crypto.createHash('sha256').update(ref).digest('hex').slice(0,12),16) || 1;
  return Response.json({status:true,data:{status:control.state,domain:'test',reference:ref,amount:row.amount_minor,currency:'KES',channel:row.channel,customer:{email:row.payer_email},id}});
};
try {
  const handler=createHandler({providerFetch});
  const response=await handler(new Request(payload.url,{method:'POST',headers:{authorization:'Bearer '+payload.token,'content-type':'application/json'},body:JSON.stringify(payload.body)}),env);
  process.stdout.write(JSON.stringify({status:response.status,body:await response.json()}));
} finally {db.close();}
