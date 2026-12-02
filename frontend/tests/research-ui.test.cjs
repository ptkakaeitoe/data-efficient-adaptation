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
const libraryModule = {exports: {}};
vm.runInNewContext(ts.transpileModule(fs.readFileSync(path.join(root, 'lib/research.ts'), 'utf8'), {compilerOptions: {module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022}}).outputText, {exports: libraryModule.exports, module: libraryModule});
const helpers = libraryModule.exports;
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
const run = {status: 'completed', id: 'run-test', protocol_id: protocol.id, condition: 'repetition', seed: 17, stage: 'main', processed_tokens: 262144, test: {exact_match: .5, token_f1: .6}};
const state = {question: '', datasets: [dataset], protocols: [protocol], runs: [run], jobs: [], runtime_ready: true, models: {student: {repository: 'student'}, teacher: {repository: 'teacher'}}, summary: {}};
function render(overrides = {}) {
  const values = {screen: 'overview', state, online: true, connectedOnce: true, datasetId: dataset.id, experimentDatasetId: dataset.id, protocolId: protocol.id, ...overrides};
  const module = {exports: {}};
  const sandboxRequire = id => {
    if (id === '@/lib/api') return {api: () => {throw Error('API access during static test');}, post: () => {throw Error('Model action during static test');}};
    if (id === '@/lib/research') return helpers;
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
  assert.match(html, /View results/);
  assert.doesNotMatch(html, /research-hero|REPRODUCIBLE BY DESIGN|Can synthetic variants/);
});
test('disconnected state explains disabled model controls and retains the error', () => {
  const html = render({screen: 'answers', online: false, connectionError: 'Connection unavailable'});
  assert.match(html, /role="alert"/);
  assert.match(html, /Displaying the last received state/);
  assert.match(html, /local service is offline/);
  assert.match(button(html, 'Generate')[1], /disabled/);
});
test('pending actions show progress and block repeated submission', () => {
  const html = render({screen: 'experiments', creatingExperiment: true, busy: 'register'});
  assert.match(button(html, 'Saving…')[1], /disabled/);
  const saved = render({screen: 'experiments', busy: 'run'});
  assert.match(button(saved, 'Starting…')[1], /disabled/);
});
test('data explorer distinguishes loading from empty results and keeps audit limits', () => {
  const loading = render({screen: 'datasets', recordsLoading: true});
  assert.match(loading, /aria-busy="true"/);
  assert.match(loading, /Loading examples/);
  assert.doesNotMatch(loading, /No examples match/);
  const empty = render({screen: 'datasets'});
  assert.match(empty, /No examples match/);
  assert.match(empty, /Automatic checks do not replace human review/);
  assert.match(empty, /human reviewed/);
});
test('answer output covers running, success, failure, and cancellation', () => {
  for (const status of ['running', 'completed', 'failed', 'cancelled']) {
    const job = {id: 'job-test', status, name: 'Answer job', progress: .2, result: {text: 'Naypyidaw'}, metrics: []};
    const html = render({screen: 'answers', state: {...state, jobs: [job]}, answerJob: job.id});
    if (status === 'running') {
      assert.match(html, /Generating…/);
      assert.match(button(html, 'Generating…')[1], /disabled/);
    } else if (status === 'completed') assert.match(html, /Naypyidaw/);
    else assert.match(html, new RegExp(`Generation ${status}`));
    assert.match(html, /Models can be wrong/);
  }
});
test('main results and pilot limitations remain distinct and tables are keyboard accessible', () => {
  const main = render({screen: 'results'});
  assert.match(main, /aria-label="Comparison summary table"|No completed evaluations/);
  assert.match(main, /aria-label="Run ledger table" tabindex="0"/);
  assert.match(main, /scope="col"/);
  assert.match(main, /do not establish human factuality or semantic correctness/);
  const pilotProtocol = {...protocol, config: {...protocol.config, stage: 'pilot', engine: 'mlx_quality_v1'}};
  const pilot = render({screen: 'results', state: {...state, protocols: [pilotProtocol]}});
  assert.match(pilot, /One validation seed only; no held-out test conclusion/);
  assert.match(pilot, /Trial results use practice questions, not the final test/);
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
  // One accent colour is allowed (matches the presentation deck); every other colour stays grey.
  const accents = new Set(['2659f2', '1d47c7']);
  for (const [, hex] of css.matchAll(/#([0-9a-f]{3,6})\b/gi)) {
    if (accents.has(hex.toLowerCase())) continue;
    const channels = hex.length === 3 ? [...hex] : [hex.slice(0,2), hex.slice(2,4), hex.slice(4,6)];
    assert.ok(channels.every(channel => channel === channels[0]), `Non-monochrome color #${hex}`);
  }
  const html = render();
  assert.doesNotMatch(html, /Research workspace|Questions, source passages|Repetition vs\. synthetic augmentation/);
});


test('new comparisons start with a small trial and hide technical controls by default', () => {
  const html = render({screen: 'experiments', creatingExperiment: true});
  assert.match(html, /value="pilot" selected=""/);
  assert.match(html, /value="16384"/);
  assert.match(html, /value="17"/);
  assert.match(html, /<details class="research-help"><summary>Advanced training settings/);
  assert.match(html, /Saving fixes these settings. Training does not start yet/);
  assert.match(html, /Tokens are pieces of text/);
});
test('saved comparisons come before setup and completed work is not offered to run again', () => {
  const completeRuns = ['baseline:0', ...['repetition', 'augmentation', 'full_data'].flatMap(condition => [17,42,2026].map(seed => `${condition}:${seed}`))].map((key,index) => {
    const [condition,seed] = key.split(':');
    return {...run, id: `run-${index}`, condition, seed: Number(seed)};
  });
  const html = render({screen: 'experiments', state: {...state, runs: completeRuns}});
  assert.match(html, /Saved comparisons/);
  assert.match(html, /Complete/);
  assert.doesNotMatch(html, /Adaptation size|Start training|Continue training/);
  assert.equal(helpers.comparisonComplete(protocol, completeRuns), true);
  assert.equal(helpers.expectedEvaluations(protocol).length, 10);
});
test('defaults prefer main evidence and its compatible question set over later trials', () => {
  const original = {...dataset, id: 'qa-original'};
  const quality = {...dataset, id: 'qa-quality', data_schema: 'new_fact_augmentation_v1'};
  const main = {...protocol, config: {...protocol.config, dataset_id: original.id}};
  const pilot = {...protocol, id: 'exp-pilot', config: {...protocol.config, stage: 'pilot', dataset_id: quality.id}};
  const values = {...state, datasets: [quality,original], protocols: [pilot,main], summary: {[main.id]: [{condition:'repetition'}]}};
  assert.equal(helpers.preferredProtocol(values).id, main.id);
  assert.equal(helpers.preferredDataset(values).id, original.id);
});
test('trials show their completed validation scores instead of an empty main summary', () => {
  const pilot = {...protocol, config: {...protocol.config, stage: 'pilot', engine: 'mlx_quality_v1', conditions: ['repetition','augmentation'], seeds: [17]}};
  const trialRun = {...run, stage: 'pilot', test: undefined, validation: {exact_match: .5, token_f1: .6}};
  const html = render({screen: 'results', state: {...state, protocols: [pilot], runs: [trialRun]}});
  assert.match(html, /This is a trial, not a final result/);
  assert.match(html, /50.0%/);
  assert.match(html, /See answers/);
  assert.match(html, /What do these scores mean/);
  assert.match(html, /not a confidence interval/);
  assert.equal(helpers.expectedEvaluations(pilot).length, 2);
});
test('interpretation never calls incomplete or pilot scores a final finding', () => {
  const scores = [{condition:'repetition',exact_match:.54},{condition:'augmentation',exact_match:.49}];
  assert.match(helpers.mainComparisonMessage(protocol,[run],scores), /not complete/);
  assert.match(helpers.mainComparisonMessage({...protocol,config:{...protocol.config,stage:'pilot'}},[run],scores), /not the final test/);
  const completeRuns = helpers.expectedEvaluations(protocol).map((key,index) => {
    const [condition,seed] = key.split(':'); return {...run,id:`run-${index}`,condition,seed:Number(seed)};
  });
  assert.match(helpers.mainComparisonMessage(protocol,completeRuns,scores), /Repeating examples scored 5.0 percentage points higher/);
});
test('data browsing precedes optional creation and explains the selected group', () => {
  const html = render({screen:'datasets'});
  assert.match(html, /Each example has a passage/);
  assert.ok(html.indexOf('Question set') < html.indexOf('Create a new question set'));
  assert.match(html, /<details class="research-help research-create-data"><summary>Create a new question set/);
  assert.match(html, /Examples available for teaching the model/);
  assert.match(html, /File fingerprints|file fingerprints/);
});


test('answer inspection opens ten examples at a time without discarding the full record', () => {
  const predictions = Array.from({length:25}, (_,index) => ({id:`example-${index}`,question:`Question ${index}`,answer:'Expected',prediction:'Model answer',title:'Article',exact_match:1,token_f1:1}));
  const html=render({screen:'results',runId:run.id,predictions});
  assert.equal((html.match(/class="research-prediction"/g)||[]).length,10);
  assert.match(html,/Showing 10 of 25 answers/);
  assert.match(html,/Show 10 more/);
  assert.equal((render({screen:'results',runId:run.id,predictions,predictionLimit:20}).match(/class="research-prediction"/g)||[]).length,20);
});


test('short navigation labels and both local models are available', () => {
  const html=render({screen:'answers'});
  assert.match(html, /value="answers" selected="">Model/);
  assert.match(html, />Overview<|>Overview<\/option>/);
  assert.doesNotMatch(html,/Try the model|Paper &amp; sources|Compare methods/);
  assert.match(html,/value="smollm2" selected="">SmolLM2 · 135M/);
  assert.match(html,/value="qwen">Qwen 2.5 · 1.5B/);
  assert.match(html,/name="prompt" required=""/);
  assert.match(html,/Source text \(optional\)/);
  assert.match(html,/Trained SmolLM2/);
  assert.match(html,/value="run:run-test"/);
  assert.doesNotMatch(button(html,'Generate')[1],/disabled/);
});
test('Qwen readiness is independent of SmolLM2 and empty prompts cannot submit', () => {
  const answer={model:'qwen',prompt:'Hello',context:'',run_id:'',max_tokens:256};
  const available=render({screen:'answers',answer,state:{...state,models:{teacher:{repository:'qwen'}}}});
  assert.doesNotMatch(button(available,'Generate')[1],/disabled/);
  const missing=render({screen:'answers',answer,state:{...state,models:{student:{repository:'smollm2'}}}});
  assert.match(button(missing,'Generate')[1],/disabled/);
  assert.match(missing,/This model is not installed/);
  assert.match(button(render({screen:'answers',answer:{...answer,prompt:'  '}}),'Generate')[1],/disabled/);
});
test('responses retain their actual model label and explain truncation', () => {
  const job={id:'generate-test',status:'completed',config:{model:'qwen'},result:{text:'Hello world',model_label:'Qwen',finish_reason:'length'}};
  const html=render({screen:'answers',state:{...state,jobs:[job]},answerJob:job.id});
  assert.match(html,/research-response-model">Qwen/);
  assert.match(html,/Hello world/);
  assert.match(html,/Output limit reached/);
});
test('running generation offers cancellation and blocks duplicate generation', () => {
  const job={id:'generate-test',status:'running',message:'Generating with Qwen',config:{model:'qwen'},result:{}};
  const html=render({screen:'answers',state:{...state,jobs:[job]},answerJob:job.id});
  assert.match(html,/Generating with Qwen/);
  assert.match(button(html,'Generating…')[1],/disabled/);
  assert.doesNotMatch(button(html,'Cancel')[1],/disabled/);
});
