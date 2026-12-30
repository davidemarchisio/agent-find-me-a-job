// The pages of Firefox for the login helper (scripts/fill_login.js), over the control protocol of its port (WebDriver BiDi).
// The package that drives the other browsers cannot connect to a Firefox that runs. This module has the few functions of that
// package that the helper uses, with the same names and the same results, so the steps and the checks of the helper are one text.
//
// Firefox has one control session. The form tool (scripts/form_port.py) holds it between two commands, so connect() first
// ends the session of that tool, and end() gives it back: the next command of the form tool connects again by itself.
// A value goes from this process to Firefox on this computer and through no other program: the process of the form tool
// repeats each command that it gets to each program that listens to it, so a password never goes through it.
//
// Each script runs apart from the scripts of the page (a sandbox). An element is bound to the document in which it was found:
// after a change of the page Firefox knows it no more, so a value never reaches another document.
//
// Python and the shell do not run this file. Test: python3 scripts/test_fill_login.py
const http = require('http');
const path = require('path');
const { spawnSync } = require('child_process');

// The words of Firefox on its port, as in scripts/system.py (FIREFOX_SIGN, FIREFOX_PAGE).
const SIGN = 'The handshake request has incorrect Upgrade header', PAGE = 'session';
const ENTER = '\uE007', LIMIT = 10000;
const sleep = ms => new Promise(r => setTimeout(r, ms));

// True when Firefox answers on this port. The request takes no control session.
const answers = port => new Promise(resolve => {
  const ask = http.get({ host: '127.0.0.1', port, path: `/${PAGE}`, timeout: 3000 }, reply => {
    let text = '';
    reply.on('data', part => { if (text.length < 1000) text += part; });
    reply.on('error', () => resolve(false));
    reply.on('end', () => resolve(text.includes(SIGN)));
  });
  ask.on('timeout', () => ask.destroy());
  ask.on('error', () => resolve(false));
});

// True when the form browser of the settings is Firefox.
const saved = () => !!(spawnSync('python3', ['-B', path.join(__dirname, 'system.py'), 'sign', 'form'],
  { stdio: ['ignore', 'pipe', 'ignore'], encoding: 'utf8', timeout: 20000 }).stdout || '').trim();

// End the control session of the form tool on this port. Its next command starts a new one.
function release(port) {
  const tool = spawnSync('python3', ['-B', path.join(__dirname, 'system.py'), 'tool'], { stdio: ['ignore', 'pipe', 'ignore'], encoding: 'utf8', timeout: 20000 });
  if (tool.status !== 0) return;  // no form tool on this computer: it holds nothing
  spawnSync(tool.stdout.trim(), ['close'], { stdio: 'ignore', timeout: 20000,
    env: { ...process.env, AGENT_BROWSER_SESSION: `form-browser-${port}`, AGENT_BROWSER_NO_VERSION_CHECK: '1' } });
}

// The functions that run in a page.
// The elements of a list of steps. As in the package: a CSS selector finds an element below an open shadow root too.
function search(steps, root) {
  const below = r => [r, ...[...r.querySelectorAll('*')].filter(e => e.shadowRoot).flatMap(e => below(e.shadowRoot))];
  const css = (scope, sel) => below(scope).flatMap(r => [...r.querySelectorAll(sel)]);
  const shown = e => e.checkVisibility({ visibilityProperty: true }) && !e.closest('[aria-hidden=true]');
  const name = e => ((e.getAttribute('aria-labelledby') || '').split(/\s+/).filter(Boolean).map(id => e.ownerDocument.getElementById(id))
    .filter(Boolean).map(l => l.textContent).join(' ') || e.getAttribute('aria-label') || (e.matches('input') ? e.value || e.alt : e.innerText) ||
    e.title || '').replace(/\s+/g, ' ').trim();
  let found = [root || document];
  for (const [kind, what, flags] of steps) {
    if (kind === 'form') found = found.map(e => e.parentElement && e.parentElement.closest('form')).filter(Boolean);
    else if (kind === 'css') found = found.flatMap(e => css(e, what));
    else if (kind === 'text') found = found.filter(e => new RegExp(what, flags).test(e.textContent.replace(/\s+/g, ' ').trim()));
    else found = found.flatMap(e => css(e, 'button, input[type=button], input[type=submit], input[type=reset], input[type=image], summary, [role=button]'))
      .filter(e => (!e.hasAttribute('role') || e.getAttribute('role') === 'button') && shown(e) && new RegExp(what, flags).test(name(e)));
  }
  return [...new Set(found)];
}
const visible = e => { const r = e.getBoundingClientRect(); return e.isConnected && r.width > 0 && r.height > 0 && getComputedStyle(e).visibility === 'visible'; };
// Write a text as a user does: the page sees the events of an input. An empty text also ends the list of the undo command.
function write(e, text) {
  if (!e.isConnected || e.disabled || e.readOnly) return false;
  if (text) {
    e.focus();
    e.select();
    if (document.execCommand('insertText', false, text) && e.value === text) return true;
  }
  e.value = text;
  e.dispatchEvent(new Event('input', { bubbles: true, composed: true }));
  e.dispatchEvent(new Event('change', { bubbles: true }));
  return true;
}
// True when a click in the middle of the element reaches it: nothing covers it.
function free(e) {
  if (!e.isConnected || e.disabled) return false;
  e.scrollIntoView({ block: 'center', inline: 'center', behavior: 'instant' });
  const r = e.getBoundingClientRect();
  let hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
  while (hit && hit.shadowRoot && hit.shadowRoot.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2) && hit !== e) {
    const inner = hit.shadowRoot.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
    if (inner === hit) break;
    hit = inner;
  }
  for (; hit; hit = hit.parentNode || hit.host) if (hit === e) return true;
  return false;
}

class Handle {
  constructor(frame, id) { this.frame = frame; this.id = id; }
  evaluate(fn, arg) { return this.frame.call(fn, [this, arg]); }
  isVisible() { return this.evaluate(visible); }
  async fill(text) { if (typeof text !== 'string' || !await this.evaluate(write, text)) throw new Error('not filled'); }
  act(actions) { return this.frame.browser.send('input.performActions', { context: this.frame.id, actions }); }
}

// An element, or the search for one: `steps` start at `root`, a handle, or at the document of the frame.
class Locator {
  constructor(frame, steps, root) { this.frame = frame; this.steps = steps; this.root = root; }
  step(...step) { return new Locator(this.frame, [...this.steps, step], this.root); }
  locator(sel) { return sel === 'xpath=ancestor::form[1]' ? this.step('form') : this.step('css', sel); }
  filter({ hasText }) { return this.step('text', hasText.source, hasText.flags); }
  getByRole(role, { name }) { return this.step(role, name.source, name.flags); }
  async all() { return (await this.frame.nodes(search, [this.steps, this.root])).map(node => new Locator(this.frame, [], node)); }
  async count() { return (await this.all()).length; }
  async elementHandle() {
    const node = this.steps.length ? ((await this.all())[0] || {}).root : this.root;
    if (!node) throw new Error('no element');
    return node;
  }
  async evaluate(fn, arg) { return (await this.elementHandle()).evaluate(fn, arg); }
  async evaluateHandle(fn) { return (await this.frame.nodes(fn, [await this.elementHandle()]))[0]; }
  isVisible() { return this.evaluate(visible); }
  inputValue() { return this.evaluate(e => e.value); }
  async click({ trial, timeout }) {
    const node = await this.elementHandle();
    for (const end = Date.now() + timeout; !(await node.isVisible() && await node.evaluate(free)); await sleep(100))
      if (Date.now() > end) throw new Error('covered');
    if (trial) return;
    await node.act([{ type: 'pointer', id: 'mouse', actions: [
      { type: 'pointerMove', x: 0, y: 0, origin: { type: 'element', element: { sharedId: node.id } } },
      { type: 'pointerDown', button: 0 }, { type: 'pointerUp', button: 0 }] }]);
  }
  async press() {  // the helper presses one key only: Enter
    const node = await this.elementHandle();
    await node.evaluate(e => e.focus());
    await node.act([{ type: 'key', id: 'keys', actions: [{ type: 'keyDown', value: ENTER }, { type: 'keyUp', value: ENTER }] }]);
  }
}

class Frame {
  constructor(browser, id, url, parent) { this.browser = browser; this.id = id; this.address = url; this.parent = parent; }
  url() { return this.address; }
  isDetached() { return this.browser.known.get(this.id) !== this; }
  locator(sel) { return new Locator(this, [['css', sel]]); }
  getByRole(role, { name }) { return new Locator(this, [[role, name.source, name.flags]]); }
  evaluate(fn, arg) { return this.call(fn, [arg]); }
  async raw(text, args) {
    const { result, type } = await this.browser.send('script.callFunction', { functionDeclaration: text, awaitPromise: true,
      target: { context: this.id, sandbox: 'login-helper' }, serializationOptions: { maxDomDepth: 0, maxObjectDepth: 1 },
      arguments: args.map(a => a instanceof Handle ? { sharedId: a.id } : { type: 'string', value: JSON.stringify(a ?? null) }) });
    if (type !== 'success') throw new Error('a script failed');  // no detail: it can hold a value
    return result;
  }
  static given = 'a.map(x => typeof x === "string" ? JSON.parse(x) : x)';
  async call(fn, args) { return JSON.parse((await this.raw(`async (...a) => JSON.stringify(await (${fn})(...${Frame.given})) ?? "null"`, args)).value); }
  async nodes(fn, args) {
    const { value } = await this.raw(`(...a) => [(${fn})(...${Frame.given})].flat()`, args);
    return value.filter(one => one.sharedId).map(one => new Handle(this, one.sharedId));
  }
  // The frames of this page: the page itself, then each frame below it.
  frames() { return [this, ...[...this.browser.known.values()].filter(f => f.parent === this.id).flatMap(f => f.frames())]; }
  front() { return this.browser.send('browsingContext.activate', { context: this.id }); }
}

class Remote {
  constructor(socket) {
    this.socket = socket; this.last = 0; this.waits = new Map(); this.known = new Map();
    socket.onmessage = message => this.got(JSON.parse(message.data));
    socket.onclose = () => { for (const { bad } of this.waits.values()) bad(new Error('closed')); this.waits.clear(); };
  }
  got({ id, type, result, method, params }) {
    if (type === 'event') {
      if (method === 'browsingContext.contextCreated') this.add(params);
      else if (method === 'browsingContext.contextDestroyed') this.known.delete(params.context);
      else if (this.known.has(params.context)) this.known.get(params.context).address = params.url;
      return;
    }
    const wait = this.waits.get(id);
    if (!wait) return;
    this.waits.delete(id);
    clearTimeout(wait.timer);
    if (type === 'success') wait.good(result); else wait.bad(new Error('refused'));
  }
  add({ context, url, parent, children }) {
    this.known.set(context, new Frame(this, context, url, parent || null));
    for (const child of children || []) this.add({ ...child, parent: context });
  }
  send(method, params = {}) {
    return new Promise((good, bad) => {
      const id = ++this.last;
      const timer = setTimeout(() => { this.waits.delete(id); bad(new Error('no answer')); }, LIMIT);
      this.waits.set(id, { good, bad, timer });
      this.socket.send(JSON.stringify({ id, method, params }));
    });
  }
  contexts() { return [{ pages: () => [...this.known.values()].filter(f => !f.parent) }]; }
  async end() { await this.send('session.end').catch(() => {}); this.socket.close(); }
}

// The browser on this port, "busy" when another program holds its one control session, or null.
async function connect(port) {
  release(port);
  for (let turn = 0; turn < 5; turn++) {  // the session of the form tool can need a moment to end
    if (turn) await sleep(300);
    const socket = new WebSocket(`ws://127.0.0.1:${port}/${PAGE}`);
    const open = await new Promise(r => { socket.onopen = () => r(true); socket.onerror = () => r(false); setTimeout(() => r(false), LIMIT).unref(); });
    if (!open) return null;
    const browser = new Remote(socket);
    if (!await browser.send('session.new', { capabilities: {} }).then(() => true, () => false)) { socket.close(); continue; }
    try {
      await browser.send('session.subscribe', { events: ['contextCreated', 'contextDestroyed', 'navigationCommitted', 'fragmentNavigated',
        'historyUpdated', 'domContentLoaded', 'load'].map(name => `browsingContext.${name}`) });
      for (const top of (await browser.send('browsingContext.getTree')).contexts) browser.add(top);
      return browser;
    } catch { await browser.end(); return null; }
  }
  return 'busy';
}

module.exports = { answers, connect, saved, SIGN, PAGE };
