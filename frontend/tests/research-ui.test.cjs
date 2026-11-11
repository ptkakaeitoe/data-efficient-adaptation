const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const ts = require('typescript');
const React = require('react');
const {renderToStaticMarkup} = require('react-dom/server');

// Render every screen and interaction state without API writes or model jobs.
// A test-only compiler transform injects named initial hook values. Production
// code is unchanged and React still renders the actual component tree.
const root = path.resolve(__dirname, '..');
const source = fs.readFileSync(path.join(root, 'components/research-studio.tsx'), 'utf8');
const compiled = ts.transpileModule(source, {
  compilerOptions: {jsx: ts.JsxEmit.ReactJSX, module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022},
  transformers: {before: [context => file => {
    const visit = node => {
      if (ts.isVariableDeclaration(node) && ts.isArrayBindingPattern(node.name)
        && node.initializer && ts.isCallExpression(node.initializer)
        && node.initializer.expression.getText(file) === 'useState') {
        const name = node.name.elements[0].name.text;
        return ts.factory.updateVariableDeclaration(node, node.name, node.exclamationToken, node.type,
          ts.factory.updateCallExpression(node.initializer, node.initializer.expression, node.initializer.typeArguments,
            [ts.factory.createCallExpression(ts.factory.createIdentifier('__fixture'), undefined,
              [ts.factory.createStringLiteral(name), node.initializer.arguments[0]])]));
      }
      return ts.visitEachChild(node, visit, context);
    };
    return ts.visitNode(file, visit);
  }]},
}).outputText;
const dataset = {
  id: 'qa-test', name: 'Fixture data', counts: {train: 160, validation: 40, test: 80},
  limited_articles: 40, variants: 62, originals_sha256: 'original-hash', variants_sha256: 'variant-hash',
  audit: {article_overlap: {train_test: 0}, answer_containment: true, train_only_variants: true, human_reviewed: 0, limitations: ['Generated labels']},
};
const protocol = {id: 'exp-test', config_sha256: 'test-hash', config: {name: 'Fixture experiment', stage: 'main', token_budget: 262144, seeds: [17,42,2026]}};
const run = {id: 'run-test', protocol_id: protocol.id, condition: 'repetition', seed: 17, stage: 'main', processed_tokens: 262144, test: {exact_match: .5, token_f1: .6}};
const state = {question: '', datasets: [dataset], protocols: [protocol], runs: [run], jobs: [], runtime_ready: true, models: {student: {repository: 'student'}, teacher: {repository: 'teacher'}}, summary: {}};
function render(overrides = {}) {
  const values = {screen: 'overview', state, online: true, connectedOnce: true, datasetId: dataset.id, protocolId: protocol.id, ...overrides};
  const module = {exports: {}};
  const sandboxRequire = id => {
    if (id === '@/lib/api') return {api: () => {throw Error('API access during static test');}, post: () => {throw Error('Model action during static test');}};
    if (id === '@/lib/research') return {conditionName: value => ({baseline: 'Before adaptation', repetition: 'Limited data · repetition'}[value] || value)};
    return require(id);
  };
  vm.runInNewContext(compiled, {exports: module.exports, module, require: sandboxRequire,
    __fixture: (name, initial) => Object.hasOwn(values, name) ? values[name] : initial});
  return renderToStaticMarkup(React.createElement(module.exports.default));
}
const button = (html, label) => [...html.matchAll(/<button\b([^>]*)>([\s\S]*?)<\/button>/g)]
  .find(match => match[2].replace(/<[^>]+>/g, '').includes(label));

test('all seven screens render with one main heading and accessible navigation', () => {
  for (const screen of ['overview', 'datasets', 'experiments', 'results', 'answers', 'paper', 'activity']) {
    const html = render({screen});
    assert.equal((html.match(/<h1\b/g) || []).length, 1, screen);
    assert.match(html, /id="research-main"/);
    assert.match(html, /aria-current="page"/);
    assert.match(html, /class="research-mobile-nav"/);
    assert.ok((html.match(/class="primary(?: small)?"/g) || []).length <= 1, `${screen}: only one primary action`);
  }
});
test('overview removes the decorative hero and routes its primary action to results', () => {
  const html = render();
  assert.match(html, /Review results/);
  assert.doesNotMatch(html, /research-hero|REPRODUCIBLE BY DESIGN|Can synthetic variants/);
});
test('disconnected state explains disabled model controls and retains the error', () => {
  const html = render({screen: 'answers', online: false, connectionError: 'Connection unavailable'});
  assert.match(html, /role="alert"/);
  assert.match(html, /Displaying the last received state/);
  assert.match(html, /Connect the backend to continue/);
  assert.match(button(html, 'Generate answer')[1], /disabled/);
});
test('pending actions show progress and block repeated submission', () => {
  const html = render({screen: 'experiments', busy: 'register'});
  assert.match(button(html, 'Registering…')[1], /disabled/);
  assert.match(button(html, 'Run comparison')[1], /disabled/);
});
test('data explorer distinguishes loading from empty results and keeps audit limits', () => {
  const loading = render({screen: 'datasets', recordsLoading: true});
  assert.match(loading, /aria-busy="true"/);
  assert.match(loading, /Loading examples/);
  assert.doesNotMatch(loading, /No examples match/);
  const empty = render({screen: 'datasets'});
  assert.match(empty, /No examples match/);
  assert.match(empty, /automatic checks do not replace human review/);
  assert.match(empty, /Human reviewed/);
});
test('answer output covers running, success, failure, and cancellation', () => {
  for (const status of ['running', 'completed', 'failed', 'cancelled']) {
    const job = {id: 'job-test', status, name: 'Answer job', progress: .2, result: {text: 'Naypyidaw'}, metrics: []};
    const html = render({screen: 'answers', state: {...state, jobs: [job]}, answerJob: job.id});
    if (status === 'running') {
      assert.match(html, /Generating an answer/);
      assert.match(button(html, 'Generating…')[1], /disabled/);
    } else if (status === 'completed') assert.match(html, /Naypyidaw/);
    else assert.match(html, new RegExp(`Generation ${status}`));
    assert.match(html, /Source-grounded prompting can still produce incorrect answers/);
  }
});
test('main results and pilot limitations remain distinct and tables are keyboard accessible', () => {
  const main = render({screen: 'results'});
  assert.match(main, /aria-label="Comparison summary table"|No completed test results/);
  assert.match(main, /aria-label="Run ledger table" tabindex="0"/);
  assert.match(main, /scope="col"/);
  assert.match(main, /no human factuality judgment is implied/);
  const pilotProtocol = {...protocol, config: {...protocol.config, stage: 'pilot', engine: 'mlx_quality_v1'}};
  const pilot = render({screen: 'results', state: {...state, protocols: [pilotProtocol]}});
  assert.match(pilot, /One validation seed only; no held-out test conclusion/);
  assert.match(pilot, /Main-test summaries are kept separate/);
});
test('success notice is announced and source loading is explicit', () => {
  assert.match(render({notice: 'Protocol registered'}), /class="toast" role="status"/);
  const html = render({screen: 'paper', sourcesLoading: true});
  assert.match(html, /Loading sources/);
  assert.doesNotMatch(html, /No sources are available/);
});
test('stylesheet scopes changes and includes desktop, tablet, mobile, focus and motion states', () => {
  const css = fs.readFileSync(path.join(root, 'app/research.css'), 'utf8');
  assert.match(css, /--content-width: 1760px/);
  for (const width of [1600, 1199, 1023, 767, 389]) assert.ok(css.includes(`${width}px`));
  assert.match(css, /focus-visible/);
  assert.match(css, /prefers-reduced-motion/);
  assert.match(css, /overflow-x: auto/);
  assert.match(css, /min-height: 44px/);
  assert.doesNotMatch(css, /(^|\n)(body|:root|main|\.sidebar)\s*\{/);
});

test('research palette stays monochrome and nonessential subtitles are removed', () => {
  const css = fs.readFileSync(path.join(root, 'app/research.css'), 'utf8');
  for (const [, hex] of css.matchAll(/#([0-9a-f]{3,6})\b/gi)) {
    const channels = hex.length === 3 ? [...hex] : [hex.slice(0,2), hex.slice(2,4), hex.slice(4,6)];
    assert.ok(channels.every(channel => channel === channels[0]), `Non-monochrome color #${hex}`);
  }
  const html = render();
  assert.doesNotMatch(html, /Research workspace|Questions, source passages|Repetition vs\. synthetic augmentation/);
});
