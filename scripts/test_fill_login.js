// Tests of fill_login.js on local login pages, in a browser with a debugging port.
// A fake password manager returns an item with a canary password; no case may print it.
// The settings are a copy of the profile and of the pack of the example person, with a computer file that
// names the fake password manager and the port of the test browser. The home folder of each run is a
// temporary folder, so the token file of the test is not a file of the user.
// The test needs the package playwright (npm install --no-save playwright) and its browser (npx playwright
// install). The variable FILL_LOGIN_TEST_BROWSER names another browser program. With no package or no
// browser the test prints SKIP and ends with exit 3.
// When that program is Firefox, the same cases run in Firefox, with no package. The test writes a log of all that the
// stand-in of the form tool gets, and no password may be in it.
// Usage: node scripts/test_fill_login.js      ONLY=<part of a name> runs the cases with that part in the name
//        SHARD=<i>/<n> runs each n-th case, from case i: n runs side by side, each with its own browser, are the full test
const fs = require('fs');
const os = require('os');
const path = require('path');
const { spawn, spawnSync } = require('child_process');
const http = require('http');
const net = require('net');

const skip = why => { console.log(`SKIP ${why}`); process.exit(3); };
// The name of the browser engine is joined from parts, so that no shared file holds a browser name.
const firefox = require('./firefox_page.js');
const IN_FIREFOX = /^firefox/i.test(path.basename(process.env.FILL_LOGIN_TEST_BROWSER || ''));  // then no package is needed
const engine = IN_FIREFOX ? null : (() => { try { return require('playwright')['chrom' + 'ium']; } catch { return skip('the package playwright is not installed'); } })();
const BROWSER = process.env.FILL_LOGIN_TEST_BROWSER || engine.executablePath();
if (!fs.existsSync(BROWSER)) skip('the browser of the package playwright is not installed');

const MAKER = 'PROTON';  // the first part of each variable name of the password manager
const CANARY = 'CANARY-pw-6877';
const SCRIPT = path.join(__dirname, 'fill_login.js');
const PERSON = path.join(__dirname, '..', 'examples', 'person-de');
const USER = JSON.parse(fs.readFileSync(path.join(PERSON, 'profile.json'), 'utf8')).person.email;
const OTHER = 'https://other.example/login';
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'fill-login-test-'));
// Three personal folders: MY names the password manager, BARE does not (the default), and ASKS names it with the
// switch of the new accounts off: there the user says yes before each new account is made.
const MY = path.join(tmp, 'my'), BARE = path.join(tmp, 'bare'), ASKS = path.join(tmp, 'asks'), HOME = path.join(tmp, 'home');
for (const my of [MY, BARE, ASKS]) {
  fs.mkdirSync(my);
  fs.copyFileSync(path.join(PERSON, 'profile.json'), path.join(my, 'profile.json'));
  fs.cpSync(path.join(PERSON, 'region'), path.join(my, 'region'), { recursive: true });
}
function set(my, key, value) {
  const r = spawnSync('python3', ['-B', path.join(__dirname, 'settings.py'), 'set', key, String(value)], { env: { ...process.env, AFMAJ_MY: my } });
  if (r.status !== 0) { console.log(`FAIL the test cannot save the setting ${key}`); process.exit(1); }
}
let posted = [];

const field = (extra = '') => `<input type="email" name="email" ${extra}><input type="password" name="pw">`;
const form = (inner, next) => `<form method="post" action="/submit?next=${next}">${inner}<button type="submit">Sign in</button></form>`;
const PAGES_WORKDAY = `<div><input data-automation-id="email" id="e"><input type="password" id="p">
    <div data-automation-id="click_filter" id="go" style="width:80px;height:30px">Sign In</div></div>
    <script>go.onclick = () => fetch('/submit?next=welcome', {method: 'POST',
      body: new URLSearchParams({email: e.value, pw: p.value})}).then(r => r.text())
      .then(t => { document.body.innerHTML = t; });</script>`;
const PAGES = {
  one: form(field(), 'welcome'),
  wrong: form(field(), 'wrong'),
  captcha: form(field(), 'captcha'),
  code: form(field(), 'code'),
  captchaform: form(field(), 'captchaform'),
  badge: form(field(), 'badge'),
  two: `<form method="post" action="/submit?next=welcome"><input type="text" name="username" id="username">
    <span id="pwbox"></span><button type="button" id="next">Next</button></form>
    <script>next.onclick = () => setTimeout(() => { pwbox.innerHTML = '<input type="password" name="pw">';
      next.textContent = 'Sign in'; next.type = 'submit'; next.onclick = null; }, 300);</script>`,
  workday: `<div><input data-automation-id="email" id="e"><input type="password" id="p">
    <div data-automation-id="click_filter" id="go" style="width:80px;height:30px">Sign In</div></div>
    <script>go.onclick = () => fetch('/submit?next=welcome', {method: 'POST',
      body: new URLSearchParams({email: e.value, pw: p.value})}).then(r => r.text())
      .then(t => { document.body.innerHTML = t; });</script>`,
  frame: '<iframe src="/one" width="600" height="300"></iframe>',
  framesso: '<iframe src="/ssouser" width="600" height="300"></iframe>',
  crossdomain: form(field(), 'crossdomain'),
  twocode: '<form method="post" action="/submit?next=welcome"><input type="email" name="email" id="em"><span id="box"></span>' +
    '<button type="button" id="nx">Next</button></form><script>nx.onclick = () => setTimeout(() => ' +
    '{ box.innerHTML = \'<input autocomplete="one-time-code" name="c">\'; }, 300);</script>',
  toast: form(field(), 'toast'),
  hiddenerr: form(field(), 'hiddenerr'),
  nobutton: '<form method="post" action="/submit?next=welcome">' + field() + '</form><button>Continue</button>',
  overlay: form(field(), 'welcome') + '<div style="position:fixed;inset:0;background:rgba(0,0,0,.2)">Cookie settings</div>',
  welcome: '<h1>Welcome</h1>',
  sso: form(field(), 'sso'),
  ssouser: form(field(), 'ssouser'),
  latecaptcha: form(field(), 'latecaptcha'),
  locked: form(field(), 'locked'),
  searchdiv: '<form method="post" action="/submit?next=searched"><input name="q"><button type="submit">Search</button></form>' +
    PAGES_WORKDAY,
  twoemail: '<form method="post" action="/submit?next=subscribed"><input type="email" name="newsletter">' +
    '<button type="submit">Subscribe</button></form>' + form(field(), 'welcome'),
  headersearch: '<header><form method="post" action="/submit?next=searched"><input name="q"><button type="submit">Search</button>' +
    '</form></header><main><div><input type="email" id="e"><input type="password" id="p"></div></main>',
  deep: '<div><div><div><div><div><div><div><div><div><div><input type="email" id="e"><input type="password" id="p"></div></div></div></div></div></div></div></div></div></div>' +
    '<div data-automation-id="click_filter" id="go" style="width:80px;height:30px">Sign In</div>' +
    `<script>go.onclick = () => fetch('/submit?next=welcome', {method: 'POST',
      body: new URLSearchParams({email: e.value, pw: p.value})}).then(r => r.text()).then(t => { document.body.innerHTML = t; });</script>`,
  svglock: form(field(), 'svglock'),
  slowimg: form(field(), 'slowimg'),
  search: '<form method="post" action="/submit?next=searched"><input name="q"><button type="submit">Search</button></form>' +
    form(field(), 'welcome'),
  hiddencode: form(field(), 'hiddencode'),
  nopw: '<input type="email" name="email"><button type="button">Next</button>',
  latepw: '<form method="post" action="/submit?next=welcome"><input type="email" name="email"><span id="b"></span>' +
    '<button type="submit">Sign in</button></form><script>setTimeout(() => { b.innerHTML = \'<input type="password" name="pw">\'; }, 150);</script>',
  codeonform: form(field(), 'codeonform'),
  boundary: form(field(), 'boundary'),
  footprint: form(field(), 'footprint'),
  reg: '<form method="post" action="/submit?next=welcome"><input type="email" name="email" id="em">' +
    '<input type="password" name="p1" id="p1"><input type="password" name="p2" id="p2"><label><input type="checkbox">Terms</label>' +
    '<button type="submit">Create account</button></form>',
  // The create button has no type attribute and its onclick does the real send; sent without the click, the
  // site shows the empty form again. The word on the button is a word of the pack of the example person.
  regsf: '<form id="f" method="post" action="/submit?next=regsf"><input type="text" name="email" id="em">' +
    '<input type="password" name="p1" id="p1"><button type="button">Show</button><input type="password" name="p2" id="p2">' +
    '<button onclick="f.action = \'/submit?next=welcome\'">Konto anlegen</button></form>',
  // An untyped "Show" toggle that stops the send: the form is still sent as before, not left on the toggle.
  toggle: '<form method="post" action="/submit?next=welcome"><input type="email" name="email">' +
    '<input type="password" name="pw" id="pw"><button onclick="event.preventDefault()">Show</button></form>',
  // The form stays and keeps its values: the site answers in place (no new page), as many SPAs do.
  stuck: '<form id="f"><input type="email" name="email"><input type="password" id="p1"><button type="submit">Sign in</button></form>' +
    '<div id="msg"></div><script>f.onsubmit = e => { e.preventDefault(); msg.innerHTML = \'<div role="alert">Invalid credentials</div>\'; };</script>',
  stuckcaptcha: '<form id="f"><input type="email" name="email"><input type="password" id="p1"><button type="submit">Sign in</button></form>' +
    '<div id="msg"></div><script>f.onsubmit = e => { e.preventDefault(); msg.innerHTML = ' +
    '\'<iframe src="recaptcha/api2/anchor?k=x" width="304" height="78"></iframe>\'; };</script>',
  regtwice: '<form method="post" action="/submit?next=welcome"><input type="email" name="email"><input type="email" name="email2">' +
    '<input type="password" name="p1"><input type="password" name="p2"><button type="submit">Create account</button></form>',
  // Form-less page (no form): a login box, the sign-up block and a newsletter box. Only the sign-up block is used.
  divboth: '<div><input type="email" id="le"><input type="password" id="lp"><div role="button" id="lb">Sign in</div></div>' +
    '<div><input type="email" id="re"><input type="password" id="r1"><input type="password" id="r2">' +
    '<div role="button" id="rb">Create Account</div></div><div><input type="email" id="ne"><button id="nb">Subscribe</button></div>' +
    '<script>const send = n => fetch("/submit?next=" + n, {method: "POST", body: new URLSearchParams({re: re.value, r1: r1.value,' +
    ' r2: r2.value, le: le.value, lp: lp.value, ne: ne.value})}).then(r => r.text()).then(t => { document.body.innerHTML = t; });' +
    ' rb.onclick = () => send("welcome"); lb.onclick = () => send("wrong"); nb.onclick = () => send("subscribed");</script>',
  // The site answers in place and puts a new password field with the same value in the place of the filled one.
  swapped: '<form id="f"><input type="email" name="email"><span id="box"><input type="password" id="p1"></span><button type="submit">Sign in</button></form>' +
    '<div id="msg"></div><script>f.onsubmit = e => { e.preventDefault(); const v = p1.value; box.innerHTML = \'<input type="password" id="p2">\'; p2.value = v;' +
    ' msg.innerHTML = \'<div role="alert">Invalid credentials</div>\'; };</script>',
  // The page puts a value back whenever the field is emptied: the guard must report it.
  sticky: '<form id="f"><input type="email" name="email"><input type="password" id="p1"><button type="submit">Sign in</button></form>' +
    '<div id="msg"></div><script>p1.addEventListener("input", () => { if (!p1.value) p1.value = "stuck"; });' +
    ' f.onsubmit = e => { e.preventDefault(); msg.innerHTML = \'<div role="alert">Invalid credentials</div>\'; };</script>',
  // Nothing happens after submit: the script waits, and is killed while it waits.
  quiet: '<form id="f"><input type="email" name="email"><input type="password" id="p1"><button type="submit">Sign in</button></form>' +
    '<script>f.onsubmit = e => e.preventDefault();</script>',
  // A login form above the sign-up form: only the sign-up form's two fields get the password.
  loginandreg: '<form method="post" action="/submit?next=wrong"><input type="email" name="le"><input type="password" name="lp" id="lp">' +
    '<button type="submit">Sign in</button></form><form method="post" action="/submit?next=welcome"><input type="email" name="email">' +
    '<input type="password" name="p1"><input type="password" name="p2"><button type="submit">Create account</button></form>',
  regstuck: '<form id="f"><input type="email" name="email" id="em"><input type="password" id="p1"><input type="password" id="p2">' +
    '<button type="submit">Create account</button></form><div id="msg"></div>' +
    '<script>f.onsubmit = e => { e.preventDefault(); msg.innerHTML = \'<div role="alert">Account could not be created</div>\'; };</script>',
  slow: '<div id="box"></div><script>setTimeout(() => { box.innerHTML = ' + JSON.stringify(form(field(), 'welcome')) + '; }, 1500);</script>',
};
const AFTER = {
  regsf: PAGES.regsf,  // the site shows the empty sign-up form again
  welcome: '<h1>Welcome</h1>',
  wrong: '<p>Invalid credentials</p>' + form(field(), 'wrong'),
  captcha: '<p>Prove you are human</p><iframe src="recaptcha/api2/anchor?k=x" width="304" height="78"></iframe>',
  captchaform: '<p>Confirm you are not a robot is required</p>' + form(field(), 'captchaform') +
    '<iframe src="recaptcha/api2/anchor?k=x" width="304" height="78"></iframe>',
  hiddencode: '<h1>Welcome</h1><div style="visibility:hidden"><input name="otp"></div>',
  searched: '<p>Search results</p>',
  subscribed: '<p>Subscribed</p>',
  toast: '<h1>Welcome</h1><div role="alert">Welcome back</div>',
  hiddenerr: '<h1>Welcome</h1><div class="field-error" style="padding:8px"><span hidden>Required</span></div>',
  svglock: '<svg class="icon-error" width="20" height="20"><circle cx="10" cy="10" r="8"/></svg>' +
    '<div class="error-message">Your account is locked.</div>',
  slowimg: '<h1>Welcome</h1><img src="/hang" width="10" height="10">',
  latecaptcha: '<p>One moment</p><div id="c"></div><script>setTimeout(() => { c.innerHTML = ' +
    '\'<iframe src="recaptcha/api2/anchor?k=x" width="304" height="78"></iframe>\'; }, 500);</script>',
  locked: '<div role="alert">Your account is locked. Contact the employer.</div>',
  codeonform: form(field(), 'codeonform') + '<p>Enter the code we sent</p><input autocomplete="one-time-code" name="c">',
  boundary: '<div class="ErrorBoundary"><h1>Welcome</h1><p>Blockers: none. Clock in at 9.</p></div>',
  footprint: '<h1>Welcome</h1><input id="footprint"><input name="notPrimaryEmail">',
  code: '<p>Enter the code we sent</p><input autocomplete="one-time-code" name="c">',
  badge: '<h1>Welcome</h1><input name="postalCode"><div class="grecaptcha-badge">' +
    '<iframe src="recaptcha/api2/anchor?k=x&size=invisible" width="256" height="60"></iframe></div>',
};

function serve() {
  const server = http.createServer((req, res) => {
    const url = new URL(req.url, 'http://x');
    res.setHeader('content-type', 'text/html');
    if (req.method === 'POST') {
      let body = '';
      req.on('data', c => { body += c; });
      req.on('end', () => {
        posted.push(body);
        const handoff = { sso: 'one', ssouser: 'useronly', crossdomain: 'welcome' }[url.searchParams.get('next')];
        if (handoff) {  // a hand-off to a sign-in page on another host
          res.writeHead(302, { location: `http://localhost:${server.address().port}/${handoff}` });
          return res.end();
        }
        res.end(AFTER[url.searchParams.get('next')] || '');
      });
      return;
    }
    const name = url.pathname.slice(1);
    if (name === 'hang') return;  // never answers: a part of the page that keeps the page from its end
    if (name === 'foreign') {  // the login form is in an iframe of another host (localhost and not 127.0.0.1)
      res.end(`<iframe src="http://localhost:${server.address().port}/one" width="600" height="300"></iframe>`);
      return;
    }
    if (name === 'foreignpw') {  // the username on the page, the password field in an iframe of another host
      res.end(`<input type="email" name="email"><iframe src="http://localhost:${server.address().port}/pwonly" width="600" height="200"></iframe>`);
      return;
    }
    if (name === 'pwonly') { res.end('<input type="password" name="pw">'); return; }
    if (name === 'useronly') { res.end('<p>Sign in</p><input type="email" name="loginfmt"><button>Next</button>'); return; }
    res.end(PAGES[name] || '<p>nothing</p>');
  });
  return new Promise(r => server.listen(0, '127.0.0.1', () => r(server)));
}

function freePort() {
  return new Promise(resolve => { const s = net.createServer(); s.listen(0, '127.0.0.1', () => { const p = s.address().port; s.close(() => resolve(p)); }); });
}

// The fake password manager. FAKE_MODE: ok | item-fail | hang | hang-item | nologin, and more below. FAKE_URLS: the URLs of the item as JSON.
const FAKE = path.join(tmp, 'pass-cli');
fs.writeFileSync(FAKE, `#!${['', 'usr', 'bin', 'env'].join('/')} node
const [cmd] = process.argv.slice(2);
const mode = process.env.FAKE_MODE;
if (mode === 'hang') setInterval(() => {}, 1000);
else if (cmd === 'info') process.exit(mode === 'nologin' || mode === 'relogin' ? 1 : 0);
else if (cmd === 'login') process.exit(mode === 'relogin' && process.env['${MAKER}_PASS_PERSONAL_ACCESS_TOKEN'] === 'pst_fake::fake' ? 0 : 1);
else if (cmd === 'item' && mode === 'badjson') console.log('{not json ${CANARY}');
else if (cmd === 'item' && mode === 'hang-item') setInterval(() => {}, 1000);
else if (cmd === 'item' && process.argv[3] === 'create') {  // create: create-fail fails; each other mode marks the item as made
  if (mode === 'create-fail') process.exit(1);
  require('fs').writeFileSync(process.env.FAKE_MARK, process.argv.join(' ')); console.log('${CANARY}');
}
else if (cmd === 'item' && mode === 'create-viewerr') { console.error('Error: request timed out'); process.exit(1); }
else if (cmd === 'item' && mode.startsWith('create') && !require('fs').existsSync(process.env.FAKE_MARK)) {
  console.error('Error: No item found with title: Some Item'); process.exit(1); }
else if (cmd === 'item') {
  if (mode === 'item-fail') { console.error('boom ${CANARY}'); process.exit(1); }
  const urls = JSON.parse(process.env.FAKE_URLS || '[]');
  console.log(JSON.stringify({ item: { content: { title: 'T', content: { Login: {
    email: mode === 'nouser' ? '' : '${USER}', username: '',
    password: mode === 'nopassword' ? '' : mode === 'objpassword' ? { bad: 1 } : '${CANARY}',
    urls: mode.startsWith('autofill') ? [] : urls, totp_uri: '',
    autofill_urls: !mode.startsWith('autofill') ? [] : urls.map(url => mode === 'autofill' ? { url } : { url, mode: mode.slice(9) }) } } } } }));
}
`, { mode: 0o755 });
const MARK = path.join(tmp, 'created');
// The stand-in of the form tool: it writes down each call of the helper. No program of the user is called.
const TOOL_LOG = path.join(tmp, 'tool.log');
fs.writeFileSync(path.join(tmp, 'agent-browser'), `#!${['', 'bin', 'sh'].join('/')}
echo "$AGENT_BROWSER_SESSION $*" >> "${TOOL_LOG}"
echo "agent-browser 9.9.9"
`, { mode: 0o755 });
process.env.PATH = tmp + path.delimiter + process.env.PATH;
fs.mkdirSync(path.join(HOME, '.config', 'agent-find-me-a-job'), { recursive: true });
fs.writeFileSync(path.join(HOME, '.config', 'agent-find-me-a-job', 'pass-token'), 'pst_fake::fake', { mode: 0o600 });
for (const my of [MY, ASKS]) { set(my, 'computer.tools.password_manager', FAKE); set(my, 'computer.tools.password_vault', 'Portals'); }
set(ASKS, 'profile.apply.accounts', 'off');

function run(folder, mode, urls, args, killAfter) {
  return new Promise(resolve => {
    const env = { ...process.env, HOME, AFMAJ_MY: folder, FAKE_MODE: mode, FAKE_MARK: MARK, FAKE_URLS: JSON.stringify(urls),
      FILL_LOGIN_EXTRA_SHARED_ROOTS: 'shared.localhost', FILL_LOGIN_WAIT_MS: '8000', FILL_LOGIN_PASS_TIMEOUT_MS: '2000' };
    const child = spawn('node', [SCRIPT, ...(args || ['Some Item'])], { env });
    let out = '', err = '';
    if (killAfter) setTimeout(() => child.kill('SIGTERM'), killAfter);
    const killer = setTimeout(() => child.kill('SIGKILL'), 120000);  // a run that hangs fails the case, and the test goes on
    child.stdout.on('data', d => { out += d; });
    child.stderr.on('data', d => { err += d; });
    child.on('close', code => { clearTimeout(killer); resolve({ out, err, code }); });
  });
}

(async () => {
  const server = await serve();
  const web = `http://127.0.0.1:${server.address().port}`;
  const port = await freePort();
  for (const my of [MY, BARE, ASKS]) set(my, 'computer.ports.form_browser', port);  // the helper reads the port from the settings
  if (IN_FIREFOX) for (const my of [MY, BARE, ASKS]) set(my, 'computer.browsers.form_browser', BROWSER);
  fs.mkdirSync(path.join(tmp, 'profile'));
  const start = IN_FIREFOX
    ? ['--headless', '--no-remote', '--remote-debugging-port', String(port), '--profile', path.join(tmp, 'profile'), 'about:blank']
    : ['--headless=new', '--no-sandbox', `--remote-debugging-port=${port}`,
      `--user-data-dir=${path.join(tmp, 'profile')}`, 'about:blank'];
  const browserProcess = spawn(BROWSER, start, { stdio: 'ignore' });
  const cleanup = () => { browserProcess.kill('SIGKILL'); server.close(); fs.rmSync(tmp, { recursive: true, force: true }); };
  browserProcess.on('error', () => { console.log('FAIL the browser did not start'); cleanup(); process.exit(1); });
  process.on('unhandledRejection', e => { console.log(`FAIL the test crashed: ${e && e.message}`); cleanup(); process.exit(1); });
  let remote;
  for (let i = 0; i < 150 && !remote; i++) {
    remote = IN_FIREFOX ? await firefox.answers(port) : await engine.connectOverCDP(`http://127.0.0.1:${port}`).catch(() => null);
    if (!remote) await new Promise(r => setTimeout(r, 200));
  }
  if (!remote) { console.log('FAIL the browser did not open its debugging port in 30 s'); cleanup(); process.exit(1); }
  // Firefox has one control session: the test takes it to open the pages and gives it back, then the helper takes it,
  // and the test takes it again. So each case also proves that the helper gave it back.
  let held = null;
  async function session() {
    if (!held) held = await firefox.connect(port);
    if (!held || held === 'busy') { console.log('FAIL the helper did not give the control session back'); cleanup(); process.exit(1); }
    return held;
  }
  const giveBack = async () => { if (held) await held.end(); held = null; };
  async function tab(address) {
    if (!IN_FIREFOX) { const pg = await remote.contexts()[0].newPage(); await pg.goto(address); return pg; }
    const { context } = await (await session()).send('browsingContext.create', { type: 'tab' });
    await held.send('browsingContext.navigate', { context, url: address, wait: 'complete' });
    // Firefox gives a tab a new number in each control session. A case opens one tab, or it asks for the first of them.
    const mine = async () => (await session()).contexts()[0].pages().find(p => p.url() !== 'about:blank');
    return { evaluate: async fn => (await mine()).evaluate(fn),
      close: async () => { const { id } = await mine(); await held.send('browsingContext.close', { context: id }); } };
  }
  let failures = 0, count = 0;
  const [SHARD_I, SHARD_N] = (process.env.SHARD || '0/1').split('/').map(Number);

  async function check(name, { pages, mode = 'ok', urls = [web], expect, posts, args, dom, killAfter, my = MY }) {
    if (process.env.ONLY && !name.includes(process.env.ONLY)) return;
    if (count++ % SHARD_N !== SHARD_I) return;
    posted = [];
    fs.rmSync(MARK, { force: true });
    const opened = [];
    for (const p of pages) opened.push(await tab(p.startsWith('http') ? p : web + '/' + p));
    await giveBack();
    const result = await run(my, mode, urls, args, killAfter);
    const want = expect === 'ok' ? 'ok\n' : `failed: ${expect}\n`;
    const problems = [];
    if (result.out !== want) problems.push(`stdout ${JSON.stringify(result.out)}, want ${JSON.stringify(want)}`);
    if (result.err !== '') problems.push(`stderr not empty: ${JSON.stringify(result.err)}`);
    if ((result.out + result.err).includes(CANARY)) problems.push('canary password printed');
    if (result.code !== (expect === 'ok' ? 0 : expect === 'usage' ? 2 : 1)) problems.push(`exit ${result.code}`);
    if (dom && await dom(opened[0]) !== true) problems.push('form fields not as expected');
    if (posts !== undefined && posts(posted) !== true) problems.push(`posted ${JSON.stringify(posted).split(CANARY).join('<canary>')}`);
    for (const pg of opened) await pg.close();
    if (problems.length) { failures++; console.log(`FAIL ${name}: ${problems.join('; ')}`); }
    else console.log(`ok   ${name}`);
  }
  const gotLogin = p => p.length === 1 && p[0].includes(encodeURIComponent(USER)) && p[0].includes(CANARY);
  const nothing = p => p.length === 0;

  const signedUp = p => p.length === 1 && p[0].includes(encodeURIComponent(USER)) && p[0].split(CANARY).length === 3;
  // The yes of the user for a new account: the host of the site.
  const createArgs = (yes = ['--yes', new URL(web).hostname]) => ['--create', 'Some Item', '--url', web, '--email', USER, ...yes];
  const noItemMade = p => p.length === 0 && !fs.existsSync(MARK);
  const pwEmpty = pg => pg.evaluate(() => [...document.querySelectorAll('input[type=password]')].every(i => i.value === ''));
  const allEmpty = pg => pg.evaluate(() => [...document.querySelectorAll('input:not([type=checkbox])')].every(i => i.value === ''));
  await check('create: the default makes the account with no yes: a missing item is created, filled and submitted',
    { pages: ['reg'], mode: 'create', expect: 'ok', posts: signedUp, args: createArgs([]) });
  await check('create: the default uses an item that exists with no yes',
    { pages: ['reg'], expect: 'ok', posts: p => signedUp(p) && !fs.existsSync(MARK), args: createArgs([]) });
  await check('create: with the switch off and no yes of the user no account and no item is made, and nothing is filled',
    { pages: ['reg'], mode: 'create', my: ASKS, expect: 'ask-user', posts: noItemMade, dom: allEmpty, args: createArgs([]) });
  await check('create: with the switch off the yes for the site makes the account',
    { pages: ['reg'], mode: 'create', my: ASKS, expect: 'ok', posts: signedUp, args: createArgs() });
  await check('create: a yes for another site is no yes, with each value of the switch',
    { pages: ['reg'], mode: 'create', expect: 'ask-user', posts: noItemMade, dom: allEmpty, args: createArgs(['--yes', new URL(OTHER).hostname]) });
  await check('create: with the switch off an item that exists still needs the yes',
    { pages: ['reg'], my: ASKS, expect: 'ask-user', posts: nothing, dom: allEmpty, args: createArgs([]) });
  await check('create: a new account is for one host, so a tab of the item on another host gets nothing',
    { pages: ['reg'], expect: 'no-tab', posts: nothing, dom: allEmpty,
      args: ['--create', 'Some Item', '--url', web.replace('127.0.0.1', 'localhost'), '--email', USER] });
  await check('a password field that the page put in the place of the filled one is emptied too', { pages: ['swapped'], expect: 'still-on-login', dom: pwEmpty });
  await check('--yes without --create', { pages: [], expect: 'usage', args: ['Some Item', '--yes', new URL(web).hostname] });
  await check('no password manager in the computer file: nothing is filled', { pages: ['one'], my: BARE, expect: 'no-manager', posts: nothing, dom: allEmpty });
  await check('create: existing item fills both password fields and the email, then submits',
    { pages: ['reg'], expect: 'ok', posts: p => signedUp(p) && !fs.existsSync(MARK), args: createArgs() });
  await check('create: missing item is created, then filled and submitted',
    { pages: ['reg'], mode: 'create', expect: 'ok', posts: signedUp, args: createArgs() });
  await check('create: a form whose create button has no type is sent with that button',
    { pages: ['regsf'], mode: 'create', expect: 'ok', args: createArgs() });
  await check('login: an untyped Show toggle is not taken for the submit button', { pages: ['toggle'], expect: 'ok' });
  await check('create: the item is made with the title, the email, the URL and a generated password',
    { pages: ['reg'], mode: 'create', expect: 'ok', args: createArgs(), posts: () => {
      const made = fs.readFileSync(MARK, 'utf8');
      return ['--title Some Item', `--email ${USER}`, `--url ${web}`, '--generate-password='].every(part => made.includes(part)); } });
  await check('create: item view fails for another reason, so no item is made', { pages: ['reg'], mode: 'create-viewerr', expect: 'pass-item',
    posts: noItemMade, args: createArgs() });
  await check('create: a login form above the sign-up form gets nothing', { pages: ['loginandreg'], mode: 'create', expect: 'ok',
    args: createArgs(),
    posts: p => p.length === 1 && p[0].startsWith('email=') && p[0].split(CANARY).length === 3 && !p[0].includes('lp=') });
  await check('create: failure after the item was made says so', { pages: ['regstuck'], mode: 'create', expect: 'still-on-login (item created)',
    dom: pwEmpty, args: createArgs() });
  await check('create: email asked twice gets it twice', { pages: ['regtwice'], expect: 'ok', args: createArgs(),
    posts: p => p.length === 1 && p[0].split(encodeURIComponent(USER)).length === 3 });
  await check('create: form-less page, only the sign-up block is filled and clicked', { pages: ['divboth'], expect: 'ok', args: createArgs(),
    posts: p => p.length === 1 && p[0].includes(`re=${encodeURIComponent(USER)}`) && p[0].includes(`r1=${CANARY}&r2=${CANARY}`) &&
      p[0].includes('le=&lp=&ne=') });
  await check('a field the page refills is reported, not left silently', { pages: ['sticky'], expect: 'not-cleared' });
  await check('killed while waiting still empties the password field', { pages: ['quiet'], expect: 'error', dom: pwEmpty, killAfter: 4000 });
  await check('create: create refused', { pages: ['reg'], mode: 'create-fail', expect: 'pass-create', posts: nothing, args: createArgs() });
  await check('create: no password field, so no item is made', { pages: ['nopw'], mode: 'create', expect: 'no-password-field', posts: noItemMade, args: createArgs() });
  await check('create: no matching tab, so no item is made', { pages: ['reg'], mode: 'create', expect: 'no-tab', posts: noItemMade,
    args: ['--create', 'Some Item', '--url', OTHER, '--email', USER, '--yes', new URL(OTHER).hostname] });
  await check('create: no --url', { pages: [], expect: 'usage', args: ['--create', 'Some Item', '--email', USER] });
  await check('create: no --email', { pages: [], expect: 'usage', args: ['--create', 'Some Item', '--url', web] });
  await check('--url without --create', { pages: [], expect: 'usage', args: ['Some Item', '--url', web] });
  await check('create: sign-up refused in place leaves no password in the fields',
    { pages: ['regstuck'], expect: 'still-on-login', dom: pwEmpty, args: createArgs() });
  await check('login refused in place leaves no password in the field', { pages: ['stuck'], expect: 'still-on-login', dom: pwEmpty });
  await check('captcha in place leaves no password in the field', { pages: ['stuckcaptcha'], expect: 'captcha', dom: pwEmpty });
  await check('one-step form', { pages: ['one'], expect: 'ok', posts: gotLogin });
  await check('two-step form', { pages: ['two'], expect: 'ok', posts: gotLogin });
  await check('a div as the button, no form', { pages: ['workday'], expect: 'ok', posts: gotLogin });
  await check('cookie banner covers the submit button', { pages: ['overlay'], expect: 'ok', posts: gotLogin });
  await check('same-host iframe', { pages: ['frame'], expect: 'ok', posts: gotLogin });
  await check('foreign-host iframe gets nothing', { pages: ['foreign'], expect: 'no-username-field', posts: nothing });
  await check('wrong password stays on login', { pages: ['wrong'], expect: 'still-on-login' });
  await check('captcha after submit', { pages: ['captcha'], expect: 'captcha' });
  await check('captcha on the login form itself', { pages: ['captchaform'], expect: 'captcha' });
  await check('email code after submit', { pages: ['code'], expect: 'code' });
  await check('badge and postalCode are not a challenge', { pages: ['badge'], expect: 'ok', posts: gotLogin });
  const lh = web.replace('127.0.0.1', 'localhost'), sub = web.replace('127.0.0.1', 'login.localhost');
  await check('subdomain tab matches parent item', { pages: [sub + '/one'], urls: [lh], expect: 'ok', posts: gotLogin });
  await check('parent tab does not match subdomain item', { pages: [lh + '/one'], urls: [sub], expect: 'no-tab', posts: nothing });
  await check('item host differs from every tab', { pages: ['one'], urls: [OTHER], expect: 'no-tab', posts: nothing });
  await check('item without URL', { pages: ['one'], urls: [], expect: 'no-url', posts: nothing });
  await check('two matching tabs', { pages: ['one', 'one'], expect: 'many-tabs', posts: nothing });
  await check('nothing on the port', { pages: [], args: ['Some Item', '--port', '1'], expect: 'no-browser' });
  await check('item view fails', { pages: ['one'], mode: 'item-fail', expect: 'pass-item', posts: nothing });
  await check('pass-cli hangs', { pages: ['one'], mode: 'hang', expect: 'pass-login', posts: nothing });
  await check('not logged in and login fails', { pages: ['one'], mode: 'nologin', expect: 'pass-login', posts: nothing });
  await check('no item title', { pages: [], args: [], expect: 'usage' });
  await check('--port without a value', { pages: [], args: ['Some Item', '--port'], expect: 'usage' });
  await check('session expired, token login works', { pages: ['one'], mode: 'relogin', expect: 'ok', posts: gotLogin });
  await check('item view returns bad JSON', { pages: ['one'], mode: 'badjson', expect: 'pass-item', posts: nothing });
  await check('item has no password', { pages: ['one'], mode: 'nopassword', expect: 'pass-item', posts: nothing });
  await check('--port not a number', { pages: [], args: ['Some Item', '--port', 'abc'], expect: 'usage' });
  await check('search form before a form-less login', { pages: ['searchdiv'], expect: 'ok', posts: gotLogin });
  await check('newsletter email field above the login', { pages: ['twoemail'], expect: 'ok', posts: gotLogin });
  await check('form-less login with no button never clicks a header search', { pages: ['headersearch'], expect: 'still-on-login', posts: nothing });
  await check('item URL only in autofill_urls', { pages: ['one'], mode: 'autofill', expect: 'ok', posts: gotLogin });
  await check('form-less login nested deep', { pages: ['deep'], expect: 'ok', posts: gotLogin });
  await check('lockout page with an SVG error icon', { pages: ['svglock'], expect: 'still-on-login' });
  await check('post-login page with a hanging image', { pages: ['slowimg'], expect: 'ok', posts: gotLogin });
  await check('SSO hand-off inside the login iframe', { pages: ['framesso'], expect: 'still-on-login' });
  await check('item URL with another port', { pages: ['one'], urls: [web.replace(/:\d+$/, ':1')], expect: 'no-tab', posts: nothing });
  await check('item without username or email', { pages: ['one'], mode: 'nouser', expect: 'pass-item', posts: nothing });
  await check('login that lands on another domain', { pages: ['crossdomain'], expect: 'ok', posts: gotLogin });
  await check('welcome notice with role=alert after login', { pages: ['toast'], expect: 'ok', posts: gotLogin });
  await check('error box holding only hidden text', { pages: ['hiddenerr'], expect: 'ok', posts: gotLogin });
  await check('form with no button and a Continue button outside', { pages: ['nobutton'], expect: 'ok', posts: gotLogin });
  await check('second step asks for an email code', { pages: ['twocode'], expect: 'code' });
  await check('item URL without a port, tab on another port', { pages: ['one'], urls: [web.replace(/:\d+$/, '')], expect: 'no-tab', posts: nothing });
  await check('unexpected item shape gives error', { pages: ['one'], mode: 'objpassword', expect: 'error', posts: nothing });
  await check('item view hangs', { pages: ['one'], mode: 'hang-item', expect: 'pass-item', posts: nothing });
  const noCanary = p => !p.join().includes(CANARY);
  await check('password field in a foreign-host iframe', { pages: ['foreignpw'], expect: 'no-password-field', posts: noCanary });
  await check('password step never appears', { pages: ['nopw'], expect: 'no-password-field', posts: noCanary });
  await check('hand-off to a sign-in page on another host', { pages: ['sso'], expect: 'still-on-login' });
  await check('search form before the login form', { pages: ['search'], expect: 'ok', posts: gotLogin });
  await check('hand-off to a username-only sign-in page', { pages: ['ssouser'], expect: 'still-on-login' });
  await check('captcha that appears after the form is gone', { pages: ['latecaptcha'], expect: 'captcha' });
  await check('lockout page without a form', { pages: ['locked'], expect: 'still-on-login' });
  await check('login form renders late', { pages: ['slow'], expect: 'ok', posts: gotLogin });
  await check('hidden code field is not a code page', { pages: ['hiddencode'], expect: 'ok', posts: gotLogin });
  await check('https item never goes to an http tab', { pages: ['one'], urls: [web.replace('http:', 'https:')], expect: 'no-tab', posts: nothing });
  await check('autofill URL marked Never is not trusted', { pages: ['one'], mode: 'autofill-Never', expect: 'no-url', posts: nothing });
  await check('Exact autofill URL does not cover a subdomain', { pages: [sub + '/one'], urls: [lh], mode: 'autofill-Exact', expect: 'no-tab', posts: nothing });
  await check('Exact autofill URL on its own host', { pages: ['one'], mode: 'autofill-Exact', expect: 'ok', posts: gotLogin });
  await check('password field renders late on a one-step form', { pages: ['latepw'], expect: 'ok', posts: gotLogin });
  await check('code field under a login form still shown', { pages: ['codeonform'], expect: 'code' });
  await check('ErrorBoundary wrapper and Blockers text after login', { pages: ['boundary'], expect: 'ok', posts: gotLogin });
  await check('footprint and notPrimary fields are not a code field', { pages: ['footprint'], expect: 'ok', posts: gotLogin });
  const wd = web.replace('127.0.0.1', 'wd3.shared.localhost'), tenant = web.replace('127.0.0.1', 'acme.wd3.shared.localhost');
  const sf = web.replace('127.0.0.1', 'career5.shared.localhost');
  await check('shared-platform host does not cover other tenants', { pages: [tenant + '/one'], urls: [wd + '/x'], expect: 'no-tab', posts: nothing });
  await check('shared-platform tenant item on its own host', { pages: [tenant + '/one'], urls: [tenant + '/x'], expect: 'ok', posts: gotLogin });
  await check('shared-platform item with company= on another company', { pages: [sf + '/one?company=beta'], urls: [sf + '/x?company=acme'], expect: 'no-tab', posts: nothing });
  await check('shared-platform item with company= on the same company', { pages: [sf + '/one?company=ACME'], urls: [sf + '/x?company=acme'], expect: 'ok', posts: gotLogin });

  if (IN_FIREFOX) {
    const calls = fs.existsSync(TOOL_LOG) ? fs.readFileSync(TOOL_LOG, 'utf8') : '';
    if (calls.includes(CANARY) || calls.includes(USER) || !process.env.ONLY && !calls.includes(`form-browser-${port} close`)) {
      failures++;
      console.log('FAIL the form tool got a value of the login, or it was not asked to give the browser back');
    }
    await giveBack();
    const other = await firefox.connect(port);  // another program holds the one control session
    const busy = await run(MY, 'ok', [web]);
    if (busy.out !== 'failed: browser-busy\n') { failures++; console.log(`FAIL a held browser is one line: ${JSON.stringify(busy.out)}`); }
    await other.end();
  } else await remote.close().catch(() => {});
  cleanup();
  console.log(failures ? `${failures} failed` : `all passed (${count} cases, this run: each case ${SHARD_I} of ${SHARD_N})`);
  process.exit(failures ? 1 : 0);
})();
