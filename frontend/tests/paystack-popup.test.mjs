import test from 'node:test';
import assert from 'node:assert/strict';
import { openProviderPopup, validAccessCode, trustedCheckoutUrl } from '../src/services/paystackPopup.ts';

test('Popup receives only one valid provider-issued access code and no callbacks or new transactions', async () => {
  const calls=[];
  class FakePopup {
    resumeTransaction(...args) {
      calls.push(args);
      return Promise.resolve({status:'success',reference:'forged-browser-result'});
    }
    newTransaction() { throw Error('unreachable'); }
  }
  const result=await openProviderPopup('fixturePopup123456', async()=>FakePopup);
  assert.equal(result,undefined);
  assert.deepEqual(calls,[['fixturePopup123456']]);
});

test('unsafe codes and URLs fail closed; SDK rejection is an availability hint only', async()=>{
  for(const invalid of ['sk_test_secret','pk_test_public','whsec_secret','short','a/bad-code',null]) {
    assert.equal(validAccessCode(invalid),false);
    await assert.rejects(openProviderPopup(invalid,async()=>{throw Error('must not load SDK')}));
  }
  for(const invalid of ['http://checkout.paystack.com/abc','https://evil.test/','https://login@checkout.paystack.com/abc','https://checkout.paystack.com:8080/abc','https://checkout.paystack.com/']) {
    assert.equal(trustedCheckoutUrl(invalid),null);
  }
  assert.equal(trustedCheckoutUrl('https://checkout.paystack.com/fixture'), 'https://checkout.paystack.com/fixture');
  let hints=0;
  class BrokenPopup { resumeTransaction() { return Promise.reject({sensitive:'fixture-only'}); } }
  await openProviderPopup('fixturePopup123456',async()=>BrokenPopup,()=>{hints++});
  await Promise.resolve();
  assert.equal(hints,1);
});
