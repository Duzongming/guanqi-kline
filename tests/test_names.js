// 页面脚本里有没有用到根本没定义的名字（点了才报错的那种）：node --expose-internals tests/test_names.js
const fs = require('fs'), path = require('path'), A = require('internal/deps/acorn/acorn/dist/acorn'), dir = path.join(__dirname, '../web/js'); let bad = 0;
const env = new Set([...Object.getOwnPropertyNames(globalThis), ...'window document location history navigator localStorage sessionStorage innerWidth innerHeight devicePixelRatio requestAnimationFrame cancelAnimationFrame getComputedStyle matchMedia ResizeObserver MutationObserver IntersectionObserver Image FileReader Path2D HTMLElement Element Node Event MouseEvent PointerEvent KeyboardEvent CustomEvent Option Audio alert confirm prompt scrollTo scrollX scrollY screen addEventListener removeEventListener dispatchEvent arguments module require exports speechSynthesis SpeechSynthesisUtterance AudioContext DOMParser XMLHttpRequest OffscreenCanvas ClipboardItem CSS visualViewport open close isSecureContext self HTMLAnchorElement'.split(' ')]);
for (const f of fs.readdirSync(dir).filter(x => x.endsWith('.js'))) {
  const def = new Set(), use = new Map(), add = p => { if (!p) return; if (p.type === 'Identifier') def.add(p.name); else if (p.type === 'ObjectPattern') p.properties.forEach(q => add(q.value || q.argument)); else if (p.type === 'ArrayPattern') p.elements.forEach(add); else if (p.type === 'AssignmentPattern') add(p.left); else if (p.type === 'RestElement') add(p.argument); };
  const walk = (n, up, key) => { if (!n || typeof n !== 'object') return; if (Array.isArray(n)) return n.forEach(x => walk(x, up, key)); if (!n.type) return;
    if (n.type === 'VariableDeclarator') add(n.id); if (/Function/.test(n.type)) { add(n.id); n.params.forEach(add); } if (/^Class/.test(n.type)) add(n.id); if (n.type === 'CatchClause') add(n.param);
    if (n.type === 'Identifier' && !(up.type === 'MemberExpression' && key === 'property' && !up.computed) && !(/^(Property|MethodDefinition|PropertyDefinition)$/.test(up.type) && key === 'key' && !up.computed) && !(up.type === 'UnaryExpression' && up.operator === 'typeof') && !/^(LabeledStatement|BreakStatement|ContinueStatement)$/.test(up.type) && !use.has(n.name)) use.set(n.name, n.loc.start.line);
    for (const k in n) if (k !== 'loc') walk(n[k], n, k); };
  walk(A.parse(fs.readFileSync(path.join(dir, f), 'utf8'), { ecmaVersion: 'latest', locations: true }), {}, '');
  for (const [k, l] of use) if (!def.has(k) && !env.has(k)) { bad++; console.log('没定义：' + k + '　' + f + ':' + l); }
}
console.log(bad ? '脚本里的名字：' + bad + ' 个没定义' : '脚本里的名字：通过'); process.exit(bad ? 1 : 0);
