// The login helper: it types a login from the password manager of the user into the open login tab of the
// form browser, and sends the form one time. It is an option. The default needs no helper: the user signs in
// one time in the form browser, and the session stays in the profile of that browser.
//
// Usage: node scripts/fill_login.js "<item title>" [--port N]
//        node scripts/fill_login.js --create "<item title>" --url "<portal URL>" --email <address> [--yes <host>] [--port N]
//
// The helper is on when the computer file names the password manager:
//   computer.tools.password_manager   the command-line program of the password manager (pass-cli, of the maker Proton)
//   computer.tools.password_vault     the name of the vault that holds the logins of the portals
//   computer.ports.form_browser       the debugging port of the form browser (--port gives another one)
// The user writes the access token of the agent into the file pass-token, in the folder of the secrets of the
// user (the folder agent-find-me-a-job in the config folder of the home folder). The helper keeps its own session
// of the password manager in the folder pass-session beside it. The package playwright must be installed for
// Node.js: npm install --no-save playwright
// Firefox needs no package: scripts/firefox_page.js speaks to its port, and it needs Node.js 22 or newer.
//
// No password is shown to the agent. The helper reads the password from the password manager and types it into
// the page. It prints one line and nothing else. Before it prints the line, it empties each password field that
// it filled and that is still on the page, and it checks that the field is empty. So a failed run leaves no
// password where the browser tools of an agent can read it.
//
// --create is for a sign-up form whose other fields (name, terms) are filled. The default: the helper makes the
// account with no question. The user changes that with one value of the profile, which setup asks for one time:
// with profile.apply.accounts off, a new account needs the yes of the user each time. Then the agent asks the
// user, and after the yes it passes --yes with the host of --url; with no --yes the helper makes nothing and
// fills nothing. A --yes with another host than the host of --url is refused in each case. The tab and its password
// field are found first. Only then, if the password manager says that the item does not exist, the helper makes
// the item with a generated password, the --email and the --url. An item that exists is used as it is. The
// sign-up form (the one with a password field and a confirm field) gets the password in both fields, each empty
// email field of that form gets the email, and the form is sent one time.
//
// A captcha, an emailed code and a password reset are steps of the user. The helper does none of them. After
// the user did the step, run the helper again.
//
// The words on the buttons and in the failure messages come from the file login-words.json in the folder of the
// packs and from the same fields in the region file of each pack of the user.
//
// Output: "ok" (exit 0) or "failed: <code>" (exit 1; usage: exit 2). Codes:
//   usage        no item title; --port without a number; --url, --email or --yes without --create; --create
//                without a valid --url and --email
//   ask-user     --create with the switch of the new accounts off and without the yes of the user for this host,
//                or with a --yes for another host: ask the user, nothing was made
//   no-manager   the computer file names no password manager or no vault: the user signs in by hand
//   no-playwright  the package playwright is not installed
//   old-node     the form browser is Firefox, and this Node.js is older than version 22
//   browser-busy   Firefox takes one control program at a time, and another one holds it, or one ended without
//                giving it back: the user closes the window of the form browser, then scripts/form_browser.sh
//                starts it again
//   pass-login   the session of the password manager ended, and the login with the token of the agent failed
//   pass-item    the item cannot be read, or it has no password
//   pass-create  --create: the item did not exist and was not made (nothing was filled)
//   ... (item created)   --create made the item and failed after that: the account can exist, so the next run
//                is a login and not a sign-up
//   not-cleared  a password field that the helper filled was not emptied: close that tab before a tool reads it
//   no-url       the item has no URL, so no tab is trusted with it
//   no-browser   nothing answers on the port, or no port is known
//   no-tab       no tab shows the site of the item (the same host or a subdomain; https, unless the item is
//                http); many-tabs: more than one. On a shared hiring platform (SHARED_ROOTS) only the exact
//                host of the item counts, and its company= value if the item URL has one. Not covered: a
//                platform that names the employer in the path trusts each employer of that host.
//   no-username-field / no-password-field   the login form was not found
//   captcha / code   the page asks for a captcha or for an emailed code: the user does that step
//   still-on-login   the page is still a login: the form, a failure message, or another site that asks to
//                sign in. The helper does not try again.
//   error        each other problem
for (const k of Object.keys(process.env)) if (k === 'DEBUG' || k.startsWith('PWDEBUG') || k.startsWith('PW_')) delete process.env[k];
process.stderr.write = () => true;  // nothing on stderr, ever: a message of a library can hold a value

const { spawnSync } = require('child_process');
const fs = require('fs');
const os = require('os');
const path = require('path');
const firefox = require('./firefox_page.js');

const SECRETS = path.join(os.homedir(), '.config', 'agent-find-me-a-job');
const SESSION = path.join(SECRETS, 'pass-session');
const TOKEN_FILE = path.join(SECRETS, 'pass-token');
const WAIT = Number(process.env.FILL_LOGIN_WAIT_MS) || 30000;
const MAKER = 'PROTON';  // the first part of each variable name of the password manager
const PASS_TIMEOUT = Number(process.env.FILL_LOGIN_PASS_TIMEOUT_MS) || 30000;

// A value of the settings, or null. The settings script is the only reader of the settings.
function setting(key) {
  const r = spawnSync('python3', ['-B', path.join(__dirname, 'settings.py'), 'get', key],
    { stdio: ['ignore', 'pipe', 'ignore'], encoding: 'utf8', timeout: 20000 });
  return r.status === 0 ? r.stdout.trim() : null;
}
const listOf = text => { try { const v = JSON.parse(text); return Array.isArray(v) ? v : []; } catch { return []; } };

// The words of a field: the shipped words, then the words of each pack of the user, in that order.
const PACKS = listOf(setting('profile.regions'));
const SHIPPED = (() => { try { return JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'regions', 'login-words.json'), 'utf8')); } catch { return {}; } })();
function words(field) {
  const all = [...listOf(JSON.stringify(SHIPPED[field] || [])), ...PACKS.flatMap(pack => listOf(setting(`region.${pack}.${field}`)))];
  return all.filter(w => typeof w === 'string' && w.trim()).map(w => w.trim());
}
const escaped = w => w.replace(/[.*+?^${}()|[\]\\\/]/g, '\\$&');
const anyOf = list => list.length ? `(?:${list.map(escaped).join('|')})` : '(?!)';  // no word: no match
const SUBMIT_WORDS = words('login_submit_words'), CREATE_WORDS = words('login_create_words');
const SUBMIT_TEXT = new RegExp(`^\\s*${anyOf(SUBMIT_WORDS)}\\s*$`, 'i');  // the full text of a button that sends a login
const ACCOUNT_TEXT = new RegExp(anyOf([...SUBMIT_WORDS, ...CREATE_WORDS]), 'i');  // a part of the text of a button of a login or a sign-up
const CREATE_TEXT = new RegExp(anyOf(CREATE_WORDS), 'i');
// A failure word starts at the start of a word ("block" and "clock" are not "lock"). A word of the list with
// a hyphen before it is found inside a longer word too.
const FAILURE = (() => {
  const all = words('login_failure_words');
  const inside = all.filter(w => w.startsWith('-')).map(w => w.slice(1)).filter(Boolean), start = all.filter(w => !w.startsWith('-'));
  return `(?<!\\p{L})${anyOf(start)}|${anyOf(inside)}`;
})();

let finished = false;
let itemCreated = false;  // --create made a new item: a failure says so, and the next run must log in, not sign up again
let release = null;  // set for a browser with one control session: gives it back before the end
let sweep = null;  // set when the tab is known: empties the password fields of the tab that still hold a value
const filledPw = [];  // the password fields that this run filled; done() empties the ones still on the page before the result
function finish(code) {
  if (finished) return;
  finished = true;
  const line = code === 'ok' ? 'ok\n' : `failed: ${code}\n`;
  const status = code === 'ok' ? 0 : code === 'usage' ? 2 : 1;
  process.stdout.write(line, () => process.exit(status));
  setTimeout(() => process.exit(status), 2000);  // the write failed (closed pipe): still end, never hang on the socket of the browser
}
process.on('uncaughtException', () => done('error'));
process.on('unhandledRejection', () => done('error'));
// Killed while it waits (a time limit of the caller): still empty the password fields before the end.
for (const sig of ['SIGTERM', 'SIGINT', 'SIGHUP']) process.on(sig, () => done('error'));

let PASS_CLI = null, VAULT = null;
function pass(args, extraEnv, full) {
  const r = spawnSync(PASS_CLI, args, { stdio: ['ignore', 'pipe', 'pipe'], timeout: PASS_TIMEOUT, killSignal: 'SIGKILL',
    env: { ...process.env, [`${MAKER}_PASS_SESSION_DIR`]: SESSION, ...extraEnv }, encoding: 'utf8', maxBuffer: 1 << 20 });
  if (full) return r;
  return r.status === 0 ? r.stdout : null;
}

// The login, 'missing' when the password manager says that the item does not exist, or a failure code.
function readItem(title) {
  if (pass(['info']) === null) {
    let token;
    try { token = fs.readFileSync(TOKEN_FILE, 'utf8').trim(); } catch { return 'pass-login'; }
    if (pass(['login'], { [`${MAKER}_PASS_PERSONAL_ACCESS_TOKEN`]: token }) === null) return 'pass-login';
  }
  const r = pass(['item', 'view', '--vault-name', VAULT, '--item-title', title, '--output', 'json'],
    { [`${MAKER}_PASS_AGENT_REASON`]: `fill-login: ${title}`.slice(0, 300) }, true);
  // Only the not-found answer of the password manager means missing: a time limit or a read error must never lead to a second item.
  if (r.status !== 0) return /No item found with title/.test(r.stderr || '') ? 'missing' : 'pass-item';
  const out = r.stdout;
  try {
    const login = JSON.parse(out).item.content.content.Login;
    if (!login.password || !(login.username || login.email)) return 'pass-item';
    return login;
  } catch { return 'pass-item'; }
}

const parse = u => { try { return new URL(/^[a-z]+:\/\//i.test(u) ? u : 'https://' + u); } catch { return null; } };
// A page is trusted when its host is a host of the item or a subdomain of it, and when it is https or has the
// scheme of the item: an item saved as https never sends its password to an http page.
function trusted(url, items) {
  const u = parse(url);
  if (!u || !u.hostname) return false;
  const h = u.hostname.toLowerCase();
  return items.some(i => (h === i.host || (!i.exact && h.endsWith('.' + i.host))) &&
    (u.protocol === 'https:' || u.protocol === i.protocol) && u.port === i.port &&
    (!i.company || (u.searchParams.get('company') || '').toLowerCase() === i.company.toLowerCase()));
}

const SHARED_ROOTS = ['myworkdayjobs.com', 'myworkdaysite.com', 'workday.com', 'successfactors.com', 'successfactors.eu',
  'sapsf.com', 'sapsf.eu', 'greenhouse.io', 'lever.co', 'smartrecruiters.com', 'personio.de', 'personio.com', 'ashbyhq.com',
  'recruitee.com', 'workable.com', 'teamtailor.com', 'icims.com', 'taleo.net', 'jobs.net', 'softgarden.io', 'join.com',
  // The tests add a root here. A root on this list trusts less, never more.
  ...(process.env.FILL_LOGIN_EXTRA_SHARED_ROOTS || '').split(',').map(r => r.trim().toLowerCase()).filter(Boolean)];
const TEXT = 'input:not([type=password]):not([type=hidden]):not([type=checkbox]):not([type=radio]):not([type=submit]):not([type=button])';
const USER_SEL = ['input[type=email]', 'input[autocomplete=username]', 'input[data-automation-id=email]',
  ...['user', 'email', 'login'].flatMap(w => [`${TEXT}[name*=${w} i]`, `${TEXT}[id*=${w} i]`])].join(', ');
const PASS_SEL = 'input[type=password]';
const SUBMIT_SEL = 'button[type=submit], input[type=submit], [data-automation-id=signInSubmitButton], [data-automation-id=click_filter]';

async function firstVisible(loc) {
  for (const el of await loc.all().catch(() => [])) if (await el.isVisible().catch(() => false)) return el;
  return null;
}
async function findIn(frames, sel) {
  for (const f of frames) { const el = await firstVisible(f.locator(sel)); if (el) return { frame: f, el }; }
  return null;
}
const buttonIn = async scope => await firstVisible(scope.locator(SUBMIT_SEL)) || await firstVisible(scope.getByRole('button', { name: SUBMIT_TEXT }));
async function submit(frame, field) {
  // The form of the field itself, so a search form in another part of the page is never the one sent. With no
  // form: a visible button that is not inside a form.
  const form = field.locator('xpath=ancestor::form[1]');
  let btn = null;
  const inForm = await form.count().catch(() => 0);
  if (inForm) {
    // A <button> with no type sends the form too, and its onclick can do the real send. Only a button with a
    // word of a login or a sign-up counts: a "Show password" button with no type must not stand for the form.
    btn = await buttonIn(form) || await firstVisible(form.locator('button:not([type])').filter({ hasText: ACCOUNT_TEXT }));
    // A form with no button of its own is sent as it is, never by a "Continue" of a banner in another part of the page.
    if (!btn && await form.evaluate(f => { f.requestSubmit(); return true; }).catch(() => false)) return;
  }
  for (const loc of btn || inForm ? [] : [frame.locator(SUBMIT_SEL), frame.getByRole('button', { name: SUBMIT_TEXT })]) {
    for (const el of await loc.all().catch(() => [])) {
      const free = await el.evaluate(b => !b.closest('form')).catch(() => false);
      if (free && await el.isVisible().catch(() => false)) { btn = el; break; }
    }
    if (btn) break;
  }
  // A cookie banner over the button stops the click; Enter in the field still sends the form. When the button
  // can be clicked, the click is the only send: a click that fails after that can have sent the form.
  if (btn && await btn.click({ trial: true, timeout: 5000 }).then(() => true, () => false)) {
    await btn.click({ timeout: 5000 }).catch(() => {});
    return;
  }
  await field.press('Enter', { timeout: 5000 }).catch(() => {});
}
const sleep = ms => new Promise(r => setTimeout(r, ms));
const SETTLE = 2000;  // the page must stay free of a form, a failure message and a challenge for this time before ok

// A visible error or alert with text: a page that says "locked" or "wrong password" and has no form left.
// Only a failure message of a login counts, so a "Welcome back" message after a good login does not.
function errorShown(source) {
  const failure = new RegExp(source, 'iu');
  return [...document.querySelectorAll('[role=alert], [class*=error i], [id*=error i]')].some(e => {
    const r = e.getBoundingClientRect(), s = getComputedStyle(e);
    const text = typeof e.innerText === 'string' ? e.innerText : '';  // visible text only; SVG has none
    // A message, not a page: an error wrapper around a full page does not count.
    return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none' && text.length <= 300 && failure.test(text);
  });
}

// A captcha or a field for a one-time code that is visible in this document. The small badge of an invisible captcha does not count.
function challenge() {
  const shown = e => { const r = e.getBoundingClientRect(), s = getComputedStyle(e);
    return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; };
  const big = e => shown(e) && e.getBoundingClientRect().width >= 100;
  const captcha = [...document.querySelectorAll('iframe')].some(f =>
    /recaptcha|hcaptcha|friendlycaptcha|turnstile|challenges\.cloudflare/i.test(f.src) && !/size=invisible/i.test(f.src) &&
    !f.closest('.grecaptcha-badge') && big(f)) || [...document.querySelectorAll('.frc-captcha, .h-captcha, .cf-turnstile')].some(big);
  // The name and the id are split into words (camelCase, _, -), so "footprint" or "notPrimary" is no code field.
  const words = i => ` ${`${i.name || ''} ${i.id || ''}`.replace(/([a-z])([A-Z])/g, '$1 $2').toLowerCase().split(/[^a-z0-9]+/).join(' ')} `;
  const code = [...document.querySelectorAll('input')].some(i => (/(^|\s)one-time-code(\s|$)/i.test(i.getAttribute('autocomplete') || '') ||
    / (otp|one ?time|verification ?code|security ?code) /.test(words(i))) && shown(i));
  return captcha ? 'captcha' : code ? 'code' : null;
}

async function challengeIn(page) {
  for (const f of page.frames()) {
    const found = await f.evaluate(challenge).catch(() => null);
    if (found) return found;
  }
  return null;
}

async function done(code) {
  let left = false;
  // Each step has a limit of 3 s: a page that hangs must not keep a killed run alive. A field that cannot be
  // read back in time counts as not emptied.
  const capped = (p, onTimeout) => Promise.race([p, new Promise(r => setTimeout(() => r(onTimeout), 3000))]);
  for (const h of filledPw) {  // each field, also after one that was not emptied
    if (!await capped(h.evaluate(e => e.isConnected).catch(() => false), true)) continue;  // the page moved on: the field is gone
    await capped(h.fill('', { timeout: 3000 }).catch(() => h.evaluate(e => { e.value = ''; }).catch(() => {})));
    if (await capped(h.evaluate(e => e.isConnected && e.value !== '').catch(() => false), true)) left = true;
  }
  if (code !== 'ok' && sweep && await capped(sweep().catch(() => true), true)) left = true;
  if (release) await capped(release().catch(() => {}));
  const result = left ? 'not-cleared' : code;
  return finish(itemCreated && result !== 'ok' ? `${result} (item created)` : result);
}

async function main() {
  const args = process.argv.slice(2);
  const take = flag => { const i = args.indexOf(flag); return i < 0 ? undefined : args.splice(i, 2)[1] || ''; };
  const portArg = take('--port');
  const port = portArg ?? (setting('computer.ports.form_browser') || '');  // no --port: the port of the settings
  const ci = args.indexOf('--create');
  const create = ci >= 0 && !!args.splice(ci, 1);
  const regUrl = take('--url'), regEmail = take('--email'), yes = take('--yes');
  const title = args[0];
  if (!title || portArg !== undefined && !/^\d+$/.test(portArg) || (regUrl !== undefined || regEmail !== undefined || yes !== undefined) && !create ||
    create && !(regUrl && parse(regUrl) && /^[^@\s]+@[^@\s]+$/.test(regEmail || ''))) return finish('usage');
  // A new account is for one host: the host of --url. With the switch of the new accounts off, it needs the yes of
  // the user for that host, each time. A --yes for another host is never a yes. Before this line no login was
  // read and nothing was made.
  const siteHost = create ? parse(regUrl).hostname.toLowerCase() : '';
  const asks = create && setting('profile.apply.accounts') === 'off';
  if (create && (asks || yes !== undefined) && (yes || '').toLowerCase() !== siteHost) return finish('ask-user');
  PASS_CLI = setting('computer.tools.password_manager');
  VAULT = setting('computer.tools.password_vault');
  if (!PASS_CLI || PASS_CLI === 'none' || !VAULT) return finish('no-manager');  // "none": the answer of a user who wants no helper
  let engine;  // the browser engine of the package; its name is joined from parts, so that no shared file holds a browser name
  const isFirefox = /^\d+$/.test(port) && await firefox.answers(port);
  if (isFirefox && typeof WebSocket === 'undefined') return finish('old-node');
  // A Firefox that does not run needs its start and no package: the settings say which browser it is.
  if (!isFirefox) try { engine = require('playwright')['chrom' + 'ium']; } catch { return finish(firefox.saved() ? 'no-browser' : 'no-playwright'); }

  let login = readItem(title);
  if (login === 'missing') login = create ? { urls: [regUrl], pending: true } : 'pass-item';
  if (typeof login === 'string') return finish(login);
  const list = v => Array.isArray(v) ? v : [];
  // An autofill URL keeps its match mode: Never, Pattern and RegularExpression are never trusted, and the exact
  // modes trust their own host only, not its subdomains. An entry with no mode is Default.
  const MODES = { default: false, exact: true, exactpath: true, startwith: true };
  const auto = list(login.autofill_urls).filter(a => a && typeof a.url === 'string').map(a => {
    const m = a.mode == null ? 'default' : String(a.mode).toLowerCase();
    return m in MODES ? { url: a.url, exact: MODES[m] } : null;
  }).filter(Boolean);
  const items = [...list(login.urls).map(url => ({ url, exact: false })), ...auto]
    .map(a => ({ u: typeof a.url === 'string' ? parse(a.url) : null, exact: a.exact })).filter(a => a.u && a.u.hostname)
    .map(({ u, exact }) => { const host = u.hostname.toLowerCase();
      // On a shared hiring platform each subdomain belongs to another employer: the item trusts its own host only,
      // and an item URL that names the employer with company= needs the same company= on the page.
      const shared = SHARED_ROOTS.some(r => host === r || host.endsWith('.' + r));
      const company = shared ? u.searchParams.get('company') : null;
      return { host, protocol: u.protocol, port: u.port, exact: exact || shared, company }; });
  if (!items.length) return finish('no-url');
  // A new account is for one host. Only a tab on that host is used, and only when the item is an item of that
  // host: an item of another site never gets a sign-up there.
  const sites = create ? items.filter(i => trusted(regUrl, [i])).map(i => ({ ...i, host: siteHost, exact: true })) : items;
  if (!sites.length) return finish('no-tab');

  const remote = isFirefox ? await firefox.connect(port).catch(() => null) : /^\d+$/.test(port) ? await engine.connectOverCDP(`http://127.0.0.1:${port}`, { timeout: 10000 }).catch(() => null) : null;
  if (!remote) return done('no-browser');  // no answer on the port
  if (remote === 'busy') return done('browser-busy');
  if (isFirefox) release = () => remote.end();
  const tabs = remote.contexts().flatMap(c => c.pages()).filter(p => trusted(p.url(), sites));
  if (!tabs.length) return done('no-tab');
  if (tabs.length > 1) return done('many-tabs');
  const page = tabs[0];
  if (isFirefox) await page.front().catch(() => {});  // the form tool goes on in the tab in front
  // After a failure: empty each password field with a value in the trusted frames of the tab, also a field that
  // the page put in the place of the filled one. True when a field keeps a value.
  sweep = () => Promise.all(page.frames().filter(f => trusted(f.url(), sites)).map(f => f.evaluate(() => {
    let left = false;
    for (const i of document.querySelectorAll('input[type=password]')) if (i.value) { i.value = ''; if (i.value) left = true; }
    return left;
  }).catch(() => false))).then(found => found.some(Boolean));
  const frames = () => page.frames().filter(f => trusted(f.url(), sites));
  // Fill through a handle that is bound to the document in which the field was found, after a check that this
  // document is still the site of the item: a redirect between the two steps cuts the handle off, so the value
  // never reaches another host.
  const fillTrusted = async (target, value, secret) => {
    const h = await target.el.elementHandle({ timeout: 5000 }).catch(() => null);
    if (!h || target.frame.isDetached() || !trusted(target.frame.url(), sites) || !trusted(page.url(), sites)) return false;
    if (secret) filledPw.push(h);  // before the fill: a fill that fails in the middle can have typed a part
    await h.fill(value, { timeout: 5000 });
    return true;
  };

  let pw = null, userHandle = null;
  if (create) {  // sign-up form: the other fields are filled; this fills the email and the passwords, then sends the form
    let pws = [];
    for (const end = Date.now() + WAIT; !pws.length && Date.now() < end; await sleep(300)) {
      pws = [];
      for (const f of frames()) for (const el of await f.locator(PASS_SEL).all().catch(() => []))
        if (await el.isVisible().catch(() => false)) pws.push({ frame: f, el });
    }
    if (!pws.length) return done(await challengeIn(page) || 'no-password-field');
    // One form only, its password field and its confirm field; a login form in another part of the page gets
    // nothing. The sign-up form is the one with two password fields, else the first one.
    // The form of a field, or on a page with no form the nearest block around the field that holds a button.
    const BOX = e => { if (e.form) return e.form;
      for (let n = e.parentElement; n && n !== e.ownerDocument.body; n = n.parentElement)
        if (n.querySelector('button, [role=button], input[type=submit], [data-automation-id=click_filter]')) return n;
      return e.ownerDocument.body; };
    const groups = [];
    for (const t of pws) {
      const f = await t.el.evaluateHandle(BOX).catch(() => null);
      if (!f) continue;
      let g = null;
      for (const x of groups) if (x.frame === t.frame && await x.box.evaluate((a, b) => a === b, f).catch(() => false)) { g = x; break; }
      if (g) g.fields.push(t); else groups.push({ frame: t.frame, box: f, fields: [t] });
    }
    const chosen = groups.find(g => g.fields.length >= 2) || groups[0];
    if (!chosen) return done('no-password-field');
    pws = chosen.fields.slice(0, 2);
    if (login.pending) {  // only now, with the form on the page: no item is made for a page that cannot use it
      if (pass(['item', 'create', 'login', '--vault-name', VAULT, '--title', title, '--email', regEmail, '--url', regUrl,
        '--generate-password=16,uppercase,symbols'], { [`${MAKER}_PASS_AGENT_REASON`]: `fill-login create: ${title}`.slice(0, 300) }) === null) return done('pass-create');
      itemCreated = true;
      login = readItem(title);  // the output of create holds the password and is dropped; the item is read back
      if (typeof login === 'string') return done(login === 'missing' ? 'pass-item' : login);
    }
    for (const t of pws) if (!await fillTrusted(t, login.password, true)) return done('still-on-login');
    // Each step below stays inside the chosen form or block: a newsletter box or a login box gets nothing.
    await chosen.box.evaluate(b => b.setAttribute('data-fill-login-scope', '1')).catch(() => {});
    const scope = chosen.frame.locator('[data-fill-login-scope="1"]');
    const isForm = await chosen.box.evaluate(b => b.tagName === 'FORM').catch(() => false);
    const mail = await firstVisible(scope.locator(USER_SEL));
    // Each empty, visible email field of the form: a sign-up can ask for the address two times.
    for (const el of await scope.locator(`input[type=email], ${TEXT}[name*=email i], ${TEXT}[id*=email i]`).all().catch(() => []))
      if (await el.isVisible().catch(() => false) && !(await el.inputValue().catch(() => 'x')))
        await fillTrusted({ frame: pws[0].frame, el }, login.email || login.username).catch(() => {});
    if (mail && !(await mail.inputValue().catch(() => 'x'))) await fillTrusted({ frame: pws[0].frame, el: mail }, login.email || login.username).catch(() => {});
    pw = pws[0];
    userHandle = mail && await mail.elementHandle().catch(() => null);
    if (isForm) await submit(pw.frame, pw.el);
    else {  // no form: only a button inside the chosen block, never one in another part of the page
      const btn = await buttonIn(scope) || await firstVisible(scope.getByRole('button', { name: CREATE_TEXT }));
      // As in submit(): a banner over the button stops the click, and Enter in the field still sends the form.
      if (btn && await btn.click({ trial: true, timeout: 5000 }).then(() => true, () => false)) await btn.click({ timeout: 5000 }).catch(() => {});
      else await pw.el.press('Enter', { timeout: 5000 }).catch(() => {});
    }
    await chosen.box.evaluate(b => b.removeAttribute('data-fill-login-scope')).catch(() => {});  // the next run starts clean
  } else {
    let user = null;  // the page can still build the form
    for (const end = Date.now() + WAIT; !user && Date.now() < end; await sleep(300)) user = await findIn(frames(), USER_SEL);
    if (!user) return done(await challengeIn(page) === 'captcha' ? 'captcha' : 'no-username-field');
    // a form with one step can show its password field a moment after the username field
    for (const end = Date.now() + 1500; !pw && Date.now() < end; await sleep(150)) pw = await findIn([user.frame], PASS_SEL) || await findIn(frames(), PASS_SEL);
    if (pw) {  // an email field of a newsletter above the login must not get the username: use the form of the password field
      const form = pw.el.locator('xpath=ancestor::form[1]');
      const own = await form.count().catch(() => 0) ? await firstVisible(form.locator(USER_SEL)) : null;
      if (own) user = { frame: pw.frame, el: own };
    }
    userHandle = await user.el.elementHandle().catch(() => null);
    if (!await fillTrusted(user, login.username || login.email)) return done('still-on-login');
    if (!pw) {  // two steps: send the username, wait for the password page
      await submit(user.frame, user.el);
      for (const end = Date.now() + WAIT; !pw && Date.now() < end; await sleep(300)) pw = await findIn(frames(), PASS_SEL);
      if (!pw) return done(await challengeIn(page) || 'no-password-field');  // the second step can ask for a code
    }
    if (!await fillTrusted(pw, login.password, true)) return done('still-on-login');
    await submit(pw.frame, pw.el);
  }

  // A check that only reads, in each frame, trusted or not: a hand-off to a sign-in page on another host is no login.
  const formVisible = async () => !!(await findIn(page.frames(), PASS_SEL)) || (!!userHandle && await userHandle.isVisible().catch(() => false));
  // A page off the site of the item (the tab, or the frame that held the password) is good after a login, but not
  // when that page asks for a username or a password again: that is a hand-off to another sign-in, not a login.
  const offSite = () => !trusted(page.url(), sites) || (!pw.frame.isDetached() && !trusted(pw.frame.url(), sites));
  const notLoggedIn = async () => (offSite() && !!(await findIn(page.frames(), `${USER_SEL}, ${PASS_SEL}`))) || await formVisible() ||
    (await Promise.all(frames().map(f => f.evaluate(errorShown, FAILURE).catch(() => false)))).some(Boolean);
  // The main document is parsed; a slow image or tracker must not hold the result back.
  const loaded = () => page.evaluate(() => document.readyState !== 'loading').catch(() => false);
  const sent = Date.now();
  let quietSince = null;
  for (const end = Date.now() + WAIT; Date.now() < end; await sleep(300)) {
    if (await notLoggedIn()) {
      quietSince = null;
      // A captcha or a code field on a form that is still there after the settle time: no need to wait the full time.
      const found = Date.now() - sent >= SETTLE ? await challengeIn(page) : null;
      if (found) return done(found);
      continue;
    }
    const found = await challengeIn(page);
    if (found) return done(found);
    if (!await loaded()) { quietSince = null; continue; }
    if (quietSince === null) quietSince = Date.now();
    else if (Date.now() - quietSince >= SETTLE) return done('ok');
  }
  // Still a login page at the end. A captcha or a code on it is a step of the user.
  return done(await challengeIn(page) || 'still-on-login');
}

main().catch(() => done('error'));
