// Official Paystack InlineJS v2, loaded only by an explicit test Popup action.
// Never call newTransaction/charge APIs or accept OTP/PIN/card/3DS credentials.
export const PAYSTACK_SDK_URL = 'https://js.paystack.co/v2/inline.js';
const codePattern = /^(?!sk_|pk_|whsec_)[A-Za-z0-9_-]{8,128}$/;
type Popup = { resumeTransaction: (accessCode: string) => unknown };
export type PopupConstructor = new () => Popup;
declare global { interface Window { PaystackPop?: PopupConstructor } }
let loading: Promise<PopupConstructor> | undefined;

export const validAccessCode = (value: unknown): value is string =>
  typeof value === 'string' && codePattern.test(value);

export function trustedCheckoutUrl(value: unknown): string | null {
  try {
    if (typeof value !== 'string') return null;
    const url = new URL(value);
    return url.protocol === 'https:' && url.host === 'checkout.paystack.com' && !url.username &&
      !url.password && !!url.pathname.slice(1) && !url.hash ? url.href : null;
  } catch { return null; }
}

export function loadOfficialPopup(): Promise<PopupConstructor> {
  if (loading) return loading;
  const promise = new Promise<PopupConstructor>((resolve, reject) => {
    const script = document.createElement('script');
    script.src = PAYSTACK_SDK_URL;
    script.async = true;
    script.referrerPolicy = 'no-referrer';
    let done = false;
    const fail = () => {
      if (done) return;
      done = true; clearTimeout(timer); script.remove();
      reject(new Error('Secure test Popup unavailable'));
    };
    const timer = window.setTimeout(fail, 12000);
    script.onerror = fail;
    script.onload = () => {
      if (done) return;
      if (typeof window.PaystackPop !== 'function') { fail(); return; }
      done = true; clearTimeout(timer); resolve(window.PaystackPop);
    };
    document.head.append(script);
  }).catch(() => { loading = undefined; throw new Error('Secure test Popup unavailable'); });
  loading = promise;
  return promise;
}

export async function openProviderPopup(
  accessCode: unknown,
  load: () => Promise<PopupConstructor> = loadOfficialPopup,
  onUnavailable: () => void = () => undefined,
): Promise<void> {
  if (!validAccessCode(accessCode)) throw new Error('Invalid test Popup capability');
  const Popup = await load();
  const instance = new Popup();
  if (typeof instance.resumeTransaction !== 'function') throw new Error('Secure test Popup unavailable');
  // Kenya docs specify one argument. The SDK's return, closure, callback and
  // any claimed success are advisory, never a payment verification or grant.
  const outcome = instance.resumeTransaction(accessCode);
  if (outcome && typeof (outcome as PromiseLike<unknown>).then === 'function') {
    Promise.resolve(outcome).catch(() => onUnavailable());
  }
}
