#!/usr/bin/env node
// The task board of the job search: one JSON file, one CLI, one page. No dependencies.
// A changed copy of the file board.js of a task board of the owner of this repo: see THIRD-PARTY.md.
// Run it through its launcher, scripts/board.py: the launcher gives the board file and the actor.
const fs = require('fs');
const path = require('path');
const http = require('http');

const FILE = process.env.BOARD_FILE; // the launcher sets it: the board file is in the personal folder
const LOCK = FILE + '.lock';
const STATUSES = ['todo', 'doing', 'blocked', 'applied', 'interview', 'done'];
const WHENS = ['now', 'next', 'later'];

// ---------- storage ----------
function load() {
  try { return JSON.parse(fs.readFileSync(FILE, 'utf8')); }
  catch (e) { if (e.code === 'ENOENT') return { next_id: 1, tasks: [] }; throw e; }
}
function save(board) {
  fs.mkdirSync(path.dirname(FILE), { recursive: true });
  const tmp = FILE + '.' + process.pid + '.tmp';
  fs.writeFileSync(tmp, JSON.stringify(board, null, 2) + '\n');
  fs.renameSync(tmp, FILE); // atomic on the same filesystem
}
function lock() {
  fs.mkdirSync(path.dirname(FILE), { recursive: true });
  const deadline = Date.now() + 3000;
  for (;;) {
    try { fs.writeFileSync(LOCK, String(process.pid), { flag: 'wx' }); return; }
    catch (e) {
      if (e.code !== 'EEXIST') throw e;
      try { if (Date.now() - fs.statSync(LOCK).mtimeMs > 10000) fs.unlinkSync(LOCK); } catch {} // stale
      if (Date.now() > deadline) throw new Error('board is locked by another process (' + LOCK + ')');
      Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, 50);
    }
  }
}
function unlock() { try { fs.unlinkSync(LOCK); } catch {} }
// Run fn(board) under the lock and persist the result.
function mutate(fn) {
  lock();
  try { const b = load(); const r = fn(b); save(b); return r; }
  finally { unlock(); }
}

// ---------- domain ----------
function now() { return new Date().toISOString(); }
function find(board, id) {
  const t = board.tasks.find(t => t.id === Number(id));
  if (!t) throw new Error('no task #' + id);
  return t;
}
function record(t, by, type, text) {
  t.history.push({ at: now(), by, type, text });
  t.updated_at = t.history[t.history.length - 1].at;
}
function checkUrl(url) { // only http(s): the board page renders it as a link
  if (url && !/^https?:\/\//.test(url)) throw new Error('url must be an address (https://...)');
}
function checkInitiative(v) { // a bare --initiative parses as true
  if (v !== undefined && typeof v !== 'string') throw new Error('initiative needs a name: --initiative <name>');
}
function isReady(board, t) {
  return (t.status === 'todo') &&
    t.deps.every(d => { const x = board.tasks.find(y => y.id === d); return x && x.status === 'done'; });
}

const ops = {
  add(board, by, { title, project, spec = '', deps = [], branch = '', when = 'later', initiative = '' }) {
    if (!title) throw new Error('title required');
    checkInitiative(initiative);
    if (!WHENS.includes(when)) throw new Error('when must be one of ' + WHENS.join('|'));
    const t = { id: board.next_id++, title, project, status: 'todo', when, owner: '', branch, initiative, spec,
      deps: deps.map(Number), created_at: now(), updated_at: '', history: [] };
    record(t, by, 'create', title);
    board.tasks.push(t);
    return t;
  },
  move(board, by, { id, status, text = '', url }) {
    if (!STATUSES.includes(status)) throw new Error('status must be one of ' + STATUSES.join('|'));
    const t = find(board, id);
    checkUrl(url);
    if (url) t.url = url;
    record(t, by, 'status', t.status + ' -> ' + status + (text ? ': ' + text : ''));
    t.status = status;
    return t;
  },
  claim(board, by, { id, branch }) {
    const t = find(board, id);
    if (t.owner && t.owner !== by && t.status === 'doing')
      throw new Error('#' + id + ' is owned by ' + t.owner + ' (board edit ' + id + ' --owner "" to take it over)');
    t.owner = by;
    if (branch) t.branch = branch;
    record(t, by, 'status', t.status + ' -> doing');
    t.status = 'doing';
    return t;
  },
  note(board, by, { id, text }) {
    if (!text) throw new Error('note text required');
    const t = find(board, id);
    record(t, by, 'note', text);
    return t;
  },
  edit(board, by, { id, ...fields }) {
    const t = find(board, id);
    const allowed = ['title', 'project', 'when', 'owner', 'branch', 'initiative', 'url', 'spec', 'deps'];
    if (fields.url) checkUrl(fields.url);
    checkInitiative(fields.initiative);
    if (fields.when !== undefined && !WHENS.includes(fields.when)) throw new Error('when must be one of ' + WHENS.join('|'));
    const changed = [];
    for (const k of allowed) if (fields[k] !== undefined) {
      const v = k === 'deps' ? [].concat(fields[k]).map(Number) : fields[k];
      if (JSON.stringify(v) !== JSON.stringify(t[k])) { changed.push(k + '=' + JSON.stringify(v)); t[k] = v; }
    }
    if (changed.length) record(t, by, 'edit', changed.join(' '));
    return t;
  },
  del(board, by, { id }) {
    const i = board.tasks.findIndex(t => t.id === Number(id));
    if (i < 0) throw new Error('no task #' + id);
    return board.tasks.splice(i, 1)[0];
  },
  reorder(board, by, { id, before }) { // move task `id` in front of task `before` (or to end)
    if (before !== undefined && !/^\d+$/.test(before)) throw new Error('before needs a card id');
    if (before !== undefined) find(board, before);
    if (Number(before) === Number(id)) return find(board, id);
    const t = ops.del(board, by, { id });
    if (before === undefined) board.tasks.push(t);
    else board.tasks.splice(board.tasks.findIndex(x => x.id === Number(before)), 0, t);
    return t;
  },
};

// ---------- CLI ----------
const MUTATING = ['add', 'claim', 'move', 'done', 'block', 'note', 'edit', 'reorder', 'rm'];
function who(required) { // the actor: the launcher takes it from the settings
  if (process.env.BOARD_AGENT) return process.env.BOARD_AGENT;
  if (required) throw new Error('no actor: run the board through its launcher, or pass --by <name>');
  return '';
}
function parseArgs(argv) {
  const pos = [], opt = {};
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a.startsWith('--')) {
      const k = a.slice(2), v = argv[i + 1] !== undefined && !argv[i + 1].startsWith('--') ? argv[++i] : true;
      if (k === 'dep') (opt.deps = opt.deps || []).push(v); else opt[k] = v;
    } else pos.push(a);
  }
  return { pos, opt };
}
function fmt(t) {
  const last = t.history.filter(h => h.type === 'note').pop();
  return `#${t.id} [${t.status}${t.when && t.when !== 'later' ? ' ' + t.when : ''}] ${t.title}` +
    (t.project ? `  (${t.project})` : '') + (t.owner ? `  @${t.owner}` : '') + (t.branch ? `  ${t.branch}` : '') + (t.initiative ? `  initiative:${t.initiative}` : '') + (t.url ? `  ${t.url}` : '') +
    (t.deps.length ? `  deps:${t.deps.join(',')}` : '') + (last ? `\n    ${last.by}: ${last.text}` : '');
}
const HELP = `usage: board <cmd> [args] [--by name] [--project name] [--json]
  add "title" [--when now|next|later] [--spec path] [--dep id]... [--branch b] [--initiative name]
  list [--status s] [--when w] [--initiative name]   ready [--initiative name]   show <id>
  claim <id> [--branch b]       move <id> <status> [--url address]  (${STATUSES.join('|')})
  done <id>  block <id> "why"   note <id> "text"
  edit <id> [--title t] [--when w] [--owner o] [--branch b] [--initiative name] [--url address] [--spec p] [--project p] [--dep id]...
  reorder <id> [--before id]    (no --before: to the end)
  rm <id>    serve <port>       file
actor: the launcher gives the name of the settings; --by <name> gives another name for one command.
  It is needed for add/claim/move/done/block/note/edit/reorder/rm. project: only with --project.`;

function cli(argv) {
  const { pos, opt } = parseArgs(argv);
  if (!FILE) throw new Error('no board file: run the board through its launcher, scripts/board.py');
  const [cmd, a, b] = pos;
  const by = opt.by || who(MUTATING.includes(cmd));
  const project = opt.project || ''; // one board for one person: a card needs no project
  const out = t => console.log(opt.json ? JSON.stringify(t, null, 2) : fmt(t));
  const list = (pred) => {
    checkInitiative(opt.initiative);
    const ts = load().tasks.filter(t => (!project || t.project === project) && (!opt.when || (t.when || 'later') === opt.when) &&
      (!opt.initiative || (t.initiative || '') === opt.initiative) && pred(t));
    if (opt.json) return console.log(JSON.stringify(ts, null, 2));
    if (!ts.length) return console.log('(none)');
    ts.forEach(t => console.log(fmt(t)));
  };
  switch (cmd) {
    case 'add': return out(mutate(bd => ops.add(bd, by, { title: a, project, spec: opt.spec, deps: opt.deps, branch: opt.branch, when: opt.when, initiative: opt.initiative })));
    case 'list': return list(t => !opt.status || t.status === opt.status);
    case 'ready': { const bd = load(); return list(t => isReady(bd, t)); }
    case 'show': { const t = find(load(), a); if (opt.json) return out(t); console.log(fmt(t));
      if (t.spec) console.log('    spec: ' + t.spec);
      t.history.forEach(h => console.log(`    ${h['at'].slice(0, 16)} ${h.by} ${h.type}: ${h.text}`)); return; }
    case 'claim': return out(mutate(bd => ops.claim(bd, by, { id: a, branch: opt.branch })));
    case 'move': return out(mutate(bd => ops.move(bd, by, { id: a, status: b, url: opt.url })));
    case 'done': return out(mutate(bd => ops.move(bd, by, { id: a, status: 'done' })));
    case 'block': return out(mutate(bd => ops.move(bd, by, { id: a, status: 'blocked', text: b })));
    case 'note': return out(mutate(bd => ops.note(bd, by, { id: a, text: b })));
    case 'edit': return out(mutate(bd => ops.edit(bd, by, { id: a, ...opt })));
    case 'reorder': return out(mutate(bd => ops.reorder(bd, by, { id: a, before: opt.before })));
    case 'rm': return out(mutate(bd => ops.del(bd, by, { id: a })));
    case 'serve': if (!Number(a)) throw new Error('serve needs a port: serve <port>'); return serve(Number(a));
    case 'file': return console.log(FILE);
    default: console.log(HELP); process.exitCode = cmd ? 1 : 0;
  }
}

// ---------- web ----------
function serve(port) {
  const html = fs.readFileSync(path.join(__dirname, 'board.html'));
  http.createServer((req, res) => {
    const send = (code, body, type = 'application/json') => { res.writeHead(code, { 'content-type': type }); res.end(body); };
    // only the page of this board: another site in the browser must not read or change the cards
    const own = ['localhost:' + port, '127.0.0.1:' + port], from = (req.headers.origin || '').replace(/^https?:\/\//, '');
    if (!own.includes(req.headers.host) || (from && !own.includes(from))) return send(403, '{"error":"not the page of this board"}');
    if (req.method === 'GET' && req.url === '/') return send(200, html, 'text/html');
    if (req.method === 'GET' && req.url === '/cards') return send(200, JSON.stringify(load()));
    if (req.method === 'POST' && req.url.startsWith('/api/')) {
      const op = ops[req.url.slice(5)];
      if (!op) return send(404, '{"error":"unknown op"}');
      let body = '';
      req.on('data', c => body += c).on('end', () => {
        try { send(200, JSON.stringify(mutate(bd => op(bd, who(true), JSON.parse(body || '{}'))))); }
        catch (e) { send(400, JSON.stringify({ error: e.message })); }
      });
      return;
    }
    send(404, '{"error":"not found"}');
  }).listen(port, '127.0.0.1', () => console.log(`board: http://localhost:${port}  file: ${FILE}`));
}

module.exports = { ops, load, mutate, isReady, STATUSES, WHENS };
if (require.main === module) {
  try { cli(process.argv.slice(2)); }
  catch (e) { console.error('error: ' + e.message); process.exitCode = 1; }
}
